"""The limiter keeps its sealed stop when the current audio alias advances."""
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.virtual_wt_stop_service import _digest
from phoneemu.errors import Trap


def stop(serial):
    request = dict(cycle_serial=serial, source='detached synthetic binding fixture')
    return SimpleNamespace(_request=request, snapshot=lambda: dict(request=request, serial=serial))


def test_completed_owner_resolves_its_captured_row_after_the_active_alias_changes():
    first, latest = stop(12), stop(13)
    phone = SimpleNamespace(opaque_voice_limiter_bit0=SimpleNamespace(
        _source=dict(stop_request_sha256=_digest(first._request))),
        virtual_wt_stop_cycle=latest,
        audio_runtime_epochs=SimpleNamespace(epochs=[SimpleNamespace(stop=s) for s in (first, latest)]))
    assert OT208Machine.voice_limiter_stop_snapshot(phone) == first.snapshot()
    assert phone.virtual_wt_stop_cycle is latest


@pytest.mark.parametrize('count', [0, 2])
def test_missing_or_duplicated_original_request_never_falls_back_to_the_active_alias(count):
    original, latest = stop(12), stop(13)
    phone = SimpleNamespace(opaque_voice_limiter_bit0=SimpleNamespace(
        _source=dict(stop_request_sha256=_digest(original._request))),
        virtual_wt_stop_cycle=latest,
        audio_runtime_epochs=SimpleNamespace(epochs=[SimpleNamespace(stop=original)] * count))
    with pytest.raises(Trap, match='unique captured native stop history'):
        OT208Machine.voice_limiter_stop_snapshot(phone)


def test_only_an_unissued_owner_uses_the_current_native_stop():
    current = stop(12)
    phone = SimpleNamespace(opaque_voice_limiter_bit0=SimpleNamespace(_source=None),
                            virtual_wt_stop_cycle=current)
    assert OT208Machine.voice_limiter_stop_snapshot(phone) == current.snapshot()
    phone.virtual_wt_stop_cycle = None
    assert OT208Machine.voice_limiter_stop_snapshot(phone) == {}
