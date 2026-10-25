"""Initial host work area fitting and centering without a real desktop."""
from types import SimpleNamespace

import pytest

from phoneemu import window_placement as placement


def fake_pg(*, desktop=(1920, 1080), driver='windows', size=(900, 700)):
    window = SimpleNamespace(size=size, position=None)
    pg = SimpleNamespace(display=SimpleNamespace(get_driver=lambda: driver,
        get_desktop_sizes=lambda: [desktop]),
        Window=SimpleNamespace(from_display_module=lambda: window), error=RuntimeError)
    return pg, window


def test_windows_uses_selected_monitor_work_area_including_negative_origin(monkeypatch):
    pg, window = fake_pg()
    area = (-1920, 0, 1920, 1040)
    monkeypatch.setattr(placement.sys, 'platform', 'win32')
    monkeypatch.setattr(placement, '_windows_work_area', lambda: area)
    assert placement.startup_work_area(pg) == area
    assert placement.client_bounds(area) == (1856, 928)
    placement.center_initial_window(pg, area)
    assert window.position == (-1410, 170)


@pytest.mark.parametrize('reason', ['other-platform', 'other-driver', 'monitor-failure'])
def test_desktop_fallback_retains_space_for_os_panels_and_decorations(monkeypatch, reason):
    pg, _ = fake_pg(desktop=(1366, 768), driver='dummy' if reason == 'other-driver' else 'windows')
    monkeypatch.setattr(placement.sys, 'platform', 'linux' if reason == 'other-platform' else 'win32')

    def monitor_failure():
        if reason != 'monitor-failure':
            pytest.fail('Native monitor query used for a non-Windows display')
        raise OSError('no monitor')

    monkeypatch.setattr(placement, '_windows_work_area', monitor_failure)
    area = placement.startup_work_area(pg)
    assert area == (0, 0, 1366, 768)
    assert placement.client_bounds(area) == (1302, 656)


def test_too_small_desktop_keeps_title_accessible_and_bounds_positive():
    pg, window = fake_pg(size=(600, 500))
    assert placement.client_bounds((10, 20, 40, 40)) == (1, 1)
    placement.center_initial_window(pg, (10, 20, 400, 300))
    assert window.position == (26, 68)


def test_unavailable_placement_does_not_prevent_headless_driver():
    pg, _ = fake_pg()
    pg.Window.from_display_module = lambda: (_ for _ in ()).throw(pg.error('unsupported'))
    placement.center_initial_window(pg, (0, 0, 1000, 800))
