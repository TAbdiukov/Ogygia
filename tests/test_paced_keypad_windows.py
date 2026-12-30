"""Queued mouse taps exercise every matrix-window adapter with dummy SDL.

The clocks and OT756/OT208 contacts are host-only doubles. These tests establish
ordered transport and cancellation; external firmware validates native UI use.
"""
from types import SimpleNamespace

import pytest

from ot208.shared_window import OT208SharedWindow
from ot715.input import Keypad
from ot715.window import OT715Window
from ot756 import window as ot756_window
from ot756.profile import OT756Profile
from phoneemu.savestates import SlotStore
from test_ot208_shared_window import HostOnlyMachine, native_frame
from test_ot715_window import frame_display


@pytest.fixture(params=('ot715', 'ot756', 'ot208'))
def phone(request, monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    history, held = [], set()

    def record(name, pressed):
        history.append((name, pressed))
        if pressed:
            held.add(name)
        else:
            held.discard(name)

    if request.param == 'ot715':
        keypad = Keypad()
        original = keypad.set_key

        def set_key(name, pressed):
            record(name, pressed)
            return original(name, pressed)

        keypad.set_key = set_key
        window = OT715Window(frame_display(), keypad, scale=1)
        rebind = lambda: window.rebind(frame_display(), keypad)
    elif request.param == 'ot756':
        def inactive_bridge(machine):
            return SimpleNamespace(set_enabled=lambda value: None,
                cancel_pending=lambda: 0, close=lambda **kwargs: None,
                after_run=lambda result: result)

        monkeypatch.setattr(ot756_window, 'NativeTextInput', inactive_bridge)
        keypad = SimpleNamespace(set_host_key=record,
                                 release_host_contacts=held.clear)
        machine = SimpleNamespace(profile=OT756Profile(), board=SimpleNamespace(keypad=keypad,
            lcd=SimpleNamespace(projection=lambda: {'available': False})),
            sim_card=SimpleNamespace(inserted=False, operator_name='Test'),
            heap_requires_restart=lambda name: False,
            trace=lambda *args, **kwargs: None)
        window = ot756_window.OT756Window(machine, scale=1)
        rebind = lambda: window.rebind(machine)
    else:
        machine = HostOnlyMachine(frame=native_frame())
        window = OT208SharedWindow(machine, scale=1)
        names = {code: name for name, code in window.keymap.logical_keys.items()}
        original = machine.set_contact

        def set_contact(code, pressed):
            record(names[code], pressed)
            return original(code, pressed)

        machine.set_contact = set_contact
        rebind = lambda: window.rebind(machine)
    now = [0.0]
    window.set_keypad_clock(lambda: now[0])
    window.pg.event.clear()
    yield SimpleNamespace(window=window, now=now, held=held,
                          history=history, rebind=rebind)
    window.close()


def queue_clicks(window, sequence):
    pg = window.pg
    for key in sequence:
        rect = next(rect for rect, name, _ in window.buttons if name == key)
        pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
        pg.event.post(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=rect.center))


def advance(phone):
    phone.now[0] += .11
    assert phone.window.pump()


def queue_keyboard_taps(window, sequence):
    pg = window.pg
    for symbol in sequence:
        key = {'*': '8', '#': '3', 'up': 'UP'}.get(symbol, symbol)
        fields = dict(key=getattr(pg, f'K_{key}'), scancode=getattr(pg, f'KSCAN_{key}'))
        pg.event.post(pg.event.Event(pg.KEYDOWN, unicode=symbol, **fields))
        pg.event.post(pg.event.Event(pg.KEYUP, **fields))


@pytest.mark.parametrize('phone', ('ot756',), indirect=True)
def test_ot756_interleaves_keyboard_and_on_screen_taps_in_arrival_order(phone):
    ui = phone.window
    queue_keyboard_taps(ui, '*#')
    queue_clicks(ui, '0')
    queue_keyboard_taps(ui, '6#')
    assert ui.pump() and phone.held == {'*'}
    for _ in range(9):
        advance(phone)
    assert phone.history == [(key, pressed) for key in '*#06#'
                             for pressed in (True, False)]
    assert not phone.held


@pytest.mark.parametrize('phone', ('ot756',), indirect=True)
@pytest.mark.parametrize('boundary', ('focus', 'rotation', 'rebind'))
def test_ot756_cancels_paced_keyboard_contacts_at_host_boundaries(phone, boundary):
    ui, pg = phone.window, phone.window.pg
    queue_keyboard_taps(ui, ('up', 'up', '1'))
    assert ui.pump() and phone.held == {'up'}
    if boundary == 'focus':
        queue_keyboard_taps(ui, '2')
        pg.event.post(pg.event.Event(pg.WINDOWFOCUSLOST))
    elif boundary == 'rotation':
        ui.rotate_image(1)
    else:
        phone.now[0] = 0.0
        phone.rebind()
    assert ui.pump() and not phone.held
    for _ in range(10):
        advance(phone)
    expected = [('up', True), ('up', False)]
    if boundary == 'rotation':
        expected += [('1', True), ('1', False)]
    assert phone.history == expected
    assert not phone.held


@pytest.mark.parametrize('sequence', ('*#06#', '111'))
def test_one_sdl_batch_preserves_every_click_and_released_interval(phone, sequence):
    queue_clicks(phone.window, sequence)
    assert phone.window.pump()
    assert phone.held == {sequence[0]}
    for index, key in enumerate(sequence):
        # Polling/presentation without guest time cannot erase the held pulse.
        for _ in range(3):
            assert phone.window.pump()
            assert phone.held == {key}
        advance(phone)
        assert phone.held == set()
        if index + 1 < len(sequence):
            advance(phone)
            assert phone.held == {sequence[index + 1]}
    assert phone.history == [(key, pressed) for key in sequence
                             for pressed in (True, False)]
    advance(phone)
    assert not phone.held


@pytest.mark.parametrize('boundary', ('focus', 'menu', 'save', 'rebind', 'reset'))
def test_boundaries_drop_queued_clicks_and_release_delivered_contact(phone, boundary):
    ui = phone.window
    queue_clicks(ui, '*#06#')
    assert ui.pump() and phone.held == {'*'}
    if boundary == 'focus':
        ui.pg.event.post(ui.pg.event.Event(ui.pg.WINDOWFOCUSLOST))
        assert ui.pump()
    elif boundary == 'menu':
        rect = next(iter(ui.menu_tabs.values()))
        ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
        assert ui.pump()
    elif boundary == 'save':
        ui.release_state_inputs()
    elif boundary == 'rebind':
        phone.rebind()
    else:
        ui._activate_host_action('reset')
        assert ui.pump()
    assert not phone.held
    for _ in range(12):
        advance(phone)
        assert not phone.held
    assert phone.history == [('*', True), ('*', False)]


@pytest.mark.parametrize('boundary', ('focus', 'menu'))
def test_boundary_in_same_sdl_batch_drops_unpublished_clicks(phone, boundary):
    ui = phone.window
    queue_clicks(ui, '*#06#')
    if boundary == 'focus':
        ui.pg.event.post(ui.pg.event.Event(ui.pg.WINDOWFOCUSLOST))
    else:
        rect = next(iter(ui.menu_tabs.values()))
        ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert ui.pump()
    for _ in range(12):
        advance(phone)
    assert not phone.held and phone.history == []


def test_keyboard_owner_survives_virtual_release_of_same_contact(phone):
    ui, pg = phone.window, phone.window.pg
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_1, scancode=pg.KSCAN_1, unicode='1'))
    queue_clicks(ui, '1')
    assert ui.pump() and phone.held == {'1'}
    advance(phone)
    assert phone.held == {'1'} and phone.history == [('1', True)]
    pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_1, scancode=pg.KSCAN_1))
    assert ui.pump()
    assert not phone.held and phone.history == [('1', True), ('1', False)]


def test_rebind_to_earlier_guest_clock_discards_old_deadlines(phone):
    phone.now[0] = 10.0
    queue_clicks(phone.window, '12')
    assert phone.window.pump() and phone.held == {'1'}
    phone.now[0] = 0.0
    phone.rebind()
    assert phone.window.pump() and not phone.held
    queue_clicks(phone.window, '3')
    assert phone.window.pump() and phone.held == {'3'}
    advance(phone)
    assert not phone.held
    assert phone.history == [('1', True), ('1', False), ('3', True), ('3', False)]


@pytest.mark.parametrize('boundary', ('close', 'quit'))
def test_closing_drops_queued_taps_and_releases_delivered_contact(phone, boundary):
    ui = phone.window
    queue_clicks(ui, '123')
    assert ui.pump() and phone.held == {'1'}
    if boundary == 'close':
        ui.close()
    else:
        ui.pg.event.post(ui.pg.event.Event(ui.pg.QUIT))
    assert not ui.pump()
    assert not phone.held
    assert phone.history == [('1', True), ('1', False)]


@pytest.mark.parametrize('function,action', ((2, 'save_state_requested'), (4, 'load_state_requested')))
def test_state_shortcut_cancels_taps_and_remains_latched_until_keyup(phone, function, action):
    ui, pg = phone.window, phone.window.pg
    ui.set_savestates(SimpleNamespace(slot=1, occupied_slots=frozenset))
    queue_clicks(ui, '123')
    assert ui.pump() and phone.held == {'1'}
    fields = dict(key=getattr(pg, 'K_F' + str(function)),
                  scancode=getattr(pg, 'KSCAN_F' + str(function)))
    pg.event.post(pg.event.Event(pg.KEYDOWN, **fields))
    assert ui.pump()
    assert ui.take_action() == action and not phone.held
    # A second down without a release, even absent SDL's repeat flag, is held.
    pg.event.post(pg.event.Event(pg.KEYDOWN, **fields))
    assert ui.pump() and ui.take_action() is None
    pg.event.post(pg.event.Event(pg.KEYDOWN, repeat=True, **fields))
    assert ui.pump() and ui.take_action() is None
    for _ in range(12):
        advance(phone)
    assert not phone.held and phone.history == [('1', True), ('1', False)]
    pg.event.post(pg.event.Event(pg.KEYUP, **fields))
    pg.event.post(pg.event.Event(pg.KEYDOWN, **fields))
    assert ui.pump() and ui.take_action() == action


def test_f3_and_save_state_menu_share_the_active_slot(phone, tmp_path):
    ui, pg = phone.window, phone.window.pg
    machine = SimpleNamespace(model_id=ui.spec.device_id, firmware=SimpleNamespace(sha256='a' * 64))
    store = SlotStore(machine, tmp_path, slot=5)
    ui.set_savestates(store)

    def click(rect):
        for kind in (pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
            pg.event.post(pg.event.Event(kind, button=1, pos=rect.center))
        assert ui.pump()

    def cycle(expected):
        queue_keyboard_taps(ui, ('F3',))
        assert ui.pump() and ui.take_action() == 'next_state_slot_requested'
        assert ui.state_slot == expected
        store.cycle_slot()
        ui.set_savestates(store)
        assert ui.state_slot == store.slot == expected

    cycle(1)
    click(ui.menu_button)
    assert ui.menu_open and ui.state_slot == 1
    click(ui.state_slot_buttons[3])
    assert ui.state_slot == store.slot == 4
    cycle(5)
    click(ui.state_action_buttons['save_state'])
    assert ui.take_action() == 'save_state_requested' and store.slot == 5
    click(ui.menu_button)
    click(ui.state_slot_buttons[2])
    queue_keyboard_taps(ui, ('F2',))
    assert ui.pump() and ui.take_action() == 'save_state_requested' and store.slot == 3
    assert not phone.history


def test_rotation_discards_already_released_clicks_in_old_direction_mapping(phone):
    ui = phone.window
    queue_clicks(ui, ('up', 'down', 'right'))
    assert ui.pump() and phone.held == {'up'}
    ui.rotate_image(1)
    assert ui.pump() and not phone.held
    for _ in range(12):
        advance(phone)
    assert not phone.held and phone.history == [('up', True), ('up', False)]
    queue_clicks(ui, ('up',))
    assert ui.pump() and phone.held == {'left'}


@pytest.mark.parametrize('sequence', (('1', 'up', '2'), ('up', '1', 'down', '2')))
def test_rotation_retains_numeric_taps_while_discarding_old_directions(phone, sequence):
    ui = phone.window
    queue_clicks(ui, sequence)
    assert ui.pump() and phone.held == {sequence[0]}
    ui.rotate_image(1)
    assert ui.pump()
    for _ in range(6):
        advance(phone)
    assert [key for key, pressed in phone.history if pressed] == (
        ['1', '2'] if sequence[0] == '1' else ['up', '1', '2'])
    assert not phone.held


def test_rotation_in_same_event_batch_keeps_digits_and_discards_old_directions(phone):
    ui, pg = phone.window, phone.window.pg
    ui.set_option('display.rotation_controls', True)
    queue_clicks(ui, ('up', '1', 'down', '2'))
    rect = ui.rotation_buttons['right']
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=rect.center))
    assert ui.pump() and phone.held == {'1'}
    for _ in range(6):
        advance(phone)
    assert phone.history == [('1', True), ('1', False), ('2', True), ('2', False)]
