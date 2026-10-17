"""Host-only checks for bounded Composer validation under host contention."""
import importlib.util
from pathlib import Path

import pytest


@pytest.fixture
def timing_class(monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / 'scripts'
    monkeypatch.syspath_prepend(str(scripts))
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    spec = importlib.util.spec_from_file_location('composer_validation_timing_test',
                                                scripts / 'validate_composer_ui.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ComposerTiming


def test_host_stall_cannot_release_key_or_satisfy_route_dwell(timing_class):
    timing = timing_class(deterministic=True, tick_hz='650/3', max_quanta=20000,
                          wall_seconds=300)
    sent = timing.position(100, 1)
    release = sent + timing.duration(100)
    dwell = sent + timing.duration(1500)
    # Large scheduling pauses change neither guest time nor input decisions.
    for wall in (1, 70, 299):
        assert timing.position(121, wall) < release
        assert timing.position(424, wall) < dwell
    assert timing.position(122, 2) == release
    assert timing.position(425, 2) == dwell


def test_guest_work_and_host_watchdog_are_independent_failure_bounds(timing_class):
    timing = timing_class(deterministic=True, tick_hz='650/3', max_quanta=20000,
                          wall_seconds=1800)
    assert timing.exhausted(19999, 1799) is None
    # Work is finite even if no timer callback or native readiness ever arrives.
    assert timing.exhausted(20000, 1) == 'guest_work_budget'
    # The liveness bound also handles a child making negligible guest progress.
    assert timing.exhausted(1, 1800) == 'host_watchdog'


def test_default_realtime_pacing_and_wall_budget_are_preserved(timing_class):
    timing = timing_class(deterministic=False, tick_hz='650/3', max_quanta=20000,
                          wall_seconds=75)
    assert timing.position(9999, 0.1) == 0.1
    assert timing.duration(100) == 0.1
    assert timing.duration(1500) == 1.5
    assert timing.exhausted(50000, 74.999) is None
    assert timing.exhausted(1, 75) == 'wall_budget'


def test_virtual_delays_round_up_at_the_configured_exact_tick_rate(timing_class):
    timing = timing_class(deterministic=True, tick_hz='1300/6', max_quanta=20000,
                          wall_seconds=300)
    assert timing.duration(100) == 22
    assert timing.duration(1500) == 325
