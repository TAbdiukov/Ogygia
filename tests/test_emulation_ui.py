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
    window = PygameUI(display)
    pygame.event.clear()
    try:
        yield window
    finally:
        window.close()


def click(ui, rect):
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
    assert canvas.contains(ui.sim_button)
    assert all(canvas.contains(rect) for rect, _, _ in ui.buttons)
    assert max(rect.bottom for rect, _, _ in ui.buttons) < canvas.height - 48
    assert len(ui.buttons) == 27


@pytest.mark.parametrize("size,scale", [((640, 720), 2), ((1000, 1000), 4),
                                        ((1600, 1200), 5), ((492, 552), 1)])
def test_auto_chooses_largest_integer_scale_and_resize_keeps_controls(ui, size, scale):
    assert ui.fit_scale(size) == scale
    ui.pg.event.post(ui.pg.event.Event(ui.pg.VIDEORESIZE, size=size, w=size[0], h=size[1]))
    assert ui.poll() == []
    assert ui.scale == scale
    assert ui.screen.get_size() == size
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
    ui.resize((1000, 1000))
    original = dict(ui.display.frames)
    assert click(ui, ui.menu_button) == []
    assert click(ui, ui.menu_rows[0]) == []
    assert ui.secondary_rect is None
    assert ui.scale == 5
    assert list(ui.host_commands) == [("set_option", "display.show_secondary", False)]
    assert click(ui, ui.menu_rows[0]) == []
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
    click(ui, ui.menu_rows[2])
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


def test_at_toggle_and_terminal_state_reflection_do_not_create_echo_commands(ui):
    assert ui.at_enabled
    click(ui, ui.menu_button)
    click(ui, ui.menu_rows[3])
    assert not ui.at_enabled
    assert list(ui.host_commands) == [("set_option", "at.enabled", False)]
    ui.host_commands.clear()
    ui.set_at_io_enabled(True)
    assert ui.at_enabled and not ui.host_commands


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
