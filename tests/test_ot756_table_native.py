"""Controlled whole native table routines, never boot/Home/scheduler passes.

Original reset initializes the pools/LCD, then publishes the heap API object.
The fixture stops before the first naturally reached table entry, then enters
the original table routine with isolated arguments/stack/return sentinel. Native
allocator/free, search, pointer publication and record updates remain guest
instructions; only the unavailable memory import uses its guarded HLE contract.
"""
import os
import json
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.memory import MemoryRegion

ENTRY, INSERT_COPY, DELETE_COPY = 0x03B72978, 0x03B72A38, 0x03B72A8A
SENTINEL, STACK, RECORD = 0x00100000, 0x0003A000, 0x03140000
PROFILE, DESCRIPTORS = 0x03B83F1C, 0x03169DA0


@pytest.fixture(scope='module')
def original_heap_table_fixture(tmp_path_factory):
    configured = os.environ.get('OT756_FIRMWARE')
    if not configured:
        pytest.skip('Set OT756_FIRMWARE for controlled original table/allocator instruction fixtures')
    firmware = Path(configured)
    assert firmware.is_file(), 'OT756_FIRMWARE explicitly points to a missing/non-file image'
    machine = OT756Machine(firmware, OT756Profile(startup_latch=16,
        hold_startup_contact=True, counter_ticks_per_opportunity=32), fresh=True,
        read_only=True, output=tmp_path_factory.mktemp('ot756-native-table-fixture'),
        stop_at='LCD_STARTUP_FRAME')
    assert machine.run(10000) == 'LCD_STARTUP_FRAME'
    assert machine.cpu.cpsr & 0x3F == 0x33
    heap_before = machine.u32(0x031615B0)
    published, native_entry = [], []

    def heap_published(uc, address, width, data):
        if machine.cpu.reg(4) == 0x031615B0:
            assert machine.read(0x03B7CEF4, 0x2C) == machine.firmware.data[0xB7CEF4:0xB7CF20]
            predecessor = machine.recent_instructions[-2]
            assert (predecessor['address'], predecessor['width']) == (0x03B7CF18, 2)
            published.append(machine.u32(0x031615B0))

    def table_entry(uc, address, width, data):
        assert width == 2 and machine.cpu.cpsr & 0x3F == 0x33
        assert machine.read(ENTRY, 2) == machine.firmware.data[0xB72978:0xB7297A]
        native_entry.append(machine.context())
        machine.pending = ('stop', 'CONTROLLED_NATIVE_TABLE_SEED_ENTRY')
        uc.emu_stop()  # The naturally reached routine has not executed PUSH.

    publication_hook = machine.uc.hook_add(UC_HOOK_CODE, heap_published,
        begin=0x03B7CF1A, end=0x03B7CF1A)
    entry_hook = machine.uc.hook_add(UC_HOOK_CODE, table_entry, begin=ENTRY, end=ENTRY)
    machine.stop_at = None
    assert machine.run(10000) == 'CONTROLLED_NATIVE_TABLE_SEED_ENTRY'
    machine.uc.hook_del(publication_hook)
    machine.uc.hook_del(entry_hook)
    assert len(native_entry) == 1 and published == [PROFILE]
    assert machine.u32(0x031615B0) == PROFILE
    # This actual profile supplies the native allocator's comparator and pool,
    # rather than interpreting a zero handle as an address in reset vectors.
    assert machine.u32(PROFILE+16) == 0x03B24A49
    assert machine.read(0x03B24A48, 8) == machine.firmware.data[0xB24A48:0xB24A50]
    print(json.dumps(dict(scope='CONTROLLED_NATIVE_ROUTINE_FIXTURE seed',
        heap_at_lcd=heap_before, original_heap_publication=published,
        pre_instruction_native_table_entry=native_entry[0])))
    # Observe original heap initialization. Never create or repair pool data.
    classes = machine.read(PROFILE+2, 1)[0]
    capacities, counts = machine.u32(PROFILE+8), machine.u32(PROFILE+12)
    metadata, metadata_size = machine.u32(PROFILE+20), machine.u32(PROFILE+24)
    assert classes == 28 and metadata == 0x03002324 and metadata_size == 0x12CB84
    assert machine.u32(0x03169D98) == metadata
    assert machine.u32(0x03169D9C) == metadata+metadata_size
    assert not metadata <= RECORD < metadata+metadata_size
    for index in range(classes):
        descriptor = machine.u32(DESCRIPTORS+4*index)
        assert descriptor == metadata+20*index, 'original heap descriptor initialization is incomplete'
        assert machine.u32(descriptor+8) == machine.u32(capacities+4*index)
        assert machine.read(descriptor, 1) == machine.read(counts+index, 1)
        assert machine.u32(descriptor+16) == PROFILE
    machine.memory.map(MemoryRegion(SENTINEL, 0x1000,
        'controlled native table return sentinel', 'rwx', 0))
    returned = []

    def sentinel(uc, address, width, data):
        returned.append(machine.context())
        machine.pending = ('stop', 'CONTROLLED_NATIVE_TABLE_RETURN')
        uc.emu_stop()  # No sentinel instruction executes.

    machine.uc.hook_add(UC_HOOK_CODE, sentinel, begin=SENTINEL, end=SENTINEL)

    def call(operation, key=0, value=0, update=0):
        returned.clear()
        # PUSH{r1,r2,r3,r4,r5,r6,r7,lr} moves SP by32; original
        # [SP+20h]/[SP+24h] therefore read these two entry stack arguments.
        machine.cpu.set_reg(13, STACK)
        machine.cpu.set_reg(14, SENTINEL | 1)
        for index, argument in enumerate((RECORD, 0, key, value)):
            machine.cpu.set_reg(index, argument)
        machine.write(STACK, struct.pack('<II', update, operation))
        preserved = [machine.cpu.reg(index) for index in range(4, 12)]
        calls = machine.rom_library.calls
        machine.cpu.branch(ENTRY | 1)
        assert machine.run(1000) == 'CONTROLLED_NATIVE_TABLE_RETURN'
        assert len(returned) == 1 and machine.cpu.reg(13) == STACK
        assert machine.cpu.cpsr & 0x3F == 0x33
        assert [machine.cpu.reg(index) for index in range(4, 12)] == preserved
        count = machine.rom_library.calls-calls
        assert count <= 32, 'controlled native routine exceeded bounded memory-import history'
        return list(machine.rom_library.history)[-count:] if count else []

    return machine, call


def entries(machine):
    pointer = machine.u32(RECORD)
    count = int.from_bytes(machine.read(RECORD+4, 2), 'little')
    if pointer == 0xFFFFFFFF:
        assert count == 0
        return pointer, []
    return pointer, [(machine.read(pointer+4*index, 1)[0],
                      int.from_bytes(machine.read(pointer+4*index+2, 2), 'little'))
                     for index in range(count)]


def live_allocation(machine, pointer, required):
    header, index = struct.unpack('<HH', machine.read(pointer-4, 4))
    assert header & 1, 'native table does not own a currently allocated payload'
    assert (header ^ index) & 0xFFFE == 0x3BAA
    classes = machine.read(PROFILE+2, 1)[0]
    assert index < classes
    metadata, capacities, counts = (machine.u32(PROFILE+offset) for offset in (20, 8, 12))
    descriptor = machine.u32(DESCRIPTORS+4*index)
    assert descriptor == metadata+20*index
    capacity = machine.u32(descriptor+8)
    assert capacity == machine.u32(capacities+4*index) and capacity >= required
    assert machine.u32(descriptor+16) == PROFILE
    # Shared trailer is the next slot/class header. Its low allocated bit is
    # independent, while its position/index follows the native pool layout.
    first = metadata+20*classes+4
    for previous in range(index):
        first += machine.read(counts+previous, 1)[0]*(machine.u32(capacities+4*previous)+4)
    slot, remainder = divmod(pointer-first, capacity+4)
    slots = machine.read(counts+index, 1)[0]
    assert remainder == 0 and 0 <= slot < slots
    tag, next_index = struct.unpack('<HH', machine.read(pointer+capacity, 4))
    assert next_index == (index if slot+1 < slots else index+1)
    assert (tag ^ next_index) & 0xFFFE == 0x3BAA
    return descriptor, capacity


def test_original_insert_delete_allocate_publish_shift_count_and_free(original_heap_table_fixture):
    machine, call = original_heap_table_fixture
    assert not machine.milestones.get('HOME')
    machine.write(RECORD, struct.pack('<IH', 0xFFFFFFFF, 0))
    initial_nor = machine.flash.snapshot()
    expected = []
    observed = []
    # The first three appends exercise native allocation plus zero-length
    # sentinel/append copies, without writing allocator metadata in the host.
    for key, value in ((3, 0x1000), (6, 0x2000), (9, 0x3000)):
        observed.extend(call(0, key, value))
        expected.append((key, value))
        pointer, actual = entries(machine)
        assert actual == expected
        live_allocation(machine, pointer, 4*len(expected))
    first_pointer = pointer
    right = call(0, 1, 0x7777)
    observed.extend(right)
    expected.insert(0, (1, 0x7777))
    pointer, actual = entries(machine)
    assert actual == expected and pointer == first_pointer
    assert any(row['caller'] == INSERT_COPY and row['size'] == 12
               and row['destination'] == row['source']+4 for row in right)
    _, old_capacity = live_allocation(machine, pointer, 16)
    assert old_capacity == 16
    # Restore N3 in that same native allocation, then append into its last
    # record. The zero-copy destination is exactly the payload/trailer edge;
    # only subsequent native STRB/STRH writes the actual new record inside it.
    trim = call(1, 1, 0x7777)
    observed.extend(trim)
    expected.pop(0)
    assert entries(machine) == (pointer, expected)
    append_at_capacity = call(0, 12, 0x4000)
    observed.extend(append_at_capacity)
    expected.append((12, 0x4000))
    assert entries(machine) == (pointer, expected)
    assert any(row['caller'] == INSERT_COPY and row['size'] == 0
               and row['destination'] == pointer+old_capacity for row in append_at_capacity)
    # Fifth entry requires native growth to a larger class before shifting
    # four entries right. Original code frees the old buffer and publishes new.
    right_after_growth = call(0, 1, 0x7777)
    observed.extend(right_after_growth)
    expected.insert(0, (1, 0x7777))
    pointer, actual = entries(machine)
    assert actual == expected and pointer != first_pointer
    _, capacity = live_allocation(machine, pointer, 20)
    assert capacity > old_capacity
    assert not int.from_bytes(machine.read(first_pointer-4, 2), 'little') & 1
    assert any(row['caller'] == INSERT_COPY and row['size'] == 16
               and row['destination'] == row['source']+4 for row in right_after_growth)
    left = call(1, 1, 0x7777)
    observed.extend(left)
    expected.pop(0)
    assert entries(machine) == (pointer, expected)
    assert any(row['caller'] == DELETE_COPY and row['size'] == 16
               and row['source'] == row['destination']+4 for row in left)
    last = call(1, 12, 0x4000)
    observed.extend(last)
    expected.pop()
    assert entries(machine) == (pointer, expected)
    assert any(row['caller'] == DELETE_COPY and row['size'] == 0 for row in last)
    assert any(row['caller'] == INSERT_COPY and row['size'] == 0 for row in observed)
    descriptor, _ = live_allocation(machine, pointer, 4*len(expected))
    live_before = machine.read(descriptor+1, 1)[0]
    cleanup = call(4)
    assert cleanup == []  # Native free and publication need no memory import.
    assert entries(machine) == (0xFFFFFFFF, [])
    assert not int.from_bytes(machine.read(pointer-4, 2), 'little') & 1
    assert machine.read(descriptor+1, 1)[0] == live_before-1
    final_nor = machine.flash.snapshot()
    assert final_nor['elapsed_ticks'] > initial_nor['elapsed_ticks']
    assert {key:value for key,value in final_nor.items() if key != 'elapsed_ticks'} == {
        key:value for key,value in initial_nor.items() if key != 'elapsed_ticks'}
    assert not machine.flash.path.exists()
    assert not machine.milestones.get('HOME')
