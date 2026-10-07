"""A real idle wake must not lose interrupt eligibility between CPU slices."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.machine import OT715Machine
from test_ot715_factory_resources import assert_virtual_nor_views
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
    assert_virtual_nor_views(machine)


def test_real_reset_committed_gate_irq_returns_to_original_task_scheduling(firmware, tmp_path):
    committed = []
    delivered = []

    def trace(category, event, **fields):
        if (category, event) == ('irq', 'gate_load_committed') and not committed:
            # Observe an eligible release after real timer-driven scheduling
            # starts. Whether the default board selects deep idle is separate.
            if machine.milestones.get('MILESTONE_FIRST_TIMER_IRQ') and machine.context_switches:
                committed.append((machine.time, machine.context_switches, fields,
                                  machine.irq.gate_depth, machine.irq.pending,
                                  machine.read(fields['load_pc'],
                                               2 if machine.cpu.cpsr & 0x20 else 4)))
        elif (category, event) == ('exception', 'entry') and committed and not delivered:
            delivered.append((machine.time, fields, machine.irq.gate_depth, machine.irq.pending))

    machine = OT715Machine(firmware, native_hooks='auto', output_dir=tmp_path, trace=trace)

    def switched_after_irq(uc, address, size, data):
        if (delivered and machine.cpu.cpsr & 31 == 0x13
                and machine.context_switches > committed[0][1]):
            machine.pending = ('stop', 'native_scheduler_progress_after_gate_irq')
            uc.emu_stop()

    switch_hook = machine._code_hook(switched_after_irq, 0x03C43142)
    try:
        result = machine.run(8000, quantum=1000)
        assert result == 'native_scheduler_progress_after_gate_irq', (
            result, machine.cpu.snapshot(), machine.power_idle.snapshot(),
            committed, delivered, machine.context_switches)
        gate_time, switches, gate, gate_depth, pending, load_code = committed[0]
        irq_time, exception, irq_depth, irq_pending = delivered[0]
        assert irq_time == gate_time  # No device tick between release and IRQ.
        assert exception['kind'] == 'irq' and exception['vector'] == 0x18
        assert exception['pc'] == gate['pc']
        assert exception['lr'] == gate['pc'] + 4
        assert gate_depth == irq_depth == 0 and pending == irq_pending != 0
        assert machine.irq_boundary.completed >= 1
        assert machine.context_switches > switches
        assert machine.milestones['MILESTONE_FIRST_TIMER_IRQ']
        assert machine.milestones['MILESTONE_SCHEDULER_RUNNING']
        raw = machine.firmware.data
        # Assert original executable/vector regions and protected NOR without
        # treating writable data sectors or temporary bus overlays as code.
        assert machine.flash.data[0xF0000:] == raw[0xF0000:]
        assert machine.read(0x03C0B0DE, 0x158) == raw[0x20B0DE:0x20B236]
        assert machine.read(0x03C0B066, 0x46) == raw[0x20B066:0x20B0AC]
        assert machine.read(0x40, 0x278) == raw[0x200040:0x2002B8]
        load_pc = gate['load_pc']
        load_size = 2 if exception['saved_cpsr'] & 0x20 else 4
        assert gate['pc'] == load_pc + load_size
        assert len(load_code) == load_size
        assert machine.read(load_pc, load_size) == load_code
    finally:
        machine.uc.hook_del(switch_hook)
        machine.power_idle.close()
        machine.factory_fallback.close()
