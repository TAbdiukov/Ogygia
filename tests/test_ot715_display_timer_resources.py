"""Original deferred display timer lookup/conversion; no key or expiry HLE."""
import struct

import pytest

from ot715.display_timer_resources import (
    DISPLAY_BASE, DISPLAY_FLAG, DISPLAY_STATE, DISPLAY_TIMER_DELAY,
    EVENT_ID, LOAD_PC, TIMER_CALL, TIMER_HANDLE,
)
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def display_timer(abi):
    abi.memory.map(MemoryRegion(0, 0x40000, 'original relocated timer code', 'rwx', 0))
    abi.write(0, abi.firmware.data[0x507188:0x547188])
    handle = open_tag(abi, 0x13)
    abi.write(0x03084322, struct.pack('<H', handle))
    abi.write(DISPLAY_STATE, b'\1')
    abi.write(DISPLAY_FLAG, b'\0')
    abi.write(TIMER_HANDLE, b'\xff\xff')
    abi.w32(TIMER_HANDLE + 4, 0x03090000)
    abi.write(TIMER_HANDLE + 8, b'\x12\0')
    abi.display_handle = handle
    abi.packet = 0x03090100
    abi.allocations = []

    def allocated(uc, address, size, data):
        # Only the uninitialized RTOS allocator is a fixture boundary. Its
        # requested pool/size/output are observed; native header stores,
        # getter/wrapper, LDRB, argument setup and conversion all execute.
        args = tuple(abi.cpu.reg(i) for i in range(4))
        abi.allocations.append(args)
        assert args[:3] == (0, 20, abi.u32(TIMER_HANDLE + 4))
        abi.write(abi.packet, bytes(6) + b'\x14\0' + bytes(12))
        abi.w32(args[3], abi.packet)
        abi.cpu.return_call(0)

    hook = abi._code_hook(allocated, 0x03C38BAE)
    try:
        yield abi
    finally:
        abi.uc.hook_del(hook)


def run_display_slice(machine, *, stop=0xAFD8):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native display timer conversion complete')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.set_reg(13, 0x00100FB0)
        machine.cpu.set_reg(4, DISPLAY_FLAG)
        machine.cpu.set_reg(5, DISPLAY_BASE)
        machine.cpu.set_reg(6, 1)
        # Original state-one branch: reset handle, call real producer, create
        # message header and read130C before native timer conversion.
        machine.cpu.branch(0x03C31E99)
        assert machine.run(1, quantum=10000) == 'native display timer conversion complete'
    finally:
        machine.uc.hook_del(hook)


def test_native_display_message_getter_byte_load_and_timer_conversion(display_timer):
    machine = display_timer
    before = machine.cpu.unaligned_loads
    run_display_slice(machine)
    guard = machine.factory_fallback.display_timer_resources
    assert len(machine.allocations) == 1
    assert machine.read(machine.packet + 6, 10) == struct.pack('<HHHI', 20, 0xFFFF, 0x12, EVENT_ID)
    assert guard.loads == guard.timer_requests == 1 and guard._call is None
    assert DISPLAY_TIMER_DELAY == 50
    assert machine.cpu.reg(0) == 0
    assert machine.u32(machine.cpu.reg(13)) == 109  # NativeAF30: floor(50*13/6)+1.
    assert machine.factory_fallback.read_ids['0x130c'] == 1
    assert machine.cpu.unaligned_loads == before
    assert machine.read(TIMER_HANDLE, 2) == b'\xff\xff'
    assert_virtual_nor_views(machine)


def test_resource_metadata_cannot_authorize_other_callers_or_padding(display_timer):
    machine = display_timer
    assert machine.call(0x03C21620, machine.display_handle, 0x130C, 0x00100084) == 0
    assert machine.u32(0x00100084) == 1
    machine.write(0x00100084, b'KEEP')
    with pytest.raises(Trap, match='exact native getter stack'):
        machine.call(0x03C215BC, machine.display_handle, 0x130C, 0x00100084)
    assert machine.read(0x00100084, 4) == b'KEEP'
    for entry in (0x03C215BC, 0x03C21620):
        with pytest.raises(Trap, match='no typed value'):
            machine.call(entry, machine.display_handle, 0x130B, 0x00100084)
    record = next(row for row in machine.factory_fallback.records if row['tag'] == 0x13)
    for index in (9, 0x10, 0x11, 0x12, 0x13, 0x14):
        offset = int.from_bytes(machine.read(record['index_table'] + 2 * index, 2), 'little')
        assert (record['node'] + 4 + offset) % 2 == 0


@pytest.mark.parametrize('mutation', ['byte', 'record', 'state', 'getter', 'producer',
                                     'literal', 'load', 'conversion', 'callback'])
def test_changed_display_resource_or_native_contract_is_rejected(display_timer, mutation):
    machine = display_timer
    guard = machine.factory_fallback.display_timer_resources
    address = {'byte': guard.pointer, 'record': guard.record[0], 'state': DISPLAY_STATE,
               'getter': 0x03C21878, 'producer': 0x03C31E9C,
               'literal': 0x03C1FB30, 'load': LOAD_PC,
               'conversion': 0xAF66, 'callback': 0x03C47214}[mutation]
    machine.write(address, bytes((machine.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='display timer130C'):
        run_display_slice(machine)
    assert guard.loads == guard.timer_requests == 0


@pytest.mark.parametrize('mutation', ['packet', 'pointer', 'delay', 'unit', 'repeat'])
def test_authorized_lookup_does_not_grant_changed_consumption(display_timer, mutation):
    machine = display_timer
    guard = machine.factory_fallback.display_timer_resources
    stop = LOAD_PC if mutation in ('packet', 'pointer', 'repeat') else TIMER_CALL
    run_display_slice(machine, stop=stop)
    if mutation == 'packet':
        machine.w32(machine.packet + 12, EVENT_ID + 1)
    elif mutation == 'pointer':
        machine.cpu.set_reg(0, guard.pointer + 1)
    elif mutation == 'delay':
        guard._call = dict(stack=machine.cpu.reg(13), packet=machine.packet, loaded=True)
        machine.cpu.set_reg(2, 0)
    elif mutation == 'unit':
        guard._call = dict(stack=machine.cpu.reg(13), packet=machine.packet, loaded=True)
        machine.cpu.set_reg(3, 0)
    with pytest.raises(Trap, match='display timer130C'):
        (guard.load if stop == LOAD_PC else guard.timer)(None, stop, 2, None)


def test_observers_can_close_twice_without_changing_native_data(display_timer):
    machine = display_timer
    before = machine.read(TIMER_HANDLE, 12)
    guard = machine.factory_fallback.display_timer_resources
    guard.close()
    guard.close()
    assert guard.hooks == [] and machine.read(TIMER_HANDLE, 12) == before


@pytest.mark.parametrize('stack', [0x06000820, 0x031FFFE8, 0x00100FF4, 0xFFFFFFF0])
def test_malformed_getter_stack_rejects_before_reading_guest_memory(display_timer, stack):
    machine = display_timer
    guard = machine.factory_fallback.display_timer_resources
    machine.cpu.set_reg(13, stack)
    machine.cpu.set_reg(2, stack)
    machine.cpu.set_reg(14, 0x03C2187D)
    with pytest.raises(Trap, match='exact native getter stack'):
        guard.field(length=False)
    assert guard._call is None


@pytest.mark.parametrize('packet', [0x06000820, 0x031FFFE8, 0x030FFFF0, 0xFFFFFFFF])
def test_malformed_packet_rejects_before_any_device_or_unmapped_read(display_timer, packet):
    machine = display_timer
    run_display_slice(machine, stop=LOAD_PC)
    guard = machine.factory_fallback.display_timer_resources
    machine.w32(machine.cpu.reg(13) + 4, packet)
    with pytest.raises(Trap, match='original event packet changed'):
        guard.load(None, LOAD_PC, 2, None)


@pytest.mark.parametrize('cache', ['code', 'low_code'])
def test_saved_native_provenance_cannot_shrink_guarded_code_ranges(display_timer, cache):
    guard = display_timer.factory_fallback.display_timer_resources
    setattr(guard, cache, getattr(guard, cache)[1:])
    with pytest.raises(Trap, match='saved native code provenance changed'):
        guard.validate()
