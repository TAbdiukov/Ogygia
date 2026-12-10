"""Headless SDL tests for host presentation and physical contact ownership."""
import pytest

from ot208.window import OT208Window


@pytest.fixture
def window(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    edges = []
    ui = OT208Window(scale=2, on_contact=lambda contact, pressed: edges.append((contact, pressed)))
    ui.edges = edges
    ui.pg.event.clear()
    yield ui
    ui.close()


def post(ui, event_type, **fields):
    ui.pg.event.post(ui.pg.event.Event(event_type, **fields))
    return ui.poll()


def button(ui, contact):
    return next(rect for rect, candidate, _ in ui.buttons if candidate == contact)


def test_display_projects_exact_rgb_pixels_with_integer_nearest_neighbor_scale(window):
    assert window.pg.display.get_caption()[0] == 'Ogygia - Alcatel OT-208'
    raw = bytes((255, 0, 0, 0, 255, 0, 0, 0, 255, 123, 45, 67))
    window.displayRGBframe(raw, 2, 2)
    native = window.pg.image.frombytes(raw, (2, 2), 'RGB')
    expected = window.pg.transform.scale(native, (4, 4))
    assert window.pg.image.tobytes(window.screen.subsurface(window.panel_rect), 'RGB') == window.pg.image.tobytes(expected, 'RGB')
    assert window.frame_bytes == raw and window.frame_count == 1
    assert all(not rect.colliderect(window.panel_rect) for rect, _, _ in window.buttons)
    assert not window.status_rect.colliderect(window.panel_rect)


def test_initial_window_reduces_integer_scale_to_fit_keypad_and_status(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    import ot208.window as window_module
    monkeypatch.setattr(window_module, 'startup_work_area', lambda pg: (0, 0, 700, 800))
    ui = OT208Window(scale=4, on_contact=lambda *args: None)
    try:
        assert ui.scale == 3
        assert ui.screen.get_width() <= 700 - 64
        assert ui.screen.get_height() <= 800 - 112
        assert all(ui.screen.get_rect().contains(rect) for rect, _, _ in ui.buttons)
        assert ui.screen.get_rect().contains(ui.status_rect)
    finally:
        ui.close()


def test_native_window_close_event_releases_contacts(window):
    post(window, window.pg.KEYDOWN, scancode=window.pg.KSCAN_RETURN)
    assert post(window, window.pg.WINDOWCLOSE) is False
    assert window.closed and window.edges == [(18, True), (18, False)]


def test_physical_scancode_wins_over_printed_key_unicode_and_repeat(window):
    pg = window.pg
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_RETURN, key=pg.K_a, unicode='x')
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_RETURN, key=pg.K_a, unicode='x', repeat=True)
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_RETURN, key=pg.K_a)
    assert window.edges == [(18, True)]
    post(window, pg.KEYUP, scancode=pg.KSCAN_RETURN, key=pg.K_z)
    assert window.edges == [(18, True), (18, False)]
    post(window, pg.KEYDOWN, key=pg.K_RETURN, unicode='\r')
    assert window.edges == [(18, True), (18, False)]


@pytest.mark.parametrize('scan_name,contact', [
    ('KSCAN_F1', 7), ('KSCAN_F2', 21), ('KSCAN_LEFT', 16),
    ('KSCAN_RIGHT', 3), ('KSCAN_ESCAPE', 17),
    ('KSCAN_1', 11), ('KSCAN_2', 4), ('KSCAN_3', 25),
    ('KSCAN_4', 10), ('KSCAN_5', 1), ('KSCAN_6', 22),
    ('KSCAN_7', 9), ('KSCAN_8', 2), ('KSCAN_9', 23), ('KSCAN_0', 0),
])
def test_evidence_backed_bindings_emit_press_and_release(window, scan_name, contact):
    pg = window.pg
    scan = getattr(pg, scan_name)
    post(window, pg.KEYDOWN, scancode=scan, key=0)
    post(window, pg.KEYUP, scancode=scan, key=0)
    assert window.edges == [(contact, True), (contact, False)]


def test_return_and_keypad_enter_are_independent_owners(window):
    pg = window.pg
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_RETURN)
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_KP_ENTER)
    post(window, pg.KEYUP, scancode=pg.KSCAN_RETURN)
    assert window.edges == [(18, True)]
    post(window, pg.KEYUP, scancode=pg.KSCAN_KP_ENTER)
    assert window.edges == [(18, True), (18, False)]


def test_keyboard_and_mouse_ownership_merge_and_release_outside_button(window):
    pg = window.pg
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_RETURN)
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=button(window, 18).center)
    post(window, pg.KEYUP, scancode=pg.KSCAN_RETURN)
    assert window.edges == [(18, True)]
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-100, -100))
    assert window.edges == [(18, True), (18, False)]


@pytest.mark.parametrize('event_kind', ['window', 'legacy'])
def test_focus_loss_releases_all_owners_and_ignores_late_key_mouse_releases(window, event_kind):
    pg = window.pg
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_RETURN)
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=button(window, 7).center)
    if event_kind == 'window':
        post(window, pg.WINDOWFOCUSLOST)
    else:
        post(window, pg.ACTIVEEVENT, gain=0, state=2)
    assert sorted(window.edges[2:]) == [(7, False), (18, False)]
    assert not window._owners and not window._key_contacts and not window._mouse_contacts
    before = list(window.edges)
    post(window, pg.KEYUP, scancode=pg.KSCAN_RETURN)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(0, 0))
    assert window.edges == before


def test_only_backed_labels_are_visible_and_star_is_mouse_only(window):
    pg = window.pg
    labels = {label for _, _, label in window.buttons}
    assert not labels & {'Up', 'Down', '#', 'Power'}
    assert 15 not in window.scancode_contacts.values()
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=button(window, 15).center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(0, 0))
    assert window.edges == [(15, True), (15, False)]
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_UP)
    post(window, pg.KEYUP, scancode=pg.KSCAN_UP)
    assert window.edges == [(15, True), (15, False)]


def test_quit_releases_keys_and_close_is_idempotent(window):
    pg = window.pg
    post(window, pg.KEYDOWN, scancode=pg.KSCAN_F1)
    assert not post(window, pg.QUIT)
    assert window.edges == [(7, True), (7, False)]
    assert window.closed and not window.poll()
    window.close()
    assert window.edges == [(7, True), (7, False)]


@pytest.mark.parametrize('raw,width,height', [
    (b'', 0, 1), (b'\x00\x00\x00', True, 1),
    (b'\x00', 1, 1), (b'\x00' * 4, 1, 1), (3, 1, 1),
])
def test_invalid_rgb_frame_is_rejected_without_claiming_frame(window, raw, width, height):
    with pytest.raises(ValueError):
        window.displayRGBframe(raw, width, height)
    assert window.frame_count == 0


@pytest.mark.parametrize('options', [{'scale': 0}, {'scale': True}, {'scale': 13}, {'on_contact': None}])
def test_invalid_constructor_does_not_initialize_display(options):
    selected = {'on_contact': lambda contact, pressed: None, **options}
    with pytest.raises(ValueError):
        OT208Window(**selected)
