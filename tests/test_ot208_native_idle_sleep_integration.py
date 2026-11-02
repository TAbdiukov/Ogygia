"""Native SLEEP_CON stores commit before the CPU stops or any time advances.

The IDLE TASK and copied SRAM code are independent fixtures. Timer/IRQ wake
and the CPSR restore execute actual models and unchanged external instructions.
"""
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208 import idle_sleep as idle
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


SP, TCB, BIT = 0x40007B9C, 0x10000, 1 << 9


@pytest.fixture
def native_sleep(monkeypatch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(value=1, *, timer=True, pending=False):
        events, holder = [], {}
        def trace(category, event, **fields):
            if event in ('native_idle_sleep', 'native_idle_wake', 'native_irq_entry'):
                machine = holder['machine']
                events.append(dict(event=event, instructions=machine.instruction_clock(),
                                   device_time=machine.device_clock(), fields=fields))
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
            dsp_policy='boot-peer', calibration_policy='virtual-failure', frame_control_policy='virtual-input',
            entry=0x40000F14, reset_cpsr=0xF3, remap=False, nor_identification=True,
            assert_bootstrap=False, boot_power=False, boot_inputs=False,
            security_engine=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=trace)
        holder['machine'] = machine
        assert isinstance(machine.idle_sleep, idle.MCUIdleSleep) and machine.idle_sleep.enabled
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent native IDLE task metadata')
        machine.map_region(0x40000000, 0xA000, 'independent native IDLE code and stack')
        machine.write(0x18, struct.pack('<I', 0xEAFFFFFE))
        # Include the real ARM CPSR restore at E28..E44, preceding the helper.
        offset = idle.HELPER_SOURCE - 0x08000000
        machine.write(idle.HELPER - 0x6C, machine.firmware.data[offset - 0x6C:offset + idle.HELPER_SIZE])
        machine.write(SP + 0x24, struct.pack('<I', idle.SAVED_RETURN))
        machine.write(idle.CURRENT_TCB, struct.pack('<I', TCB))
        machine.write(TCB + 0x0C, struct.pack('<I', 0x5441534B))
        machine.write(TCB + 0x10, b'IDLE\0\0\0\0')
        machine.write(TCB + 0x1A, b'\xFF')
        for offset, data in ((0x24, 0x400079E0), (0x30, 0x400), (0x5C, idle.HELPER | 1)):
            machine.write(TCB + offset, struct.pack('<I', data))
        machine.write(0x40006130, struct.pack('<I', 2 if value == 3 else 0))
        for index, data in {4: 23, 5: 0x13, 6: 1, 7: 0x4000612C, 13: SP, 14: 0x40000E93}.items():
            machine.cpu.set_reg(index, data)
        monkeypatch.setattr(machine, 'native_irq_line', lambda logical: {1: 0, 2: 1, 10: 9, 8: 7}[logical])
        machine.interrupts.write(0x80020030, 4, BIT)
        machine.interrupts.write(0x80020020, 4, BIT)
        if timer:
            machine.board.write(0x80100004, 2, 1)
            machine.board.write(0x80100000, 2, 0x8000)
        if pending:
            machine.interrupts.request(9)
        machine.cpu.branch((0x40000F0C if value == 3 else 0x40000F14) | 1)
        return machine, events
    return create


def stop_at_irq_vector(machine):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_idle_irq_vector')
        uc.emu_stop()
    return machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x18, end=0x18)


@pytest.mark.parametrize('value,store_pc,post_pc', [(1, 0x40000F16, 0x40000F18), (3, 0x40000F10, 0x40000F12)])
def test_native_sleep_store_gate_waits_without_cpu_steps_then_real_cpsr_restore_takes_irq(
        native_sleep, value, store_pc, post_pc):
    machine, events = native_sleep(value)
    hook = stop_at_irq_vector(machine)
    try:
        assert machine.run(2, quantum=100) == 'native_idle_irq_vector'
    finally:
        machine.uc.hook_del(hook)
    sleep, wake, irq = (next(event for event in events if event['event'] == name)
                        for name in ('native_idle_sleep', 'native_idle_wake', 'native_irq_entry'))
    assert wake['instructions'] == sleep['instructions']
    assert wake['device_time'] == 32 > sleep['device_time']
    assert irq['instructions'] > wake['instructions']  # Actual native ARM unmask executed after wake.
    state = machine.idle_sleep.snapshot()
    assert state['requests'] == state['wakes'] == 1 and not state['sleeping']
    assert state['last_request']['store_pc'] == store_pc and state['last_request']['poststore_pc'] == post_pc
    assert state['last_request']['stop_ahb'] is (value == 3)
    assert state['elapsed_device_ticks'] == wake['device_time'] - sleep['device_time']
    assert machine.board.config[idle.ADDRESS] == value  # Historical request, no invented autoclear.
    assert machine.cpu.cpsr & 0x1F == 0x12 and machine.cpu.reg(15) == 0x18
    assert machine.cpu.reg(14) == 0x40000E44  # IRQ interrupted native POP after its real MSR CPSR.
    assert machine.interrupts.asserted & BIT and machine.timers.status == 1
    assert machine.device_transaction is None and not machine.sleep_gate.active


def test_native_sleep_with_already_pending_eligible_irq_wakes_without_adding_sleep_time(native_sleep):
    machine, events = native_sleep(timer=False, pending=True)
    hook = stop_at_irq_vector(machine)
    try:
        assert machine.run(2, quantum=100) == 'native_idle_irq_vector'
    finally:
        machine.uc.hook_del(hook)
    sleep = next(event for event in events if event['event'] == 'native_idle_sleep')
    wake = next(event for event in events if event['event'] == 'native_idle_wake')
    assert (sleep['instructions'], sleep['device_time']) == (wake['instructions'], wake['device_time'])
    assert machine._sleep_elapsed_ticks == 0
    assert machine.idle_sleep.snapshot()['elapsed_device_ticks'] == 0


def test_actual_sleep_store_without_any_wake_deadline_stops_before_poststore_instruction(native_sleep):
    machine, _ = native_sleep(timer=False)
    with pytest.raises(Trap, match='no modeled peripheral wake deadline'):
        machine.run(1, quantum=100)
    state = machine.idle_sleep.snapshot()
    assert state['sleeping'] and state['requests'] == 1 and state['wakes'] == 0
    assert machine.cpu.reg(15) == 0x40000F18
    assert machine.cpu.reg(0) == 0x80000100  # ADDS r0,r5 at F18 has not executed.
    assert machine._sleep_elapsed_ticks == 0 and machine.instruction_clock() == machine.device_clock()


def test_non_idle_task_rejects_native_store_before_accepting_sleep_shadow(native_sleep):
    machine, _ = native_sleep(timer=False)
    machine.write(TCB + 0x10, b'OTHER\0\0\0')
    before = machine.board.config.get(idle.ADDRESS)
    with pytest.raises(Trap, match='TASK is not the verified IDLE'):
        machine.run(1, quantum=10)
    assert machine.board.config.get(idle.ADDRESS) == before
    assert machine.idle_sleep.snapshot()['requests'] == 0 and not machine.idle_sleep.sleeping
    assert machine._sleep_elapsed_ticks == 0
