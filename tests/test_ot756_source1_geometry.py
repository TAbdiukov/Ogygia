"""The allocation-light scalar path preserves custom geometry callbacks."""
from types import SimpleNamespace

import pytest

from ot756 import source1_geometry as geometry
from ot756.frame_clock import Source1PeriodicClock, HANDLER_SP
from phoneemu.errors import Trap


def test_custom_fields_still_reaches_the_original_clock_validator(monkeypatch):
    clock = Source1PeriodicClock(SimpleNamespace(context=lambda: {}))
    row = {'sp': HANDLER_SP-0x18}
    calls = []

    def custom(record):
        calls.append(record)
        return {'irq_depth': 1}  # Explicit depth1 is invalid in nested grammar.

    monkeypatch.setattr(geometry, 'fields', custom)
    with pytest.raises(Trap, match='nested source1 frame'):
        geometry.frame_sp(clock, HANDLER_SP-0x18, row)
    assert calls == [row]


def test_every_call_passes_current_owner_to_a_custom_clock_method(monkeypatch):
    clock = Source1PeriodicClock(SimpleNamespace(context=lambda: {}))
    calls = []

    def observe(self, canonical, owner=None):
        assert self is clock
        calls.append((canonical, owner))
        return len(calls)

    monkeypatch.setattr(Source1PeriodicClock, '_frame_sp', observe)
    canonical = HANDLER_SP-0x18
    assert geometry.frame_sp(clock, canonical, {'sp': canonical}) == 1
    assert geometry.frame_sp(clock, canonical, {'sp': canonical-0x34, 'irq_depth': 2}) == 2
    assert geometry.frame_sp(clock, canonical) == 3
    assert calls == [(canonical, {'sp': HANDLER_SP}),
                     (canonical, {'sp': HANDLER_SP-0x34, 'irq_depth': 2}),
                     (canonical, None)]
