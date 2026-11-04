"""Completed tone receipts outlive later native shared-register changes."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.cold_first_tone_request import source_snapshot
from ot208.virtual_keytone_start import VirtualKeytoneStart
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def diagnostic():
    root = os.environ.get('OT208_HEADSET_PROFILE_COPY_RUN')
    if not root:
        pytest.skip('external native post-popup pre-copy diagnostic required')
    diagnostic = json.loads((Path(root) / 'proof-diagnostic.json').read_text())
    assert (diagnostic['instruction_admissions'], diagnostic['device_clock_ticks']) == (209605597, 365623791)
    assert diagnostic['afe_med_configuration_cycle']['shared_configuration_word'] == 0x93C
    return diagnostic


@pytest.fixture
def tone(diagnostic):
    state = diagnostic['virtual_keytone_start']
    owner = VirtualKeytoneStart.__new__(VirtualKeytoneStart)
    for field, key in (('enabled', 'enabled'), ('_idle', 'idle_input'), ('_request', 'request'),
                       ('_initial_poll', 'initial_authored_poll'), ('_sleep_call', 'native_sleep_call'),
                       ('_sleep_return', 'native_sleep_return'), ('_reply', 'start_reply'),
                       ('_invalidated', 'invalidating_native_write'), ('_observed_total', 'observed_absolute_writes')):
        setattr(owner, field, deepcopy(state[key]))
    owner._parents = owner._request['predecessor_history_sha256']
    owner._frame_hash = owner._request['frame_sha256']
    return owner, diagnostic


def test_completed_receipts_validate_without_reading_live_hardware(tone):
    owner, _ = tone
    before = deepcopy(vars(owner))
    owner.validate_retained_reply()
    assert vars(owner) == before
    with pytest.raises(Trap, match='spent'):
        owner.read_override(0x5800041C, 2, pc=0x08188112)
    assert vars(owner) == before


@pytest.mark.parametrize('kind', ['missing-idle', 'missing-return', 'request-source', 'request-pc',
    'reply-value', 'reply-ordinal', 'reply-iteration', 'parents', 'frame', 'call-frame',
    'return-frame', 'cursor', 'request-ordinal', 'backwards-time', 'short-sleep',
    'reply-before-return', 'kernel-reply', 'return-registers', 'call-registers', 'disabled'])
def test_spent_receipt_corruption_does_not_become_a_new_input(tone, kind):
    owner, _ = tone
    if kind == 'missing-idle': owner._idle = None
    elif kind == 'missing-return': owner._sleep_return = None
    elif kind == 'request-source': owner._request['source'] = 'reconstructed'
    elif kind == 'request-pc': owner._request['pc'] += 2
    elif kind == 'reply-value': owner._reply['value'] = 1
    elif kind == 'reply-ordinal': owner._reply['request_write_ordinal'] += 1
    elif kind == 'reply-iteration': owner._reply['iteration'] = True
    elif kind == 'parents': owner._parents = '0' * 64
    elif kind == 'frame': owner._frame_hash = '0' * 64
    elif kind == 'call-frame': owner._sleep_call['frame_sha256'] = '0' * 64
    elif kind == 'return-frame': owner._sleep_return['frame_sha256'] = '0' * 64
    elif kind == 'cursor': owner._observed_total = owner._request['write_ordinal'] - 1
    elif kind == 'request-ordinal': owner._request['write_ordinal'] += 1
    elif kind == 'backwards-time': owner._initial_poll['device_tick'] = 0
    elif kind == 'short-sleep': owner._sleep_return['kernel_clock'] = owner._sleep_call['kernel_clock'] + 1
    elif kind == 'reply-before-return': owner._reply['device_tick'] = owner._sleep_return['device_tick']
    elif kind == 'kernel-reply': owner._reply['kernel_clock'] += 1
    elif kind == 'return-registers': owner._sleep_return['registers'][13] += 4
    elif kind == 'call-registers': owner._sleep_call['registers'][0] = 0
    elif kind == 'disabled': owner.enabled = False
    before = deepcopy(vars(owner))
    with pytest.raises(Trap): owner.validate_retained_reply()
    assert vars(owner) == before


@pytest.mark.parametrize('pending', [False, True])
def test_source_factory_checks_live_parents_only_while_reply_is_pending(tone, monkeypatch, pending):
    owner, diagnostic = tone
    if pending: owner._reply = None
    def live_check(**kwargs):
        raise Trap('live pending parent check')
    owner._predecessors = live_check
    owner._history = live_check
    machine = SimpleNamespace(virtual_wt_stop_service=object(), virtual_keytone_start=owner,
        analog_queued_zero_request=None)
    names = ('dsp_second_upsample_fir_copy', 'afe_med_configuration_cycle',
             'opaque_afe_audio_operation_reassert', 'vbi_second_audio_notification')
    for name in names:
        value = deepcopy(diagnostic[name])
        setattr(machine, name, SimpleNamespace(snapshot=lambda value=value: deepcopy(value)))
    monkeypatch.setattr('ot208.receive_pending_audio_off.source_snapshot', lambda service: {'retained': True})
    if pending:
        with pytest.raises(Trap, match='live pending'): source_snapshot(machine)
    else:
        result = source_snapshot(machine)
        assert result['med']['shared_configuration_word'] == 0x93C
        assert result['keytone_start']['start_reply'] == owner._reply
        assert result['keytone_start']['issued_test_inputs'] == 2
