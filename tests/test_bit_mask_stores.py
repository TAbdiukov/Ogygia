"""Generic mask transport preserves architectural stores and ordered history."""
import ctypes

import pytest
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn.arm_const import (UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1,
                              UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R7)

from phoneemu.machine import CoreMachine


PC, BASE = 0x1000, 0x2000
# The generic transport supports immediate STRH, including a taken condition.
SITES = ((0x98, 'b839c7e1', 1, 0, UC_ARM_REG_R3),
         (0x9C, 'bc39c711', 1, 16, UC_ARM_REG_R3),
         (0x90, 'b009c7e1', 2, 0, UC_ARM_REG_R0),
         (0x94, 'b409c711', 2, 16, UC_ARM_REG_R0))


class MaskBus:
    def __init__(self):
        self.core = CoreMachine(native_hooks='native', grouped_pending_hooks=True,
                                sparse_code_hooks=True)
        self.helper, self.uc = self.core.cpu.native_hooks, self.core.uc
        if not self.helper.bit_mask_stores_available:
            pytest.skip('optional native bit-mask stores are unavailable')
        self.uc.mem_map(PC, 0x1000)
        self.uc.mem_write(PC, b''.join(bytes.fromhex(site[1]) for site in SITES))
        self.cache = self.core.map_device(BASE, 0x1000, self,
            mapper=self.helper.map_repeated_counter_mmio)
        self.cache.begin_counter()
        self.native = self.helper.bit_mask_stores(self.cache)
        assert self.native is not None
        self.mask, self.pending, self.routes, self.status = (
            ctypes.c_uint32(value) for value in (0x0FFFFFFF, 0x800000B, 8, 0))
        self.shadows = {site[0]: ctypes.c_uint32() for site in SITES}
        self.events, self.rows, self.slow = [], [], []
        self.cache.before_slow = self.flush
        # Each context follows its complete successful ordinary write.
        for index in range(len(SITES)):
            self.store(index, 0)
            offset, code, operation, shift, source = SITES[index]
            assert self.native.learn_store(offset=offset, pc=PC+4*index,
                cpsr=self.core.cpu.cpsr, code=bytes.fromhex(code),
                address_register=UC_ARM_REG_R7, address_addend=offset,
                source_register=source, operation=operation, shift=shift,
                allowed_mask=0x0FFFFFFF, shadow=self.shadows[offset])
        self.events.clear()
        self.helper.set_python_callback_barrier(self.before, self.after)
        self.publish()

    def publish(self):
        self.native.publish(mask=self.mask, pending=self.pending, routes=self.routes,
            status=self.status, input_mask=0x0FFFFFFF,
            primary_clear_bit=0x80, routed_clear_bit=0x40)

    def before(self, kind):
        self.flush()
        self.native.revoke()

    def after(self, kind):
        if kind == 'mmio' and self.core.pending is None:
            self.publish()

    def flush(self):
        details = iter(self.native.records())
        for row in self.cache.drain_transactions():
            self.rows.append(row)
            if row[-1] == 'bit_mask':
                record = next(details)
                assert record[:4] == row[:4]
                self.events.append(record)

    def read(self, address, width):
        return self.status.value & 0xFFFF

    def write(self, address, width, value):
        self.slow.append((address, width, value))
        if width != 2:
            return
        offset = address-BASE
        if offset not in self.shadows:
            return
        operation, shift = next((site[2], site[3]) for site in SITES if site[0] == offset)
        old = self.mask.value
        bits = value << shift
        self.mask.value = ((old | bits) if operation == 1 else (old & ~bits)) & 0x0FFFFFFF
        self.shadows[offset].value = value
        eligible = self.pending.value & ~self.mask.value & 0x0FFFFFFF
        self.status.value = eligible & ~self.routes.value
        self.cache.counter.release_clear_mask = ((0x80 if self.status.value else 0)
            | (0x40 if eligible & self.routes.value else 0))
        pc, cpsr = self.core.cpu.execution_position()
        self.events.append((offset, pc, cpsr, value, old, self.mask.value,
            self.pending.value, self.routes.value, self.status.value,
            self.cache.counter.release_clear_mask))

    def store(self, index, value, *, flags=0, count=1):
        self.core.cpu.set_reg(7, BASE)
        self.uc.reg_write(UC_ARM_REG_CPSR, (self.core.cpu.cpsr & 0x0FFFFFFF) | flags)
        self.uc.reg_write(SITES[index][4], value)
        self.core.cpu.branch(PC+4*index)
        self.core.cpu.run(count)


def test_live_mask_shadow_status_and_release_change_at_actual_store():
    bus = MaskBus()
    bus.store(2, 0xABCD000B)
    assert bus.mask.value == 0x0FFFFFF4
    assert bus.shadows[0x90].value == 11
    assert bus.status.value == 3 and bus.cache.counter.release_clear_mask == 0xC0
    assert not bus.events and bus.cache.pending_reads == 0
    assert bus.cache.pending_transactions == 1 and len(bus.slow) == 4
    assert bus.core.device_transaction is None
    bus.store(3, 0x800)
    assert bus.status.value == 0x8000003
    bus.store(0, 1)
    assert bus.status.value == 0x8000002
    bus.flush()
    assert [row[-1] for row in bus.rows] == ['bit_mask']*3
    assert [row[5] for row in bus.events] == [0x0FFFFFF4, 0x07FFFFF4, 0x07FFFFF5]
    assert [row[8] for row in bus.events] == [3, 0x8000003, 0x8000002]


@pytest.mark.parametrize('kind', ['write', 'code'])
def test_python_observer_sees_immediate_state_and_exact_prior_event(kind):
    bus = MaskBus()
    seen = []
    def observe(*args):
        seen.append((bus.mask.value, bus.status.value, bus.shadows[0x90].value,
                     bus.native.active, list(bus.events)))
    if kind == 'write':
        bus.uc.hook_add(UC_HOOK_MEM_WRITE, observe, begin=BASE+0x90, end=BASE+0x91)
    else:
        bus.uc.hook_add(UC_HOOK_CODE, observe, begin=PC+12, end=PC+12)
    bus.store(2, 3, count=2 if kind == 'code' else 1)
    assert seen and seen[0][:4] == (0x0FFFFFFC, 3, 3, False)
    assert len(seen[0][4]) == 1 and seen[0][4][0][5] == 0x0FFFFFFC


def test_record_captures_inputs_instead_of_reading_later_sources():
    bus = MaskBus()
    bus.store(2, 3)
    bus.pending.value = 0
    bus.routes.value = 0
    bus.store(0, 1)
    bus.flush()
    assert [row[6:10] for row in bus.events] == [(0x800000B, 8, 3, 0x80), (0, 0, 0, 0)]


def test_thumb_store_executes_same_primitive_without_register_or_flag_changes():
    bus = MaskBus()
    pc, code = PC+0x100, bytes.fromhex('1181')  # STRH r1,[r2,#8]
    bus.uc.mem_write(pc, code)
    bus.core.cpu.set_reg(2, BASE+0x90-8)
    bus.core.cpu.set_reg(1, 3)
    bus.core.cpu.branch(pc|1)
    bus.core.cpu.run(1)
    assert bus.native.learn_store(offset=0x90, pc=pc, cpsr=bus.core.cpu.cpsr,
        code=code, address_register=UC_ARM_REG_R2, address_addend=8,
        source_register=UC_ARM_REG_R1, operation=2, shift=0,
        allowed_mask=0x0FFFFFFF, shadow=bus.shadows[0x90])
    bus.events.clear()
    bus.publish()
    bus.core.cpu.set_reg(1, 0xABCD0008)
    bus.core.cpu.branch(pc|1)
    before = bus.core.cpu.snapshot()
    bus.core.cpu.run(1)
    assert bus.mask.value == 0x0FFFFFF4
    assert bus.core.cpu.cpsr == before['cpsr'] and bus.core.cpu.reg(15) == pc+2
    assert bus.core.cpu.reg(1) == 0xABCD0008
    bus.flush()
    assert len(bus.events) == 1 and bus.events[0][3] == 8


def test_mask_metadata_uses_same_ring_slots_between_counter_reads():
    bus = MaskBus()
    pc, code = PC+0x200, bytes.fromhex('b010d2e1')  # LDRH r1,[r2]
    bus.uc.mem_write(pc, code)
    bus.cache.counter.value = 2
    assert bus.cache.learn_counter(offset=0xC4, pc=pc, cpsr=bus.core.cpu.cpsr,
        code=code, address_register=UC_ARM_REG_R2, address_addend=0,
        operation=bus.cache.PEEK, value=2, repeat=1)
    def peek():
        bus.core.cpu.set_reg(2, BASE+0xC4)
        bus.core.cpu.branch(pc)
        bus.core.cpu.run(1)
        assert bus.core.cpu.reg(1) == 2
    peek()
    bus.store(2, 3)
    peek()
    bus.store(0, 1)
    bus.flush()
    assert [row[-1] for row in bus.rows] == ['counter', 'bit_mask', 'counter', 'bit_mask']
    assert [row[5] for row in bus.events] == [0x0FFFFFFC, 0x0FFFFFFD]


def test_decoded_transactions_retain_mask_details_after_the_ring_is_drained():
    bus = MaskBus()
    bus.store(2, 3)
    bus.store(0, 1)
    expected = bus.native.records()
    rows = bus.cache.drain_transactions()
    assert bus.native.records() == []
    assert bus.native.records(rows) == expected
    assert bus.native.records(tuple(rows)) == expected
    # A slot overwritten by a different transaction cannot be interpreted
    # through the preceding decoded row. Callers capture before any reentry.
    bus.store(2, 8)
    with pytest.raises(ValueError, match='journal slot'):
        bus.native.records(rows)


@pytest.mark.parametrize('rows', [(), [(1,2,3,4,0)],
                                 [(1,2,3,4,0,'unknown')],
                                 [(0x90,PC,0xD3,3,1,'bit_mask')]])
def test_decoded_mask_details_validate_bounded_transaction_shapes(rows):
    bus = MaskBus()
    if rows == ():
        assert bus.native.records(rows) == []
    else:
        with pytest.raises(ValueError):
            bus.native.records(rows)


def test_conditional_store_not_taken_performs_no_native_or_ordinary_transaction():
    bus = MaskBus()
    bus.store(1, 0xFFFF, flags=0x40000000)
    assert len(bus.slow) == 4 and not bus.events and not bus.cache.pending_transactions
    assert bus.mask.value == 0x0FFFFFFF and not bus.shadows[0x9C].value


@pytest.mark.parametrize('change', ['flags', 'code', 'base', 'disabled', 'bounds'])
def test_unproved_store_uses_original_callback(change):
    bus = MaskBus()
    flags = 0x80000000 if change == 'flags' else 0
    if change == 'code':
        # Same architectural transaction from a different original opcode.
        bus.uc.mem_write(PC+8, bytes.fromhex('b019c7e1'))
        bus.core.cpu.set_reg(1, 3)
    if change == 'disabled':
        bus.native.revoke()
    if change == 'bounds':
        bus.mask.value = 0xFFFFFFFF
    if change == 'base':
        bus.uc.reg_write(UC_ARM_REG_R7, BASE+4)
        bus.uc.reg_write(UC_ARM_REG_R0, 3)
        bus.core.cpu.branch(PC+8)
        bus.core.cpu.run(1)
    else:
        bus.store(2, 3, flags=flags)
    assert len(bus.slow) == 5 and not bus.cache.pending_transactions
    assert not bus.rows


def test_full_ordered_ring_falls_back_without_losing_or_reordering_writes():
    bus = MaskBus()
    for index in range(65):
        bus.store(0 if index % 2 else 2, 1)
    bus.flush()
    assert len(bus.events) == 65 and len(bus.slow) == 5
    assert [row[5] & 1 for row in bus.events] == [index % 2 for index in range(65)]
    assert len(bus.rows) == 64 and all(row[-1] == 'bit_mask' for row in bus.rows)


def test_later_observer_revoke_preserves_already_accepted_fragment():
    bus = MaskBus()
    bus.uc.hook_add(UC_HOOK_MEM_WRITE, lambda *args: bus.native.revoke(),
        begin=BASE+0x90, end=BASE+0x91)
    bus.store(2, 3)
    assert bus.mask.value == 0x0FFFFFFC and len(bus.events) == 1
    assert len(bus.slow) == 4 and not bus.cache.bit_masks.staged
    bus.native.end()


def test_fragment_mismatch_retains_original_error_path():
    bus = MaskBus()
    function = bus.helper.library.phoneemu_bit_mask_write
    def corrupt(uc, *args):
        function(uc._uch, 0x94, 2, 7, ctypes.byref(bus.cache.bit_masks))
    bus.uc.hook_add(UC_HOOK_MEM_WRITE, corrupt, begin=BASE+0x90, end=BASE+0x91)
    with pytest.raises(RuntimeError, match='unmatched architectural transaction'):
        bus.store(2, 3)


def test_old_helper_retains_complete_existing_mapping(monkeypatch):
    bus = MaskBus()
    class OldLibrary:
        def __getattr__(self, name):
            if name.startswith('phoneemu_bit_mask_'):
                raise AttributeError(name)
            return getattr(library, name)
    library = bus.helper.library
    monkeypatch.setattr(bus.helper, 'library', OldLibrary())
    assert not bus.helper.bit_mask_stores_available
    assert bus.helper.bit_mask_stores(bus.cache) is None


@pytest.mark.parametrize('kwargs', [
    {'operation': 3}, {'shift': 8}, {'allowed_mask': -1}, {'shadow': 1},
    {'code': bytes.fromhex('b43987e1')},  # post-index/writeback
    {'code': bytes.fromhex('b439c7f1')},  # unconditional extension space
    {'code': bytes.fromhex('b439c701')},  # EQ not taken with Z clear
    {'address_addend': 0}, {'source_register': UC_ARM_REG_R0},
])
def test_invalid_store_proofs_are_rejected(kwargs):
    bus = MaskBus()
    args = dict(offset=0x9C, pc=PC+4, cpsr=bus.core.cpu.cpsr,
        code=bytes.fromhex(SITES[1][1]), address_register=UC_ARM_REG_R7,
        address_addend=0x9C, source_register=UC_ARM_REG_R3,
        operation=1, shift=16, allowed_mask=0x0FFFFFFF, shadow=bus.shadows[0x9C])
    with pytest.raises(ValueError):
        bus.native.learn_store(**(args | kwargs))


@pytest.mark.parametrize('field,value', [('mask', 3), ('input_mask', -1),
                                      ('primary_clear_bit', 0x100000000), ('routed_clear_bit', True)])
def test_invalid_projection_or_source_is_rejected(field, value):
    bus = MaskBus()
    args = dict(mask=bus.mask, pending=bus.pending, routes=bus.routes, status=bus.status,
        input_mask=0x0FFFFFFF, primary_clear_bit=0x80, routed_clear_bit=0x40)
    with pytest.raises(ValueError):
        bus.native.publish(**(args | {field: value}))
