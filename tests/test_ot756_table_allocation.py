"""Live pool-lease checks; declared metadata is not native boot evidence.

The final test also obtains and frees slots through original table/allocator
instructions. Generic memory imports remain independent of this pool contract.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import (
    architectural_state, controlled_library, seed_table_pool,
)  # noqa: F401
from test_ot756_table_native import (
    original_heap_table_fixture, RECORD, STACK,
)  # noqa: F401


POINTER, OWNER, FRAME = 0x030025D0, 0x03140000, 0x50000


def protected(machine, allocation):
    p, capacity = allocation['table'], allocation['capacity']
    return (architectural_state(machine), machine.read(p-4, capacity+8),
            machine.read(allocation['descriptor'], 0x14),
            machine.read(0x03169D98, 8+28*4),
            deepcopy(machine.rom_library.summary()), machine.flash.snapshot(),
            deepcopy({k: v for k, v in vars(machine.board.timers).items() if k not in ('trace','_machine')}),
            machine.board.interrupts.snapshot(),
            machine.pending, machine.device_transaction)


def test_first_and_last_slots_of_all_original_classes_allow_arbitrary_caller(controlled_library):
    m = controlled_library
    # No current task, canonical SP, or instruction caller is an allocation
    # permission. These registers are deliberately unrelated to the consumer.
    for register, value in ((10, 0xDEAD0000), (13, 0x100), (14, 0x333), (15, 0x50200)):
        m.cpu.set_reg(register, value)
    cursor = 0x03002324+28*20
    image = m.firmware.data
    for index in range(28):
        capacity = int.from_bytes(image[0xB83E90+4*index:0xB83E94+4*index], 'little')
        quantity = image[0xB83F00+index]
        for slot in set((0, quantity-1)):
            p = cursor+4+slot*(capacity+4)
            a = seed_table_pool(m, p)
            assert a['index'] == index and a['capacity'] == capacity
            # A neighboring allocation does not invalidate this live slot.
            tag = int.from_bytes(m.read(p+capacity, 2), 'little')
            m.write(p+capacity, (tag | 1).to_bytes(2, 'little'))
            before = protected(m, a)
            assert m.rom_library._table_allocation(p, capacity, OWNER, FRAME) == capacity
            assert m.rom_library._table_allocation(p, 0, OWNER, FRAME) == capacity
            assert protected(m, a) == before
        cursor += quantity*(capacity+4)
    assert cursor+4 == 0x0312EEA8


def test_lease_reads_only_consumed_metadata_and_never_payload_or_caller_contents(
        controlled_library, monkeypatch):
    m = controlled_library
    a = seed_table_pool(m, POINTER)
    m.write(POINTER, b'P'*a['capacity'])
    before, original = protected(m, a), m.read

    def read(address, size):
        assert not (address < POINTER+a['capacity'] and POINTER < address+size)
        assert not (address < OWNER+6 and OWNER < address+size)
        assert not (address < FRAME+0x28 and FRAME < address+size)
        return original(address, size)

    def forbidden(*args, **kwargs):
        pytest.fail('allocation verification performed guest or device work')

    with monkeypatch.context() as patch:
        patch.setattr(m, 'read', read)
        patch.setattr(m.memory, 'write', forbidden)
        patch.setattr(m.memory, 'write_code', forbidden)
        patch.setattr(m.flash, 'read', forbidden)
        patch.setattr(m.flash, 'write', forbidden)
        assert m.rom_library._table_allocation(POINTER, 4, OWNER, FRAME) == a['capacity']
    assert protected(m, a) == before


@pytest.mark.parametrize('changed', (
    'freed', 'header-tag', 'header-index', 'trailer-tag', 'trailer-index',
    'bounds', 'class-owner', 'quantity', 'used-zero', 'used-over-peak',
    'peak-over-total', 'capacity', 'descriptor-owner', 'allocator-code',
    'allocator-literal', 'unsupported-image',
))
def test_invalid_live_allocation_rejects_without_effects(controlled_library, changed):
    m = controlled_library
    a = seed_table_pool(m, POINTER)
    d, cap = a['descriptor'], a['capacity']
    if changed == 'freed':
        m.write(POINTER-4, (int.from_bytes(m.read(POINTER-4, 2), 'little') & ~1).to_bytes(2, 'little'))
    elif changed == 'header-tag': m.write(POINTER-4, b'\x01\0')
    elif changed == 'header-index': m.write(POINTER-2, b'\x1c\0')
    elif changed == 'trailer-tag': m.write(POINTER+cap, bytes(2))
    elif changed == 'trailer-index': m.write(POINTER+cap+2, b'\x1c\0')
    elif changed == 'bounds': m.w32(0x03169D9C, 0x0312EEA4)
    elif changed == 'class-owner': m.w32(0x03169DA0+a['index']*4, d+4)
    elif changed == 'quantity': m.write(d, bytes(1))
    elif changed == 'used-zero': m.write(d+1, bytes(1))
    elif changed == 'used-over-peak': m.write(d+1, b'\x02\x01')
    elif changed == 'peak-over-total': m.write(d+2, bytes((a['quantity']+1,)))
    elif changed == 'capacity': m.w32(d+8, cap+4)
    elif changed == 'descriptor-owner': m.w32(d+16, 0)
    elif changed == 'allocator-code': m.memory.write_code(0x1B4E8, bytes(2))
    elif changed == 'allocator-literal': m.memory.write_code(0x03B83F1C, bytes(2))
    elif changed == 'unsupported-image':
        raw = bytearray(m.firmware.data); raw[0] ^= 1
        m.firmware = SimpleNamespace(data=raw, file_data=raw, sha256=m.firmware.sha256)
    before = protected(m, a)
    with pytest.raises(Trap, match='OT756 ROM HLE guard'):
        m.rom_library._table_allocation(POINTER, 4, OWNER, FRAME)
    assert protected(m, a) == before


@pytest.mark.parametrize('index,value', (
    (0, True), (0, POINTER+1), (0, POINTER+4), (0, -1), (0, 0x100000000),
    (1, True), (1, -1), (1, 0x100000000), (1, 0x100000),
    (2, True), (2, 0x06000000), (3, True), (3, 0xFFFFFFFF),
))
def test_bad_slot_size_or_safety_extent_rejects_atomically(controlled_library, index, value):
    m = controlled_library
    a = seed_table_pool(m, POINTER)
    args = [POINTER, 4, OWNER, FRAME]; args[index] = value
    before = protected(m, a)
    with pytest.raises(Trap, match='OT756 ROM HLE guard'):
        m.rom_library._table_allocation(*args)
    assert protected(m, a) == before


@pytest.mark.parametrize('index,offset', ((2, -4), (2, 0), (2, 16), (3, -4), (3, 0), (3, 16)))
def test_entire_slot_including_boundary_tags_cannot_own_record_or_frame(
        controlled_library, index, offset):
    m = controlled_library
    a = seed_table_pool(m, POINTER)
    assert a['capacity'] == 16
    args = [POINTER, 4, OWNER, FRAME]; args[index] = POINTER+offset
    before = protected(m, a)
    with pytest.raises(Trap, match='overlaps live record/frame/code'):
        m.rom_library._table_allocation(*args)
    assert protected(m, a) == before


def test_original_allocate_grow_and_free_determine_live_lease(original_heap_table_fixture):
    m, call = original_heap_table_fixture
    m.write(RECORD, b'\xff'*4+bytes(2))
    original_pointer = None
    for key in range(1, 6):
        call(0, key, 0x1000+key)
        pointer = m.u32(RECORD)
        capacity = m.rom_library._table_allocation(pointer, key*4, RECORD, STACK)
        assert capacity >= key*4
        if key == 1: original_pointer = pointer
    assert pointer != original_pointer  # Fifth item grew past native16B slot.
    with pytest.raises(Trap, match='allocation ownership'):
        m.rom_library._table_allocation(original_pointer, 4, RECORD, STACK)
    call(4)  # Original native free, then sentinel publication.
    assert m.u32(RECORD) == 0xFFFFFFFF
    with pytest.raises(Trap, match='allocation ownership'):
        m.rom_library._table_allocation(pointer, 4, RECORD, STACK)
    assert not m.flash.path.exists()


@pytest.mark.parametrize('consumer', ('directory', 'hash'))
def test_existing_metadata_consumers_reuse_the_same_live_pool_check(controlled_library, consumer):
    m = controlled_library
    if consumer == 'directory':
        from ot756 import directory_prefix
        from test_ot756_directory_prefix import seed_prefix, protected as capture
        fixture = seed_prefix(m)
        before = capture(m, fixture)
        directory_prefix.validate(m.rom_library, 'copy8', m.cpu.reg(0), m.cpu.reg(1), 0,
                                  fixture['sp'])
        assert capture(m, fixture) == before
    else:
        from ot756 import hash_tail
        from test_ot756_hash_tail import enter_tail, protected as capture, STACK as frame
        enter_tail(m)
        before = capture(m)
        hash_tail.validate(m.rom_library, 'copy8', m.cpu.reg(0), m.cpu.reg(1), 0, frame)
        assert capture(m) == before
