"""Elapsed board pacing must preserve native event-consumption boundaries."""
import os
from pathlib import Path

import pytest

from phoneemu.timing import HostTickClock
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.pacing import PHASE_HZ, bounded_board_ticks


@pytest.fixture
def paced(tmp_path):
    path = os.environ.get('OT715_FIRMWARE')
    if not path:
        pytest.skip('Set OT715_FIRMWARE to the external original raw image')
    # These historical large-debt boundary fixtures explicitly retain the
    # diagnostic legacy policy; default opportunity bounds are tested separately.
    machine = OT715Machine(Path(path), native_hooks='python', output_dir=tmp_path,
                           elapsed_work_pacing=False,
                           profile=OT715Profile(sim_inserted=True))
    now = [0]
    machine.configure_host({'timing_mode': 'realtime'})
    machine.host_clock = HostTickClock(PHASE_HZ, clock_ns=lambda: now[0])
    machine.frame_timer.write(machine.frame_timer.CONTROL, 2, 1)
    machine.frame_timer.write(machine.frame_timer.FRAME_CONFIG, 2, 0x60)
    yield machine, now
    machine.display.close()
    machine.flash_bus.close()


def test_host_clock_catchup_requires_native_consumption_between_frame_edges(paced):
    machine, now = paced
    machine._advance_devices(None)
    assert machine.time == 0 and machine.timers.compare_ticks == 1
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    assert machine.time == 8 and machine.frame_timer.frame_events == 1
    assert machine._board_tick_debt == 1733 - 8
    machine._advance_devices(None)
    assert machine.time == 15 and machine.frame_timer.frame_events == 1
    machine._advance_devices(None)
    assert machine.time == 15 and machine.frame_timer.frame_events == 1
    assert machine.timers.compare_ticks == 4
    assert machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2) == 1
    machine._advance_devices(None)
    assert machine.time == 16 and machine.frame_timer.frame_events == 2
    assert machine.timers.counter == 16 * 6144 // 325


def test_cpu_calibration_domain_is_independent_from_host_clock(paced):
    machine, now = paced
    channel = machine.timers.channels[1]
    channel.control, channel.counter = 0x80, 0x1234
    machine._advance_devices(None)
    assert machine.timers.counter == 0 and channel.counter == 0x1233
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    assert machine.timers.counter == 8 * 6144 // 325
    assert channel.counter == 0x1232
    # A host-clock regression does not reverse or double-count board time.
    now[0] = 500_000_000
    machine._advance_devices(None)
    assert machine.host_clock.clock_anomalies == 1
    assert machine.time == 15 and channel.counter == 0x1231


def test_dsp_request_deadline_bounds_elapsed_board_advance(paced):
    machine, now = paced
    machine.dsp.write(machine.dsp.FRAME_REQUEST, 2, 1)
    assert bounded_board_ticks(machine, 100) == 1
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    assert machine.time == 1 and machine.dsp.frame_snapshots == 1
    assert machine.dsp.read(machine.dsp.FRAME_STATUS, 2) & 0x8000
    assert not machine.frame_timer.frame_pending


def test_elapsed_catchup_does_not_overwrite_sim_completion(paced):
    machine, now = paced
    aux = machine.aux_serial
    aux.reset_released = True
    aux.tx.append(0)  # An original transmitted byte, not an invented response.
    aux.tx_due = aux.byte_ticks
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    assert aux.tx_bytes == 1 and aux.pending_events & 2
    machine._advance_devices(None)
    assert aux.tx_bytes == 1 and aux.pending_events & 2


def test_headless_auto_and_explicit_deterministic_remain_repeatable(paced):
    machine, now = paced
    for mode in ('auto', 'deterministic'):
        machine.timing_mode = mode
        before = machine.time
        machine._advance_devices(None)
        assert machine.time == before + 1
    assert not machine.host_clock.armed


@pytest.mark.parametrize('mode', ['auto', 'deterministic'])
def test_default_headless_native_sleep_wakes_on_original_pending_frame_cause(paced, mode):
    machine, _ = paced
    machine.elapsed_work_pacing = True
    machine.timing_mode = mode
    machine.cpu.set_reg(4, 0x060028C0)
    machine.cpu.set_reg(5, 0x30)
    machine.cpu.set_reg(6, 3)
    machine.cpu.set_reg(7, 1)
    machine.cpu.set_reg(13, 0x03070F00)
    machine.write(0x03080152, b'\x30')
    machine.irq.mask &= ~(1 << machine.frame_timer.FRAME_SOURCE)
    machine.cpu.branch(0x03C0B209)  # Original gate/read and command2 store.
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    idle = machine.power_idle
    assert idle.sleeping and idle.requests == 1 and idle.wakes == 0
    assert machine.irq.gate_depth == 1 and machine.time == 1
    context = machine.cpu.snapshot()
    before_work = machine.timers.compare_ticks
    for phase in range(2, 9):
        assert machine.run(1, quantum=100) == 'budget_exhausted'
        assert machine.time == phase
        assert machine.cpu.snapshot() == context
        assert machine.timers.compare_ticks == before_work
    assert idle.wakes == 1 and not idle.sleeping
    assert machine.frame_timer.frame_pending and machine.frame_timer.frame_events == 1
    assert machine.irq.irq_pending == 1 << machine.frame_timer.FRAME_SOURCE
    assert machine.irq.gate_depth == 1  # Native successor still owns its release.
    assert machine.virtual_clock.phase_remainder == 0 and machine._board_tick_debt == 0


@pytest.mark.parametrize('mode', ['auto', 'deterministic', 'realtime'])
def test_original_command2_sleep_allows_timer0_wake_past_masked_pending_frame_edge(paced, mode):
    machine, now = paced
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    machine._advance_devices(None)
    assert machine.time == 15 and machine.frame_timer.frame_pending
    machine.elapsed_work_pacing = True
    machine.timing_mode = mode
    # Timer0 starts on its normal original register boundary and expires one
    # independent phase later. FRAME remains masked and unread throughout.
    timer0_source = machine.timers.SOURCES[0]
    machine.irq.mask &= ~(1 << timer0_source)
    machine.timers.write(machine.timers.BASES[0] + 0x10, 2, 0xFFFF)
    machine.timers.write(machine.timers.BASES[0], 2, 0x880)
    assert machine.timers.timer0_deadline() == 1
    machine.cpu.set_reg(4, 0x060028C0)
    machine.cpu.set_reg(5, 0x30)
    machine.cpu.set_reg(6, 3)
    machine.cpu.set_reg(7, 1)
    machine.cpu.set_reg(13, 0x03070F00)
    machine.write(0x03080152, b'\x30')
    machine.cpu.branch(0x03C0B209)
    machine._run_cpu(100)  # Observe the real committed sleep before board advancement.
    idle = machine.power_idle
    assert idle.sleeping and idle.requests == 1 and idle.wakes == 0
    assert machine.irq.gate_depth == 1 and machine.irq.irq_pending == 0
    assert machine.time == 15
    context = machine.cpu.snapshot()
    before_work = machine.timers.compare_ticks
    assert bounded_board_ticks(machine, 1000) == 1
    machine._advance_devices(None)
    assert machine.time == machine.frame_timer.ticks == machine.dsp.ticks == 16
    assert idle.wakes == 1 and not idle.sleeping
    assert machine.cpu.snapshot() == context and machine.irq.gate_depth == 1
    assert machine.timers.compare_ticks == before_work
    assert machine.timers.channels[0].status == 2
    assert machine.irq.irq_pending == 1 << timer0_source
    assert machine.frame_timer.frame_events == 2 and machine.frame_timer.frame_pending
    assert machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2) == 1
    assert machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2) == 0x8000


def test_disabled_frame_clock_keeps_armed_board_time_without_double_count(paced):
    machine, now = paced
    machine._advance_devices(None)
    machine.frame_timer.write(machine.frame_timer.FRAME_CONFIG, 2, 0)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    assert machine.time == 1733 and machine._board_tick_debt == 0
    machine.frame_timer.write(machine.frame_timer.FRAME_CONFIG, 2, 0x60)
    machine._advance_devices(None)
    assert machine.time == 1733 and machine._board_tick_debt == 0


def test_acknowledged_active_handler_allows_one_new_latch_without_releasing_irq_gate(paced):
    machine, now = paced
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2)
    machine._frame_service_depth = 1
    machine.irq.gate_depth = 1
    machine._advance_devices(None)
    assert machine.time == 16 and machine.frame_timer.frame_events == 2
    machine._advance_devices(None)
    assert machine.time == 23 and machine.frame_timer.frame_events == 2
    machine._advance_devices(None)
    assert machine.time == 23 and machine.frame_timer.frame_pending
    assert machine.irq.gate_depth == machine._frame_service_depth == 1
    machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2)
    machine._advance_devices(None)
    assert machine.time == 24 and machine.frame_timer.frame_events == 3


@pytest.mark.parametrize('elapsed_work_pacing', [False, True])
def test_original_free_counter_delay_can_finish_inside_acknowledged_frame_handler(paced, elapsed_work_pacing):
    from phoneemu.memory import MemoryRegion

    machine, now = paced
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture native delay return', 'rx'))
    machine.cpu.set_reg(13, 0x03070F00)
    machine.cpu.set_reg(14, 0x00100001)
    machine.cpu.set_reg(0, 64)
    machine.cpu.set_reg(1, 0)
    machine.cpu.branch(0x03CF107F)
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    machine._advance_devices(None)
    assert machine.time == 15
    machine.frame_timer.read(machine.frame_timer.FRAME_STATUS, 2)
    machine._frame_service_depth = machine.irq.gate_depth = 1
    # A paused native state may be resumed under either diagnostic policy.
    # Bounding CPU opportunity must retain this independent delay producer.
    machine.elapsed_work_pacing = elapsed_work_pacing
    counter = machine.timers.counter
    original = machine.read(0x03CF1048, 0x50)
    observed = []

    def returned(uc, address, size, data):
        observed.append(machine.timers.counter)
        machine.pending = ('stop', 'native_counter_delay_returned')
        uc.emu_stop()

    machine._code_hook(returned, 0x00100000)
    # The real delay executes unchanged. Repeated observational reads cannot
    # finish it until independent board time advances at an acknowledged edge.
    machine.cpu.run(100)
    assert not observed and machine.timers.counter == counter
    machine._advance_devices(None)
    assert machine.time == 16 and machine.timers.counter - counter > 2
    assert machine.run(1, quantum=100) == 'native_counter_delay_returned'
    assert observed and machine.irq.gate_depth == machine._frame_service_depth == 1
    assert machine.read(0x03CF1048, 0x50) == original


def test_masked_frame_cause_cannot_deadlock_a_committed_dsp_wait(paced):
    machine, now = paced
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    machine._advance_devices(None)
    assert machine.time == 15 and machine.frame_timer.frame_pending
    machine.irq.gate_depth = 2
    machine.dsp.write(machine.dsp.FRAME_REQUEST, 2, 1)
    before_work = machine.timers.compare_ticks
    machine.pending = ('device_wait', {'source': 'dsp_snapshot', 'due': machine.dsp.frame_due})
    machine._advance_devices(None)
    assert machine.time == 16 and machine.dsp.frame_word & 0x8000
    assert machine.frame_timer.frame_pending and machine.frame_timer.frame_events == 2
    assert machine.irq.gate_depth == 2  # Firmware alone releases its gate.
    assert machine.timers.compare_ticks == before_work


@pytest.mark.parametrize('instructions', [4, 100])
def test_original_serial_receive_can_cross_a_pending_frame_edge(paced, instructions):
    machine, now = paced
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    machine._advance_devices(None)
    assert machine.time == 15 and machine.frame_timer.frame_pending
    machine.irq.gate_depth = 2

    # Stage the same board-status-0 request observed during native shutdown.
    serial = machine.serial
    serial.write(serial.BASE, 2, 0)
    for byte in (0xE0, 0):
        serial.write(serial.BASE + 8, 2, byte)
    serial.write(serial.BASE, 2, 1)
    context, descriptor = 0x03080870, 0x03080900
    machine.w32(context + 0x20, descriptor)
    machine.w32(context + 0x24, 0x8000)
    for reg, value in ((1, serial.BASE), (2, 2), (4, descriptor), (5, context)):
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(0x03C1BBE1)
    before_work = machine.timers.compare_ticks
    machine.board_poll.begin_slice(elapsed=True)
    machine._run_cpu(instructions)
    assert machine.pending[0] == 'device_wait'
    assert machine.pending[1]['poll_pc'] == 0x03C1BBE6
    assert machine.cpu.reg(15) == 0x03C1BBE8 and machine.cpu.reg(3) == 0
    assert machine.time == 15 and serial.completed == 0

    machine._advance_devices(None)
    assert machine.time == 16 and machine.frame_timer.frame_pending
    assert serial.completed == 1 and list(serial.rx) == [0, 0]
    assert machine.timers.compare_ticks == before_work
    assert machine.irq.gate_depth == 2
    assert machine.u32(context + 0x24) == 0x8000

    # Resume the actual comparison and loop. The next pair of loads sees
    # the completed transfer and firmware alone takes the receive exit.
    machine.pending = None

    def received(uc, address, size, data):
        machine.pending = ('stop', 'original_serial_exit')
        uc.emu_stop()

    machine._code_hook(received, 0x03C1BBF0)
    assert machine.run(1, quantum=100) == 'original_serial_exit'
    assert machine.u32(context + 0x24) == 0x7FFF


def test_blocked_sim_rx_deadline_does_not_freeze_other_board_devices(paced):
    machine, now = paced
    machine._advance_devices(None)
    machine.aux_serial.rx.append(0x42)
    machine.aux_serial.rx_due = 0
    now[0] = 1_000_000_000
    machine.dsp.write(machine.dsp.FRAME_REQUEST, 2, 1)
    machine._advance_devices(None)
    assert machine.time == 1 and machine.dsp.frame_word & 0x8000
    assert list(machine.aux_serial.rx) == [0x42]


@pytest.mark.parametrize('servicing', [False, True])
def test_exact_dsp_deadline_crosses_only_one_masked_edge_and_coalesces_frame_latch(paced, servicing):
    machine, now = paced
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    machine._advance_devices(None)
    timer = machine.frame_timer
    assert timer.ticks == 15 and timer.frame_pending and timer.frame_events == 1
    machine.irq.gate_depth = 2
    machine._frame_service_depth = int(servicing)
    machine.dsp.write(machine.dsp.FRAME_REQUEST, 2, 1)
    due = machine.dsp.frame_due
    assert due == 16
    before = machine.timers.compare_ticks
    machine.pending = ('device_wait', {'source': 'dsp_snapshot', 'due': due})
    assert bounded_board_ticks(machine, 1000) == 1
    machine._advance_devices(None)
    assert machine.time == timer.ticks == machine.dsp.ticks == due
    assert machine.dsp.frame_snapshots == 1 and machine.dsp.frame_word & 0x8000
    assert machine.irq.gate_depth == 2 and machine._frame_service_depth == int(servicing)
    assert machine.timers.compare_ticks == before
    assert timer.frame_events == 2 and timer.frame_pending
    # The existing one-bit cause stays pending; it does not become a fabricated
    # two-entry IRQ queue merely because the native critical section waited.
    assert timer.read(timer.FRAME_STATUS, 2) == 1
    assert timer.read(timer.FRAME_STATUS, 2) == 0x8000


@pytest.mark.parametrize('wrong_proof', ['source', 'due', 'cancelled'])
def test_unverified_wait_cannot_release_a_masked_frame_edge(paced, wrong_proof):
    machine, now = paced
    machine._advance_devices(None)
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    machine._advance_devices(None)
    machine.dsp.write(machine.dsp.FRAME_REQUEST, 2, 1)
    proof = {'source': 'dsp_snapshot', 'due': machine.dsp.frame_due}
    if wrong_proof == 'source':
        proof['source'] = 'unknown_device'
    elif wrong_proof == 'due':
        proof['due'] += 1
    else:
        machine.dsp.frame_requested = False
    machine.pending = ('device_wait', proof)
    assert machine.time == 15 and bounded_board_ticks(machine, 1000) == 0


@pytest.mark.parametrize('blocked_by', ['unread-rx', 'unacknowledged-tx'])
def test_overdue_next_sim_byte_waits_for_native_consumer_without_blocking_dsp(paced, blocked_by):
    machine, now = paced
    machine._advance_devices(None)
    aux = machine.aux_serial
    aux.reset_released = True
    aux.card.rx.append(0x73)
    aux.rx_due = 0
    if blocked_by == 'unread-rx':
        aux.rx.append(0x42)
        aux.pending_events = 1
    else:
        aux.pending_events = 2
    before_rx, before_card, before_events = list(aux.rx), list(aux.card.rx), aux.pending_events
    machine.dsp.write(machine.dsp.FRAME_REQUEST, 2, 1)
    assert bounded_board_ticks(machine, 1000) == 1
    now[0] = 1_000_000_000
    machine._advance_devices(None)
    assert machine.time == 1 and machine.dsp.frame_snapshots == 1
    assert list(aux.rx) == before_rx and list(aux.card.rx) == before_card
    assert aux.pending_events == before_events and aux.rx_bytes == 0
    assert aux.rx_due == 0  # Deadline remains pending; no early byte consumption.
