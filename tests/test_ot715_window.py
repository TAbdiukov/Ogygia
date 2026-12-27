"""Host-only OT controls: no firmware execution or manufactured phone UI."""
from hashlib import sha256
from types import SimpleNamespace

from PIL import Image
import pytest

from ot715.display import OT715Window as CompatibilityWindow
from ot715.input import KEY_CONTACTS, Keypad
from ot715.window import OT715Window
from phoneemu.savestates import SlotStore
from phoneemu.window import SharedPhoneWindow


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
                     sim=SimpleNamespace(inserted=False, operator_name='Test'))
    ui.pg.event.clear()
    yield ui
    ui.close()


def post(ui, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, **fields))
    assert ui.pump()


def key_rect(ui, key):
    return next(rect for rect, name, _ in ui.buttons if name == key)


def test_display_compatibility_import_is_shared_shell_ot_adapter():
    assert CompatibilityWindow is OT715Window
    assert issubclass(OT715Window, SharedPhoneWindow)


def test_internet_menu_routes_toggle_to_ot715_session(window):
    assert window.screen.get_rect().contains(window.menu_tabs['internet'])
    assert list(window.internet_items) == ['internet_toggle', 'internet_gateway']
    assert window.internet_label == 'Enable Internet'
    window._activate_host_action('internet_toggle')
    assert window.pump()
    assert window.take_action() == 'internet_toggle_requested'
    window.set_internet_enabled(True)
    assert window.internet_label == 'Disable Internet'


@pytest.mark.parametrize('operation', ['import_nvram', 'export_nvram', 'delete_nvram'])
def test_nvram_commands_reach_session_with_selected_path(window, operation):
    path = None if operation == 'delete_nvram' else 'chosen.ppnv'
    window.host_commands.append((operation, path))
    assert window.pump()
    assert window.take_action() == operation + '_requested'
    assert window.take_nvram_path() == path and window.take_nvram_path() is None


def test_default_auto_fits_work_area_and_centers_once_without_recentering_resize(monkeypatch):
    from phoneemu import window_placement
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    area = (100, 50, 1280, 680)
    centers = []
    monkeypatch.setattr(window_placement, 'startup_work_area', lambda pg: area)
    monkeypatch.setattr(window_placement, 'center_initial_window', lambda pg, area: centers.append(area))
    ui = OT715Window(frame_display(), Keypad())
    try:
        assert ui.scale_mode == 'auto'
        assert all(actual <= limit for actual, limit in zip(ui.screen.get_size(),
                                                          window_placement.client_bounds(area)))
        assert ui.scale < 4 and centers == [area]
        ui.resize((1200, 800))
        ui.rebind(frame_display(), Keypad())
        assert centers == [area]
    finally:
        ui.close()


def test_personal_control_spans_the_three_column_keypad(window):
    personal = key_rect(window, 'personal')
    first, third = key_rect(window, '1'), key_rect(window, '3')
    assert personal.left == first.left and personal.right == third.right
    assert personal.height == first.height
    assert next(label for _, name, label in window.buttons if name == 'personal') == 'Personal'


def test_receiver_label_is_gray_smooth_and_keeps_the_original_contact(window):
    label = next(label for _, name, label in window.buttons if name == 'phone')
    image = window._render_key_label('phone', label)
    assert label == '📞' and image.get_size() == (22, 22)
    raw = window.pg.image.tobytes(image, 'RGBA')
    visible = [tuple(raw[i:i+4]) for i in range(0, len(raw), 4) if raw[i+3]]
    assert visible and all(r == g == b for r, g, b, _ in visible)
    assert any(0 < alpha < 255 for _, _, _, alpha in visible)
    image.fill('red')
    assert window._render_key_label('phone', label).get_at((0, 0)).a == 0
    post(window, window.pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, 'phone').center)
    assert window.keypad.held_keys == {'phone'}
    post(window, window.pg.MOUSEBUTTONUP, button=1, pos=key_rect(window, 'phone').center)
    assert not window.keypad.pressed


def test_ot_direct_typing_is_opt_in_and_routes_committed_text(window):
    pg = window.pg
    post(window, pg.TEXTINPUT, text='ignored')
    assert window.take_text_input() == []
    window.set_option('input.allow_any', True)
    post(window, pg.KEYDOWN, key=pg.K_a, scancode=pg.KSCAN_A, unicode='a')
    post(window, pg.TEXTINPUT, text='Abé 19+#')
    post(window, pg.KEYUP, key=pg.K_a, scancode=pg.KSCAN_A)
    assert window.take_text_input() == ['Abé 19+#']
    assert window.take_text_input() == []
    assert not window.keypad.pressed and not window.notice


def test_ot_direct_typing_digits_are_text_but_numpad_remains_physical(window):
    pg = window.pg
    window.set_option('input.allow_any', True)
    post(window, pg.KEYDOWN, key=pg.K_2, scancode=pg.KSCAN_2, unicode='2')
    post(window, pg.TEXTINPUT, text='2')
    post(window, pg.KEYUP, key=pg.K_2, scancode=pg.KSCAN_2)
    assert window.take_text_input() == ['2'] and window.keypad.transitions == 0
    post(window, pg.KEYDOWN, key=pg.K_KP2, scancode=pg.KSCAN_KP2, unicode='2')
    post(window, pg.TEXTINPUT, text='2')
    assert window.keypad.held_keys == {'8'}
    assert window.take_text_input() == []
    post(window, pg.KEYUP, key=pg.K_KP2, scancode=pg.KSCAN_KP2)
    assert not window.keypad.pressed


def test_ot_direct_typing_releases_old_keys_and_clears_text_on_disable_reset_save(window):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_2, unicode='2')
    window.set_option('input.allow_any', True)
    window.pump()
    assert not window.keypad.pressed
    for operation in ('disable', 'save', 'reset'):
        window.set_option('input.allow_any', True)
        post(window, pg.TEXTINPUT, text='old')
        if operation == 'disable':
            window.set_option('input.allow_any', False)
        elif operation == 'save':
            window.release_state_inputs()
        else:
            window.rebind(window.display.source, window.keypad, sim=window.sim)
        assert window.take_text_input() == []


@pytest.mark.parametrize('size', [(380, 440), (640, 480), (800, 600), (1280, 720)])
@pytest.mark.parametrize('native', [(100, 150), (160, 104)])
def test_small_and_large_layouts_keep_controls_and_integer_lcd_visible(window, size, native):
    window.display.source = frame_display(native)
    window.set_scale('auto')
    window.resize(size)
    window.present()
    bounds = window.screen.get_rect()
    minimum = window.layout_size(window.scale)
    assert bounds.size == tuple(max(requested, natural) for requested, natural in zip(size, minimum))
    assert bounds.contains(window.lcd_rect)
    controls = [rect for rect, _, _ in window.buttons] + list(window.menu_tabs.values())
    for index, rect in enumerate(controls):
        assert bounds.contains(rect) and rect.height >= 24
        assert not rect.colliderect(window.lcd_rect)
        assert all(not rect.colliderect(other) for other in controls[index + 1:])
    assert window.lcd_rect.size == tuple(n * window.scale for n in native)
    rgb = window.display.frames['main'].image
    expected = rgb.resize(window.lcd_rect.size, Image.Resampling.NEAREST).tobytes()
    assert window.pg.image.tobytes(window.screen.subsurface(window.lcd_rect), 'RGB') == expected
    assert bounds.contains(window.footer_rect) and bounds.contains(window.status_rect)
    assert bounds.contains(window.help_rect)
    assert max(rect.bottom for rect, _, _ in window.buttons) < window.status_rect.top
    assert not window.footer_rect.colliderect(window.lcd_rect)
    assert window.FOOTER_TEXT == 'With 🩶 by Tim Abdiukov'
    footer = window.pg.image.tobytes(window.screen.subsurface(window.footer_rect), 'RGB')
    assert len(set(zip(footer[0::3], footer[1::3], footer[2::3]))) > 2


def test_shared_emulation_controls_keep_model_specific_capabilities_and_printed_labels(window):
    labels = {key: label for _, key, label in window.buttons}
    assert labels['select'] == 'OK' and labels['back'] == 'C'
    assert labels['phone'] == '📞'
    assert set(window.toolbar_actions) == {'reset', 'sim'}
    assert set(window.menu_items) == {'scale', 'numpad', 'allow_any', 'hack:cyberpoint', 'rotation',
                                      'save_state', 'state_slot', 'load_state', 'optimizations'}
    pg = window.pg
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.menu_button.center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=window.menu_button.center)
    assert window.menu_open and not window.keypad.pressed
    for rect in (window.scale_auto_rect, window.scale_minus_rect,
                 window.scale_edit_rect, window.scale_plus_rect):
        assert window.menu_rect.contains(rect)
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.scale_plus_rect.center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=window.scale_plus_rect.center)
    assert window.scale_mode == 3 and not window.keypad.pressed


def open_hacks(window):
    pg = window.pg
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.menu_button.center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=window.menu_button.center)
    assert window.menu_open and window.menu_group == 'emulation'
    assert window.hack_items['cyberpoint'] == window.menu_items['hack:cyberpoint']


def test_emulation_scale_feedback_stays_below_optimization_controls(window):
    open_hacks(window)
    window.present()
    section = window.menu_items['optimizations']
    pixels = window.screen.subsurface(section)
    initial = window.pg.image.tobytes(pixels, 'RGB')

    window.set_notice('Saved phone data.')
    window.present()
    assert window.pg.image.tobytes(pixels, 'RGB') == initial

    footer = window.pg.Rect(section.left, section.bottom, section.width,
                           window.menu_rect.bottom - section.bottom - 7)
    footer_pixels = window.screen.subsurface(footer)
    blank = window.pg.image.tobytes(footer_pixels, 'RGB')
    window._edit_scale()
    window.scale_text = '0'
    assert not window._commit_scale()
    window.present()
    assert window.pg.image.tobytes(footer_pixels, 'RGB') != blank
    assert window.pg.image.tobytes(pixels, 'RGB') == initial


def test_keyboard_slot_selection_keeps_earlier_save_and_retargets_later_load(window, tmp_path):
    machine = SimpleNamespace(model_id='alcatel-ot715', firmware=SimpleNamespace(sha256='a' * 64))
    store = SlotStore(machine, tmp_path)
    store.path.parent.mkdir(parents=True)
    (store.path.parent / 'slot5.ppst').write_bytes(b'archive presence')
    window.set_savestates(store)
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_F2)
    open_hacks(window)
    window.menu_focus = window.MENU_NAMES.index('state_slot')
    post(window, pg.KEYDOWN, key=pg.K_LEFT)
    assert window.state_slot == 5
    post(window, pg.KEYDOWN, key=pg.K_RETURN)
    assert window.MENU_NAMES[window.menu_focus] == 'save_state'
    post(window, pg.KEYDOWN, key=pg.K_DOWN)
    post(window, pg.KEYDOWN, key=pg.K_RETURN)
    assert window.take_action() == 'save_state_requested' and store.slot == 1
    window.set_savestates(store)
    assert window.state_slot == 5
    assert window.pump()
    assert window.take_action() == 'load_state_requested' and store.slot == 5
    assert not window.menu_open and not window.keypad.pressed


def test_cyberpoint_hack_is_opt_in_and_checkmark_follows_successful_machine(window):
    assert window.hack_enabled == {'cyberpoint': False}
    open_hacks(window)
    rect = window.hack_items['cyberpoint']
    detail_pos = (rect.left + 48, rect.bottom - 10)
    post(window, window.pg.MOUSEBUTTONDOWN, button=1, pos=detail_pos)
    post(window, window.pg.MOUSEBUTTONUP, button=1, pos=detail_pos)
    assert window.take_action() == 'enable_cyberpoint_requested'
    assert not window.menu_open and not window.hack_enabled['cyberpoint']
    assert not window.keypad.pressed

    # The active state changes only after the CLI installs its replacement.
    window.set_cyberpoint_enabled(True)
    window.rebind(frame_display(), Keypad(), sim=window.sim)
    assert window.hack_enabled['cyberpoint']
    open_hacks(window)
    window.menu_focus = window.MENU_NAMES.index('hack:cyberpoint')
    post(window, window.pg.KEYDOWN, key=window.pg.K_RETURN)
    assert window.take_action() == 'disable_cyberpoint_requested'
    assert window.hack_enabled['cyberpoint'] and not window.keypad.pressed
    window.set_cyberpoint_enabled(False)
    assert not window.hack_enabled['cyberpoint']


@pytest.mark.parametrize('rotation, native_down', [(0, 'down'), (90, 'right'),
                                                  (180, 'up'), (270, 'left')])
def test_cyberpoint_toggle_reset_with_delayed_mouse_release_retains_rotation_and_routes_keys(
        window, rotation, native_down):
    pg = window.pg
    window.rotate_image(rotation // 90)
    open_hacks(window)
    checkbox = window.hack_items['cyberpoint']
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=checkbox.center)
    assert window.take_action() == 'enable_cyberpoint_requested'
    assert not window.hack_enabled['cyberpoint']
    assert not window.menu_open
    assert not window.restart_requested and window._mouse_button_held

    # A real mouse release may arrive after the CLI has installed the reset
    # machine. Rebinding preserves its latch so it cannot become a keypad click.
    replacement_keys = Keypad()
    window.rebind(frame_display(), replacement_keys, sim=window.sim)
    window.set_cyberpoint_enabled(True)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=checkbox.center)
    assert window.rotation == rotation and window.hack_enabled['cyberpoint']
    assert not window.menu_open
    assert not window._mouse_button_held and not replacement_keys.pressed
    post(window, pg.KEYDOWN, key=pg.K_DOWN)
    assert replacement_keys.held_keys == {native_down}
    post(window, pg.KEYUP, key=pg.K_DOWN)
    assert not replacement_keys.pressed
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, 'down').center)
    assert replacement_keys.held_keys == {native_down}
    post(window, pg.MOUSEBUTTONUP, button=1, pos=key_rect(window, 'down').center)
    assert not replacement_keys.pressed and replacement_keys.transitions == 4
    assert window.take_action() is None


def test_cyberpoint_section_keyboard_skips_heading_and_never_presses_phone(window):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_2, unicode='2')
    assert window.keypad.held_keys == {'2'}
    open_hacks(window)
    assert not window.keypad.pressed
    assert 'hack' not in window.MENU_NAMES
    window.menu_focus = window.MENU_NAMES.index('rotation')
    for key in (pg.K_DOWN, pg.K_TAB):
        post(window, pg.KEYDOWN, key=key)
        post(window, pg.KEYUP, key=key)
        assert window.menu_open and window.MENU_NAMES[window.menu_focus] == 'hack:cyberpoint'
        post(window, pg.KEYDOWN, key=pg.K_UP)
        post(window, pg.KEYUP, key=pg.K_UP)
        assert window.MENU_NAMES[window.menu_focus] == 'rotation'
    post(window, pg.KEYDOWN, key=pg.K_DOWN)
    post(window, pg.KEYUP, key=pg.K_DOWN)
    post(window, pg.KEYDOWN, key=pg.K_DOWN)
    post(window, pg.KEYUP, key=pg.K_DOWN)
    assert window.MENU_NAMES[window.menu_focus] == 'state_slot'
    assert window.hack_items['cyberpoint'].bottom < window.menu_items['state_slot'].top
    post(window, pg.KEYDOWN, key=pg.K_ESCAPE)
    post(window, pg.KEYUP, key=pg.K_ESCAPE)
    assert not window.menu_open
    assert not window.keypad.pressed and window.take_action() is None


def test_cyberpoint_heading_click_is_noninteractive_and_outside_click_is_consumed(window):
    pg = window.pg
    open_hacks(window)
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.hack_heading_rect.center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=window.hack_heading_rect.center)
    assert window.menu_open and not window.hack_enabled['cyberpoint']
    assert window.take_action() is None
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, 'personal').center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=key_rect(window, 'personal').center)
    assert not window.menu_open and not window.keypad.pressed
    assert window.take_action() is None


@pytest.mark.parametrize('size', [(380, 440), (640, 480), (1280, 720)])
def test_cyberpoint_direct_section_fits_small_large_and_rotated_windows(window, size):
    window.set_scale('auto')
    window.resize(size)
    for angle in (0, 90, 180, 270):
        window.rotation = angle
        window._apply_zoom()
        if window.menu_open:
            window._close_menu()
        open_hacks(window)
        window.present()
        bounds = window.screen.get_rect()
        assert bounds.contains(window.menu_rect)
        assert window.menu_rect.contains(window.hack_heading_rect)
        assert all(window.menu_rect.contains(rect) for rect in window.hack_items.values())
        assert all(window.menu_rect.contains(rect) for rect in window.menu_rows)
        assert window.hack_heading_rect.bottom <= window.hack_items['cyberpoint'].top
        assert not hasattr(window, 'hack_menu_rect')


def test_cyberpoint_hack_caption_and_reset_storage_explanation(window, monkeypatch):
    rendered, original = [], window.small.render

    def observe(text, *args, **kwargs):
        rendered.append(text)
        return original(text, *args, **kwargs)

    monkeypatch.setattr(window.small, 'render', observe)
    open_hacks(window)
    window.dirty = True
    window.present()
    heading = rendered.index('Hacks')
    option = rendered.index('Enable Cyberpoint game')
    note = rendered.index('Restarts phone. Keeps saved data.')
    assert heading < option < note
    with pytest.raises(ValueError, match='boolean'):
        window.set_cyberpoint_enabled(1)


@pytest.mark.parametrize('key', ['0', '1', '*', '#', 'up', 'down', 'left', 'right', 'select', 'back', 'phone', 'personal'])
def test_clickable_phone_keys_use_original_contacts_and_release_outside(window, key):
    pg = window.pg
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, key).center)
    assert window.keypad.pressed == set(KEY_CONTACTS[key])
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-20, -20))
    assert not window.keypad.pressed


@pytest.mark.parametrize('direction', ['up', 'down'])
def test_regular_navigation_keeps_keyboard_mouse_ownership_without_volume_aliases(window, direction):
    pg = window.pg
    assert not {'volume_up', 'volume_down'} & window.keymap.logical_keys.keys()
    assert not any(name.startswith('volume_') for _, name, _ in window.buttons)
    keyboard = pg.K_UP if direction == 'up' else pg.K_DOWN
    post(window, pg.KEYDOWN, key=keyboard, unicode='')
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, direction).center)
    assert window.keypad.held_keys == {direction}
    assert window.keypad.pressed == set(KEY_CONTACTS[direction])
    assert window.keypad.transitions == 1
    post(window, pg.KEYUP, key=keyboard)
    assert window.keypad.held_keys == {direction}
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1))
    assert not window.keypad.held_keys and window.keypad.transitions == 2


@pytest.mark.parametrize('arrangement', ['original', 'phone'])
@pytest.mark.parametrize('key_name,scan_name', [
    ('KP_PLUS', 'KP_PLUS'), ('KP_MINUS', 'KP_MINUS'),
    ('PAGEUP', 'PAGEUP'), ('PAGEDOWN', 'PAGEDOWN'),
])
def test_ot_does_not_turn_volume_shortcuts_into_navigation(window, arrangement, key_name, scan_name):
    pg = window.pg
    window.set_option('input.numpad_arrangement', arrangement)
    window.pump()
    key, scan = getattr(pg, 'K_' + key_name), getattr(pg, 'KSCAN_' + scan_name)
    symbol = '+' if key_name == 'KP_PLUS' else '-' if key_name == 'KP_MINUS' else ''
    post(window, pg.KEYDOWN, key=key, scancode=scan, unicode=symbol)
    post(window, pg.KEYUP, key=key, scancode=scan)
    assert not window.keypad.held_keys and not window.keypad.pressed
    assert window.keypad.transitions == 0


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


def test_f10_and_phone_button_share_matrix_ownership_without_host_call_action(window):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_F10, unicode='')
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, 'phone').center)
    assert window.keypad.pressed == set(KEY_CONTACTS['phone'])
    assert window.keypad.transitions == 1
    assert window.take_action() is None
    post(window, pg.KEYUP, key=pg.K_F10)
    assert window.keypad.held_keys == {'phone'}
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1))
    assert not window.keypad.pressed and window.keypad.transitions == 2
    assert window.take_action() is None


def test_shared_numpad_policy_uses_physical_contact_and_releases_on_live_change(window):
    pg = window.pg
    # Physical position wins over NumLock's translated symbol and typed text.
    post(window, pg.KEYDOWN, key=pg.K_HOME, scancode=pg.KSCAN_KP7, unicode='7')
    assert window.keypad.held_keys == {'1'}
    window.set_option('input.numpad_arrangement', 'original')
    window.pump()
    assert not window.keypad.held_keys
    post(window, pg.KEYUP, key=pg.K_KP7, scancode=pg.KSCAN_KP7)
    post(window, pg.KEYDOWN, key=pg.K_HOME, scancode=pg.KSCAN_KP7, unicode='1')
    assert window.keypad.held_keys == {'7'}
    post(window, pg.KEYUP, key=pg.K_END, scancode=pg.KSCAN_KP7)
    assert not window.keypad.held_keys


def test_state_shortcuts_queue_actions_without_inserting_phone_keys(window):
    pg = window.pg
    for key in (pg.K_F3, pg.K_F2, pg.K_F4):
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=key, unicode=''))
        pg.event.post(pg.event.Event(pg.KEYUP, key=key))
    window.pump()
    assert window.state_slot == 2 and not window.keypad.held_keys
    assert window.take_action() == 'next_state_slot_requested'
    window.pump()
    assert window.take_action() == 'save_state_requested'
    window.pump()
    assert window.take_action() == 'load_state_requested'
    assert not window.keypad.transitions


@pytest.mark.parametrize('action', ['attach_at_cable_requested', 'detach_at_cable_requested'])
def test_serial_cable_actions_request_reset_without_changing_phone_keys(window, action):
    window.host_commands.append(action)
    assert window.pump()
    assert window.take_action() == action
    assert window.take_action() is None
    assert window.status == 'Rebooting phone. Saved phone data is retained.'
    assert not window.keypad.pressed and not window.keypad.transitions


def test_save_state_releases_window_contacts_and_preserves_other_key_sources(window):
    window.keypad.press('3')
    post(window, window.pg.KEYDOWN, key=window.pg.K_RETURN, unicode='')
    assert window.keypad.held_keys == {'3', 'select'}
    assert window.release_state_inputs() == []
    assert window.keypad.held_keys == {'3'} and not window._owners


def test_rotation_controls_default_on_and_preserve_asymmetric_firmware_frame(window):
    original = window.display.frames['main']
    pixels, digest = original.image.tobytes(), original.digest
    assert window.rotation_controls and window.rotation_buttons and window.rotation == 0
    pg = window.pg
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.rotation_buttons['right'].center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1))
    assert window.rotation == 90 and window.lcd_rect.size == (300, 200)
    expected = original.image.transpose(Image.Transpose.ROTATE_270).resize((300, 200), Image.Resampling.NEAREST)
    assert pg.image.tobytes(window.screen.subsurface(window.lcd_rect), 'RGB') == expected.tobytes()
    assert original.image.tobytes() == pixels and original.digest == digest
    assert window.take_action() is None and not window.keypad.transitions
    window.rebind(frame_display(), Keypad(), sim=window.sim)
    assert window.rotation == 90 and window.rotation_controls
    assert window.display.config['rotation'] == 90


@pytest.mark.parametrize('width, rotated_scale', [(900, 3), (960, 4)])
def test_rotating_at_four_x_fits_the_landscape_view_and_restores_portrait_zoom(window, width, rotated_scale):
    window.resize((width, 800))
    window.set_scale(4)
    assert window.lcd_rect.size == (400, 600)
    original = window.display.frames['main'].image

    window.rotate_image(1)
    window.present()
    assert window.scale_mode == window.display.config['scale'] == 4
    assert window.scale == rotated_scale
    assert window.lcd_rect.size == (150 * rotated_scale, 100 * rotated_scale)
    assert all(actual <= available for actual, available in zip(window.screen.get_size(), (width, 800)))
    expected = original.transpose(Image.Transpose.ROTATE_270).resize(
        window.lcd_rect.size, Image.Resampling.NEAREST)
    assert window.pg.image.tobytes(window.screen.subsurface(window.lcd_rect), 'RGB') == expected.tobytes()

    window.rotate_image(-1)
    assert window.rotation == 0 and window.scale == 4
    assert window.lcd_rect.size == (400, 600)


def test_rotating_ot715_auto_zoom_does_not_jump_from_five_to_six(window):
    window.resize((1500, 1000))
    window.set_scale('auto')
    assert window.scale == 5

    for _ in range(2):
        window.rotate_image(1)
        window.poll()
        window.present()
        assert window.rotation == 90 and window.scale == 5
        assert window.fit_scale(window.available_bounds) == 6
        assert window.scale_mode == window.display.config['scale'] == 'auto'
        window.rotate_image(-1)
        assert window.rotation == 0 and window.scale == 5

    window.rotate_image(1)
    window.resize((1500, 1000))
    assert window.scale == 6


def test_rotating_ot715_auto_zoom_restores_five_after_fitting_landscape_at_four(window):
    window.resize((1000, 1000))
    window.set_scale('auto')
    assert window.scale == 5

    for _ in range(2):
        window.rotate_image(1)
        assert window.rotation == 90 and window.scale == 4
        window.rotate_image(-1)
        assert window.rotation == 0 and window.scale == 5


def test_host_settings_supply_shared_keyboard_and_rotation_preferences(monkeypatch):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    ui = OT715Window(frame_display(), Keypad(), scale=1,
                     host_settings={'numpad_arrangement': 'original', 'rotation_controls': False, 'rotation': 270})
    try:
        assert ui.numpad_arrangement == 'original' and ui.rotation == 270
        assert ui.lcd_rect.size == (150, 100) and not ui.rotation_controls and not ui.rotation_buttons
    finally:
        ui.close()


@pytest.mark.parametrize('rotation,target', [(0, 'up'), (90, 'left'), (180, 'down'), (270, 'right')])
def test_rotated_dpad_has_independent_original_matrix_owners(window, rotation, target):
    pg = window.pg
    window.rotate_image(rotation // 90)
    window.pump()
    post(window, pg.KEYDOWN, key=pg.K_UP)
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=key_rect(window, 'up').center)
    assert window.keypad.held_keys == {target}
    assert window.keypad.pressed == set(KEY_CONTACTS[target])
    assert window.keypad.transitions == 1
    post(window, pg.KEYUP, key=pg.K_UP)
    assert window.keypad.held_keys == {target}
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(-1, -1))
    assert not window.keypad.pressed and window.keypad.transitions == 2


def test_rotating_held_ot_direction_preserves_other_matrix_sources_and_rebind_latches(window):
    pg = window.pg
    window.keypad.press('3')
    post(window, pg.KEYDOWN, key=pg.K_UP)
    post(window, pg.KEYDOWN, key=pg.K_BACKSPACE)
    window.rotate_image(1)
    window.pump()
    assert window.keypad.held_keys == {'3', 'back'}
    assert not window._direction_owners[next(iter(window._direction_owners))][1]
    post(window, pg.KEYDOWN, key=pg.K_UP, repeat=True)
    assert window.keypad.held_keys == {'3', 'back'}
    # A queued physical release survives reset/rebind, and no old contact is
    # delivered to the replacement phone. Rotation remains a host preference.
    pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_UP))
    old = window.keypad
    replacement = Keypad()
    window.rebind(frame_display(), replacement, sim=window.sim)
    window.pump()
    assert old.held_keys == {'3'} and not replacement.held_keys
    assert not window._direction_owners and window.rotation == 90
    post(window, pg.KEYDOWN, key=pg.K_UP)
    assert replacement.held_keys == {'left'}
    window.release_state_inputs()
    assert not replacement.pressed and not window._direction_owners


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
    window.menu_open, window.menu_group = True, 'sim'
    pg, pos = window.pg, window.toolbar_actions['sim'].center
    for _ in range(2):
        window.menu_open, window.menu_group = True, 'sim'
        post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() == ('eject_sim_requested' if inserted else 'insert_sim_requested')
    assert window.sim.inserted == inserted and not window.keypad.pressed
    old_keypad = window.keypad
    replacement = Keypad()
    window.rebind(SimpleNamespace(frames={}), replacement,
                  sim=SimpleNamespace(inserted=not inserted, operator_name='Test'))
    window.menu_open, window.menu_group = True, 'sim'
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() is None
    post(window, pg.MOUSEBUTTONUP, button=1, pos=pos)
    window.menu_open, window.menu_group = True, 'sim'
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() == ('insert_sim_requested' if inserted else 'eject_sim_requested')
    assert not old_keypad.pressed and not replacement.pressed


def test_reset_and_disabled_sim_are_host_actions_without_phone_keys(window):
    pg = window.pg
    window.rebind(frame_display(), Keypad(), sim=None)
    assert not window.sim_available and window.sim_label == 'SIM unavailable'
    window.menu_open, window.menu_group = True, 'sim'
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.toolbar_actions['sim'].center)
    assert window.take_action() is None
    post(window, pg.MOUSEBUTTONUP, button=1, pos=(0, 0))
    post(window, pg.KEYDOWN, key=pg.K_F9, unicode='')
    assert window.take_action() is None
    window.menu_open, window.menu_group = True, 'phone'
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.toolbar_actions['reset'].center)
    assert window.take_action() == 'reset_requested'
    assert not window.keypad.pressed


def test_reset_mouse_latch_survives_rebind_until_real_release(window):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1')
    pos = window.toolbar_actions['reset'].center
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.menu_tabs['phone'].center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=window.menu_tabs['phone'].center)
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() == 'reset_requested' and not window.keypad.pressed
    old = window.keypad
    replacement = Keypad()
    window.rebind(frame_display(), replacement, sim=window.sim)
    pos = window.toolbar_actions['reset'].center
    window.menu_open, window.menu_group = True, 'phone'
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() is None
    post(window, pg.MOUSEBUTTONUP, button=1, pos=pos)
    window.menu_open, window.menu_group = True, 'phone'
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=pos)
    assert window.take_action() == 'reset_requested'
    assert not old.pressed and not replacement.pressed


def test_rebind_releases_old_phone_and_retains_zoom_size_notice_independence(window):
    pg = window.pg
    window.set_scale('auto')
    window.resize((640, 600))
    size = window.screen.get_size()
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1')
    old = window.keypad
    window.set_notice('Cannot save phone storage')
    window.set_status('Phone is running')
    assert window.notice == 'Cannot save phone storage'
    window.present()
    replacement = Keypad()
    window.rebind(SimpleNamespace(frames={}), replacement, sim=window.sim)
    assert not old.pressed and not replacement.pressed
    assert window.screen.get_size() == size and window.scale_mode == 'auto'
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
    assert window.pump()
    assert window.screen.get_size() == tuple(max(requested, natural) for requested, natural
                                             in zip((640, 480), window.layout_size(3)))
    assert window.scale == 3
    assert window.lcd_rect.bottom < window.status_rect.top
    expected = window.display.frames['main'].image.resize(window.lcd_rect.size, Image.Resampling.NEAREST)
    assert pg.image.tobytes(window.screen.subsurface(window.lcd_rect), 'RGB') == expected.tobytes()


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


def test_scale_menu_resize_failure_closes_display_and_releases_owned_keys(window, monkeypatch):
    pg = window.pg
    post(window, pg.KEYDOWN, key=pg.K_1, unicode='1')
    # Opening the shared menu releases phone ownership; the failed zoom must
    # also close SDL cleanly rather than leaking a partially usable window.
    post(window, pg.MOUSEBUTTONDOWN, button=1, pos=window.menu_button.center)
    post(window, pg.MOUSEBUTTONUP, button=1, pos=window.menu_button.center)
    assert not window.keypad.pressed
    def fail(*args, **kwargs):
        raise pg.error('video mode unavailable')
    monkeypatch.setattr(pg.display, 'set_mode', fail)
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=window.scale_plus_rect.center))
    with pytest.raises(OSError, match='OT715 display resize failed: video mode unavailable'):
        window.pump()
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


@pytest.mark.parametrize('finished', [False, True], ids=['in-flight', 'completed'])
def test_transfer_session_handles_sdl_quit_with_a_pending_progress_update(window, finished):
    from phoneemu.file_transfer import FileTransferSession

    receipt = {'status': 'PASS'} if finished else None
    session = FileTransferSession(window, None, lambda _: 'Saved ringtone')
    session.backend = SimpleNamespace(
        progress=dict(filename='Ringtone.seq', stage='done' if finished else 'sending'),
        last_result=receipt, after_run=lambda result: result)
    pg = window.pg
    pg.event.post(pg.event.Event(pg.QUIT))
    assert not window.pump() and not pg.display.get_init()

    assert session.after_run('window_closed') == 'window_closed'
    assert session.receipts == ([receipt] if finished else [])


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
