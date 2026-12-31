"""Dummy-SDL adapter checks; these do not establish physical-host acceptance.

The machine and pixels below are explicit host-only test doubles. No firmware,
CPU, interrupt publisher, save-state serializer or operating-system input runs.
"""
from copy import deepcopy
from hashlib import sha256
from types import SimpleNamespace

from PIL import Image
import pytest

from ot208 import native_audio_bridge
from ot208.display import LCDFrame
from ot208.shared_window import OT208SharedWindow
from ot208.variant import UNLOCKED_IMAGE_SHA256
from phoneemu.startup_settings import MODES
from phoneemu.window import SharedPhoneWindow


def native_frame(number=1, salt=0):
    image = Image.new('RGB', (128, 128))
    image.putdata([((x * 3 + salt) % 256, (y * 5 + salt) % 256,
                    (x + 2 * y + salt) % 256)
                   for y in range(128) for x in range(128)])
    return LCDFrame(bytes([number % 256]) * (128 * 128 * 2), image.tobytes(),
                    128, 128, {'frame': number, 'native-test-double': True})


def test_startup_queue_progress_uses_acknowledged_send_sequence(make_window, monkeypatch):
    ui, machine = make_window()
    now = [10.0]
    monkeypatch.setattr('ot208.shared_window.monotonic', lambda: now[0])
    machine.queue_evidence = SimpleNamespace(exchanges=[])
    ui.present()
    assert ui.status_detail == 'Startup queue progress: 0/800'

    machine.queue_evidence.exchanges.append({'send_sequence': 744})
    now[0] += 1
    ui.present()
    assert ui.status_detail == 'Startup queue progress: 744/800'

    machine.queue_evidence.exchanges.append({'send_sequence': 802})
    ui.present()
    assert ui.status_detail == 'Startup queue progress: 800/800'

    replacement = HostOnlyMachine()
    replacement.queue_evidence = SimpleNamespace(exchanges=[])
    ui.rebind(replacement)
    ui.present()
    assert ui.status_detail == 'Startup queue progress: 0/800'


@pytest.mark.parametrize('method', ['menu', 'f9'])
def test_sim_toggle_requests_restart_and_rebinds_the_indicator_without_guest_keys(make_window, method):
    ui, machine = make_window(sim_policy='virtual-no-atr')
    before = machine.guest_memory, machine.pending_requests
    assert ui.sim_available and ui.sim_label == 'Insert SIM (F9)'

    def toggle():
        if method == 'menu':
            for rect in (ui.menu_tabs['sim'], ui.sim_items['sim']):
                post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center)
                post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=rect.center)
        else:
            key(ui, 'F9', True)
            key(ui, 'F9', False)
        assert ui.pump()
        assert ui.take_action() == 'sim_toggle_requested'
        assert ui.take_action() is None

    toggle()
    assert ui.sim_label == 'Insert SIM (F9)'
    replacement = HostOnlyMachine()
    replacement.profile.sim_policy = 'virtual-card'
    replacement.profile.startup_config = True
    replacement.virtual_sim_card = SimpleNamespace(card=SimpleNamespace(operator_name='Lab'))
    ui.rebind(replacement)
    assert ui.sim_inserted and ui.sim_label == 'Eject SIM (F9)'
    assert ui.sim_operator_name == 'Lab'
    toggle()
    assert not machine.edges and not replacement.edges
    assert before == (machine.guest_memory, machine.pending_requests)


class HostOnlyMachine:
    """Only the adapter's legitimate presentation/contact interface exists."""
    def __init__(self, variant='alnl1-unlocked', frame=None):
        self.profile = SimpleNamespace(variant=variant, sim_policy='strict', startup_config=False)
        self.display = SimpleNamespace(last_frame=frame, frame_count=0 if frame is None else frame.metadata['frame'])
        self.edges = []
        self.held = set()
        self.traces = []
        self.guest_memory = bytes(range(256))
        self.pending_requests = ('still-pending',)

    def trace(self, *args, **kwargs):
        self.traces.append((args, kwargs))

    def set_contact(self, contact, pressed):
        assert type(contact) is int and type(pressed) is bool
        self.edges.append((contact, pressed))
        if pressed:
            self.held.add(contact)
        else:
            self.held.discard(contact)

    def drain_frames(self):
        raise AssertionError('Host presentation must not drain model-owned frame history')


@pytest.fixture
def make_window(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    windows = []

    def make(*, variant='alnl1-unlocked', frame=None, verified=False, sim_policy='strict', **kwargs):
        machine = HostOnlyMachine(variant, native_frame() if frame is None else frame)
        machine.profile.sim_policy = sim_policy
        machine.profile.startup_config = sim_policy != 'strict'
        if verified:
            machine.firmware_sha256 = UNLOCKED_IMAGE_SHA256
            machine.profile.nvram_policy = 'virtual'
            machine.profile.nor_identification = True
        ui = OT208SharedWindow(machine, scale=2, **kwargs)
        ui.pg.event.clear()
        windows.append(ui)
        return ui, machine

    yield make
    for ui in reversed(windows):
        ui.close()


@pytest.fixture
def window(make_window):
    return make_window()


def test_zoom_enlarges_keypad_and_labels_and_auto_accounts_for_their_width(window):
    ui, _ = window
    baseline_label = ui._render_key_label('select', 'OK').get_size()
    ui.set_option('display.scale', 5, notify=False)
    assert ui.lcd_rect.size == (640, 640)
    buttons = [rect for rect, _, _ in ui.buttons]
    panel = buttons[0].unionall(buttons[1:])
    assert panel.size == (475, 492)
    end = button(ui, 'end')
    assert button(ui, '1').top - end.bottom == end.height // 2
    assert ui._render_key_label('end', 'End').get_size() == (42, 42)
    assert ui.screen.get_rect().contains(panel) and not panel.colliderect(ui.lcd_rect)
    assert ui._render_key_label('select', 'OK').get_height() > baseline_label[1]

    ui.set_option('display.scale', 'auto', notify=False)
    ui.resize((1180, 800))
    assert ui.scale == 5 and ui.screen.get_size() == (1180, 800)
    ui.resize((1179, 800))
    assert ui.scale == 4 and ui.screen.get_size() == (1179, 800)


@pytest.mark.parametrize('variant', ['alnl1-unlocked', 'original'])
def test_call_icons_and_navigation_are_separated_from_the_number_pad(make_window, variant):
    ui, machine = make_window(variant=variant)
    send, end, digit = (button(ui, key) for key in ('send', 'end', '1'))
    assert send.top == end.top and send.right < end.left
    assert digit.top - end.bottom == digit.height // 2
    ui.present()
    for rect, glyph_color in ((send, (83, 194, 108)), (end, (222, 91, 91))):
        pixels = Image.frombytes('RGB', rect.size, ui.pg.image.tobytes(ui.screen.subsurface(rect), 'RGB'))
        assert glyph_color in pixels.get_flattened_data()

    gap = digit.centerx, (end.bottom + digit.top) // 2
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=gap)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=gap)
    assert machine.edges == []


@pytest.mark.parametrize('operation', ['start', 'stop'])
def test_native_audio_ownership_diagnostics_stay_out_of_the_window(window, monkeypatch, operation):
    ui, machine = window
    machine.device_clock = lambda: 100
    machine.board = SimpleNamespace(sherif=SimpleNamespace(counts={'writes': 10}))
    machine.virtual_keytone_epoch = None
    owner = SimpleNamespace(snapshot=lambda: {
        'request': {'write_ordinal': 10, 'commit_device_tick': 100},
        'native_request_commit': {'device_tick': 100},
    })

    def reject_observation(*args, **kwargs):
        raise ValueError('Native MIDI playing handle/format state changed')

    bridge = SimpleNamespace(observe_start=reject_observation, observe_stop=reject_observation,
                             service=lambda: None, stop_host=lambda: None, _errors=[],
                             snapshot=lambda: {})
    output = SimpleNamespace(errors=[], snapshot=lambda: {})
    monkeypatch.setitem(native_audio_bridge._HOST, machine,
                        dict(bridge=bridge, output=output, errors=[], notices=[], reported=0, backend_reported=0))
    observe = (native_audio_bridge.observe_native_start if operation == 'start'
               else native_audio_bridge.observe_native_stop)
    observe(machine, owner)
    ui.present()
    assert not ui.notice
    assert native_audio_bridge.host_snapshot(machine)['errors'] == [
        'Native MIDI playing handle/format state changed']

    output.errors.append({'reason': 'Host audio device unavailable'})
    ui.present()
    assert ui.notice == 'Audio: Host audio device unavailable'


def post(ui, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, **fields))
    return ui.pump()


def key(ui, scan, pressed, **fields):
    return post(ui, ui.pg.KEYDOWN if pressed else ui.pg.KEYUP,
                scancode=getattr(ui.pg, 'KSCAN_' + scan), key=0, **fields)


def button(ui, logical):
    return next(rect for rect, candidate, _ in ui.buttons if candidate == logical)


def test_adapter_inherits_shared_shell_and_only_projects_native_frame(window):
    ui, machine = window
    assert isinstance(ui, SharedPhoneWindow)
    frame = machine.display.last_frame
    before = (frame.raw, frame.rgb, deepcopy(frame.metadata), machine.guest_memory, machine.pending_requests)
    ui.present()
    expected = Image.frombytes('RGB', (128, 128), frame.rgb).resize(ui.lcd_rect.size, Image.Resampling.NEAREST)
    assert ui.pg.image.tobytes(ui.screen.subsurface(ui.lcd_rect), 'RGB') == expected.tobytes()
    projected = ui.display.frames['main']
    assert projected.raw is frame.raw and projected.number == 1
    assert projected.digest == sha256(frame.rgb).hexdigest()
    assert machine.display.last_frame is frame
    assert before == (frame.raw, frame.rgb, frame.metadata, machine.guest_memory, machine.pending_requests)
    assert not machine.edges


def test_latest_native_frame_is_viewed_without_consuming_history(window):
    ui, machine = window
    first = machine.display.last_frame
    second = native_frame(2, 37)
    machine.display.last_frame = second
    machine.display.frame_count = 2
    assert ui.pump()
    assert machine.display.last_frame is second and first.metadata['frame'] == 1
    assert ui.display.frames['main'].raw is second.raw
    assert ui.display.frames['main'].image.tobytes() == second.rgb
    assert ui.display.frames['main'].number == 2
    assert not machine.edges


def test_no_native_frame_means_no_host_fabricated_phone_frame(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    machine = HostOnlyMachine()
    ui = OT208SharedWindow(machine, scale=1)
    try:
        ui.pg.event.clear()
        ui.present()
        assert not ui.display.frames and machine.display.last_frame is None
        assert not machine.edges
    finally:
        ui.close()


@pytest.mark.parametrize('scan,contact', [
    ('F5', 18), ('F6', 24), ('F7', 7), ('F8', 21),
    ('F10', 8), ('F11', 6), ('ESCAPE', 6),
    ('UP', 16), ('DOWN', 3), ('LEFT', 14), ('RIGHT', 17),
    ('RETURN', 15), ('KP_ENTER', 15),
    ('1', 11), ('2', 4), ('3', 25), ('4', 10), ('5', 1),
    ('6', 22), ('7', 9), ('8', 2), ('9', 23), ('0', 0),
])
def test_unlocked_shared_bindings_deliver_only_native_matrix_edges(window, scan, contact):
    ui, machine = window
    key(ui, scan, True)
    key(ui, scan, False)
    assert machine.edges == [(contact, True), (contact, False)]
    assert not machine.held and ui.take_action() is None


def test_unlocked_button_labels_use_full_evidence_backed_contact_map(window):
    ui, machine = window
    expected = {
        'left_soft': 18, 'up': 16, 'right_soft': 24,
        'left': 14, 'select': 15, 'right': 17,
        'send': 8, 'down': 3, 'end': 6,
        **dict(zip('1234567890', (11, 4, 25, 10, 1, 22, 9, 2, 23, 0))), '*': 7, '#': 21,
    }
    assert ui.keymap.logical_keys == expected
    assert {name for _, name, _ in ui.buttons} == set(expected)
    assert next(label for _, name, label in ui.buttons if name == 'select') == 'OK'
    for _, name, _ in ui.buttons:
        post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=button(ui, name).center)
        post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=(-20, -20))
        assert machine.edges[-2:] == [(expected[name], True), (expected[name], False)]


def test_keyboard_mouse_and_second_enter_owners_merge_without_spurious_release(window):
    ui, machine = window
    key(ui, 'RETURN', True)
    key(ui, 'KP_ENTER', True)
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=button(ui, 'select').center)
    key(ui, 'RETURN', False)
    key(ui, 'KP_ENTER', False)
    assert machine.edges == [(15, True)] and machine.held == {15}
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=(-20, -20))
    assert machine.edges == [(15, True), (15, False)] and not ui._owners


def test_repeats_and_stray_releases_do_not_duplicate_native_edges(window):
    ui, machine = window
    key(ui, 'F7', False)
    key(ui, 'F7', True, repeat=True)
    assert not machine.edges
    key(ui, 'F7', True)
    key(ui, 'F7', True, repeat=True)
    key(ui, 'F7', True)
    key(ui, 'F7', False)
    key(ui, 'F7', False)
    assert machine.edges == [(7, True), (7, False)]


@pytest.mark.parametrize('scan', ['F2', 'F3', 'F4'])
def test_unavailable_state_shortcuts_remain_host_only_persistent_notice(window, scan):
    ui, machine = window
    key(ui, scan, True)
    key(ui, scan, True, repeat=True)
    key(ui, scan, False)
    assert not machine.edges and ui.take_action() is None
    assert 'not available' in ui.notice and ui._notice_deadline is None
    assert not ui.keymap.pressed


@pytest.mark.parametrize('scan,action', [
    ('F2', 'save_state_requested'), ('F3', 'next_state_slot_requested'), ('F4', 'load_state_requested'),
])
def test_attached_state_store_exposes_actions_without_serializing_or_contact(window, scan, action):
    ui, machine = window
    ui.set_savestates(SimpleNamespace(slot=3, occupied_slots=frozenset))
    key(ui, scan, True)
    key(ui, scan, True, repeat=True)
    key(ui, scan, False)
    assert ui.take_action() == action and ui.take_action() is None
    assert ui.state_slot == (4 if scan == 'F3' else 3)
    assert not machine.edges


def test_stopped_gate_preserves_guest_held_matrix_and_suppresses_all_future_edges(window):
    ui, machine = window
    key(ui, 'RETURN', True)
    before = (list(machine.edges), set(machine.held), machine.guest_memory, machine.pending_requests)
    ui.set_input_enabled(False)
    assert not ui._owners and not ui.keymap.pressed
    key(ui, 'RETURN', False)
    key(ui, 'F7', True)
    key(ui, 'F7', False)
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=button(ui, 'left_soft').center)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=(-20, -20))
    post(ui, ui.pg.WINDOWFOCUSLOST)
    with pytest.raises(ValueError, match='host contacts held'):
        ui.release_state_inputs()
    ui.close()
    assert before == (machine.edges, machine.held, machine.guest_memory, machine.pending_requests)


def test_native_key_observer_is_suppressed_when_stopped(make_window):
    observed = []
    ui, machine = make_window(on_key_event=lambda **row: observed.append(row))
    key(ui, 'F7', True)
    key(ui, 'F7', False)
    assert observed == [dict(scancode=ui.pg.KSCAN_F7, pressed=True, contact=7),
                        dict(scancode=ui.pg.KSCAN_F7, pressed=False, contact=7)]
    ui.set_input_enabled(False)
    key(ui, 'F7', True)
    key(ui, 'F7', False)
    assert len(observed) == 2 and machine.edges == [(7, True), (7, False)]


def test_rebind_releases_running_old_machine_and_does_not_forward_stale_release(window):
    ui, old = window
    key(ui, 'RETURN', True)
    replacement = HostOnlyMachine(frame=native_frame(4, 12))
    ui.rebind(replacement)
    assert old.edges == [(15, True), (15, False)] and not old.held
    assert not replacement.edges and not ui._owners
    key(ui, 'RETURN', False)
    assert not replacement.edges
    key(ui, 'RETURN', True)
    key(ui, 'RETURN', False)
    assert replacement.edges == [(15, True), (15, False)]
    ui.present()
    assert ui.display.frames['main'].number == 4


def test_rebind_after_stop_never_releases_or_changes_frozen_old_guest(window):
    ui, old = window
    key(ui, 'F7', True)
    ui.set_input_enabled(False)
    assert ui.has_held_host_contacts
    replacement = HostOnlyMachine(frame=native_frame())
    ui.rebind(replacement)
    assert not ui.has_held_host_contacts and not ui._frozen_host_contacts
    assert old.edges == [(7, True)] and old.held == {7}
    assert not replacement.edges
    key(ui, 'F7', False)
    assert not replacement.edges
    key(ui, 'F7', True)
    key(ui, 'F7', False)
    assert replacement.edges == [(7, True), (7, False)]


def test_freeze_retains_actual_host_owners_across_release_disable_and_save_refusal(window):
    ui, machine = window
    key(ui, 'RETURN', True)
    key(ui, 'KP_ENTER', True)
    assert ui.has_held_host_contacts and machine.edges == [(15, True)]
    ui.set_savestates(SimpleNamespace(slot=1, occupied_slots=frozenset))
    ui.set_input_enabled(False)
    proof = dict(ui._frozen_host_contacts)
    assert proof == {15: frozenset({'Enter', 'NumpadEnter'})}
    assert not ui._owners and not ui.keymap.pressed
    before = (list(machine.edges), set(machine.held), machine.guest_memory, machine.pending_requests)
    key(ui, 'RETURN', False)
    key(ui, 'KP_ENTER', False)
    post(ui, ui.pg.WINDOWFOCUSLOST)
    ui.set_input_enabled(False)
    assert ui.has_held_host_contacts and ui._frozen_host_contacts == proof
    key(ui, 'F2', True)
    assert ui.take_action() == 'save_state_requested'
    with pytest.raises(ValueError, match='host contacts held'):
        ui.release_state_inputs()
    assert ui._frozen_host_contacts == proof
    assert before == (machine.edges, machine.held, machine.guest_memory, machine.pending_requests)
    ui.close()
    ui.close()
    assert ui.closed and ui.has_held_host_contacts
    assert ui._frozen_host_contacts == proof
    assert before == (machine.edges, machine.held, machine.guest_memory, machine.pending_requests)


def test_running_state_release_clears_live_hold_without_creating_frozen_provenance(window):
    ui, machine = window
    key(ui, 'F7', True)
    assert ui.has_held_host_contacts
    assert ui.release_state_inputs() == []
    assert not ui.has_held_host_contacts and not ui._frozen_host_contacts
    assert machine.edges == [(7, True), (7, False)]
    ui.set_input_enabled(False)
    assert ui.release_state_inputs() == [] and not ui.has_held_host_contacts
    assert machine.edges == [(7, True), (7, False)]


@pytest.mark.parametrize('held', [False, True])
def test_stopped_input_gate_cannot_reopen_without_rebind(window, held):
    ui, machine = window
    if held:
        key(ui, 'F7', True)
    ui.set_input_enabled(False)
    before = (list(machine.edges), set(machine.held), dict(ui._frozen_host_contacts))
    with pytest.raises(ValueError, match='rebinding'):
        ui.set_input_enabled(True)
    assert before == (machine.edges, machine.held, ui._frozen_host_contacts)
    key(ui, 'F6', True)
    key(ui, 'F6', False)
    assert before == (machine.edges, machine.held, ui._frozen_host_contacts)


def test_release_state_inputs_releases_once_without_mutating_guest_data(window):
    ui, machine = window
    key(ui, 'RETURN', True)
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=button(ui, 'left_soft').center)
    before = (machine.guest_memory, machine.pending_requests)
    assert ui.release_state_inputs() == []
    assert sorted(machine.edges[2:]) == [(15, False), (18, False)]
    assert not machine.held
    assert ui.release_state_inputs() == []
    assert len(machine.edges) == 4 and before == (machine.guest_memory, machine.pending_requests)


@pytest.mark.parametrize('action', ['import_nvram', 'export_nvram', 'delete_nvram', 'open_firmware'])
def test_unsupported_menu_services_remain_notices_without_machine_effects(window, monkeypatch, action):
    ui, machine = window
    from phoneemu import host_actions

    def unexpected(*args, **kwargs):
        pytest.fail('Unsupported OT208 services must not launch file dialogs or touch storage')

    monkeypatch.setattr(host_actions, 'choose_nvram', unexpected)
    monkeypatch.setattr(host_actions, 'choose_firmware', unexpected)
    before = (machine.guest_memory, machine.pending_requests)
    ui._activate_host_action(action)
    assert ui.pump()
    assert ui.notice and ui._notice_deadline is None
    assert ui.take_action() is None and not machine.edges
    assert before == (machine.guest_memory, machine.pending_requests)


@pytest.mark.parametrize('action', ['import_nvram', 'export_nvram'])
def test_unlocked_nvram_menu_uses_shared_chooser(make_window, monkeypatch, action):
    from phoneemu import host_actions

    ui, machine = make_window(verified=True)
    choices = []
    monkeypatch.setattr(host_actions, 'choose_nvram',
                        lambda **options: choices.append(options) or 'phone.ppnv')
    ui.menu_open, ui.menu_group = True, 'nvram'
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=ui.nvram_items[action].center)
    assert choices == [dict(export=action == 'export_nvram', device_id='alcatel-ot208')]
    assert ui.take_action() == action + '_requested'
    assert ui.take_nvram_path() == 'phone.ppnv' and ui.take_nvram_path() is None
    assert not machine.edges


def test_unlocked_nvram_reset_waits_for_confirmation(make_window):
    ui, machine = make_window(verified=True)
    ui.menu_open, ui.menu_group = True, 'nvram'
    reset = ui.nvram_items['delete_nvram'].center
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=reset)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=reset)
    assert ui.delete_confirmation and ui.delete_focus == 1
    assert ui.take_action() is None
    post(ui, ui.pg.KEYDOWN, key=ui.pg.K_RETURN)  # Cancel is selected by default.
    assert not ui.delete_confirmation and ui.take_action() is None

    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=reset)
    post(ui, ui.pg.MOUSEBUTTONUP, button=1, pos=reset)
    post(ui, ui.pg.MOUSEBUTTONDOWN, button=1, pos=ui.delete_confirm_rect.center)
    assert ui.take_action() == 'delete_nvram_requested'
    assert not machine.edges


def test_strict_profile_blocks_sim_toggle_and_hidden_storage_effects(window):
    ui, machine = window
    assert ui.spec.text_input_supported is False
    assert 'allow_any' not in ui.MENU_NAMES and ui.sim_label == 'SIM unavailable'
    ui._activate_host_action('sim')
    assert not ui.host_commands
    post(ui, ui.pg.TEXTINPUT, text='*secret123#')
    key(ui, 'F9', True)
    key(ui, 'F9', False)
    for command in ('text_input', 'sim_toggle', 'import_nvram', 'export_nvram', 'delete_nvram'):
        ui.host_commands.append((command, 'test-only-unused-path'))
        assert ui.pump() and ui.take_action() is None
    assert not machine.edges
    assert machine.pending_requests == ('still-pending',)


@pytest.mark.parametrize('variant', ['alnl1-unlocked', 'original'])
def test_global_direct_typing_preference_keeps_ot208_keypad_input(make_window, variant):
    ui, machine = make_window(variant=variant, host_settings={'allow_any_input': True})
    assert 'allow_any' not in ui.menu_items and ui.allow_any is False
    assert ui.keymap.config['allow_any'] is False
    assert not ui.notice
    key(ui, '1', True)
    key(ui, '1', False)
    post(ui, ui.pg.TEXTINPUT, text='123')
    assert machine.edges == [(11, True), (11, False)]
    assert not ui.host_commands


def test_reset_is_a_host_action_and_still_available_after_guest_stops(window):
    ui, machine = window
    ui.set_input_enabled(False)
    ui._activate_host_action('reset')
    assert ui.pump() and ui.take_action() == 'reset_requested'
    assert ui.take_action() is None and not machine.edges


def test_original_variant_retains_historical_contacts_and_unknown_keys(make_window):
    ui, machine = make_window(variant='original')
    expected = {
        'left_soft': 7, 'select': 18, 'right_soft': 21, 'left': 16, 'send': 14, 'right': 3,
        **dict(zip('1234567890', (11, 4, 25, 10, 1, 22, 9, 2, 23, 0))), '*': 15, 'end': 17,
    }
    assert ui.keymap.logical_keys == expected
    assert not {'up', 'down', '#'} & {name for _, name, _ in ui.buttons}
    for scan, contact in [('F5', 7), ('F6', 21), ('RETURN', 18), ('F7', 15), ('ESCAPE', 17)]:
        key(ui, scan, True)
        key(ui, scan, False)
        assert machine.edges[-2:] == [(contact, True), (contact, False)]
    before = list(machine.edges)
    for scan in ('UP', 'DOWN', 'F8'):
        key(ui, scan, True)
        key(ui, scan, False)
    assert machine.edges == before


def test_cross_variant_rebind_is_rejected_before_old_guest_changes(window):
    ui, old = window
    key(ui, 'RETURN', True)
    with pytest.raises(ValueError, match='same selected firmware variant'):
        ui.rebind(HostOnlyMachine('original', native_frame()))
    assert ui.machine is old and old.edges == [(15, True)] and old.held == {15}


def test_verified_unlocked_slider_requires_confirmed_restart(make_window):
    ui, machine = make_window(verified=True)
    assert ui.optimization_mode == 'optimized-first'
    ui.optimization_draft = MODES.index('optimized-always')
    ui._apply_optimization()
    assert ui.optimization_confirmation
    assert ui.pump() and ui.take_action() is None
    ui._apply_optimization()
    assert ui.pump() and ui.take_action() == 'optimization_apply_requested'
    assert ui.take_optimization_request() == 'optimized-always'
    assert ui.take_optimization_request() is None
    assert machine.edges == []


def test_locked_slider_is_unavailable(make_window):
    ui, _ = make_window(variant='original')
    assert ui.optimization_mode is None
