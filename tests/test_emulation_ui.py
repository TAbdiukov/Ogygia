"""Live SDL settings use host events without synthesizing handset pixels."""
import pytest

from w5200.display import Display, PygameUI


@pytest.fixture
def ui(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    import pygame
    pygame.display.quit()
    display = Display({"scale": "auto", "show_secondary": True,
                       "dump_frames": False, "startup_logo": False}, tmp_path)
    for secondary in (False, True):
        display.capture(lambda address, size: bytes(size), secondary=secondary)
    window = PygameUI(display, host_settings={'screen_palette': 'grayscale'})
    pygame.event.clear()
    try:
        yield window
    finally:
        window.close()


def click(ui, rect):
    group = 'sim' if rect == ui.sim_button else 'phone'
    if rect is ui.delete_button and (not ui.menu_open or ui.menu_group != 'nvram'):
        click(ui, ui.menu_tabs['nvram'])
    elif rect in ui.toolbar_actions.values() and (not ui.menu_open or ui.menu_group != group):
        click(ui, ui.menu_tabs[group])
    ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    ui.pg.event.post(ui.pg.event.Event(ui.pg.MOUSEBUTTONUP, button=1, pos=rect.center))
    return ui.poll()


def text(ui, value):
    ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text=value))
    return ui.poll()


def key(ui, key, scan, *, down=True, **extra):
    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN if down else ui.pg.KEYUP,
                                     key=key, scancode=scan, mod=0, **extra))
    return ui.poll()


def assert_visible(ui):
    canvas = ui.screen.get_rect()
    assert canvas.contains(ui.main_rect.inflate(6, 6))
    if ui.secondary_rect:
        assert canvas.contains(ui.secondary_rect.inflate(6, 6))
        assert ui.secondary_rect.bottom < ui.status_rect.top
    assert canvas.contains(ui.status_rect)
    assert ui.main_rect.bottom < ui.status_rect.top
    assert canvas.contains(ui.sim_button)
    assert all(canvas.contains(rect) for rect, _, _ in ui.buttons)
    assert max(rect.bottom for rect, _, _ in ui.buttons) < canvas.height - 48
    assert len(ui.buttons) == 28


def assert_largest_auto_fit(ui, bounds):
    """Room for status/footer is part of Auto's usable LCD area."""
    assert ui.scale == ui.fit_scale(bounds)
    assert all(natural <= available for natural, available in zip(ui.layout_size(ui.scale), bounds))
    assert any(natural > available for natural, available in zip(ui.layout_size(ui.scale + 1), bounds))
    assert_visible(ui)


@pytest.mark.parametrize("size,scale", [((640, 720), 2), ((1000, 1000), 4),
                                        ((1600, 1200), 5), ((492, 552), 1)])
def test_auto_chooses_largest_integer_scale_and_resize_keeps_controls(ui, size, scale):
    assert ui.fit_scale(size) == scale
    ui.pg.event.post(ui.pg.event.Event(ui.pg.VIDEORESIZE, size=size, w=size[0], h=size[1]))
    assert ui.poll() == []
    assert ui.scale == scale
    assert ui.screen.get_size() == tuple(max(requested, minimum)
                                         for requested, minimum in zip(size, ui.layout_size(scale)))
    assert_visible(ui)
    ui.present()
    for name, rect in (("main", ui.main_rect), ("secondary", ui.secondary_rect)):
        image = ui.display.frames[name].image.convert("RGB")
        source = ui.pg.image.frombytes(image.tobytes(), image.size, "RGB")
        expected = ui.pg.transform.scale(source, rect.size)
        assert ui.pg.image.tobytes(ui.screen.subsurface(rect), "RGB") == ui.pg.image.tobytes(expected, "RGB")


def test_tiny_resize_preserves_minimum_accessible_keypad_and_fixed_zoom(ui):
    ui.resize((100, 100))
    assert ui.scale == 1
    assert_visible(ui)
    ui.set_option("display.scale", 3)
    ui.resize((100, 100))
    assert ui.scale == 3
    assert ui.screen.get_size() == ui.layout_size(3)
    assert_visible(ui)


def test_live_secondary_toggle_keeps_guest_frames_and_reflows_auto(ui):
    ui.resize((1200, 1000))
    original = dict(ui.display.frames)
    assert click(ui, ui.menu_button) == []
    assert click(ui, ui.menu_items['secondary']) == []
    assert ui.secondary_rect is None
    assert ui.scale == 5
    assert list(ui.host_commands) == [("set_option", "display.show_secondary", False)]
    assert click(ui, ui.menu_items['secondary']) == []
    assert ui.secondary_rect is not None and ui.scale == 4
    assert ui.display.frames == original
    assert_visible(ui)


def test_opening_menu_releases_held_controls_and_blocks_phone_and_sim_input(ui):
    pg = ui.pg
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7) == [(6, 1, "Numpad7")]
    assert click(ui, ui.menu_button) == [(6, 0, "Numpad7")]
    assert key(ui, pg.K_F9, pg.KSCAN_F9) == []
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7) == []
    assert text(ui, "w") == []
    assert not ui.keymap.pressed and not ui.host_commands
    assert key(ui, pg.K_ESCAPE, pg.KSCAN_ESCAPE) == []
    assert ui.menu_open is False
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7, down=False) == []
    assert not ui.keymap.pressed


def test_scale_and_numpad_controls_share_column_edges(ui):
    names = ('scale', 'numpad', 'secondary', 'allow_any', 'rotation', 'state_slot')
    rows = [ui.menu_items[name] for name in names]
    assert all(upper.bottom < lower.top for upper, lower in zip(rows, rows[1:]))
    assert ui.scale_auto_rect.left == ui.numpad_original_rect.left
    assert ui.scale_plus_rect.right == ui.numpad_phone_rect.right
    assert ui.scale_plus_rect.right == ui.state_slot_buttons[-1].right
    for row, controls in (
        ("scale", (ui.scale_auto_rect, ui.scale_minus_rect, ui.scale_edit_rect, ui.scale_plus_rect)),
        ("numpad", (ui.numpad_original_rect, ui.numpad_phone_rect)),
    ):
        assert all(ui.menu_items[row].contains(rect) for rect in controls)
        assert all(left.right < right.left for left, right in zip(controls, controls[1:]))


def test_dropdown_scale_editor_applies_numeric_value_without_guest_input(ui):
    pg = ui.pg
    click(ui, ui.menu_button)
    click(ui, ui.scale_edit_rect)
    assert text(ui, "6") == []
    assert ui.scale_text == "6"
    assert key(ui, pg.K_RETURN, pg.KSCAN_RETURN) == []
    assert ui.scale_mode == 6 and ui.scale == 6
    assert list(ui.host_commands) == [("set_option", "display.scale", 6)]
    assert_visible(ui)
    click(ui, ui.scale_auto_rect)
    assert ui.scale_mode == "auto"
    assert list(ui.host_commands)[-1] == ("set_option", "display.scale", "auto")


def test_scale_editor_rejects_zero_and_keeps_error_until_corrected(ui):
    pg = ui.pg
    click(ui, ui.menu_button)
    click(ui, ui.scale_edit_rect)
    text(ui, "0")
    key(ui, pg.K_RETURN, pg.KSCAN_RETURN)
    assert ui.scale_editing and ui.scale_error
    assert not ui.host_commands
    key(ui, pg.K_BACKSPACE, pg.KSCAN_BACKSPACE)
    text(ui, "2")
    key(ui, pg.K_RETURN, pg.KSCAN_RETURN)
    assert ui.scale == 2 and not ui.scale_error and not ui.scale_editing


def test_outside_menu_click_is_consumed_instead_of_pressing_covered_phone_key(ui):
    ui.resize((1000, 1000))
    digit = next(rect for rect, logical, _ in ui.buttons if logical == "Digit7")
    click(ui, ui.menu_button)
    assert not ui.menu_rect.collidepoint(digit.center)
    assert click(ui, digit) == []
    assert not ui.menu_open and ui.mouse_key is None
    assert click(ui, digit) == [(8, 1, "Virtual:Digit7"), (8, 0, "Virtual:Digit7")]


def test_text_is_opt_in_and_original_mapped_keys_do_not_also_type(ui):
    pg = ui.pg
    key(ui, pg.K_w, pg.KSCAN_W)
    text(ui, "W")
    assert not ui.host_commands
    click(ui, ui.menu_button)
    click(ui, ui.menu_items['allow_any'])
    assert ui.allow_any
    text(ui, "w")
    assert list(ui.host_commands) == [("set_option", "input.allow_any", True)]
    click(ui, ui.menu_button)
    key(ui, pg.K_w, pg.KSCAN_W)
    text(ui, "W")
    assert list(ui.host_commands)[-1] == ("text_input", "W")
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7) == [(6, 1, "Numpad7")]
    text(ui, "7")
    assert list(ui.host_commands)[-1] == ("text_input", "W")
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7, down=False) == [(6, 0, "Numpad7")]
    key(ui, pg.K_q, pg.KSCAN_Q)
    text(ui, "@")
    assert list(ui.host_commands)[-1] == ("text_input", "@")


def test_typing_menu_uses_clear_caption_and_preserves_option_identifier(ui):
    rendered = []
    font = ui.small

    class RecordingFont:
        def render(self, label, *args, **kwargs):
            rendered.append(label)
            return font.render(label, *args, **kwargs)

        def __getattr__(self, name):
            return getattr(font, name)

    ui.small = RecordingFont()
    click(ui, ui.menu_button)
    ui.present()
    assert "Direct typing" in rendered
    assert "Allow any input" not in rendered
    assert not ui.allow_any
    click(ui, ui.menu_items['allow_any'])
    assert list(ui.host_commands) == [("set_option", "input.allow_any", True)]


def test_old_at_checkbox_is_removed_from_emulation_options(ui):
    assert 'at' not in ui.MENU_NAMES and 'at' not in ui.menu_items
    with pytest.raises(ValueError, match='Unsupported live UI option'):
        ui.set_option('at.enabled', True)
    assert not ui.host_commands


def test_focus_loss_closes_scale_editor_and_discards_text(ui):
    click(ui, ui.menu_button)
    click(ui, ui.scale_edit_rect)
    ui.pg.event.post(ui.pg.event.Event(ui.pg.WINDOWFOCUSLOST))
    assert ui.poll() == []
    assert not ui.menu_open and not ui.scale_editing
    text(ui, "4")
    assert not ui.host_commands


@pytest.mark.parametrize("symbol,scan,character", [("K_q", "KSCAN_Q", "@"),
                                                  ("K_e", "KSCAN_E", "€")])
def test_altgr_committed_text_is_preserved_without_fabricated_phone_keys(ui, symbol, scan, character):
    pg = ui.pg
    ui.set_option("input.allow_any", True)
    ui.host_commands.clear()
    modifier = pg.KMOD_CTRL | pg.KMOD_ALT
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=getattr(pg, symbol),
                                scancode=getattr(pg, scan), mod=modifier))
    pg.event.post(pg.event.Event(pg.TEXTINPUT, text=character))
    pg.event.post(pg.event.Event(pg.KEYUP, key=getattr(pg, symbol),
                                scancode=getattr(pg, scan), mod=modifier))
    assert ui.poll() == []
    assert list(ui.host_commands) == [("text_input", character)]
    assert not ui.keymap.pressed


def test_auto_uses_desktop_bounds_across_secondary_toggles_and_manual_zoom(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    import pygame
    pygame.display.quit()
    monkeypatch.setattr(pygame.display, "get_desktop_sizes", lambda: [(1920, 1080)])
    ui = PygameUI(Display({"scale": "auto", "show_secondary": True,
                           "startup_logo": False, "dump_frames": False}, tmp_path))
    try:
        bounds = (1856, 968)
        assert ui.available_bounds == bounds and ui.scale == 4
        assert_largest_auto_fit(ui, bounds)
        def echoes():
            size = ui.screen.get_size()
            pygame.event.post(pygame.event.Event(pygame.WINDOWSIZECHANGED, x=size[0], y=size[1]))
            pygame.event.post(pygame.event.Event(pygame.WINDOWRESIZED, x=size[0], y=size[1]))
            pygame.event.post(pygame.event.Event(pygame.VIDEORESIZE, size=size, w=size[0], h=size[1]))
            assert ui.poll() == []
            assert ui.available_bounds == bounds
        for _ in range(3):
            ui.set_option("display.show_secondary", False)
            assert ui.scale == 5
            assert_largest_auto_fit(ui, bounds)
            echoes()
            ui.set_option("display.show_secondary", True)
            assert ui.scale == 4
            assert_largest_auto_fit(ui, bounds)
            echoes()
        ui.set_option("display.scale", 1)
        echoes()
        ui.set_option("display.scale", "auto")
        assert ui.scale == 4
        assert_largest_auto_fit(ui, bounds)
        echoes()
    finally:
        ui.close()


def test_user_resize_establishes_new_auto_bounds_not_natural_window(ui):
    ui.resize((1200, 700))
    assert ui.available_bounds == (1200, 700) and ui.scale == 2
    assert_largest_auto_fit(ui, ui.available_bounds)
    ui.set_option("display.show_secondary", False)
    # The enlarged keypad and accessory gap still need room with one LCD.
    assert ui.scale == 3
    assert ui.available_bounds == (1200, 700)
    assert_largest_auto_fit(ui, ui.available_bounds)
    ui.set_option("display.scale", 1)
    ui.set_option("display.scale", "auto")
    assert ui.scale == 3
    assert_largest_auto_fit(ui, ui.available_bounds)
    ui.set_option("display.show_secondary", True)
    assert ui.scale == 2
    assert_largest_auto_fit(ui, ui.available_bounds)


def test_numpad_arrangement_releases_old_mapping_before_accepting_new_press(ui):
    pg = ui.pg
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7) == [(6, 1, "Numpad7")]
    ui.set_option("input.numpad_arrangement", "original")
    assert ui.poll() == [(6, 0, "Numpad7")]
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7, down=False) == []
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7) == [(8, 1, "Numpad7")]
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7, down=False) == [(8, 0, "Numpad7")]
    click(ui, ui.menu_button)
    click(ui, ui.numpad_phone_rect)
    assert ui.numpad_arrangement == "phone"
    click(ui, ui.menu_button)
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7) == [(6, 1, "Numpad7")]


def test_reset_is_one_host_action_without_guest_key_input(ui):
    assert click(ui, ui.reset_button) == []
    assert ui.restart_requested == "reset"
    assert list(ui.host_commands) == [("reset", None)]
    assert not ui.menu_open
    text(ui, "w")
    assert list(ui.host_commands) == [("reset", None)]


def test_delete_nvram_requires_explicit_delete_and_defaults_keyboard_to_cancel(ui):
    pg = ui.pg
    click(ui, ui.delete_button)
    assert ui.delete_confirmation and not ui.host_commands
    key(ui, pg.K_RETURN, pg.KSCAN_RETURN)
    assert not ui.delete_confirmation and not ui.host_commands
    click(ui, ui.delete_button)
    click(ui, ui.delete_cancel_rect)
    assert not ui.delete_confirmation and not ui.host_commands
    click(ui, ui.delete_button)
    assert click(ui, ui.delete_confirm_rect) == []
    assert list(ui.host_commands) == [("delete_nvram", None)]
    assert ui.restart_requested == "delete_nvram"


def test_rebind_display_discards_old_frames_input_and_commands_but_keeps_canvas(ui, tmp_path):
    pg = ui.pg
    ui.resize((1200, 700))
    ui.set_option("input.allow_any", True)
    assert key(ui, pg.K_KP7, pg.KSCAN_KP7) == [(6, 1, "Numpad7")]
    ui.host_commands.append(("text_input", "old"))
    pg.event.post(pg.event.Event(pg.TEXTINPUT, text="stale"))
    pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_KP7, scancode=pg.KSCAN_KP7, mod=0))
    size, bounds, scale = ui.screen.get_size(), ui.available_bounds, ui.scale
    fresh = Display({"scale": "auto", "show_secondary": True,
                     "startup_logo": False, "dump_frames": False}, tmp_path / "new")
    ui.rebind_display(fresh, {"input": {"allow_any": True}})
    assert ui.display is fresh and not ui.display.frames
    assert not ui.host_commands and not ui.keymap.pressed
    assert ui.screen.get_size() == size and ui.available_bounds == bounds and ui.scale == scale
    assert ui.poll() == []
    assert ui.allow_any


def test_footer_is_exact_attribution_and_has_gray_heart(ui):
    assert ui.FOOTER_TEXT == "With 🩶 by Tim Abdiukov"
    ui.present()
    pixels = ui.pg.image.tobytes(ui.screen.subsurface(ui.footer_rect), "RGB")
    assert bytes((166, 172, 181)) in pixels
    assert ui.screen.get_rect().contains(ui.footer_rect)



def test_auto_floor_has_no_manual_zoom_cap_on_8k_canvas(ui):
    bounds = (7680, 4320)
    ui.resize(bounds)
    assert ui.scale == 21
    assert_largest_auto_fit(ui, bounds)
    ui.set_option('display.show_secondary', False)
    assert ui.scale == 27
    assert ui.scale > ui.spec.max_scale
    assert_largest_auto_fit(ui, bounds)


def test_auto_floor_respects_custom_lcd_geometry_and_keypad_height(ui):
    ui.display.config.update(width=256, height=96, secondary_width=512, secondary_height=128)
    assert ui.fit_scale((7680, 4320)) == 13
    assert ui.fit_scale((7680, 200)) == 1
