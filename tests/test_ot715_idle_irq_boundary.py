"""A real idle wake must not lose interrupt eligibility between CPU slices."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.machine import OT715Machine
from ot715.power_idle import PowerIdle
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_main_idle import main_idle  # noqa: F401

MAIN_RELEASE = 0x03C0B21A


@pytest.mark.parametrize('fiq', [False, True])
def test_native_main_idle_delivers_after_committed_gate_load_without_extra_tick(main_idle, fiq):
    machine = main_idle
    machine.cpu.branch(0x03C0B209)
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.power_idle.sleeping
    machine.irq.write(0x06002894, 2, 1 << 3)
    if fiq:
        machine.irq.write(0x0600284C, 2, 0x20)
    machine.irq.write(0x060028B8, 2, 2)
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.power_idle.wakes == 1 and machine.irq.gate_depth == 1
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    events = []

    def trace(category, event, **fields):
        if (category, event) in {('irq', 'gate_load_committed'), ('exception', 'entry')}:
            events.append((event, machine.time, fields, machine.cpu.reg(0)))

    machine.trace = machine.cpu.trace = trace
    for _ in range(20):
        assert machine.run(1, quantum=6000) == 'budget_exhausted'
        if machine.cpu.last_exception:
            break
    exception = machine.cpu.last_exception
    assert exception and exception['kind'] == ('fiq' if fiq else 'irq')
    assert exception['pc'] == MAIN_RELEASE
    assert exception['lr'] == MAIN_RELEASE + 4
    assert machine.cpu.reg(15) == (0x1C if fiq else 0x18)
    assert machine.irq.gate_depth == 0 and machine.irq.pending == 1 << 19
    assert [row[0] for row in events] == ['gate_load_committed', 'entry']
    assert events[0][1] == events[1][1]  # No device advance between release and entry.
    assert [row[3] for row in events] == [0, 0]  # The original LDRH committed r0.
    assert machine.irq_boundary.completed == machine.irq_boundary.requested == 1
    assert machine.irq_boundary.transaction is None
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


def test_real_reset_idle_wake_runs_original_irq_restore_and_resumes_task_scheduling(firmware, tmp_path):
    events = []
    first_idle_switch_count = []

    def trace(category, event, **fields):
        if category in {'power', 'exception'}:
            events.append((category, event, fields))

    machine = OT715Machine(firmware, native_hooks='auto', output_dir=tmp_path, trace=trace)

    def observed_idle(uc, address, size, data):
        if machine.power_idle.requests and not first_idle_switch_count:
            first_idle_switch_count.append(machine.context_switches)

    def switched_after_restore(uc, address, size, data):
        if (first_idle_switch_count and machine.power_idle.restores
                and machine.context_switches > first_idle_switch_count[0]):
            machine.pending = ('stop', 'native_scheduler_progress_after_idle_irq')
            uc.emu_stop()

    machine._code_hook(observed_idle, PowerIdle.LOOP_RESUME_PC)
    machine._code_hook(switched_after_restore, 0x03C43142)
    try:
        result = machine.run(8000, quantum=1000)
        assert result == 'native_scheduler_progress_after_idle_irq', (
            result, machine.cpu.snapshot(), machine.power_idle.snapshot(),
            first_idle_switch_count, machine.context_switches)
        assert first_idle_switch_count and machine.irq_boundary.completed >= 1
        assert machine.power_idle.restores >= 1
        assert machine.power_idle.requests >= 1 and machine.power_idle.wakes >= 1
        assert machine.context_switches > first_idle_switch_count[0]
        assert any(category == 'exception' and event == 'entry'
                   and fields['pc'] == MAIN_RELEASE
                   for category, event, fields in events)
        assert machine.milestones['MILESTONE_FIRST_TIMER_IRQ']
        assert machine.milestones['MILESTONE_SCHEDULER_RUNNING']
        raw = machine.firmware.data
        assert machine.read(0x03C0B0DE, 0x158) == raw[0x20B0DE:0x20B236]
        assert machine.read(0x03C0B066, 0x46) == raw[0x20B066:0x20B0AC]
        assert machine.read(0x40, 0x278) == raw[0x200040:0x2002B8]
    finally:
        machine.power_idle.close()
        machine.factory_fallback.close()
