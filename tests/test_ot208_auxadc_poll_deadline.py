"""A real pending AUX event has a fixed deadline beyond a generic read limit."""
from copy import deepcopy
from dataclasses import replace
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.auxadc import CON0, CON1, CON3
from ot208.machine import OT208Machine
from phoneemu.errors import Trap
from test_ot208_virtual_auxadc import fixture as adc_fixture, request
from test_ot208_auxadc_integration import profile, configure_events
from test_ot208_virtual_auxadc_integration import advance_to, run_to


def test_captured_epoch5_wait_has_fixed_deadline_and_no_conversion_side_effect():
    adc, now, tdma, events, _ = adc_fixture()
    now[0] = 94895163
    tdma.advance()
    request(adc, 0x40)
    assert adc.pending_poll_deadline(CON0, 2) == 95029600
    now[0] = 95021584
    assert adc.read_override(CON0, 2) == 0x40
    before, count = deepcopy(adc.snapshot()), len(events)
    for _ in range(5):
        assert adc.pending_poll_deadline(CON0, 2) == 95029600
    assert adc.snapshot() == before and len(events) == count
    assert 95029600 - now[0] == 8016
    now[0] = 95029599
    assert adc.read_override(CON0, 2) == 0x40
    assert adc.pending_poll_deadline(CON0, 2) == 95029600
    now[0] += 1
    assert adc.read_override(CON0, 2) == 0
    assert adc.pending_poll_deadline(CON0, 2) is None
    assert adc.snapshot()['virtual_adc']['counts']['completed_epochs'] == 1


def test_request_at_comparator_qbit_waits_until_next_frame_not_current_or_sliding_boundary():
    adc, now, tdma, _, _ = adc_fixture()
    now[0] = 9675 * 32
    tdma.advance()
    request(adc, 0x40)
    expected = 14675 * 32
    assert adc.pending_poll_deadline(CON0, 2) == expected
    # Artificial lost-event metadata at the fixed boundary cannot grant the
    # next frame. Normal reads diagnose lost notifications independently.
    adc._last_timing.update(last_instruction=expected, total_qbits=14675, counter=4675, phase_instructions=0)
    assert adc.pending_poll_deadline(CON0, 2) is None
    adc._last_timing.update(last_instruction=expected + 160000, total_qbits=19675)
    assert adc.pending_poll_deadline(CON0, 2) is None


@pytest.mark.parametrize('failure', ['disabled', 'unrequested', 'address', 'width', 'bool_width',
    'complete', 'triggered', 'invalidated', 'notification', 'samples', 'backing', 'immediate',
    'config', 'mask', 'epoch', 'ratio', 'clock_math', 'phase', 'counter', 'comparator',
    'disabled_event', 'event_count', 'past_deadline'])
def test_no_unknown_mode_or_inconsistent_metadata_gets_a_poll_extension(failure):
    adc, _, _, _, _ = adc_fixture(enabled=failure != 'disabled')
    if failure != 'unrequested':
        request(adc, 0x40)
    address, width = CON0, 2
    if failure == 'address': address = CON1
    elif failure == 'width': width = 4
    elif failure == 'bool_width': width = True
    elif failure == 'complete': adc._virtual_complete = True
    elif failure == 'triggered': adc._triggered = True
    elif failure == 'invalidated': adc._timing_invalidated = True
    elif failure == 'notification': adc._observed_event1 = 1
    elif failure == 'samples': adc._samples = {6: 684}
    elif failure == 'backing': adc.backing[CON0] = 0
    elif failure == 'immediate': adc.backing[CON1] = 1
    elif failure == 'config': adc.backing[CON3] ^= 1
    elif failure == 'mask': adc._request['value'] = adc.backing[CON0] = 2
    elif failure in ('epoch', 'ratio', 'clock_math', 'phase', 'counter', 'comparator', 'disabled_event', 'event_count', 'past_deadline'):
        current = adc._last_timing
        if failure == 'epoch': current['epoch_instruction'] += 1
        elif failure == 'ratio': current['instructions_per_qbit'] += 1
        elif failure == 'clock_math': current['last_instruction'] += 1
        elif failure == 'phase': current['phase_instructions'] = 32
        elif failure == 'counter': current['counter'] += 1
        elif failure == 'comparator': current['active_positions'][0x80200404] += 1
        elif failure == 'disabled_event': current['enabled'] = 1
        elif failure == 'event_count': current['event1_count'] += 1
        else: current.update(last_instruction=9675 * 32, total_qbits=9675, counter=4675, phase_instructions=0)
    before = deepcopy(adc.snapshot())
    assert adc.pending_poll_deadline(address, width) is None
    assert adc.snapshot() == before


def test_actual_native_poll_may_exceed_generic_limit_only_until_real_auxev1():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    selected = replace(profile(), tdma_divisor=32, poll_limit=10000,
        adc_policy='virtual-battery', adc_voltage_raw=684, adc_temperature_raw=294)
    max_poll, holder = [0], {}
    def trace(category, event, **fields):
        if category == 'mmio' and fields.get('address') == CON0 and fields.get('pc') == 0x08108C3A:
            max_poll[0] = max(max_poll[0], holder['machine'].board.poll_count)
    machine = OT208Machine(path, selected, trace=trace)
    holder['machine'] = machine
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'independent native pending ADC driver')
    machine.write(0x1000, struct.pack('<I', 0xEAFFFFFE))
    configure_events(machine.board)
    advance_to(machine, (5000 + 473) * 32 + 27)
    machine.write(0x1049C + 8, b'\6')
    machine.cpu.set_reg(4, 0x1049C)
    machine.cpu.set_reg(5, 1)
    run_to(machine, 0x08108B64, 0x08108B72, 'native_pending_adc_request')
    adc = machine.board.auxadc
    expected_deadline = adc.pending_poll_deadline(CON0, 2)
    assert expected_deadline == 9675 * 32
    machine.cpu.set_reg(0, 6)
    run_to(machine, 0x08108C20, 0x08108C46, 'native_pending_adc_sample', max_quanta=10, quantum=150000)
    state = adc.snapshot()['virtual_adc']
    assert max_poll[0] > selected.poll_limit
    assert machine.board.bounded_poll_waits > 0 and machine.board.last_bounded_poll_deadline == expected_deadline
    assert state['completion_event']['instruction'] == expected_deadline
    assert state['counts']['completed_epochs'] == state['counts']['sample_reads'] == 1
    assert machine.cpu.reg(7) == 684 and machine.board.config[CON0] == 0
    assert adc.pending_poll_deadline(CON0, 2) is None
    assert machine.device_transaction is None
    # A stationary unrelated poll still uses the unchanged generic limit.
    machine.board.last_poll, machine.board.poll_count = None, 0
    for _ in range(selected.poll_limit):
        machine.board.read(0x80000114, 2)
    with pytest.raises(Trap, match='Poll stalled'):
        machine.board.read(0x80000114, 2)
