"""Original OT power stores pause and resume without substituting CPU state."""
import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot715.machine import OT715Machine
from ot715.power_idle import PowerIdle
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from test_ot715_factory_resources import firmware  # noqa: F401


CONTROL, GATE, SOURCE = 0x06000800, 0x060028C0, 19


@pytest.fixture
def native(firmware, tmp_path):
    # This fixture isolates an explicit interrupt source; an automatic startup
    # key would add an unrelated real IRQ2 cause before the tested idle entry.
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False, cpu_work_scale='1'))
    machine.cpu.set_reg(4, GATE)
    machine.cpu.set_reg(5, 1)
    machine.cpu.set_reg(13, 0x03070F00)
    return machine


def _enter_original_idle(machine):
    machine.cpu.branch(0x03C0B2DB)  # Original C8 read, literal load, MOVS and STRH.
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    idle = machine.power_idle
    assert idle.sleeping and not idle.requested and idle.requests == 1
    assert machine.cpu.reg(15) == PowerIdle.RESUME_PC
    assert machine.cpu.reg(0) == 2 and machine.cpu.reg(1) == CONTROL
    assert machine.irq.gate_depth == 1
    assert machine.dsp.power_control == 2
    expected = dict(idle.saved)
    expected['registers'] = idle.saved['registers'][:]
    expected['registers'][15] = PowerIdle.RESUME_PC
    assert machine.cpu.snapshot() == expected
    return expected


@pytest.mark.parametrize('fiq', [False, True], ids=['IRQ', 'FIQ'])
def test_external_native_idle_preserves_cpu_and_wakes_before_gate_release(native, fiq):
    state = _enter_original_idle(native)
    idle = native.power_idle
    start = (native.time, native.timers.ticks, native.serial.ticks,
             native.dsp.ticks, native.frame_timer.ticks, native.flash.time)
    native.irq.write(0x060028B8, 2, 2)  # Source stays controller-masked initially.
    if fiq:
        native.irq.write(0x06002800 + 4 * SOURCE, 2, 0x20)
    assert native.run(4, quantum=100) == 'budget_exhausted'
    assert native.cpu.snapshot() == state and idle.sleeping and idle.wakes == 0
    end = (native.time, native.timers.ticks, native.serial.ticks,
           native.dsp.ticks, native.frame_timer.ticks, native.flash.time)
    assert end == tuple(value + 4 for value in start)
    assert idle.requests == 1 and idle.idle_ticks == 5
    assert native.cpu.cpsr & 0xC0 == 0xC0  # Both CPU exception masks remain set.
    native.irq.write(0x06002894, 2, 1 << (SOURCE - 16))
    assert not native.irq.irq_asserted and not native.irq.fiq_asserted  # Gate still held.
    assert native.run(1, quantum=100) == 'budget_exhausted'
    assert not idle.sleeping and idle.wakes == 1 and idle.requests == 1
    assert native.cpu.snapshot() == state and native.irq.gate_depth == 1
    assert native.irq.pending == 1 << SOURCE  # Wake did not acknowledge it.
    resumed = []

    def after_first_successor(uc, address, size, data):
        resumed.append((native.cpu.reg(0), native.cpu.reg(1)))

    def released(uc, address, size, data):
        native.pending = ('stop', 'native_resume_delay_and_gate_release')
        uc.emu_stop()

    native._code_hook(after_first_successor, 0x03C0B2E4)
    native._code_hook(released, 0x03C0B2EC)
    before_delay = native.timers.ticks
    assert native.run(20, quantum=100) == 'native_resume_delay_and_gate_release'
    assert resumed == [(2, 0)]  # B2E2 MOVS executed once, not skipped or repeated.
    assert native.timers.ticks > before_delay
    assert native.irq.gate_depth == 0 and native.irq.pending == 1 << SOURCE
    assert native.cpu.cpsr & 0xC0 == 0xC0
    assert idle.requests == idle.wakes == 1 and idle.idle_ticks == 6


def test_external_native_restore_store_and_delay_do_not_fabricate_dsp_state(native):
    native.cpu.set_reg(5, GATE)
    native.cpu.branch(0x03C0B071)  # Original nested gate read, literal load, MOVS4, STRH.
    before = (native.dsp.power_running, native.dsp.power_due,
              native.dsp.power_target, native.dsp.power_transitions)

    def restored(uc, address, size, data):
        native.pending = ('stop', 'native_restore_delay_and_gate_release')
        uc.emu_stop()

    native._code_hook(restored, 0x03C0B082)
    start_counter = native.timers.counter
    assert native.run(20, quantum=100) == 'native_restore_delay_and_gate_release'
    assert native.power_idle.restores == 1
    assert native.power_idle.requests == native.power_idle.wakes == 0
    assert native.dsp.power_control == 4
    assert (native.dsp.power_running, native.dsp.power_due,
            native.dsp.power_target, native.dsp.power_transitions) == before
    # Original B07A passes 64 to 03CF107E, which rounds to two counter
    # counts. 03CF1048 waits strictly beyond that native counter target;
    # board phases no longer correspond one-for-one with counter counts.
    assert native.irq.gate_depth == 0 and native.timers.counter - start_counter > 2


def test_external_idle_boundary_remains_correct_when_quantum_ends_on_power_store(native):
    native.cpu.branch(0x03C0B2DB)
    assert native.run(4, quantum=1) == 'budget_exhausted'
    idle = native.power_idle
    assert idle.requested and not idle.sleeping and idle.requests == 0
    assert native.cpu.reg(15) == PowerIdle.RESUME_PC
    saved = native.cpu.snapshot()
    assert native.run(1, quantum=1) == 'budget_exhausted'
    assert idle.sleeping and not idle.requested and idle.requests == 1
    assert native.cpu.snapshot() == saved
    assert native.run(4, quantum=1) == 'budget_exhausted'
    assert native.cpu.snapshot() == saved and idle.requests == 1


@pytest.mark.parametrize('fault', ['pc', 'state', 'mode', 'r0', 'r1', 'code', 'literal', 'gate', 'repeat'])
def test_external_idle_guard_rejects_unverified_requests_without_power_change(native, fault):
    native.cpu.branch(PowerIdle.COMMAND_PC | 1)
    native.cpu.set_reg(0, 2)
    native.cpu.set_reg(1, CONTROL)
    native.irq.gate_depth = 1
    if fault == 'pc':
        native.cpu.branch((PowerIdle.COMMAND_PC - 2) | 1)
    elif fault == 'state':
        native.cpu.branch(PowerIdle.COMMAND_PC)
    elif fault == 'mode':
        native.uc.reg_write(UC_ARM_REG_CPSR, 0xF0)
    elif fault in ('r0', 'r1'):
        native.cpu.set_reg(0 if fault == 'r0' else 1, 0)
    elif fault in ('code', 'literal'):
        address = PowerIdle.COMMAND_PC if fault == 'code' else 0x03C0B314
        native.write(address, bytes([native.read(address, 1)[0] ^ 1]))
    elif fault == 'gate':
        native.irq.gate_depth = 0
    else:
        native.dsp.write(CONTROL, 2, 2)
    before = native.cpu.snapshot(), native.dsp.power_control, native.power_idle.snapshot()
    with pytest.raises(Trap, match='power-idle'):
        native.dsp.write(CONTROL, 2, 2)
    assert (native.cpu.snapshot(), native.dsp.power_control, native.power_idle.snapshot()) == before


@pytest.mark.parametrize('fault', ['code', 'literal', 'pc', 'busy'])
def test_external_restore_guard_rejects_changed_code_or_active_idle(native, fault):
    native.cpu.branch(PowerIdle.RESTORE_PC | 1)
    native.cpu.set_reg(0, 4)
    native.cpu.set_reg(1, CONTROL)
    if fault in ('code', 'literal'):
        address = PowerIdle.RESTORE_PC if fault == 'code' else 0x03C0B314
        native.write(address, bytes([native.read(address, 1)[0] ^ 1]))
    elif fault == 'pc':
        native.cpu.branch((PowerIdle.RESTORE_PC - 2) | 1)
    else:
        native.power_idle.sleeping = True
    before = native.cpu.snapshot(), native.dsp.power_control, native.power_idle.snapshot()
    with pytest.raises(Trap, match='power-(idle|restore)'):
        native.dsp.write(CONTROL, 2, 4)
    assert (native.cpu.snapshot(), native.dsp.power_control, native.power_idle.snapshot()) == before


def test_external_strict_machine_leaves_power_idle_commands_unmodeled(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False))
    assert machine.power_idle is None
    for value in (2, 4):
        with pytest.raises(Trap, match='offline profile'):
            machine.dsp.write(CONTROL, 2, value)
    assert machine.dsp.power_control is None


def test_external_bad_clock_reaches_native_power_entry_rejection(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    # Explicit hardware fault injection: withhold the virtual CPU rate change
    # even after the original clock-table code writes its selector. The native
    # measurement/comparison must fail and drive the real power-retry path; no
    # firmware instruction, measurement, return value or branch is replaced.
    machine.virtual_clock = None
    clock_results = []

    def calibration_return(uc, address, size, data):
        if machine.cpu.reg(7) == 0:
            clock_results.append(machine.cpu.reg(0))

    def power_entry_rejected(uc, address, size, data):
        # Successful DSP initialization leaves this native admission flag set.
        # B298 reads it once, then B29E/B2A0 assert by looping without reload.
        # A bad clock therefore reaches rejection before any idle command.
        machine.pending = ('stop', 'native_bad_clock_power_entry_rejected')
        uc.emu_stop()

    rejection_hook = machine._code_hook(power_entry_rejected, 0x03C0B2A0)
    machine._code_hook(calibration_return, 0x03C1C1FE)
    assert machine.run(7000, quantum=1000) == 'native_bad_clock_power_entry_rejected'
    assert clock_results == [0x10003C00]
    assert machine.system.clock_control & 0x70 == 0x10
    admission_flag = machine.read(0x03080155, 1)[0]
    assert machine.cpu.reg(1) == admission_flag and admission_flag != 0
    assert not machine.cpu.cpsr & (1 << 30)  # Original CMP's zero flag is clear.
    machine.uc.hook_del(rejection_hook)
    machine.cpu.run(1)  # Execute the original BNE, without advancing devices.
    assert machine.cpu.reg(15) == 0x03C0B29E
    machine.cpu.run(2)  # Original CMP/BNE loop does not reread its admission flag.
    assert machine.cpu.reg(15) == 0x03C0B29E and machine.cpu.reg(1) == admission_flag
    idle = machine.power_idle
    assert idle.requests == idle.wakes == idle.restores == idle.idle_ticks == 0
    assert not idle.requested and not idle.sleeping
    assert machine.milestones['MILESTONE_SCHEDULER_RUNNING']
    raw = firmware.read_bytes()
    assert machine.read(0x03C1C174, 0x8C) == raw[0x21C174:0x21C200]
    assert machine.read(0x60C8, 0x2C) == raw[0x50D250:0x50D27C]
    assert machine.read(0x03C0B298, 10) == raw[0x20B298:0x20B2A2]
