"""Shared host presentation capabilities without importing a phone model."""
from dataclasses import FrozenInstanceError
from types import SimpleNamespace

from PIL import Image
import pytest

from phoneemu.window import PhoneWindowSpec, SharedPhoneWindow


class FixtureKeys:
    def __init__(self, config):
        self.logical_keys = {'accept': 'first', 'cancel': 'second'}
        self.bindings = [SimpleNamespace(phone_key='accept', firmware_code='first', host_physical='A')]
        self.pressed = {}
        self.by_scancode = {}

    def is_bound(self, event):
        return getattr(event, 'unicode', '') == 'a'

    def transition_event(self, event):
        import pygame
        if event.type == pygame.KEYUP:
            binding = self.pressed.pop(event.key, None)
            return (binding.firmware_code, 0, 'A') if binding else None
        if event.key not in self.pressed and self.is_bound(event) and not getattr(event, 'repeat', False):
            self.pressed[event.key] = self.bindings[0]
            return 'first', 1, 'A'
        return None

    def release_all(self):
        result = [(binding.firmware_code, 0, 'A') for binding in self.pressed.values()]
        self.pressed.clear()
        return result


def validate_scale(value):
    if value != 'auto' and (type(value) is not int or not 1 <= value <= 12):
        raise ValueError('scale')


def fixture_display(size=(50, 80)):
    image = Image.new('RGB', size, (30, 50, 70))
    descriptor = SimpleNamespace(size=size, width=size[0], height=size[1])
    return SimpleNamespace(config={'scale': 2}, frames={'main': SimpleNamespace(image=image, digest='fixture')},
                           screen=lambda name: descriptor if name == 'main' else None,
                           trace=lambda *args, **kwargs: None)


@pytest.fixture
def ui(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    spec = PhoneWindowSpec('Fixture phone', FixtureKeys, ((None, 'accept', None), ('cancel', None, None)),
                           {'accept': 'OK', 'cancel': 'C'}, validate_scale,
                           menu_names=('scale',), toolbar_actions=('reset', 'sim'),
                           max_scale=12, keypad_width=180, help_text='Host help')
    window = SharedPhoneWindow(fixture_display(), spec=spec)
    window.pg.event.clear()
    yield window
    window.close()


def post(ui, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, **fields))
    return ui.poll()


def test_spec_freezes_rows_labels_and_capability_lists():
    rows, labels, menu = [['accept']], {'accept': 'OK'}, ['scale']
    spec = PhoneWindowSpec('Fixture', FixtureKeys, rows, labels, validate_scale, menu_names=menu)
    rows[0].append('cancel')
    labels['accept'] = 'Changed'
    menu.append('at')
    assert spec.rows == (('accept',),) and spec.labels == {'accept': 'OK'}
    assert spec.menu_names == ('scale',)
    with pytest.raises(FrozenInstanceError):
        spec.title = 'Changed'
    with pytest.raises(TypeError):
        spec.labels['accept'] = 'Changed'


def test_one_shell_filters_controls_preserves_printed_labels_and_blank_positions(ui):
    assert set(ui.toolbar_actions) == {'reset', 'sim'} and ui.delete_button is None
    assert ui.MENU_NAMES == ('scale',) and set(ui.menu_items) == {'scale'}
    assert [(key, label) for _, key, label in ui.buttons] == [('accept', 'OK'), ('cancel', 'C')]
    accept, cancel = [rect for rect, _, _ in ui.buttons]
    assert accept.left > cancel.left
    ui.menu_open = True
    ui.dirty = True
    ui.present()
    assert ui.screen.get_rect().contains(ui.menu_rect)
    for path in ('at.enabled', 'input.allow_any', 'input.numpad_arrangement', 'display.show_secondary'):
        with pytest.raises(ValueError, match='Unsupported live UI option'):
            ui.set_option(path, True)
    assert not ui.host_commands


def test_native_geometry_and_status_remain_outside_original_pixels(ui):
    ui.set_notice('Retained error')
    ui.set_status('New progress')
    ui.display = fixture_display((80, 60))
    ui.present()
    assert ui.main_rect.size == (160, 120)
    for rect in (ui.status_rect, ui.help_rect, ui.footer_rect):
        assert ui.screen.get_rect().contains(rect)
        assert not rect.colliderect(ui.main_rect.inflate(6, 6))
        assert all(not rect.colliderect(button) for button, _, _ in ui.buttons)
    assert ui.notice == 'Retained error'
    expected = ui.display.frames['main'].image.resize(ui.main_rect.size, Image.Resampling.NEAREST)
    assert ui.pg.image.tobytes(ui.screen.subsurface(ui.main_rect), 'RGB') == expected.tobytes()
    assert ui.FOOTER_TEXT == 'With 🩶 by Tim Abdiukov'


def test_event_adapter_receives_symbols_without_changing_scancode_contract(ui):
    pg = ui.pg
    # Only this model-supplied adapter interprets Unicode; the shell uses the
    # original scancode path when transition_event/is_bound are absent.
    assert post(ui, pg.KEYDOWN, key=pg.K_z, scancode=pg.KSCAN_KP9, unicode='a') == [('first', 1, 'A')]
    assert post(ui, pg.KEYUP, key=pg.K_z, scancode=pg.KSCAN_KP9) == [('first', 0, 'A')]


def test_explicit_unavailable_sim_ignores_mouse_and_f9(ui):
    ui.set_sim_state(False, available=False)
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_F9, unicode='')
    post(ui, pg.KEYUP, key=pg.K_F9)
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.sim_button.center)
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.sim_button.center)
    assert not ui.host_commands and ui.sim_label == 'SIM unavailable'
    ui.set_sim_state(False, available=True)
    post(ui, pg.KEYDOWN, key=pg.K_F9, unicode='')
    assert list(ui.host_commands) == ['sim_toggle']


def test_pending_restart_still_consumes_physical_releases(ui):
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_a, unicode='a')
    ui._request_restart('reset')
    assert post(ui, pg.KEYUP, key=pg.K_a) == [('first', 0, 'A')]
    assert not ui.keymap.pressed
    assert post(ui, pg.KEYDOWN, key=pg.K_a, unicode='a') == []
    assert list(ui.host_commands) == [('reset', None)]


def test_rebind_retains_sim_mouse_latch_and_queued_release_when_requested(ui):
    pg = ui.pg
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.sim_button.center)
    assert list(ui.host_commands) == ['sim_toggle']
    ui.rebind_display(fixture_display(), {}, preserve_input_latches=True)
    post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=ui.sim_button.center)
    assert not ui.host_commands
    post(ui, pg.MOUSEBUTTONUP, button=1, pos=ui.sim_button.center)
    post(ui, pg.KEYDOWN, key=pg.K_F9, unicode='')
    pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_F9))
    ui.rebind_display(fixture_display(), {}, preserve_input_latches=True)
    ui.poll()
    assert not ui.sim_key_held
    post(ui, pg.KEYDOWN, key=pg.K_F9, unicode='')
    assert list(ui.host_commands) == ['sim_toggle']


@pytest.mark.parametrize('ending', ['drag', 'leave', 'quit'])
def test_mouse_release_and_quit_preserve_keyboard_ownership(ui, ending):
    pg = ui.pg
    post(ui, pg.KEYDOWN, key=pg.K_a, unicode='a')
    cancel = next(rect for rect, key, _ in ui.buttons if key == 'cancel')
    assert post(ui, pg.MOUSEBUTTONDOWN, button=1, pos=cancel.center) == [('second', 1, 'Virtual:cancel')]
    if ending == 'drag':
        events = post(ui, pg.MOUSEMOTION, pos=(-1, -1))
    elif ending == 'leave':
        events = post(ui, pg.WINDOWLEAVE)
    else:
        pg.event.post(pg.event.Event(pg.QUIT))
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_b, unicode='a'))
        events = ui.poll()
    assert ('second', 0, 'Virtual:cancel') in events
    assert bool(ui.keymap.pressed) is (ending != 'quit')
    if ending == 'quit':
        assert ui.closed and ui.poll() == []
