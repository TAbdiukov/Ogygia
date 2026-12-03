"""Board routes real TDMA timing into ADC request capture, never samples."""
import os
import struct
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.auxadc import CON0, CON1, CON2, CON3, NATIVE_CON3, SAMPLE_ADDRESSES
from ot208.interrupts import InterruptController
from ot208.machine import OT208Board, OT208Machine
from ot208.profile import OT208Profile
from ot208.tdma_clock import TDMAClock, BASE as TDMA
from ot208.variant import load_unlocked
from ot208_board_helpers import board_machine
from phoneemu.errors import Trap


def profile(*, timers=True, policy='virtual-input'):
    return OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        dsp_policy='boot-peer', calibration_policy='virtual-failure', frame_control_policy=policy,
        timers=timers, tdma_divisor=1, entry=0x1000, remap=False, nor_identification=False,
        assert_bootstrap=False, interrupts=False, boot_power=False, boot_inputs=False,
        security_engine=False, capture_frames=False, downloads=False)


def configure_events(board):
    board.write(TDMA + 0x0C, 2, 4939)
    board.write(TDMA + 0x400, 2, 2323)
    board.write(TDMA + 0x404, 2, 4675)
    board.write(TDMA + 0x16C, 2, 3)
    board.write(CON3, 2, NATIVE_CON3)


def board_fixture(*, timers=True, policy='virtual-input'):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    now, records, irq_edges = [0], [], []
    machine = object.__new__(OT208Machine)
    vars(machine).update(vars(board_machine(profile(timers=timers, policy=policy))))
    machine.firmware = SimpleNamespace(data=load_unlocked(path)[0].data)
    machine.deadline_gate = SimpleNamespace(arm=lambda: None)
    machine.trace = lambda category, event, **fields: records.append((category, event, fields))
    machine.instruction_clock = lambda: now[0]
    machine.interrupts = InterruptController()
    # Constructor must not call its lazy timing source before TDMA exists.
    machine.board = OT208Board(machine)
    machine.tdma_clock = TDMAClock(machine.instruction_clock, instructions_per_qbit=1,
        timed_events=True, on_event=machine.tdma_event,
        on_irq=lambda logical, asserted: irq_edges.append((logical, asserted)))
    if timers:
        configure_events(machine.board)
        now[0] = 7000
        machine.tdma_clock.advance()
    else:
        machine.board.write(CON3, 2, NATIVE_CON3)
    return machine, now, records, irq_edges


def test_board_control_accumulation_stops_at_real_event1_but_ignores_event0():
    machine, now, records, irq_edges = board_fixture()
    board, adc = machine.board, machine.board.auxadc
    assert board.read(CON3, 2) == NATIVE_CON3 and board.read(CON0, 2) == 0
    board.write(CON0, 2, 0x40)
    now[0] = 7323  # The real active AUXEV0 comparator, not a synthetic notification.
    assert board.read(CON0, 2) == 0x40
    assert machine.tdma_clock.aux_event_counts == {0: 1, 1: 0}
    assert not adc.snapshot()['pretrigger_accumulation']['matching_trigger_observed']
    board.write(CON0, 2, 0x41)
    assert board.read(CON0, 2) == 0x41 and board.config[CON3] == NATIVE_CON3
    now[0] = 9674
    assert board.read(CON0, 2) == 0x41
    now[0] += 1
    # Board->ADC->lazy snapshot->TDMA advance->machine callback->ADC must
    # publish the genuine event before returning any stale control value.
    with pytest.raises(Trap, match='matching timer trigger'):
        board.read(CON0, 2)
    state = adc.snapshot()
    assert state['pretrigger_accumulation']['matching_notifications'] == 1
    assert state['pretrigger_accumulation']['last_matching_trigger']['instruction'] == 9675
    assert state['request']['selected_channels'] == [0, 6]
    assert board.config[CON0] == 0x41 and board.config[CON3] == NATIVE_CON3
    assert machine.tdma_clock.aux_event_counts == {0: 1, 1: 1}
    assert not irq_edges and machine.interrupts.pending == machine.interrupts.asserted == 0
    events = [fields for category, event, fields in records
              if category == 'timer' and event == 'tdma_event' and fields['kind'] == 'auxadc_timing_request']
    assert [event['index'] for event in events] == [0, 1]
    for address in (CON0, CON1, CON2, CON3, *SAMPLE_ADDRESSES):
        with pytest.raises(Trap): board.read(address, 2)
    with pytest.raises(Trap): board.write(CON0, 2, 0x41)


def test_real_owner_event_count_catches_a_lost_forwarded_notification_before_stale_read():
    machine, now, records, _ = board_fixture()
    machine.board.write(CON0, 2, 0x40)
    adc = machine.board.auxadc
    adc.observe_tdma_event = lambda record: None  # Deliberately lost host notification.
    now[0] = 9675
    with pytest.raises(Trap, match='uncertain event history'):
        machine.board.read(CON0, 2)
    assert machine.tdma_clock.aux_event_counts[1] == 1
    assert adc.snapshot()['pretrigger_accumulation']['timing_history_invalidated']
    assert machine.board.config[CON0] == 0x40


def test_no_timer_profile_retains_strict_post_request_controls_and_no_accumulation():
    machine, _, _, _ = board_fixture(timers=False)
    adc, board = machine.board.auxadc, machine.board
    assert adc is not None and not adc.snapshot()['pretrigger_accumulation']['enabled']
    assert board.read(CON0, 2) == 0
    board.write(CON0, 2, 0x40)
    with pytest.raises(Trap, match='unknown sampling/autoclear'): board.read(CON0, 2)
    with pytest.raises(Trap, match='pending-conversion'): board.write(CON0, 2, 0x41)
    assert board.config[CON0] == 0x40


def test_strict_frame_profile_does_not_acquire_the_optional_adc_control_owner():
    machine, _, _, _ = board_fixture(timers=False, policy='strict')
    assert machine.board.auxadc is None
    with pytest.raises(Trap, match='Unknown essential MMIO read'):
        machine.board.read(CON0, 2)
    with pytest.raises(Trap, match='Unknown essential MMIO write'):
        machine.board.write(CON0, 2, 0x40)


@pytest.mark.parametrize('width', [1, 4])
def test_board_never_relaxes_adc_access_width(width):
    machine, _, _, _ = board_fixture()
    before = dict(machine.board.config)
    with pytest.raises(Trap, match='exact halfword'): machine.board.read(CON0, width)
    with pytest.raises(Trap, match='exact halfword'): machine.board.write(CON0, width, 0x40)
    assert machine.board.config == before


def test_actual_native_two_descriptor_rmw_uses_real_board_and_real_tdma_deadline():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    events = []
    machine = OT208Machine(value, profile(), trace=lambda category, event, **fields:
                           events.append((category, event, fields)))
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'independent native ADC-fragment RAM')
    machine.write(0x1000, struct.pack('<I', 0xEAFFFFFE))  # Independent ARM idle branch.
    configure_events(machine.board)
    def advance_to(target):
        machine.cpu.branch(0x1000)
        for _ in range(10):
            left = target - machine.instruction_clock()
            if left == 0: return
            assert left > 0
            assert machine.run(1, quantum=left) == 'budget_exhausted'
        pytest.fail('bounded real device deadlines did not reach the requested idle clock')
    advance_to(7000)
    def descriptor(channel):
        machine.write(0x1049C + 8, bytes([channel]))
        machine.cpu.set_reg(4, 0x1049C)
        machine.cpu.set_reg(5, 1)
        def stop(uc, pc, width, user):
            machine.pending = ('stop', 'native_adc_descriptor_complete')
            uc.emu_stop()
        hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x08108B72, end=0x08108B72)
        machine.cpu.branch(0x08108B65)
        try:
            assert machine.run(1, quantum=30) == 'native_adc_descriptor_complete'
        finally:
            machine.uc.hook_del(hook)
    descriptor(6)
    assert machine.board.read(CON0, 2) == 0x40
    descriptor(0)
    assert machine.board.read(CON0, 2) == 0x41
    adc_accesses = [fields for category, event, fields in events
        if category == 'mmio' and event == 'access' and fields['address'] == CON0
        and fields['pc'] in (0x08108B66, 0x08108B70)]
    assert [(record['direction'], record['value']) for record in adc_accesses] == [
        ('read', 0), ('write', 0x40), ('read', 0x40), ('write', 0x41)]
    advance_to(7323)
    assert machine.board.read(CON0, 2) == 0x41  # AUXEV0 cannot consume SYNn.
    advance_to(9674)
    assert machine.board.read(CON0, 2) == 0x41
    advance_to(9675)
    with pytest.raises(Trap, match='matching timer trigger'): machine.board.read(CON0, 2)
    state = machine.board.auxadc.snapshot()
    assert state['pretrigger_accumulation']['matching_notifications'] == 1
    assert state['request']['value'] == 0x41 and state['counts']['pretrigger_accumulations'] == 1
    assert machine.board.config[CON3] == NATIVE_CON3
    assert machine.interrupts.pending == machine.interrupts.asserted == 0
    assert machine.tdma_clock.irq_levels == {1: False, 2: False}
    assert not [event for _, event, _ in events if event == 'native_irq_entry']
    for address in SAMPLE_ADDRESSES:
        with pytest.raises(Trap, match='sample is unavailable'): machine.board.read(address, 2)
    assert machine.device_transaction is None
