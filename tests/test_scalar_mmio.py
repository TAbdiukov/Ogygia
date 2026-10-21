"""Board-authorized stable reads keep original loads and diagnostic ordering."""
import struct

import pytest
from unicorn.arm_const import (UC_ARM_REG_CPSR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)

from phoneemu.machine import CoreMachine
from phoneemu.native_hooks import NativeHooks


BASE, PC, ADDRESS, WRITE = 0x2000, 0x1000, 0x2020, 0x2040
LOAD = struct.pack('<I', 0xE1D020B0)  # LDRH r2,[r0].
STORE = struct.pack('<I', 0xE1C310B0)  # STRH r1,[r3].


class Scalar:
    def __init__(self, *, stable=False):
        helper = NativeHooks('native')
        if not helper.scalar_mmio_available:
            pytest.skip('optional scalar-MMIO native extension is unavailable')
        self.core = CoreMachine(native_hooks='native')
        self.uc = self.core.uc
        self.uc.mem_map(PC, 0x1000)
        self.uc.mem_write(PC, LOAD + STORE)
        for register, value in ((UC_ARM_REG_CPSR, 0xD3), (UC_ARM_REG_R0, ADDRESS),
                                (UC_ARM_REG_R1, 3), (UC_ARM_REG_R3, WRITE)):
            self.uc.reg_write(register, value)
        self.value, self.stable, self.learning = 7, stable, True
        self.slow_reads, self.slow_writes, self.rows = [], [], []
        self.last, self.repeat = None, 0
        self.cache = self.core.map_device(BASE, 0x1000, self,
                                          mapper=helper.map_repeated_counter_mmio)
        self.cache.before_slow = self.flush
        self.cache.repeated_enabled = True
        self.cache.begin_counter()
        self.cache.begin_scalar_reads()

    def proof(self):
        return dict(offset=ADDRESS-BASE, pc=PC, cpsr=self.uc.reg_read(UC_ARM_REG_CPSR),
                    code=LOAD, address_register=UC_ARM_REG_R0, address_addend=0,
                    value=self.value, repeat=self.repeat, stable_across_writes=self.stable)

    def flush(self):
        for offset, pc, cpsr, value, repeat, kind in self.cache.drain_transactions():
            self.rows.append((kind, offset, value, repeat))
            self.last, self.repeat = (value, repeat) if repeat else (None, 0)

    def read(self, address, width):
        self.slow_reads.append((address, width))
        self.repeat = self.repeat+1 if self.last == self.value else 1
        self.last = self.value
        self.rows.append(('ordinary', address-BASE, self.value, self.repeat))
        if self.repeat >= 65536:
            raise ValueError('ordinary diagnostic limit')
        if self.learning and address == ADDRESS and width == 2:
            assert self.cache.learn_scalar_read(**self.proof())
        return self.value

    def write(self, address, width, value):
        self.flush()
        self.slow_writes.append((address, width, value))
        self.rows.append(('ordinary-write', address-BASE, value, 0))
        self.last, self.repeat = None, 0
        if address == WRITE and width == 2 and value == 3:
            self.cache.learn_repeated_write(offset=WRITE-BASE, pc=PC+4, cpsr=0xD3,
                code=STORE, address_register=UC_ARM_REG_R3, address_addend=0,
                source_register=UC_ARM_REG_R1, value=value)

    def load(self):
        self.core.cpu.branch(PC)
        self.core.cpu.run(1)
        assert self.uc.reg_read(UC_ARM_REG_PC) == PC+4
        return self.uc.reg_read(UC_ARM_REG_R2)

    def store(self):
        self.core.cpu.branch(PC+4)
        self.core.cpu.run(1)
        assert self.uc.reg_read(UC_ARM_REG_PC) == PC+8


def test_scalar_executes_every_load_and_leaves_independent_counter_untouched():
    scalar = Scalar()
    scalar.cache.counter.value = 123
    assert [scalar.load() for _ in range(8)] == [7]*8
    scalar.flush()
    assert len(scalar.slow_reads) == 1
    assert scalar.rows == [('ordinary', ADDRESS-BASE, 7, 1)] + [
        ('scalar', ADDRESS-BASE, 7, n) for n in range(2, 9)]
    assert scalar.cache.counter.value == 123
    assert scalar.uc.reg_read(UC_ARM_REG_CPSR) == 0xD3


def test_new_interval_requires_fresh_values_but_keeps_live_context_proof():
    scalar = Scalar(stable=True)
    scalar.load()
    scalar.cache.end_scalar_reads()
    scalar.cache.begin_scalar_reads()
    scalar.value = 11
    scalar.cache.set_scalar_value(ADDRESS-BASE, scalar.value)
    assert scalar.load() == 11
    assert len(scalar.slow_reads) == 1
    scalar.flush()
    assert scalar.rows[-1] == ('scalar', ADDRESS-BASE, 11, 1)
    scalar.cache.end_scalar_reads()
    scalar.learning = False
    scalar.value = 12
    scalar.cache.begin_scalar_reads()
    assert scalar.load() == 12
    assert len(scalar.slow_reads) == 2


def test_batched_value_publication_refreshes_retained_context_in_one_call():
    scalar = Scalar(stable=True)
    scalar.load()
    scalar.cache.end_scalar_reads()
    scalar.cache.begin_scalar_reads()
    scalar.value = 19
    scalar.cache.publish_scalar_values([(ADDRESS-BASE, 19), (ADDRESS+2-BASE, 29)])
    assert scalar.load() == 19
    assert len(scalar.slow_reads) == 1


def test_selected_value_revocation_retains_consumers_and_undrained_history():
    scalar = Scalar(stable=True)
    scalar.load()
    scalar.cache.clear_scalar_values([ADDRESS+2-BASE])
    scalar.load()
    assert len(scalar.slow_reads) == 1
    assert scalar.cache.pending_transactions == 1
    scalar.cache.clear_scalar_values([ADDRESS-BASE])
    assert scalar.cache.pending_transactions == 1
    assert scalar.cache.scalar.rule_count == 1
    scalar.learning = False
    scalar.value = 13
    assert scalar.load() == 13
    assert len(scalar.slow_reads) == 2
    scalar.value = 17
    scalar.cache.publish_scalar_values([(ADDRESS-BASE, scalar.value)])
    assert scalar.load() == 17
    assert len(scalar.slow_reads) == 2


@pytest.mark.parametrize('offsets', [[], [1], [-2], [0x1000], [False]])
def test_selected_value_revocation_requires_mapped_halfwords(offsets):
    scalar = Scalar()
    with pytest.raises(ValueError):
        scalar.cache.clear_scalar_values(offsets)


def test_counter_interval_end_also_disables_preceding_scalar_values():
    scalar = Scalar(stable=True)
    scalar.load()
    scalar.cache.end_counter()
    scalar.cache.begin_counter()
    scalar.value = 23
    scalar.learning = False
    assert scalar.load() == 23
    assert len(scalar.slow_reads) == 2


@pytest.mark.parametrize('stable', [False, True])
@pytest.mark.parametrize('native_repeated', [False, True])
def test_all_architectural_writes_revoke_only_explicitly_mutable_values(stable, native_repeated):
    scalar = Scalar(stable=stable)
    if native_repeated:
        scalar.store()  # Learn a no-effect write before learning the scalar.
    scalar.load()
    scalar.store()
    assert scalar.load() == 7
    scalar.flush()
    assert len(scalar.slow_reads) == (1 if stable else 2)
    assert len(scalar.slow_writes) == 1
    if native_repeated:
        assert [row[0] for row in scalar.rows] == [
            'ordinary-write', 'ordinary', 'write', 'scalar' if stable else 'ordinary']


@pytest.mark.parametrize('change', ['cpsr', 'code', 'address', 'disabled', 'cleared'])
def test_changed_or_unowned_context_retains_ordinary_read(change):
    scalar = Scalar(stable=True)
    scalar.load()
    scalar.learning = False
    if change == 'cpsr':
        scalar.uc.reg_write(UC_ARM_REG_CPSR, 0x53)
    elif change == 'code':
        scalar.uc.mem_write(PC, struct.pack('<I', 0xE1D010B0))
        scalar.uc.ctl_remove_cache(PC, PC+4)
    elif change == 'address':
        scalar.uc.reg_write(UC_ARM_REG_R0, ADDRESS+2)
    elif change == 'disabled':
        scalar.cache.end_scalar_reads()
    else:
        scalar.cache.invalidate_scalar_reads()
    scalar.load()
    assert len(scalar.slow_reads) == 2


def test_bounded_shared_ring_flushes_before_65th_scalar_transaction():
    scalar = Scalar()
    assert [scalar.load() for _ in range(130)] == [7]*130
    scalar.flush()
    assert len(scalar.slow_reads) == 2
    assert len(scalar.rows) == 130
    assert [row[3] for row in scalar.rows] == list(range(1, 131))


@pytest.mark.parametrize('repeat', [4095, 65535])
def test_scalar_diagnostic_boundaries_remain_ordinary_transactions(repeat):
    scalar = Scalar()
    scalar.load()
    scalar.repeat = repeat
    scalar.cache.counter.polls[0].repeat = repeat
    if repeat == 65535:
        with pytest.raises(ValueError, match='ordinary diagnostic limit'):
            scalar.load()
    else:
        scalar.load()
    assert len(scalar.slow_reads) == 2
    assert scalar.rows[-1][3] == repeat+1


def test_legacy_five_field_drain_preserves_true_repeat_without_internal_kind_marker():
    scalar = Scalar()
    scalar.load()
    scalar.load()
    assert scalar.cache.drain_counter() == [(ADDRESS-BASE, PC, 0xD3, 7, 2)]


@pytest.mark.parametrize('change', [dict(offset=1), dict(value=65536), dict(code=STORE),
    dict(address_register=UC_ARM_REG_R1), dict(address_addend=2), dict(stable_across_writes=1),
    dict(repeat=65536)])
def test_scalar_proof_rejects_malformed_or_unproved_loads(change):
    scalar = Scalar()
    scalar.repeat = 1
    with pytest.raises(ValueError):
        scalar.cache.learn_scalar_read(**(scalar.proof() | change))


@pytest.mark.parametrize('values', [[], [(1, 3)], [(0, 65536)], [(0, 1), (0, 2)]])
def test_batch_publication_rejects_malformed_values(values):
    scalar = Scalar()
    with pytest.raises(ValueError):
        scalar.cache.publish_scalar_values(values)


def test_older_helper_keeps_complete_ordinary_read_path_without_scalar_exports():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    helper = NativeHooks('native')
    if not helper.repeated_counter_available:
        pytest.skip('optional repeated-counter native extension is unavailable')
    library = helper.library

    class OlderLibrary:
        def __getattr__(self, name):
            if name.startswith('phoneemu_scalar_'):
                raise AttributeError(name)
            return getattr(library, name)

    helper.library = OlderLibrary()
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(PC, 0x1000)
    uc.mem_write(PC, LOAD)
    uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    uc.reg_write(UC_ARM_REG_R0, ADDRESS)
    reads = []
    def read(uc, offset, width, data):
        reads.append((offset, width))
        return 31
    cache = helper.map_repeated_counter_mmio(uc, BASE, 0x1000, read, lambda *args: None)
    cache.begin_counter()
    cache.begin_scalar_reads()
    assert not cache.scalar_reads_available
    for _ in range(5):
        uc.emu_start(PC, 0, count=1)
        assert uc.reg_read(UC_ARM_REG_R2) == 31
    assert reads == [(ADDRESS-BASE, 2)]*5
    assert cache.drain_transactions() == []
