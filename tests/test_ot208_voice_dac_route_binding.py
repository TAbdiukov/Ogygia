"""A retained route stays bound to its original tone when new jobs append."""
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.virtual_wt_stop_service import _digest
from phoneemu.errors import Trap


class Source:
    def __init__(self, request):
        self._request = request

    def snapshot(self):
        return {'request': self._request}


def row(request):
    return SimpleNamespace(**{name: Source(request) for name in ('tone', 'program', 'stop', 'off', 'shutdown')})


def phone():
    machine = object.__new__(OT208Machine)
    original, later = row({'native_store': 17}), row({'native_store': 18})
    machine.audio_runtime_epochs = SimpleNamespace(active=later, epochs=[original, later])
    machine.voice_afe_requests = Source({'voice': 1})
    machine.opaque_voice_limiter_bit0 = Source({'limiter': 1})
    machine.opaque_voice_limiter_bit0._source = None
    machine.voice_dac_route_requests = SimpleNamespace(
        _route={'proof': {'tone_request_sha256': _digest(original.tone._request)}})
    return machine, original, later


def test_retained_route_selects_original_tone_after_manager_moves():
    machine, original, later = phone()
    source = machine.voice_dac_route_source_snapshot()
    assert source['tone'] == original.tone.snapshot() != later.tone.snapshot()
    assert set(source) == {'tone', 'program', 'stop', 'off', 'shutdown', 'voice', 'limiter'}


@pytest.mark.parametrize('change', ['missing', 'duplicate'])
def test_missing_or_ambiguous_original_request_never_rebases_to_current(change):
    machine, original, later = phone()
    if change == 'missing':
        machine.audio_runtime_epochs.epochs.remove(original)
    else:
        machine.audio_runtime_epochs.epochs.append(row(dict(original.tone._request)))
    with pytest.raises(Trap, match='unique originally captured'):
        machine.voice_dac_route_source_snapshot()


def test_unissued_route_observes_the_current_native_epoch():
    machine, original, later = phone()
    machine.voice_dac_route_requests._route = None
    assert machine.voice_dac_route_source_snapshot()['tone'] == later.tone.snapshot()


def test_unissued_route_cannot_reconstruct_a_missing_native_epoch():
    machine, original, later = phone()
    machine.voice_dac_route_requests._route = None
    machine.audio_runtime_epochs.active = None
    with pytest.raises(Trap, match='actual native tone'):
        machine.voice_dac_route_source_snapshot()
