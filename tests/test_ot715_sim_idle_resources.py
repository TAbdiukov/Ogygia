"""Original resource lookup, byte/halfword loads and native timer conversion."""
import struct

import pytest

from ot715.sim_idle_resources import (
    DELAY_LOAD, ENDPOINT_HANDLE, EVENT_ID, MESSAGE_GLOBAL, SIM_IDLE_FIELDS,
    TIMER_CALL, TIMER_HANDLE, UNIT_LOAD,
)
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def idle(abi):
    raw = abi.firmware.data
    abi.memory.map(MemoryRegion(0, 0x40000, 'original relocated timer code', 'rwx', 0))
    abi.write(0, raw[0x507188:0x547188])
    handle = open_tag(abi, 0x13)
    abi.write(0x03084322, struct.pack('<H', handle))
    abi.write(TIMER_HANDLE, b'\xff\xff')
    abi.write(ENDPOINT_HANDLE, b'\x12\x00')
    packet = 0x03090000
    # Explicit caller-owned packet produced by the original allocation/header
    # stores before the tested slice; neither getter nor timer is stubbed.
    abi.write(packet, bytes(6) + struct.pack('<HHHI', 20, 0x12, 0x12, EVENT_ID) + bytes(4))
    abi.w32(MESSAGE_GLOBAL, packet)
    abi.idle_handle = handle
    return abi


def run_slice(machine, stop=0xAFD8):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native SIM timer conversion complete')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.set_reg(13, 0x00100FF0)
        for register, value in {1: EVENT_ID, 4: 20, 5: MESSAGE_GLOBAL, 7: TIMER_HANDLE}.items():
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(0x03C22F39)
        assert machine.run(1, quantum=10000) == 'native SIM timer conversion complete'
    finally:
        machine.uc.hook_del(hook)


def test_original_getters_load_typed_pair_and_native_timer_accepts_conversion(idle):
    run_slice(idle)
    guard = idle.factory_fallback.sim_idle_resources
    assert guard.loads == 2 and guard.timer_requests == 1
    assert idle.cpu.reg(0) == 0  # Original AF30 reports successful conversion.
    assert idle.u32(idle.cpu.reg(13)) == 11  # floor(5*13/6)+1 from original AF30.
    assert guard.fields[9][0] % 2 == 0
    assert idle.factory_fallback.read_ids['0x130a'] == 1
    assert idle.factory_fallback.read_ids['0x1309'] == 1
    # Stop before AFBA's RTOS lock/allocation because this fixture has no
    # running scheduler; no timer completion or task event is synthesized.
    assert idle.read(TIMER_HANDLE, 2) == b'\xff\xff'
    assert_virtual_nor_views(idle)


def test_lengths_are_typed_but_unrelated_getters_and_padding_remain_rejected(idle):
    guard = idle.factory_fallback.sim_idle_resources
    for index, value in SIM_IDLE_FIELDS.items():
        assert idle.call(0x03C21620, idle.idle_handle, 0x1300 + index, 0x00100088) == 0
        assert idle.u32(0x00100088) == len(value)
        with pytest.raises(Trap, match='exact native'):
            idle.call(0x03C215BC, idle.idle_handle, 0x1300 + index, 0x00100088)
    for entry in (0x03C215BC, 0x03C21620):
        with pytest.raises(Trap, match='no typed value'):
            idle.call(entry, idle.idle_handle, 0x1305, 0x00100088)
    for index in (0x10, 0x11, 0x12, 0x13, 0x14):
        record = next(r for r in idle.factory_fallback.records if r['tag'] == 0x13)
        offset = int.from_bytes(idle.read(record['index_table'] + 2 * index, 2), 'little')
        assert (record['node'] + 4 + offset) % 2 == 0


@pytest.mark.parametrize('mutation', ['delay', 'unit', 'load', 'literal', 'converter',
                                   'packet', 'active-timer'])
def test_changed_resource_or_native_consumer_contract_stops(idle, mutation):
    guard = idle.factory_fallback.sim_idle_resources
    address = {
        'delay': guard.fields[9][0], 'unit': guard.fields[10][0],
        'load': UNIT_LOAD, 'literal': 0x03C231C4, 'converter': 0xAF66,
        'packet': idle.u32(MESSAGE_GLOBAL) + 12, 'active-timer': TIMER_HANDLE,
    }[mutation]
    idle.write(address, bytes((idle.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='SIM idle1309/130A'):
        run_slice(idle)
    assert guard.timer_requests == 0


def test_changed_timer_arguments_are_not_replaced_by_hle(idle):
    run_slice(idle, stop=TIMER_CALL)
    # The first observer has validated the real call without changing it.
    # Re-arm only its observation to challenge the guard's data constraints.
    guard = idle.factory_fallback.sim_idle_resources
    guard.stack = idle.cpu.reg(13)
    guard.loaded = set(SIM_IDLE_FIELDS)
    idle.cpu.set_reg(2, 0)
    with pytest.raises(Trap, match='original timer arguments'):
        guard.timer(None, TIMER_CALL, 2, None)
    assert idle.cpu.reg(2) == 0
