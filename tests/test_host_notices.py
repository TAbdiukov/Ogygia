"""Host-only timed feedback, persistent faults and unchanged guest ownership."""
from types import SimpleNamespace

from PIL import Image
import pytest

from phoneemu.window import SharedPhoneWindow


@pytest.fixture(params=['lg-w5200', 'alcatel-ot715'])
def phone(request, tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr('phoneemu.window.monotonic', lambda: clock.now)
    if request.param == 'lg-w5200':
        from w5200.display import Display, PygameUI
        display = Display({'scale': 1, 'dump_frames': False, 'startup_logo': False}, tmp_path)
        display.capture(lambda address, size: bytes(size))
        window = PygameUI(display)
    else:
        from ot715.input import Keypad
        from ot715.window import OT715Window
        frame = SimpleNamespace(image=Image.new('L', (100, 150), 255), digest='same-frame')
        window = OT715Window(SimpleNamespace(frames={'main': frame}), Keypad(), scale=1)
    window.pg.event.clear()
    yield window, clock
    window.close()


@pytest.mark.parametrize('message', ['Saved state slot 1', 'Loaded state slot 2', 'Text input field not found'])
def test_routine_notice_expires_to_preserved_status_even_without_new_frames(phone, monkeypatch, message):
    window, clock = phone
    window.set_status('Original idle status')
    frames = tuple((name, frame.digest, frame.image.tobytes()) for name, frame in window.display.frames.items())
    config = dict(window.display.config)
    window.set_sim_state(True, 'Operator')
    pg = window.pg
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN))
    held = window.poll()[0]
    pressed = dict(window.keymap.pressed)
    flips = []
    monkeypatch.setattr(pg.display, 'flip', lambda: flips.append(clock.now))
    window.set_notice(message)
    assert window._notice_deadline == 107.0
    window.present()
    assert flips == [100.0] and window.notice == message
    clock.now = 106.999
    window.present()
    assert flips == [100.0] and window.notice == message
    clock.now = 107.0
    window.present()
    assert window.notice == '' and window._notice_deadline is None
    assert window.status == 'Original idle status' and flips == [100.0, 107.0]
    window.present()
    assert flips == [100.0, 107.0]  # Only one expiration repaint.
    assert window.keymap.pressed == pressed and not window.host_commands
    assert window.sim_inserted and window.sim_operator_name == 'Operator'
    assert dict(window.display.config) == config
    assert tuple((name, frame.digest, frame.image.tobytes())
                 for name, frame in window.display.frames.items()) == frames
    pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN))
    assert window.poll() == [(held[0], 0, held[2])]


@pytest.mark.parametrize('phone', ['lg-w5200'], indirect=True)
def test_empty_slot_load_expires_and_reveals_phone_status(phone, tmp_path, monkeypatch):
    from phoneemu import savestates
    from w5200.session import RuntimeSession

    window, clock = phone
    machine = SimpleNamespace(firmware=SimpleNamespace(sha256='fixture'))
    adapter = SimpleNamespace(MODEL=window.spec.device_id)
    monkeypatch.setattr(savestates, 'adapter_for', lambda machine: adapter)
    session = RuntimeSession.__new__(RuntimeSession)
    session.machine = machine
    slot_store = session.savestates = savestates.SlotStore(machine, tmp_path)
    window.set_savestates(slot_store)
    window.set_status('Original idle status')

    assert not session.state_action('load_state_requested', window)
    assert session.machine is slot_store.machine is machine
    assert 'slot1.ppst' in window.notice
    assert window._notice_deadline == 107.0
    clock.now = 106.999
    window.present()
    assert 'slot1.ppst' in window.notice
    clock.now = 107.0
    window.present()
    assert window.notice == '' and window.status == 'Original idle status'


def test_same_notice_restarts_its_interval_and_newest_notice_replaces_old_deadline(phone, monkeypatch):
    window, clock = phone
    flips = []
    monkeypatch.setattr(window.pg.display, 'flip', lambda: flips.append(clock.now))
    window.set_notice('Saved state slot 1')
    window.present()
    clock.now = 106.0
    window.set_notice('Saved state slot 1')
    assert window._notice_deadline == 113.0
    window.present()
    assert flips == [100.0]  # Same text does not redraw merely to reset time.
    clock.now = 108.0
    window.present()
    assert window.notice == 'Saved state slot 1'
    window.set_notice('Selected state slot 2')
    assert window._notice_deadline == 115.0
    clock.now = 113.0
    window.present()
    assert window.notice == 'Selected state slot 2'
    clock.now = 115.0
    window.present()
    assert not window.notice


def test_expiration_shows_latest_white_status_and_explicit_clear_cancels_deadline(phone):
    window, clock = phone
    window.set_status('Earlier status')
    window.set_notice('Temporary info')
    window.set_status('Latest status')
    clock.now = 107.0
    window.present()
    assert window.status == 'Latest status' and not window.notice
    window.set_notice('Another info')
    window.set_notice('')
    assert not window.notice and window._notice_deadline is None
    clock.now = 10_000.0
    window.present()
    assert window.status == 'Latest status'


def test_persistent_failure_does_not_expire_until_replaced_or_cleared(phone):
    window, clock = phone
    window.set_status('Emulation stopped')
    window.set_notice('Unsupported guest peripheral', timeout=None)
    assert window._notice_deadline is None
    clock.now = 10_000.0
    window.present()
    assert window.notice == 'Unsupported guest peripheral' and window.status == 'Emulation stopped'
    window.set_notice('Loaded state slot 1')
    assert window._notice_deadline == 10_007.0
    clock.now = 10_007.0
    window.present()
    assert not window.notice and window.status == 'Emulation stopped'


@pytest.mark.parametrize('operation', ['browser', 'firmware'])
def test_actionable_host_errors_use_persistent_notices(phone, monkeypatch, operation):
    window, clock = phone
    if operation == 'browser':
        monkeypatch.setattr('phoneemu.host_actions.open_help_link', lambda action: False)
        window._activate_host_action(next(iter(window.help_links)))
        expected = 'Cannot open the browser'
    else:
        def fail():
            raise OSError('dialog unavailable')
        monkeypatch.setattr('phoneemu.host_actions.choose_firmware', fail)
        window._activate_host_action('open_firmware')
        expected = 'Cannot open firmware'
    assert expected in window.notice and window._notice_deadline is None
    clock.now = 10_000.0
    window.present()
    assert expected in window.notice and not window.closed


def test_rebind_resets_old_notice_deadline_and_close_cancels_timer(phone):
    window, clock = phone
    window.set_notice('Old notice')
    window.set_status('Old manual status')
    clock.now = 102.0
    SharedPhoneWindow.rebind_display(window, window.display, {})
    assert not window.notice and window._notice_deadline is None
    assert window.status == 'Running original firmware'
    window.set_notice('Current notice')
    window.close()
    assert window._notice_deadline is None
    clock.now = 10_000.0
    window.present()  # Closed/disposed windows never redraw.


@pytest.mark.parametrize('timeout', [0, -1, True, '7', float('inf'), float('nan')])
def test_invalid_notice_timeout_does_not_replace_existing_message(phone, timeout):
    window, clock = phone
    window.set_notice('Original message')
    with pytest.raises(ValueError, match='positive finite'):
        window.set_notice('Invalid replacement', timeout=timeout)
    assert window.notice == 'Original message' and window._notice_deadline == 107.0


def test_explicit_duration_and_clock_regression_do_not_expire_early(phone):
    window, clock = phone
    window.set_notice('Info', timeout=5)
    clock.now = 99.0
    window.present()
    assert window.notice == 'Info'
    clock.now = 105.0
    window.present()
    assert not window.notice


def test_status_area_is_visible_and_outside_lcd_for_both_phone_layouts(phone):
    window, clock = phone
    for scale in (1, 2, 4):
        window.set_option('display.scale', scale, notify=False)
        window.present()
        bounds = window.screen.get_rect()
        assert bounds.contains(window.status_rect)
        assert window.main_rect.bottom < window.status_rect.top
        if window.secondary_rect:
            assert window.secondary_rect.bottom < window.status_rect.top
        window.set_notice('Saved state slot 1')
        window.present()
        crop = window.screen.subsurface(window.status_rect)
        assert len(set(zip(*(iter(window.pg.image.tobytes(crop, 'RGB')),)*3))) > 1
        clock.now += 7.0
        window.present()
        assert not window.notice
        crop = window.screen.subsurface(window.status_rect)
        assert len(set(zip(*(iter(window.pg.image.tobytes(crop, 'RGB')),)*3))) > 1


def test_automatic_shared_status_waits_for_main_frame_and_manual_status_is_retained(monkeypatch):
    from test_phone_window import FixtureKeys, fixture_display, validate_scale
    from phoneemu.window import PhoneWindowSpec
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    display = fixture_display()
    frames, display.frames = display.frames, {}
    spec = PhoneWindowSpec('Fixture', FixtureKeys, (('accept',),), {}, validate_scale)
    window = SharedPhoneWindow(display, spec=spec)
    try:
        assert window.status == 'Waiting for original firmware display'
        display.frames.update(frames)
        window.present()
        assert window.status == 'Running original firmware'
        window.set_status('Emulation stopped')
        window.present()
        assert window.status == 'Emulation stopped'
    finally:
        window.close()
