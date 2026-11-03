"""Atomic authority publication checks using isolated actual-source fixtures.

The CPU-output owner owns caller/request/timer validation. These direct-helper
tests mutate detached request metadata deliberately; they are not live outputs.
"""
from copy import deepcopy

import pytest

from ot208.keytone_power_output_cycle import PORT, STORE_PC, FRAME_SP
from phoneemu.errors import Trap
from tests.test_ot208_keytone_power_output_cycle import (
    actual_zero, actual_ff, zero_fixture, ff_fixture)


def request_for(f, kind):
    proof, _ = f.owner._zero_proof(FRAME_SP) if kind == 'zero' else f.owner._ff_proof(FRAME_SP)
    return dict(address=PORT, width=2, value=0 if kind == 'zero' else 0xFF, pc=STORE_PC, proof=proof)


@pytest.mark.parametrize('bad', ('cycle_bool', 'cycle_future', 'kind', 'address', 'width', 'value_bool',
    'pc', 'missing_proof', 'extra_proof', 'cycle_proof', 'ordinal', 'cursor', 'tick', 'kernel',
    'source_sha', 'uppercase_sha', 'stale_authority', 'old_ff', 'old_clear'))
def test_changed_zero_publication_is_atomic_without_promoting_upper_unknown_bits(zero_fixture, bad):
    f = zero_fixture
    request = request_for(f, 'zero')
    args = dict(cycle_serial=3, kind='zero', request=request)
    if bad == 'cycle_bool': args['cycle_serial'] = True
    elif bad == 'cycle_future': args['cycle_serial'] = 4
    elif bad == 'kind': args['kind'] = 'anything'
    elif bad == 'address': request['address'] += 2
    elif bad == 'width': request['width'] = 4
    elif bad == 'value_bool': request['value'] = False
    elif bad == 'pc': request['pc'] += 2
    elif bad == 'missing_proof': request.pop('proof')
    elif bad == 'extra_proof': request['proof']['unknown'] = 0
    elif bad == 'cycle_proof': request['proof']['cycle_serial'] = True
    elif bad == 'ordinal': request['proof']['keytone_request_write_ordinal'] = 0
    elif bad == 'cursor': request['proof']['keytone_observed_write_count'] = 0
    elif bad == 'tick': request['proof']['device_tick'] = -1
    elif bad == 'kernel': request['proof']['kernel_clock'] = True
    elif bad == 'source_sha': request['proof']['source_analog_history_sha256'] = '0'*64
    elif bad == 'uppercase_sha': request['proof']['keytone_request_sha256'] = 'A'*64
    elif bad == 'stale_authority': f.backing[PORT] = 0
    elif bad == 'old_ff': f.authority._second_keytone_ff['value'] = 0
    else: f.authority._shutdown_cycle_low2[0]['known_mask'] = 0xFFFF
    before = f.authority.snapshot(), dict(f.backing), deepcopy(f.authority._keytone_cycle_outputs)
    with pytest.raises(Trap): f.authority.record_keytone_cycle_output(**args)
    assert (f.authority.snapshot(), f.backing, f.authority._keytone_cycle_outputs) == before


def test_zero_publication_detaches_all_proof_data_and_never_replaces_old_fields(zero_fixture):
    f, request = zero_fixture, request_for(zero_fixture, 'zero')
    old = deepcopy(f.authority.snapshot())
    f.authority.record_keytone_cycle_output(cycle_serial=3, kind='zero', request=request)
    state = f.authority.snapshot()
    assert state['mcu_keytone_cycle_outputs'] == 1 and state['captured_keytone_cycle_outputs'] == [request]
    for key, value in old.items():
        if key not in ('authored_configuration_word', 'partial_control_word'):
            assert state[key] == value
    assert state['authored_configuration_word'] == 0
    assert state['partial_control_word'] == dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0)
    saved = deepcopy(state)
    request['proof']['keytone_request_sha256'] = 'changed argument'
    state['captured_keytone_cycle_outputs'][0]['proof']['keytone_sleep_call_sha256'] = 'changed snapshot'
    assert f.authority.snapshot() == saved
    with pytest.raises(Trap): f.authority.read_override(PORT, 2)


@pytest.mark.parametrize('bad', ('no_zero', 'wrong_zero', 'wrong_wait', 'gain_bool', 'gain_value', 'old_source'))
def test_ff_requires_the_exact_earlier_zero_and_same_native_wait(ff_fixture, bad):
    f = ff_fixture
    request = request_for(f, 'ff')
    if bad == 'no_zero': f.authority._keytone_cycle_outputs = None
    elif bad == 'wrong_zero': request['proof']['zero_request_sha256'] = '0'*64
    elif bad == 'wrong_wait': request['proof']['keytone_sleep_call_sha256'] = '0'*64
    elif bad == 'gain_bool': request['proof']['known_gain_word'] = True
    elif bad == 'gain_value': request['proof']['known_gain_word'] = 0x77
    else: request['proof']['source_analog_history_sha256'] = f.owner._source_analog['captured_request'].get('sha256', '0'*64)
    before = f.authority.snapshot(), dict(f.backing), deepcopy(f.authority._keytone_cycle_outputs)
    with pytest.raises(Trap): f.authority.record_keytone_cycle_output(cycle_serial=3, kind='ff', request=request)
    assert (f.authority.snapshot(), f.backing, f.authority._keytone_cycle_outputs) == before


def test_ff_appends_without_resetting_zero_or_allowing_replay(ff_fixture):
    f, request = ff_fixture, request_for(ff_fixture, 'ff')
    old = deepcopy(f.authority.snapshot())
    f.authority.record_keytone_cycle_output(cycle_serial=3, kind='ff', request=request)
    state = f.authority.snapshot()
    assert state['mcu_keytone_cycle_outputs'] == 2
    assert state['captured_keytone_cycle_outputs'] == [old['captured_keytone_cycle_outputs'][0], request]
    assert state['authored_configuration_word'] == 0xFF
    assert state['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    before = deepcopy(state), dict(f.backing)
    with pytest.raises(Trap): f.authority.record_keytone_cycle_output(cycle_serial=3, kind='ff', request=request)
    assert (f.authority.snapshot(), f.backing) == before
