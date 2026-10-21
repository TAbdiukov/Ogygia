"""Generic no-effect store filtering retains ARM execution and fallback guards."""
import struct

import pytest
from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)

from phoneemu.native_hooks import NativeHooks, RepeatedCounterMMIO
from phoneemu.machine import CoreMachine

BASE, PC, WRITE, READ = 0x2000, 0x1000, 0x2040, 0x2020
STORE = struct.pack('<I', 0xE1C310B0)  # STRH r1,[r3], no writeback.
LOAD = struct.pack('<I', 0xE1D020B0)  # LDRH r2,[r0].


class Bus:
    def __init__(self, *, repeated=True):
        helper = NativeHooks('native')
        if not helper.repeated_counter_available:
            pytest.skip('optional repeated-counter native extension is unavailable')
        self.core = CoreMachine(native_hooks='native')
        self.uc = self.core.uc
        self.uc.mem_map(PC, 0x1000)
        self.uc.mem_write(PC, STORE + LOAD)
        for reg, value in ((UC_ARM_REG_CPSR, 0xD3), (UC_ARM_REG_R0, READ),
                           (UC_ARM_REG_R1, 3), (UC_ARM_REG_R3, WRITE)):
            self.uc.reg_write(reg, value)
        self.rows, self.slow_writes = [], []
        self.retained, self.last, self.repeat = 3, None, 0
        mapper = helper.map_repeated_counter_mmio if repeated else helper.map_counter_mmio
        self.cache = self.core.map_device(BASE, 0x1000, self, mapper=mapper)
        self.cache.before_slow = self.flush
        if repeated:
            self.cache.repeated_enabled = True
        self.cache.counter.value = 7
        self.cache.begin_counter()
        self.core.cpu.branch(PC)

    def flush(self):
        for offset, pc, cpsr, value, repeat in self.cache.drain_counter():
            self.rows.append(('read' if repeat else 'write', offset, value))
            self.last, self.repeat = (value, repeat) if repeat else (None, 0)

    def write(self, address, width, value):
        uc, offset = self.uc, address-BASE
        # Architectural bus writes precede mapped fragment callbacks. Owners
        # drain earlier cached history before their ordinary mutation, as the
        # OT Devices layer does; the generic mapper supplies no device policy.
        self.flush()
        self.slow_writes.append((offset, width, value))
        self.rows.append(('write', offset, value))
        self.last, self.repeat = None, 0
        self.retained = value
        if (isinstance(self.cache, RepeatedCounterMMIO) and offset == WRITE-BASE and width == 2
                and value == 3 and uc.reg_read(UC_ARM_REG_PC) == PC
                and bytes(uc.mem_read(PC, 4)) == STORE):
            self.cache.learn_repeated_write(offset=offset, pc=PC,
                cpsr=uc.reg_read(UC_ARM_REG_CPSR), code=STORE,
                address_register=UC_ARM_REG_R3, address_addend=0,
                source_register=UC_ARM_REG_R1, value=value)

    def read(self, address, width):
        uc, offset = self.uc, address-BASE
        value = self.cache.counter.value
        self.repeat = self.repeat+1 if self.last == value else 1
        self.last = value
        self.rows.append(('read', offset, value))
        if offset == READ-BASE and width == 2:
            self.cache.learn_counter(offset=offset, pc=PC+4,
                cpsr=uc.reg_read(UC_ARM_REG_CPSR), code=LOAD,
                address_register=UC_ARM_REG_R0, address_addend=0,
                operation=self.cache.PEEK, value=value, repeat=self.repeat)
        return value

    def store(self):
        self.core.cpu.run(1)
        # Explicitly restart at this original ARM instruction for each trial.
        # Tests below supply changed registers/code before calling store.
        assert self.uc.reg_read(UC_ARM_REG_PC) == PC+4
        assert self.core.device_transaction is None
        self.core.cpu.branch(PC)

    def load(self):
        self.core.cpu.branch(PC+4)
        self.core.cpu.run(1)
        assert self.uc.reg_read(UC_ARM_REG_R2) == 7
        self.core.cpu.branch(PC)


def test_original_counter_mapper_keeps_all_write_callbacks():
    bus = Bus(repeated=False)
    for _ in range(6):
        bus.store()
    assert len(bus.slow_writes) == 6
    assert bus.cache.pending_transactions == 0


def test_bounded_write_ring_preserves_every_original_store_and_cpu_state():
    bus = Bus()
    before = tuple(bus.uc.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                                    UC_ARM_REG_R3, UC_ARM_REG_CPSR))
    for _ in range(130):
        bus.store()
    assert bus.cache.pending_reads == 0
    assert bus.cache.pending_transactions == 64
    bus.flush()
    assert len(bus.slow_writes) == 2
    assert bus.rows == [('write', WRITE-BASE, 3)] * 130
    assert tuple(bus.uc.reg_read(reg) for reg in (UC_ARM_REG_R0, UC_ARM_REG_R1,
                                                UC_ARM_REG_R3, UC_ARM_REG_CPSR)) == before


def test_interleaved_read_write_ring_invalidates_repeat_and_keeps_chronology():
    bus = Bus()
    for _ in range(80):
        bus.store()
        bus.load()
        bus.load()
    bus.flush()
    assert bus.rows == [('write', WRITE-BASE, 3), ('read', READ-BASE, 7),
                        ('read', READ-BASE, 7)] * 80
    assert bus.cache.counter.value == 7
    assert bus.last == 7 and bus.repeat == 2


def test_accepted_write_is_published_before_later_architectural_observer():
    bus = Bus()
    if not getattr(bus.cache._helper.library, '_phoneemu_repeated_at_store', False):
        pytest.skip('optional architectural repeated-store journal unavailable')
    bus.store()
    observed = []
    def after_store(uc,access,address,width,value,data):
        bus.flush()
        observed.append(list(bus.rows))
        bus.retained = 99
        bus.cache.revoke_future_repeated_writes()
    bus.uc.hook_add(UC_HOOK_MEM_WRITE,after_store,begin=WRITE,end=WRITE+1)
    bus.store()
    bus.flush()
    assert observed == [[('write',WRITE-BASE,3)]*2]
    assert bus.rows == [('write',WRITE-BASE,3)]*2
    assert bus.retained == 99 and len(bus.slow_writes) == 1
    assert not bus.cache.repeated.staged and not bus.cache.repeated.fragment_error


@pytest.mark.parametrize('change', ['cpsr', 'address', 'value', 'code', 'pending-dsp', 'direct'])
def test_changed_context_and_direct_mutations_use_original_write_callback(change):
    bus = Bus()
    bus.store()
    if change == 'cpsr':
        bus.uc.reg_write(UC_ARM_REG_CPSR, 0x53)
    elif change == 'address':
        bus.uc.reg_write(UC_ARM_REG_R3, WRITE+2)
    elif change == 'value':
        bus.uc.reg_write(UC_ARM_REG_R1, 4)
    elif change == 'code':
        bus.uc.mem_write(PC, struct.pack('<I', 0xE5C31000))  # STRB retains callback.
    elif change == 'pending-dsp':
        bus.cache._state.skipped = 1
    else:
        bus.retained = 0
        bus.cache.clear_repeated_writes(offset=WRITE-BASE, width=2)
    bus.store()
    assert len(bus.slow_writes) == 2


def test_generic_store_learning_rejects_wrong_operands_and_nonstores():
    bus = Bus()
    kwargs = dict(offset=WRITE-BASE, pc=PC, cpsr=0xD3, code=STORE,
                  address_register=UC_ARM_REG_R3, address_addend=0,
                  source_register=UC_ARM_REG_R1, value=3)
    for changed in (dict(code=LOAD), dict(source_register=UC_ARM_REG_R0),
                    dict(address_register=UC_ARM_REG_R1), dict(address_addend=2),
                    dict(value=0x10000), dict(offset=WRITE-BASE+1)):
        with pytest.raises(ValueError):
            bus.cache.learn_repeated_write(**(kwargs | changed))


@pytest.mark.parametrize('change', ['value', 'overlap', 'all'])
def test_unmatched_native_fragment_traps_without_running_device_callback(change):
    bus = Bus()
    bus.store()
    def corrupt_after_native_observer(uc, access, address, width, value, data):
        if bus.cache.repeated.staged:
            if change == 'value':
                bus.cache.repeated.staged_value ^= 1
            elif change == 'overlap':
                bus.cache.clear_repeated_writes(offset=WRITE-BASE, width=2)
            else:
                bus.cache.clear_repeated_writes()
    bus.uc.hook_add(UC_HOOK_MEM_WRITE, corrupt_after_native_observer,
                    begin=WRITE, end=WRITE+1)
    with pytest.raises(RuntimeError, match='unmatched architectural transaction'):
        bus.store()
    assert len(bus.slow_writes) == 1
    assert bus.core.device_transaction is None and not bus.cache.repeated.staged


def test_unrelated_inflight_proof_revocation_retains_exact_staged_store():
    bus = Bus()
    bus.store()
    def invalidate_unrelated_after_native_observer(uc, access, address, width, value, data):
        if bus.cache.repeated.staged:
            bus.cache.clear_repeated_writes(offset=READ-BASE, width=2)
    bus.uc.hook_add(UC_HOOK_MEM_WRITE, invalidate_unrelated_after_native_observer,
                    begin=WRITE, end=WRITE+1)
    bus.store()
    bus.flush()
    assert len(bus.slow_writes) == 1
    assert bus.rows == [('write', WRITE-BASE, 3)] * 2
    assert not bus.cache.repeated.staged and not bus.cache.repeated.fragment_error


def test_proof_learning_reuses_only_revoked_slots_after_context_validation():
    bus = Bus()
    kwargs = dict(offset=WRITE-BASE, pc=PC, cpsr=0xD3, code=STORE,
                  address_register=UC_ARM_REG_R3, address_addend=0,
                  source_register=UC_ARM_REG_R1, value=3)
    for flags in range(16):
        assert bus.cache.learn_repeated_write(**(kwargs | {'cpsr': 0xD3 | flags << 28}))
    assert bus.cache.repeated.rule_count == 16
    before = bytes(bus.cache.repeated.rules)
    assert not bus.cache.learn_repeated_write(**(kwargs | {'pc': PC+8}))
    assert bytes(bus.cache.repeated.rules) == before
    bus.cache.clear_repeated_writes(offset=WRITE-BASE, width=2)
    # An invalid candidate cannot replace a revoked slot either.
    with pytest.raises(ValueError):
        bus.cache.learn_repeated_write(**(kwargs | {'pc': PC+8, 'code': LOAD}))
    assert not any(rule.enabled for rule in bus.cache.repeated.rules)
    assert bus.cache.learn_repeated_write(**(kwargs | {'pc': PC+8}))
    assert bus.cache.repeated.rule_count == 16
    assert sum(rule.enabled for rule in bus.cache.repeated.rules) == 1
    assert bus.cache.repeated.rules[0].pc == PC+8
