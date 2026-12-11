"""Host work area fitting and placement without a real desktop."""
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


@pytest.mark.parametrize('area,insets,bounds,position', [
    ((0, 0, 1280, 680), (8, 31, 8, 8), (1264, 641), (268, 43)),
    ((-1280, -100, 1280, 655), (8, 31, 8, 8), (1264, 616), (-1012, -69)),
    ((0, 0, 1280, 694), (16, 62, 16, 16), (1248, 616), (268, 62)),
])
def test_measured_frame_fits_and_centers_the_whole_window_in_one_coordinate_space(
        area, insets, bounds, position):
    pg, window = fake_pg(size=(744, 616))
    assert placement.client_bounds(area, insets) == bounds
    placement.center_initial_window(pg, area, insets)
    assert window.position == position
    x, y = window.position
    left, top, right, bottom = insets
    assert area[0] <= x-left and x+window.size[0]+right <= area[0]+area[2]
    assert area[1] <= y-top and y+window.size[1]+bottom <= area[1]+area[3]


def test_actual_frame_is_used_only_with_verified_native_work_area(monkeypatch):
    pg, _ = fake_pg()
    area = (0, 0, 1280, 680)
    monkeypatch.setattr(placement.sys, 'platform', 'win32')
    monkeypatch.setattr(placement, '_windows_work_area', lambda: area)
    monkeypatch.setattr(placement, '_windows_frame_insets', lambda pg: (8, 31, 8, 8))
    assert placement.window_frame_insets(pg, area) == (8, 31, 8, 8)
    # Full desktop fallback must still reserve room for unknown dock/taskbars.
    assert placement.window_frame_insets(pg, (0, 0, 1280, 720)) is None
    pg.display.get_driver = lambda: 'dummy'
    assert placement.window_frame_insets(pg, area) is None


def test_failed_native_frame_query_keeps_the_existing_fallback(monkeypatch):
    pg, _ = fake_pg()
    area = (0, 0, 1280, 680)
    monkeypatch.setattr(placement.sys, 'platform', 'win32')
    monkeypatch.setattr(placement, '_windows_work_area', lambda: area)
    monkeypatch.setattr(placement, '_windows_frame_insets', lambda pg: (_ for _ in ()).throw(
        OSError('window and SDL coordinates differ')))
    assert placement.window_frame_insets(pg, area) is None
    assert placement.client_bounds(area) == (1216, 568)


@pytest.mark.parametrize('surface_size', [(744, 616), (1488, 1232)])
def test_native_rectangles_must_match_sdl_client_coordinate_units(monkeypatch, surface_size):
    import ctypes

    class Call:
        def __init__(self, callback):self.callback = callback
        def __call__(self, *args):return self.callback(*args)

    def rectangle(handle, pointer, values):
        assert handle == 42
        rect = pointer._obj
        rect.left, rect.top, rect.right, rect.bottom = values
        return True

    def origin(handle, pointer):
        assert handle == 42
        pointer._obj.x, pointer._obj.y = 108, 231
        return True

    user32 = SimpleNamespace(
        GetWindowRect=Call(lambda handle, p: rectangle(handle, p, (100, 200, 860, 855))),
        GetClientRect=Call(lambda handle, p: rectangle(handle, p, (0, 0, 744, 616))),
        ClientToScreen=Call(origin))
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(user32=user32), raising=False)
    pg, _ = fake_pg()
    pg.display.get_wm_info = lambda: {'window': 42}
    pg.display.get_surface = lambda: SimpleNamespace(get_size=lambda: surface_size)
    if surface_size == (744, 616):
        assert placement._windows_frame_insets(pg) == (8, 31, 8, 8)
    else:
        with pytest.raises(OSError, match='coordinates differ'):
            placement._windows_frame_insets(pg)


@pytest.mark.parametrize('work_height,scale', [(655, 3), (654, 2), (680, 3)])
def test_auto_uses_the_largest_fitting_ot756_scale_at_the_decoration_boundary(
        monkeypatch, work_height, scale):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    from phoneemu.window import SharedPhoneWindow
    from ot756.window import OT756_WINDOW
    from test_phone_window import fixture_display
    display = fixture_display((128, 160))
    display.config.update(scale='auto', startup_logo=False)
    monkeypatch.setattr(placement, 'startup_work_area', lambda pg: (0, 0, 1280, work_height))
    monkeypatch.setattr(placement, 'window_frame_insets', lambda pg, area: (8, 31, 8, 8))
    ui = SharedPhoneWindow(display, spec=OT756_WINDOW)
    try:
        assert ui.scale == scale
        assert ui.available_bounds == (1264, work_height-39)
        assert all(a <= b for a, b in zip(ui.layout_size(scale), ui.available_bounds))
        assert any(a > b for a, b in zip(ui.layout_size(scale+1), ui.available_bounds))
        assert ui.screen.get_rect().contains(ui.footer_rect)
        assert all(ui.screen.get_rect().contains(rect) for rect, _, _ in ui.buttons)
    finally:
        ui.close()


def test_measured_auto_capacity_does_not_change_an_explicit_manual_scale(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    from phoneemu.window import SharedPhoneWindow
    from ot756.window import OT756_WINDOW
    from test_phone_window import fixture_display
    display = fixture_display((128, 160))
    display.config.update(scale=2, startup_logo=False)
    monkeypatch.setattr(placement, 'startup_work_area', lambda pg: (0, 0, 1280, 680))
    monkeypatch.setattr(placement, 'window_frame_insets', lambda pg, area: (8, 31, 8, 8))
    ui = SharedPhoneWindow(display, spec=OT756_WINDOW)
    try:
        assert ui.scale_mode == display.config['scale'] == ui.scale == 2
        ui.set_option('display.scale', 'auto')
        assert ui.scale == 3
    finally:
        ui.close()


@pytest.mark.parametrize('size,position,expected', [
    ((900, 600), (-920, -400), []),
    ((900, 600), (-300, -200), [(-908, -268)]),
    ((1400, 1100), (-300, -200), [(-1272, -669)]),
])
def test_keep_visible_clamps_only_as_far_as_needed_on_a_secondary_monitor(
        size, position, expected):
    pg, _ = fake_pg(size=size)
    pg.display.get_window_size = lambda: size
    pg.display.get_window_position = lambda: position
    moves = []
    pg.display.set_window_position = moves.append
    snapshot = placement.WindowPlacement((-1280, -700, 1280, 1040), (8, 31, 8, 8), position)

    snapshot.keep_visible(pg)
    assert moves == expected


@pytest.mark.parametrize('driver,movable', [('x11', True), ('wayland', True), ('windows', False)])
def test_current_placement_respects_backends_that_manage_window_position(monkeypatch, driver, movable):
    pg, window = fake_pg(driver=driver)
    window.id = 42
    area = (1920, -100, 1400, 900)
    insets = (6, 25, 6, 6)

    def metrics(pg, window_id):
        assert window_id == 42
        return area, insets, movable

    monkeypatch.setattr(placement, '_sdl_window_metrics', metrics)
    if driver == 'x11':
        pg.display.get_window_position = lambda: (2300, 100)
    snapshot = placement.current_window_placement(pg)
    assert snapshot.work_area == area
    assert snapshot.client_size == (1388, 869)
    assert snapshot.position == ((2300, 100) if driver == 'x11' else None)
    if snapshot.position is None:
        # The fake backend exposes no way to move the window.
        snapshot.keep_visible(pg)


@pytest.mark.parametrize('work_width,expected_scale', [(1400, 5), (980, 4)])
def test_rotation_fits_and_repositions_on_the_current_monitor(monkeypatch, work_width, expected_scale):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    from ot715.window import OT715Window
    from test_ot715_window import frame_display, Keypad

    # The window started on a larger monitor and then was moved near the
    # right edge of a monitor above and to the left of the primary.
    monkeypatch.setattr(placement, 'startup_work_area', lambda pg: (0, 0, 1600, 1060))
    ui = OT715Window(frame_display(), Keypad(), scale=5, host_settings={'rotation': 0})
    try:
        start = (-ui.screen.get_width() - 18, -920)
        area = (-work_width, -960, work_width, 960)
        insets = (8, 31, 8, 8)
        snapshot = placement.WindowPlacement(area, insets, start)
        monkeypatch.setattr(placement, 'current_window_placement', lambda pg: snapshot)
        monkeypatch.setattr(ui.pg.display, 'get_window_position', lambda: start)
        moves = []
        monkeypatch.setattr(ui.pg.display, 'set_window_position', moves.append)

        ui.rotate_image(1)
        assert ui.scale == expected_scale and ui.scale_mode == 5
        width, height = ui.screen.get_size()
        assert width <= snapshot.client_size[0] and height <= snapshot.client_size[1]
        assert moves == [(-width - insets[2], start[1])]
    finally:
        ui.close()
