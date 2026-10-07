"""Native calendar save policy reaches storage without fabricating completion."""
from datetime import datetime, timedelta
import struct

import pytest
from unicorn import UC_HOOK_MEM_READ

from ot715.factory_resources import CALENDAR_SAVE_INTERVAL_MINUTES

from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


CALENDAR_SAVE_ENTRY = 0x03C36D32
CURRENT_CALENDAR, LAST_SAVED_CALENDAR = 0x03000760, 0x03000774
HOUR_SAVE_ENTRY, MINUTE_SAVE_ENTRY = 0x03C12968, 0x03C127D8
STORAGE_BOUNDARY = 'calendar_native_storage_boundary'


def calendar_bytes(value):
    # Raw consumers load u16 year and u8 month/day/hour/minute/second at +2..6.
    # The native saved-calendar copy is ten bytes; trailing fields stay zero.
    return struct.pack('<H8B', value.year, value.month, value.day,
                       value.hour, value.minute, value.second, 0, 0, 0)


@pytest.fixture
def calendar(abi):
    handle = open_tag(abi, 0x13)
    assert handle == 0
    # Native resource wrapper 03C2186E reads this handle installed by bootstrap.
    # The isolated fixture's initial zero matches the first native open result.
    assert abi.read(0x03084652, 2) == b'\x00\x00'
    assert abi.call(0x03C215BC, handle, 0x1308, 0x00100084) == 0
    pointer = abi.u32(0x00100084)
    assert abi.call(0x03C21620, handle, 0x1308, 0x00100088) == 0
    assert abi.u32(0x00100088) == 1
    assert CALENDAR_SAVE_INTERVAL_MINUTES == 60
    assert abi.read(pointer, 1) == b'\x3c'
    accesses, storage, hooks = [], [], []

    def observe_threshold_read(uc, access, address, size, value, data):
        accesses.append((address, size))

    def observe_storage_boundary(uc, address, size, data):
        identifier, payload, length, mode = (abi.cpu.reg(index) for index in range(4))
        storage.append(dict(pc=address, identifier=identifier, pointer=payload,
                            length=length, mode=mode, data=abi.read(payload, length)))
        # Observe before even the storage entry's PUSH executes. This fixture
        # supplies neither a storage return value nor a persistent write.
        abi.pending = ('stop', STORAGE_BOUNDARY)
        uc.emu_stop()

    hooks.append(abi.uc.hook_add(UC_HOOK_MEM_READ, observe_threshold_read,
                                 begin=pointer, end=pointer))
    for entry in (HOUR_SAVE_ENTRY, MINUTE_SAVE_ENTRY):
        hooks.append(abi._code_hook(observe_storage_boundary, entry))
    abi.calendar_threshold = pointer
    abi.calendar_accesses, abi.calendar_storage = accesses, storage
    try:
        yield abi
    finally:
        for hook in hooks:
            abi.uc.hook_del(hook)


def set_calendars(machine, elapsed_minutes):
    previous = datetime(2004, 4, 23, 10, 15)
    current = previous + timedelta(minutes=elapsed_minutes)
    machine.write(CURRENT_CALENDAR, calendar_bytes(current))
    machine.write(LAST_SAVED_CALENDAR, calendar_bytes(previous))
    return current, previous


def assert_nor_unchanged(machine):
    assert_virtual_nor_views(machine)


@pytest.mark.parametrize('elapsed', [0, 59, -1])
def test_external_calendar_interval_returns_without_saving_below_signed_threshold(calendar, elapsed):
    current, previous = set_calendars(calendar, elapsed)
    reads_before = calendar.factory_fallback.read_ids['0x1308']
    # R0 remains the real signed minute delta on this native early-return path;
    # this is not an emulator-generated success status.
    assert calendar.call(CALENDAR_SAVE_ENTRY, 0) == elapsed & 0xFFFFFFFF
    assert calendar.calendar_storage == []
    assert calendar.calendar_accesses == [(calendar.calendar_threshold, 1)]
    assert calendar.factory_fallback.read_ids['0x1308'] == reads_before + 1
    assert calendar.read(CURRENT_CALENDAR, 10) == calendar_bytes(current)
    assert calendar.read(LAST_SAVED_CALENDAR, 10) == calendar_bytes(previous)
    assert_nor_unchanged(calendar)


def run_to_storage(machine, forced):
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.set_reg(0, forced)
    machine.cpu.branch(CALENDAR_SAVE_ENTRY | 1)
    assert machine.run(1, quantum=10000) == STORAGE_BOUNDARY
    assert len(machine.calendar_storage) == 1
    assert machine.cpu.reg(15) == machine.calendar_storage[0]['pc']
    return machine.calendar_storage[0]


@pytest.mark.parametrize('elapsed', [60, 120])
def test_external_calendar_threshold_reaches_original_hour_record_storage(calendar, elapsed):
    current, previous = set_calendars(calendar, elapsed)
    event = run_to_storage(calendar, forced=0)
    assert event['pc'] == HOUR_SAVE_ENTRY
    assert event['identifier'] == 0x151C
    assert event['pointer'] == CURRENT_CALENDAR + 4
    assert event['length'] == 1
    assert event['data'] == bytes((current.hour,))
    assert calendar.calendar_accesses == [(calendar.calendar_threshold, 1)]
    assert calendar.read(LAST_SAVED_CALENDAR, 10) == calendar_bytes(previous)
    assert_nor_unchanged(calendar)


def test_external_calendar_elapsed_minute_change_reaches_original_mask_record(calendar):
    current, previous = set_calendars(calendar, 61)
    event = run_to_storage(calendar, forced=0)
    assert event['pc'] == MINUTE_SAVE_ENTRY
    assert event['identifier'] == 0x1522
    assert event['length'] == 8
    assert event['mode'] == 3  # native minute16 > previously saved minute15
    assert event['data'] == struct.pack('<II', 0xFFFF0000, 0xFFFFFFFF)
    assert calendar.calendar_accesses == [(calendar.calendar_threshold, 1)]
    assert calendar.read(LAST_SAVED_CALENDAR, 10) == calendar_bytes(previous)
    assert_nor_unchanged(calendar)


def test_external_forced_calendar_save_bypasses_interval_getter_and_reaches_minute_storage(calendar):
    current, previous = set_calendars(calendar, 0)
    reads_before = calendar.factory_fallback.read_ids['0x1308']
    event = run_to_storage(calendar, forced=1)
    assert event['pc'] == MINUTE_SAVE_ENTRY
    assert event['identifier'] == 0x1522
    assert event['length'] == 8
    assert event['mode'] == 2  # native forced path compares minute15 against60
    assert event['data'] == struct.pack('<II', 0xFFFF8000, 0xFFFFFFFF)
    assert calendar.calendar_accesses == []
    assert calendar.factory_fallback.read_ids['0x1308'] == reads_before
    assert calendar.read(CURRENT_CALENDAR, 10) == calendar_bytes(current)
    assert calendar.read(LAST_SAVED_CALENDAR, 10) == calendar_bytes(previous)
    assert_nor_unchanged(calendar)
