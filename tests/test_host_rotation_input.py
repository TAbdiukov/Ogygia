"""Screen-relative D-pad intent with original model contact codes/ownership."""
from types import SimpleNamespace

import pytest

from phoneemu.window import PhoneWindowSpec, SharedPhoneWindow


@pytest.fixture(params=['lg-w5200', 'alcatel-ot715'])
def phone(request, tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    if request.param == 'lg-w5200':
        from w5200.display import Display, PygameUI
        window = PygameUI(Display({'scale': 1, 'dump_frames': False,
                                  'startup_logo': False}, tmp_path))
    else:
        from ot715.input import Keypad
        from ot715.window import OT715Window
        window = OT715Window(SimpleNamespace(frames={}), Keypad(), scale=1)
    window.pg.event.clear()
    yield window
    window.close()


def post(window, kind, **fields):
    window.pg.event.post(window.pg.event.Event(kind, **fields))
    return window.poll()


def native_code(window, name):
    return window.keymap.logical_keys[window.spec.direction_keys[
        ('up', 'right', 'down', 'left').index(name)]]


def key_event(window, direction, down):
    pg = window.pg
    return post(window, pg.KEYDOWN if down else pg.KEYUP,
                key=getattr(pg, 'K_' + direction.upper()),
                scancode=getattr(pg, 'KSCAN_' + direction.upper()), unicode='')


@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
@pytest.mark.parametrize('screen_direction', ['up', 'right', 'down', 'left'])
def test_mouse_and_keyboard_deliver_the_same_screen_relative_direction(
        phone, rotation, screen_direction):
    phone.rotate_image(rotation // 90)
    phone.poll()
    clockwise = ('up', 'right', 'down', 'left')
    expected = clockwise[(clockwise.index(screen_direction) - rotation // 90) % 4]
    code = native_code(phone, expected)
    keyboard_down = key_event(phone, screen_direction, True)
    assert len(keyboard_down) == 1 and keyboard_down[0][:2] == (code, 1)
    owner = keyboard_down[0][2]
    logical = phone.spec.direction_keys[clockwise.index(screen_direction)]
    rect, _, label = next(button for button in phone.buttons if button[1] == logical)
    assert label.lower() == screen_direction
    assert post(phone, phone.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center) == [
        (code, 1, 'Virtual:' + logical)]
    assert key_event(phone, screen_direction, False) == [(code, 0, owner)]
    assert post(phone, phone.pg.MOUSEBUTTONUP, button=1, pos=(-1, -1)) == [
        (code, 0, 'Virtual:' + logical)]
    assert not phone.keymap.pressed and phone.mouse_key is None
    assert not phone.host_commands


@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
def test_rotation_releases_both_direction_owners_before_accepting_new_press(phone, rotation):
    phone.rotate_image(rotation // 90)
    phone.poll()
    down = key_event(phone, 'up', True)[0]
    logical = phone.spec.direction_keys[0]
    rect = next(rect for rect, key, _ in phone.buttons if key == logical)
    post(phone, phone.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center)
    phone.rotate_image(1)
    assert phone.poll() == [(down[0], 0, down[2]), (down[0], 0, 'Virtual:' + logical)]
    assert phone.mouse_key is None
    # Original host press is still latched: neither a repeated nor duplicate
    # KEYDOWN may turn the release into a new native contact under rotation.
    assert key_event(phone, 'up', True) == []
    assert post(phone, phone.pg.KEYDOWN, key=phone.pg.K_UP,
                scancode=phone.pg.KSCAN_UP, repeat=True) == []
    assert key_event(phone, 'up', False) == []
    assert post(phone, phone.pg.MOUSEBUTTONUP, button=1, pos=(-1, -1)) == []
    expected = ('up', 'left', 'down', 'right')[((rotation // 90) + 1) % 4]
    new = key_event(phone, 'up', True)[0]
    assert new[0] == native_code(phone, expected)
    assert key_event(phone, 'up', False) == [(new[0], 0, new[2])]


def test_rotation_buttons_draw_mirrored_arrows_and_angles_in_degrees(phone, monkeypatch):
    pg = phone.pg
    rendered = []
    render = phone.small.render

    def record_text(text, *args, **kwargs):
        rendered.append(text)
        return render(text, *args, **kwargs)

    monkeypatch.setattr(phone.small, 'render', record_text)
    phone.set_option('display.rotation_controls', True, notify=False)
    phone.present()
    assert '0°' in rendered
    left, right = (phone.rotation_buttons[name] for name in ('left', 'right'))
    assert left.width == right.width == 42
    assert left.union(right).centerx == phone.rotation_label_rect.centerx == phone.main_rect.centerx
    left_icon, right_icon = (phone.screen.subsurface(pg.Rect(0, 0, 22, 22).move(
        rect.centerx - 11, rect.centery - 11)) for rect in (left, right))
    assert pg.image.tobytes(left_icon, 'RGB') == pg.image.tobytes(
        pg.transform.flip(right_icon, True, False), 'RGB')
    assert pg.image.tobytes(left_icon, 'RGB') != pg.image.tobytes(right_icon, 'RGB')

    for direction, angle in (('left', 270), ('right', 0), ('right', 90)):
        rect = phone.rotation_buttons[direction]
        assert post(phone, pg.MOUSEBUTTONDOWN, button=1, pos=rect.center) == []
        assert post(phone, pg.MOUSEBUTTONUP, button=1, pos=rect.center) == []
        rendered.clear()
        phone.present()
        assert phone.rotation == angle and f'{angle}°' in rendered
        left, right = (phone.rotation_buttons[name] for name in ('left', 'right'))
        assert left.union(right).centerx == phone.rotation_label_rect.centerx == phone.main_rect.centerx


@pytest.mark.parametrize('phone', ['lg-w5200'], indirect=True)
def test_rotating_lg_at_four_x_checks_both_lcds_and_restores_zoom(phone):
    phone.set_option('display.rotation_controls', True, notify=False)
    phone.resize((1200, 1000))
    phone.set_option('display.scale', 4, notify=False)
    assert phone.main_rect.size == (512, 512) and phone.secondary_rect.size == (384, 256)

    phone.rotate_image(1)
    assert phone.scale_mode == 4 and phone.scale == 3
    assert phone.secondary_rect.size == (192, 288)
    assert phone.screen.get_height() <= 1000

    phone.rotate_image(-1)
    assert phone.scale == 4 and phone.secondary_rect.size == (384, 256)


def test_rotation_in_same_event_batch_preserves_press_release_order(phone):
    pg = phone.pg
    phone.set_option('display.rotation_controls', True, notify=False)
    pg.event.clear()
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_UP, scancode=pg.KSCAN_UP))
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1,
                                pos=phone.rotation_buttons['right'].center))
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_RIGHT, scancode=pg.KSCAN_RIGHT))
    events = phone.poll()
    assert [event[:2] for event in events] == [(native_code(phone, 'up'), 1),
        (native_code(phone, 'up'), 0), (native_code(phone, 'up'), 1)]
    assert events[0][2] == events[1][2] != events[2][2]
    assert key_event(phone, 'up', False) == []
    assert key_event(phone, 'right', False) == [(native_code(phone, 'up'), 0, events[2][2])]


def test_rotated_highlight_and_hidden_controls_still_follow_screen_intent(phone):
    phone.set_option('display.rotation_controls', True, notify=False)
    phone.rotate_image(1)
    phone.poll()
    key_event(phone, 'up', True)
    phone.present()
    up, left = phone.spec.direction_keys[0], phone.spec.direction_keys[3]
    up_rect = next(rect for rect, name, _ in phone.buttons if name == up)
    left_rect = next(rect for rect, name, _ in phone.buttons if name == left)
    assert phone.screen.get_at((up_rect.x + 6, up_rect.y + 6))[:3] == (64, 129, 145)
    assert phone.screen.get_at((left_rect.x + 6, left_rect.y + 6))[:3] == (58, 67, 80)
    key_event(phone, 'up', False)
    phone.set_option('display.rotation_controls', False, notify=False)
    assert not phone.rotation_buttons and phone.rotation == 90
    events = key_event(phone, 'up', True)
    assert events[0][0] == native_code(phone, 'left')
    key_event(phone, 'up', False)


def test_host_menu_navigation_does_not_rotate_with_phone_screen(phone):
    phone.rotate_image(1)
    phone.poll()
    phone.menu_open, phone.menu_group, phone.menu_focus = True, 'emulation', 0
    assert key_event(phone, 'down', True) == []
    assert phone.menu_focus == 1 and not phone.keymap.pressed
    assert key_event(phone, 'right', True) == []
    groups = tuple(phone.menu_tabs)
    assert phone.menu_group == groups[(groups.index('emulation') + 1) % len(groups)]
    assert not phone._direction_owners


@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
def test_nondirectional_contacts_remain_held_and_unchanged(phone, rotation):
    pg = phone.pg
    # OK, C/back and digits are physical contacts, including games which use
    # 2/4/6/8; host rotation must not silently rotate those digit controls.
    names = (('Confirm', 'Back', 'Digit2', 'VolumeUp', 'VolumeDown')
             if phone.spec.device_id == 'lg-w5200' else ('select', 'back', '2', 'phone', 'personal'))
    for key in names:
        rect = next(rect for rect, name, _ in phone.buttons if name == key)
        code = phone.keymap.logical_keys[key]
        assert post(phone, pg.MOUSEBUTTONDOWN, button=1, pos=rect.center) == [
            (code, 1, 'Virtual:' + key)]
        phone.rotate_image(1)
        assert phone.poll() == []
        assert phone.mouse_key == (code, 'Virtual:' + key)
        assert post(phone, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1)) == [
            (code, 0, 'Virtual:' + key)]
    # Keyboard OK also survives rotation until its original host release.
    down = post(phone, pg.KEYDOWN, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN)[0]
    phone.rotate_image(rotation // 90)
    assert phone.poll() == []
    assert post(phone, pg.KEYUP, key=pg.K_RETURN, scancode=pg.KSCAN_RETURN) == [
        (down[0], 0, down[2])]


@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
@pytest.mark.parametrize('ending', ['focus', 'snapshot', 'rebind'])
def test_rotated_ownership_cleanup_releases_original_delivered_contact(phone, rotation, ending):
    phone.rotate_image(rotation // 90)
    phone.poll()
    down = key_event(phone, 'up', True)[0]
    if ending == 'focus':
        released = post(phone, phone.pg.WINDOWFOCUSLOST)
    elif ending == 'snapshot':
        released = SharedPhoneWindow.release_state_inputs(phone)
    else:
        # This is the exact release primitive used before attaching a new
        # display/keymap; a later physical KEYUP cannot produce a stale event.
        released = phone._release_all()
    assert released == [(down[0], 0, down[2])]
    assert not phone.keymap.pressed and not phone._direction_owners
    assert key_event(phone, 'up', False) == []


def test_snapshot_before_poll_retains_queued_rotation_release_exactly_once(phone):
    down = key_event(phone, 'up', True)[0]
    phone.rotate_image(1)
    phone.rotate_image(1)  # Inactive old owner must not be released twice.
    assert SharedPhoneWindow.release_state_inputs(phone) == [(down[0], 0, down[2])]
    assert not phone.pending_key_events and not phone._direction_owners
    assert key_event(phone, 'up', False) == []


def test_optional_direction_contract_freezes_names_and_rejects_ambiguity():
    from test_phone_window import FixtureKeys, fixture_display, validate_scale
    names = ['north', 'east', 'south', 'west']
    spec = PhoneWindowSpec('Fixture', FixtureKeys, (('accept',),), {}, validate_scale,
                           direction_keys=names)
    names[0] = 'changed'
    assert spec.direction_keys == ('north', 'east', 'south', 'west')
    for bad in [('up',), ('up', 'right', 'down', 'up')]:
        with pytest.raises(ValueError, match='four distinct'):
            PhoneWindowSpec('Fixture', FixtureKeys, (), {}, validate_scale, direction_keys=bad)
    with pytest.raises(ValueError, match='unknown logical'):
        SharedPhoneWindow(fixture_display(), spec=spec)


@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
def test_future_phone_uses_declared_roles_with_opaque_names_and_codes(monkeypatch, rotation):
    from test_phone_window import fixture_display, validate_scale
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')

    class Keys:
        def __init__(self, config):
            self.logical_keys = dict(zip(('north', 'east', 'south', 'west'),
                                        ('n-code', 'e-code', 's-code', 'w-code')))
            self.by_scancode, self.pressed, self.bindings = {}, {}, []

        def transition_event(self, event):
            import pygame
            if event.type == pygame.KEYDOWN:
                if event.key in self.pressed:
                    return None
                binding = SimpleNamespace(phone_key='north', firmware_code='n-code', host_physical='N')
                self.pressed[event.key] = binding
                return 'n-code', 1, 'N'
            if self.pressed.pop(event.key, None):
                return 'n-code', 0, 'N'

        def release_all(self):
            events = [(binding.firmware_code, 0, binding.host_physical)
                      for binding in self.pressed.values()]
            self.pressed.clear()
            return events

    spec = PhoneWindowSpec('Future phone', Keys, (('north', 'east', 'south', 'west'),), {},
                           validate_scale, direction_keys=('north', 'east', 'south', 'west'))
    ui = SharedPhoneWindow(fixture_display(), spec=spec, host_settings={'rotation': rotation})
    try:
        ui.pg.event.clear()
        code = ('n-code', 'w-code', 's-code', 'e-code')[rotation // 90]
        assert post(ui, ui.pg.KEYDOWN, key=ui.pg.K_UP) == [(code, 1, 'N')]
        assert post(ui, ui.pg.KEYUP, key=ui.pg.K_UP) == [(code, 0, 'N')]
        rect = next(rect for rect, key, _ in ui.buttons if key == 'north')
        assert post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center) == [(code, 1, 'Virtual:north')]
        assert post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=(-1, -1)) == [(code, 0, 'Virtual:north')]
    finally:
        ui.close()


def test_custom_lg_binding_uses_logical_direction_roles_not_host_symbol_or_code_alias(tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    from w5200.display import Display, PygameUI
    ui = PygameUI(Display({'scale': 1, 'startup_logo': False, 'dump_frames': False}, tmp_path),
                  {'bindings': [{'host_physical': 'ArrowUp', 'phone_key': 'Confirm', 'firmware_code': 26},
                                {'host_physical': 'Enter', 'phone_key': 'Up', 'firmware_code': 26}]},
                  host_settings={'rotation': 90})
    try:
        ui.pg.event.clear()
        # Same native code, different logical intent: custom OK is not rotated.
        assert key_event(ui, 'up', True) == [(26, 1, 'ArrowUp')]
        ui.rotate_image(1)
        assert ui.poll() == []
        assert key_event(ui, 'up', False) == [(26, 0, 'ArrowUp')]
        # The custom Enter-to-Up direction follows the screen like default arrows.
        assert post(ui, ui.pg.KEYDOWN, key=ui.pg.K_RETURN, scancode=ui.pg.KSCAN_RETURN) == [(29, 1, 'Enter')]
        assert post(ui, ui.pg.KEYUP, key=ui.pg.K_RETURN, scancode=ui.pg.KSCAN_RETURN) == [(29, 0, 'Enter')]
        rect = next(rect for rect, key, _ in ui.buttons if key == 'Confirm')
        assert post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center) == [(26, 1, 'Virtual:Confirm')]
        ui.rotate_image(1)
        assert ui.poll() == []
        assert post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=(-1, -1)) == [(26, 0, 'Virtual:Confirm')]
    finally:
        ui.close()


def test_zero_and_full_turn_keep_explicit_lg_direction_codes(tmp_path, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    from w5200.display import Display, PygameUI
    ui = PygameUI(Display({'scale': 1, 'startup_logo': False, 'dump_frames': False}, tmp_path),
                  {'bindings': [{'host_physical': 'ArrowUp', 'phone_key': 'Up', 'firmware_code': 123}]})
    try:
        ui.pg.event.clear()
        assert key_event(ui, 'up', True) == [(123, 1, 'ArrowUp')]
        ui.rotate_image(4)
        assert ui.poll() == [] and ui.rotation == 0
        assert post(ui, ui.pg.WINDOWFOCUSLOST) == [(123, 0, 'ArrowUp')]
        assert key_event(ui, 'up', False) == []
        assert key_event(ui, 'up', True) == [(123, 1, 'ArrowUp')]
        assert SharedPhoneWindow.release_state_inputs(ui) == [(123, 0, 'ArrowUp')]
    finally:
        ui.close()
