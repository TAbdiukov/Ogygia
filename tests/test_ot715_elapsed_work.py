"""CPU opportunity bounds preserve foreground work and independent deadlines."""
from types import SimpleNamespace

import pytest

from ot715.clock import VirtualClock
from ot715.async_serial import AsyncSerialPort
from ot715.machine import OT715Machine
from ot715.pacing import PHASE_HZ, bounded_board_ticks
from ot715.profile import OT715Profile
from ot715.frame_timer import FrameTimer
from ot715.timers import Timers
from phoneemu.timing import HostTickClock


class DeviceClock:
    def __init__(self, **fields):
        self.ticks = self.time = 0
        self.__dict__.update(fields)

    def advance(self, ticks):
        self.ticks += ticks
        self.time += ticks


def make_board(*, experimental=True, divisor=1, scale=1):
    """No firmware or fabricated readiness: test only machine time accounting."""
    machine = object.__new__(OT715Machine)
    machine.profile = OT715Profile(cpu_slice_divisor=divisor, cpu_work_scale=scale)
    machine.virtual_clock = VirtualClock(work_scale=scale, slice_divisor=divisor)
    machine.elapsed_work_pacing = experimental
    machine.timing_mode = 'realtime'
    machine.time, machine._board_tick_debt = 0, 0
    machine.pending = None
    machine.at_interfaces = None
    machine.poll_reads = SimpleNamespace(flush=lambda: None)
    machine.power_idle = DeviceClock(sleeping=False)
    machine.frame_timer = FrameTimer(offline=True)
    machine.frame_timer.write(machine.frame_timer.CONTROL, 2, 1)
    machine.frame_timer.write(machine.frame_timer.FRAME_CONFIG, 2, 0x60)
    machine.timers = Timers(free_counter_ratio=VirtualClock.FREE_COUNTER_PER_PHASE)
    machine.flash = DeviceClock(pending=None)
    machine.serial = DeviceClock(due=None, endpoint=DeviceClock(adc_due=None))
    machine.aux_serial = DeviceClock(tx_due=None, rx_due=None, pending_events=0, rx=[])
    machine.async_serial = AsyncSerialPort(offline=True)
    machine.wired_serial = AsyncSerialPort(offline=True, base=0x0600A000)
    machine.dsp = DeviceClock(frame_due=None, power_due=None, aux_power_due=None,
                              frame_requested=False)
    machine.dsp_mailbox = None
    now = [0]
    machine.host_clock = HostTickClock(PHASE_HZ, clock_ns=lambda: now[0])
    machine._advance_devices(None)  # Arm the monotonic host clock.
    now[0] = 1_000_000_000
    return machine, now


def test_cpu_opportunity_pacing_is_the_ot_machine_constructor_default():
    import inspect
    assert inspect.signature(OT715Machine).parameters['elapsed_work_pacing'].default is True


@pytest.mark.parametrize('value', [0, 1, None, 'true', 1.5])
def test_cpu_opportunity_selection_requires_a_boolean_before_loading_image(value):
    with pytest.raises(ValueError, match='selection must be boolean'):
        OT715Machine(None, elapsed_work_pacing=value)


@pytest.mark.parametrize('enabled,phases', [(False, 8), (True, 1)])
def test_normal_work_opportunity_bounds_default_elapsed_catchup_and_preserves_legacy(enabled, phases):
    machine, _ = make_board(experimental=enabled)
    before = machine.timers.compare_ticks
    machine._advance_devices(None)
    assert machine.time == machine.frame_timer.ticks == phases
    assert machine.async_serial.ticks == machine.wired_serial.ticks == phases
    assert machine.timers.compare_ticks == before + 1
    assert machine._board_tick_debt == 1733 - phases
    assert machine.timers.counter == phases * 6144 // 325


def test_repeated_frame_acknowledgements_cannot_spend_host_debt_as_extra_cpu_opportunities():
    machine, _ = make_board()
    before_work = machine.timers.compare_ticks
    for step in range(1, 65):
        if machine.frame_timer.frame_pending:
            assert machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2) == 1
        previous = machine.time
        # The existing selector relationship and requested work stay unchanged.
        assert machine.virtual_clock.next_budget(1000, 0x10) == 6000
        machine._advance_devices(None)
        assert machine.time - previous == 1
        assert machine.timers.compare_ticks == before_work + step
        assert machine.time == machine.frame_timer.ticks == step
        assert machine._board_tick_debt == 1733 - step
    assert machine.frame_timer.frame_events == 8
    assert machine.frame_timer.frame_pending


def test_split_work_preserves_fractional_phase_rate_and_selector_ratio():
    machine, _ = make_board(divisor=3, scale='3/2')
    clock = machine.virtual_clock
    # make_board's initial CPU opportunity leaves one third of a phase.
    budgets = []
    for _ in range(5):
        budgets.append(clock.next_budget(1000, 0x10))
        machine._advance_devices(None)
    assert budgets == [3000] * 5
    assert machine.time == machine.timers.compare_ticks == 2
    assert clock.phase_remainder == 0
    assert clock.next_budget(1000, 0) == 500
    assert clock.next_budget(1000, 0x10) == 3000
    # The work scale changes CPU allowance, never the phase/deadline bound.
    machine._advance_devices(None)
    assert machine.time == 2 and clock.phase_remainder == 1


def test_real_device_wait_advances_to_deadline_without_accruing_cpu_burst():
    machine, _ = make_board()
    before = machine.timers.compare_ticks
    machine.dsp.frame_requested, machine.dsp.frame_due = True, 1
    machine.pending = ('device_wait', {'source': 'dsp_snapshot', 'due': 1})
    machine._advance_devices(None)
    assert machine.time == 1 and machine.timers.compare_ticks == before
    assert machine.virtual_clock.phase_remainder == 0
    machine.dsp.frame_due = None
    machine.pending = None
    assert machine.virtual_clock.next_budget(1000, 0x10) == 6000
    machine._advance_devices(None)
    assert machine.time == 2 and machine.timers.compare_ticks == before + 1


def test_native_sleep_advances_independent_devices_without_cpu_compare_work():
    machine, _ = make_board()
    before = machine.timers.compare_ticks
    machine.power_idle.sleeping = True
    machine._advance_devices(None)
    assert machine.time == 8 and machine.frame_timer.frame_pending
    assert machine.timers.compare_ticks == before
    machine.power_idle.sleeping = False
    machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2)
    assert machine.virtual_clock.next_budget(1000, 0x10) == 6000
    machine._advance_devices(None)
    assert machine.time == 9 and machine.timers.compare_ticks == before + 1


def test_irq_load_yield_does_not_receive_a_second_work_phase():
    machine, _ = make_board()
    machine.pending = ('irq_gate', 'outermost_gate_release')
    before = machine.timers.compare_ticks
    machine._advance_devices(None)
    assert machine.time == 1 and machine.timers.compare_ticks == before + 1
    # The allowance is requested work; this does not claim the abbreviated
    # batch committed 6000 instructions or refund an unmeasured remainder.
    assert machine.virtual_clock.next_budget(1000, 0x10) == 6000


def test_event_deadlines_and_unconsumed_irq_still_win_over_cpu_allowance():
    machine, _ = make_board()
    assert bounded_board_ticks(machine, 1000, work_ticks=100) == 8
    machine.frame_timer.advance(15)
    assert machine.frame_timer.frame_pending
    assert bounded_board_ticks(machine, 1000, work_ticks=100) == 0
    machine.pending = ('device_wait', {'source': 'dsp_snapshot', 'due': 1})
    machine.dsp.frame_requested, machine.dsp.frame_due = True, 1
    assert bounded_board_ticks(machine, 1000) == 1
    assert bounded_board_ticks(machine, 1000, work_ticks=0) == 0


def test_deterministic_mode_does_not_use_elapsed_opportunity_limit():
    machine, _ = make_board()
    machine.timing_mode = 'deterministic'
    machine._advance_devices(None)
    assert machine.time == 1 and machine._board_tick_debt == 0


@pytest.mark.parametrize('mode', ['auto', 'deterministic'])
def test_headless_native_sleep_keeps_independent_devices_progressing_without_cpu_work(mode):
    machine, _ = make_board()
    machine.timing_mode = mode
    machine.power_idle.sleeping = True
    before_work = machine.timers.compare_ticks
    machine.dsp.frame_requested, machine.dsp.frame_due = True, 1
    machine._advance_devices(None)
    assert machine.time == machine.frame_timer.ticks == machine.dsp.ticks == 1
    assert machine.timers.compare_ticks == before_work
    assert machine.virtual_clock.phase_remainder == 0
    assert machine._board_tick_debt == 0


@pytest.mark.parametrize('mode', ['auto', 'deterministic', 'realtime'])
def test_native_sleep_does_not_freeze_timer0_behind_an_unconsumed_frame_cause(mode):
    machine, _ = make_board()
    for _ in range(15):
        machine._advance_devices(None)
    assert machine.time == 15 and machine.frame_timer.frame_pending
    machine.timing_mode = mode
    machine.power_idle.sleeping = True
    machine.timers.timer0_board_clock = True
    timer0 = machine.timers.channels[0]
    timer0.control, timer0.counter, timer0.compare[0] = 0x880, 1, 0
    assert machine.timers.timer0_deadline() == 1
    before_work = machine.timers.compare_ticks
    machine._advance_devices(None)
    assert machine.time == machine.frame_timer.ticks == machine.dsp.ticks == 16
    assert timer0.status == 2 and machine.timers.timer0_deadline() is None
    assert machine.timers.compare_ticks == before_work
    assert machine.frame_timer.frame_events == 2 and machine.frame_timer.frame_pending
    assert machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2) == 1
    assert machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2) == 0x8000


@pytest.mark.parametrize('ticks', [-1, True, False, '1', 1.5])
def test_invalid_work_opportunity_is_rejected(ticks):
    machine, _ = make_board()
    with pytest.raises(ValueError, match='opportunity ticks'):
        bounded_board_ticks(machine, 1, work_ticks=ticks)
