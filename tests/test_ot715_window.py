"""Host-only OT controls: no firmware execution or manufactured phone UI."""
from hashlib import sha256
from types import SimpleNamespace

from PIL import Image
import pytest

from ot715.display import OT715Window as CompatibilityWindow
from ot715.input import KEY_CONTACTS, Keypad
from ot715.window import OT715Window


def frame_display(size=(100, 150)):
    image = Image.new('RGB', size)
    # Asymmetric pixels expose crop, interpolation and orientation mistakes.
    image.putdata([(x % 256, y % 256, (x + y) % 256)
                   for y in range(size[1]) for x in range(size[0])])
    frame = SimpleNamespace(image=image, digest=sha256(image.tobytes()).hexdigest())
    return SimpleNamespace(frames={'main': frame})


@pytest.fixture
def window(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    ui = OT715Window(frame_display(), Keypad(), scale=2,
                     sim=SimpleNamespace(inserted=False, operator_name='NTS'))
    ui.pg.event.clear()
    yield ui
    ui.close()


def post(ui, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, **fields))
    assert ui.pump()


def key_rect(ui, key):
    return next(rect for rect, name, _ in ui.buttons if name == key)


def test_display_compatibility_import_is_dedicated_ot_window():
    assert CompatibilityWindow is OT715Window


@pytest.mark.parametrize('size', [(380, 440), (640, 480), (800, 600), (1280, 720)])
@pytest.mark.parametrize('native', [(100, 150), (160, 104)])
def test_small_and_large_layouts_keep_controls_and_integer_lcd_visible(window, size, native):
    window.display = frame_display(native)
    window.resize(size)
    window.set_scale('auto')
    window.present()
    bounds = window.screen.get_rect()
    assert bounds.size == size
    assert bounds.contains(window.lcd_rect)
    controls = [rect for rect, _, _ in window.buttons] + list(window.toolbar.values())
    for index, rect in enumerate(controls):
        assert bounds.contains(rect) and rect.height >= 24
        assert not rect.colliderect(window.lcd_rect)
        assert all(not rect.colliderect(other) for other in controls[index + 1:])
    assert window.lcd_rect.size == tuple(n * window.scale for n in native)
    rgb = window.display.frames['main'].image
    expected = rgb.resize(window.lcd_rect.size, Image.Resampling.NEAREST).tobytes()
    assert window.pg.image.tobytes(window.screen.subsurface(window.lcd_rect), 'RGB') == expected


@pytest.mark.parametrize('key', ['0', '1', '*', '#', 'up', 'down', 'left', 'right', 'select', 'back'])
def test_clickable_phone_keys_use_original_contacts_and_release_outside(window, key):
    pg = window.pg
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, key).center)
    assert window.keypad.pressed == set(KEY_CONTACTS[key])
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-20, -20))
    assert not window.keypad.pressed


def test_keyboard_and_mouse_keep_independent_ownership_of_select(window):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_RETURN, unicode='\r')
    post(window, pg.KEYDOWN, key=pg.K_KP_ENTER, unicode='\r')
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, 'select').center)
    assert window.keypad.transitions == 1
    post(window, pg.KEYUP, key=pg.K_RETURN)
    post(window, pg.KEYUP, key=pg.K_KP_ENTER)
    assert window.keypad.held_keys == {'select'}
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1))
    assert not window.keypad.held_keys and window.keypad.transitions == 2


def test_escape_and_backspace_share_the_confirmed_back_contact(window):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_ESCAPE, unicode='')
    post(window, pg.KEYDOWN, key=pg.K_BACKSPACE, unicode='')
    assert window.keypad.pressed == {(2, 4)}
    post(window, pg.KEYUP, key=pg.K_ESCAPE)
    assert window.keypad.pressed == {(2, 4)}
    post(window, pg.KEYUP, key=pg.K_BACKSPACE)
    assert not window.keypad.pressed


def test_mouse_drag_off_and_window_leave_release_only_mouse_owner(window):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_UP, unicode='')
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, 'select').center)
    post(window, pg.MOUSEMOTION, pos=key_rect(window, '1').center)
    assert window.keypad.held_keys == {'up'}
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1))
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, '2').center)
    post(window, pg.WINDOWLEAVE)
    assert window.keypad.held_keys == {'up'}


def test_focus_loss_releases_window_keys_and_ignores_os_repeats(window):
    pg = window.pg
    window.keypad.press('3')  # Another host source owns this unrelated key.
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1')
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, 'select').center)
    post(window, pg.WINDOWFOCUSLOST)
    assert window.keypad.held_keys == {'3'}
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1', repeat=True)
    post(window, pg.KEYDOWN, key=pg.K_F9, unicode='', repeat=True)
    assert window.keypad.held_keys == {'3'} and window.take_action() is None
    post(window, pg.KEYUP, key=pg.K_1)
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1')
    assert window.keypad.held_keys == {'1', '3'}
    window.close()
    assert window.keypad.held_keys == {'3'}


@pytest.mark.parametrize('inserted', [False, True])
def test_sim_button_requests_restart_once_and_preserves_card_until_host_handles_it(window, inserted):
    window.sim.inserted = inserted
    pg, pos = window.pg, window.toolbar['sim'].center
    for _ in range(2):
        post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() == ('eject_sim_requested' if inserted else 'insert_sim_requested')
    assert window.sim.inserted == inserted and not window.keypad.pressed
    old_keypad = window.keypad
    replacement = Keypad()
    window.rebind(SimpleNamespace(frames={}), replacement,
                  sim=SimpleNamespace(inserted=not inserted, operator_name='NTS'))
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() is None
    post(window, pg.MOUSEBUTTONUP, button=1, pos=pos)
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() == ('insert_sim_requested' if inserted else 'eject_sim_requested')
    assert not old_keypad.pressed and not replacement.pressed


def test_reset_and_disabled_sim_are_host_actions_without_phone_keys(window):
    pg = window.pg
    window.sim = None
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.toolbar['sim'].center)
    assert window.take_action() is None
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(0, 0))
    post(window, pg.KEYDOWN, key=pg.K_F9, unicode='')
    assert window.take_action() is None
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.toolbar['reset'].center)
    assert window.take_action() == 'reset_requested'
    assert not window.keypad.pressed


def test_rebind_releases_old_phone_and_retains_zoom_size_notice_independence(window):
    pg = window.pg
    window.set_scale('auto')
    window.resize((640, 480))
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1')
    old = window.keypad
    window.set_notice('Cannot save phone storage')
    window.set_status('Phone is running')
    assert window.notice == 'Cannot save phone storage'
    window.present()
    replacement = Keypad()
    window.rebind(SimpleNamespace(frames={}), replacement, sim=window.sim)
    assert not old.pressed and not replacement.pressed
    assert window.screen.get_size() == (640, 480) and window.scale_mode == 'auto'
    assert not window.notice and not window.display.frames
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1', repeat=True)
    assert not replacement.pressed
    post(window, pg.KEYUP, key=pg.K_1)
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1')
    assert replacement.held_keys == {'1'}


def test_zoom_preserves_queued_keyup_and_original_pixel_capture(window):
    pg = window.pg
    source = window.display.frames['main'].image.tobytes()
    post(window, pg.KEYDOWN, key=pg.K_2, unicode='2')
    pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_2))
    window.set_scale(3)
    assert window.pump() and not window.keypad.pressed
    window.present()
    assert window.display.frames['main'].image.tobytes() == source
    pg.event.post(pg.event.Event(pg.VIDEORESIZE, size=(640, 480), w=640, h=480))
    assert window.pump() and window.screen.get_size() == (640, 480)
    assert window.lcd_rect.height <= window.controls_rect.height


def test_quit_releases_keys_and_stops_processing_later_events(window):
    pg = window.pg
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, '1').center)
    pg.event.post(pg.event.Event(pg.QUIT))
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_2, unicode='2'))
    assert not window.pump() and not window.keypad.pressed
    assert not window.pump()


def test_resize_failure_closes_host_display_and_releases_owned_keys(window, monkeypatch):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1')
    def fail(*args, **kwargs):
        raise pg.error('video mode unavailable')
    monkeypatch.setattr(pg.display, 'set_mode', fail)
    with pytest.raises(OSError, match='OT715 display resize failed: video mode unavailable'):
        window.resize((900, 700))
    assert window.closed and not window.keypad.pressed and not pg.display.get_init()


def test_host_status_and_expose_repaint_without_new_guest_frame(window, monkeypatch):
    flips = []
    monkeypatch.setattr(window.pg.display, 'flip', lambda: flips.append(True))
    window.present()
    assert flips == []
    window.set_status('Phone menu is ready')
    window.present()
    assert len(flips) == 1
    post(window, window.pg.WINDOWEXPOSED)
    window.present()
    assert len(flips) == 2


def test_first_firmware_frame_updates_only_automatic_startup_status(window):
    display = SimpleNamespace(frames={})
    window.rebind(display, Keypad(), sim=window.sim)
    assert window.status.startswith('Starting phone')
    display.frames.update(frame_display().frames)
    window.present()
    assert window.status == 'Running original firmware'
    window.rebind(SimpleNamespace(frames={}), Keypad(), sim=window.sim)
    window.set_status('Emulation stopped')
    window.display.frames.update(frame_display().frames)
    window.present()
    assert window.status == 'Emulation stopped'
