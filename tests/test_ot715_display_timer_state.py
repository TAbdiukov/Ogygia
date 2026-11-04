"""Display130C lookup state restores against the clone's native observer."""
import struct

import pytest

from ot715 import state
from ot715.display_timer_resources import (
    DISPLAY_BASE, DISPLAY_FLAG, DISPLAY_STATE, DISPLAY_TIMER_DELAY, EVENT_ID, LOAD_PC,
    PRODUCER_PC, PRODUCER_RETURN, TIMER_CALL, TIMER_HANDLE,
)
from ot715.factory_resources import GETTER_PC, HANDLE_TABLE
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.machine import CoreMachine
from phoneemu.savestates import load_state, save_state
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import firmware  # noqa: F401


def prepared_lookup(machine):
    # Isolated caller-owned RAM and native-copy fixture, not a boot claim.
    machine._remap_low_ram()
    machine.write(0, machine.firmware.data[0x507188:0x567188])
    fallback = machine.factory_fallback
    record = next(row for row in fallback.records if row['tag'] == 0x13)
    machine.write(HANDLE_TABLE, struct.pack('<HHIIBBH', 0x13, 0, record['node'] + 4,
                                           record['index_table'], 1, 0, 0))
    machine.write(0x03084322, b'\0\0')
    machine.write(DISPLAY_STATE, b'\1')
    machine.write(TIMER_HANDLE, b'\xff\xff')
    machine.write(TIMER_HANDLE + 8, b'\x12\0')
    stack, packet = 0x03030000, 0x03011000
    machine.write(packet, bytes(6) + struct.pack('<HHHI', 20, 0xFFFF, 0x12, EVENT_ID) + bytes(4))
    machine.w32(stack + 4, packet)
    machine.w32(stack + 8, DISPLAY_FLAG)
    machine.w32(stack + 12, PRODUCER_RETURN)
    cpu = machine.cpu
    for reg, value in {4: DISPLAY_FLAG, 5: DISPLAY_BASE, 6: 1, 13: stack + 16}.items():
        cpu.set_reg(reg, value)
    cpu.branch(PRODUCER_PC | 1)
    guard = fallback.display_timer_resources
    guard.producer(None, PRODUCER_PC, 4, None)
    machine.w32(stack - 4, LOAD_PC | 1)
    for reg, value in {0: 0, 1: 0x130C, 2: stack - 8, 4: TIMER_HANDLE,
                       13: stack - 8, 14: 0x03C2187D}.items():
        cpu.set_reg(reg, value)
    cpu.branch(GETTER_PC | 1)
    fallback._getter(None, GETTER_PC, 2, None)
    cpu.set_reg(13, stack)
    cpu.set_reg(0, guard.pointer)
    cpu.branch(LOAD_PC | 1)
    return guard, packet


@pytest.mark.parametrize('loaded', [False, True])
def test_in_flight_lookup_archive_resumes_once_without_restarting_native_timer(
        firmware, tmp_path, loaded):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), audio_config={'playback': False})
    clone = None
    try:
        guard, packet = prepared_lookup(machine)
        if loaded:
            assert CoreMachine.run(machine, 1, quantum=1) == 'budget_exhausted'
            assert machine.cpu.reg(15) == LOAD_PC + 2 and machine.cpu.reg(0) == DISPLAY_TIMER_DELAY
            assert guard.loads == 1 and guard._call['loaded']
        path = tmp_path / f'display130c-{loaded}.ppst'
        save_state(machine, path)
        clone = load_state(machine, path)
        restored = clone.factory_fallback.display_timer_resources
        assert restored is not guard and restored.machine is clone
        assert restored._call == guard._call and restored._producer_stack == guard._producer_stack
        assert restored.loads == guard.loads and restored.timer_requests == 0

        def reached(uc, address, size, data):
            clone.pending = ('stop', 'original display timer request reached')
            uc.emu_stop()
        hook = clone._code_hook(reached, TIMER_CALL)
        try:
            assert CoreMachine.run(clone, 1, quantum=1000) == 'original display timer request reached'
        finally:
            clone.uc.hook_del(hook)
        assert restored.loads == restored.timer_requests == 1
        assert restored._call is None and restored._producer_stack is None
        assert tuple(clone.cpu.reg(i) for i in range(4)) == (TIMER_HANDLE, packet, DISPLAY_TIMER_DELAY, 3)
        assert clone.read(TIMER_HANDLE, 2) == machine.read(TIMER_HANDLE, 2) == b'\xff\xff'
        assert guard.timer_requests == 0  # Original phone retains its in-flight lookup.
        assert clone.read(packet, 20) == machine.read(packet, 20)
        assert clone.irq.snapshot() == machine.irq.snapshot()
        assert_virtual_nor_views(clone)
    finally:
        for phone in (clone, machine):
            if phone is not None:
                state.dispose(phone)
