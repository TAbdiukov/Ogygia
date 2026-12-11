"""Startup artwork and host SIM controls remain separate from guest display/input."""
from pathlib import Path
import pytest

from w5200.display import Display, PygameUI
from w5200 import splash


@pytest.fixture
def startup_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    now = [100.0]
    monkeypatch.setattr(splash, "monotonic", lambda: now[0])
    display = Display({"scale": 2, "dump_frames": True}, tmp_path)
    ui = PygameUI(display, host_settings={"screen_palette": "grayscale"})
    ui.pg.event.clear()
    try:
        yield ui, now
    finally:
        ui.close()


def lcd_pixels(ui):
    return ui.pg.image.tobytes(ui.screen.subsurface(ui.main_rect), "RGB")


def test_startup_logo_is_present_immediately_without_firmware_capture(startup_ui):
    ui, now = startup_ui
    expected = ui.pg.transform.scale(ui.splash.render(0), ui.main_rect.size)
    assert lcd_pixels(ui) == ui.pg.image.tobytes(expected, "RGB")
    assert len(set(lcd_pixels(ui))) > 20
    assert ui.display.frames == {}
    assert ui.display.counts == {"main": 0, "secondary": 0}
    assert ui.display.changed == {"main": 0, "secondary": 0}
    assert not list(ui.display.output_dir.iterdir())
    assert len(ui.buttons) == 28


def test_startup_animates_and_coalesces_same_host_frame(startup_ui, monkeypatch):
    ui, now = startup_ui
    before = lcd_pixels(ui)
    flips = []
    monkeypatch.setattr(ui.pg.display, "flip", lambda: flips.append(True))
    now[0] += 2.8
    ui.present()
    assert lcd_pixels(ui) != before
    assert len(flips) == 1
    ui.present()
    assert len(flips) == 1
    assert ui.display.frames == {}
    assert ui.display.counts["main"] == 0
    assert not list(ui.display.output_dir.iterdir())


def test_first_firmware_flush_preempts_every_splash_phase(startup_ui, monkeypatch):
    ui, now = startup_ui
    now[0] += 2.8
    ui.present()
    ui.display.capture(lambda address, size: bytes(size))
    def forbidden(index):
        raise AssertionError("Startup artwork must not render over a guest frame")
    monkeypatch.setattr(ui.splash, "render", forbidden)
    ui.present()
    assert lcd_pixels(ui) == bytes([255]) * (ui.main_rect.width * ui.main_rect.height * 3)
    now[0] += 30
    ui.present()
    assert ui.display.counts == {"main": 1, "secondary": 0}
    assert ui.display.frames["main"].raw == bytes(4096)
    assert (ui.display.output_dir / "main-latest.raw").read_bytes() == bytes(4096)


def test_secondary_flush_keeps_startup_until_main_frame(startup_ui):
    ui, now = startup_ui
    ui.display.capture(lambda address, size: bytes(size), secondary=True)
    now[0] += 1.4
    ui.present()
    expected = ui.pg.transform.scale(ui.splash.render(ui.splash.frame_index()), ui.main_rect.size)
    assert lcd_pixels(ui) == ui.pg.image.tobytes(expected, "RGB")
    assert "main" not in ui.display.frames


def test_startup_logo_can_be_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    ui = PygameUI(Display({"scale": 1, "startup_logo": False}, tmp_path))
    try:
        assert ui.splash is None
        image = lcd_pixels(ui)
        ui.present()
        assert lcd_pixels(ui) == image
        assert ui.display.frames == {}
        assert ui.display.counts["main"] == 0
    finally:
        ui.close()


def test_sim_f9_is_host_command_with_repeat_and_focus_handling(startup_ui):
    ui, now = startup_ui
    pg = ui.pg
    def key(kind):
        pg.event.post(pg.event.Event(kind, scancode=pg.KSCAN_F9, key=pg.K_z, unicode="9"))
    key(pg.KEYDOWN)
    key(pg.KEYDOWN)
    assert ui.poll() == []
    assert list(ui.host_commands) == ["sim_toggle"]
    assert ui.sim_inserted is False
    assert not ui.keymap.pressed
    key(pg.KEYUP)
    key(pg.KEYDOWN)
    ui.poll()
    pg.event.post(pg.event.Event(pg.WINDOWFOCUSLOST))
    ui.poll()
    key(pg.KEYDOWN)
    ui.poll()
    assert list(ui.host_commands) == ["sim_toggle"] * 3
    assert ui.display.counts["main"] == 0


def test_sim_button_and_state_label_leave_phone_input_unchanged(startup_ui):
    ui, now = startup_ui
    pg = ui.pg
    before = lcd_pixels(ui)
    ui.menu_open, ui.menu_group = True, "sim"
    for _ in range(2):
        pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=ui.sim_button.center))
    assert ui.poll() == []
    assert list(ui.host_commands) == ["sim_toggle"]
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=(0, 0)))
    assert ui.poll() == []
    ui.set_sim_state(True, "Emulator Network")
    ui.present()
    assert ui.sim_label.startswith("Eject SIM (F9)")
    assert ui.sim_operator_name == "Emulator Network"
    assert lcd_pixels(ui) == before
    rect = next(rect for rect, key, label in ui.buttons if key == "Digit1")
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=rect.center))
    assert ui.poll() == [(6, 1, "Virtual:Digit1"), (6, 0, "Virtual:Digit1")]
    assert list(ui.host_commands) == ["sim_toggle"]


@pytest.mark.parametrize("scale,secondary", [(1, False), (4, False), (1, True), (4, True)])
def test_actions_live_beside_emulation_and_labels_fit(tmp_path, monkeypatch, scale, secondary):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    ui = PygameUI(Display({"scale": scale, "show_secondary": secondary}, tmp_path))
    try:
        ui.set_sim_state(True, "A long operator name that must fit within the host button")
        ui.present()
        assert set(ui.menu_items)=={"secondary","scale","allow_any","numpad",
                                   "rotation","save_state","state_slot","load_state"}
        tabs = list(ui.menu_tabs.values())
        for index, rect in enumerate(tabs):
            assert ui.screen.get_rect().contains(rect)
            assert not rect.colliderect(ui.main_rect)
            assert all(not rect.colliderect(other) for other in tabs[index + 1:])
        assert all(rect.top == ui.menu_button.top for rect in tabs)
        assert ui.screen.get_rect().contains(ui.menu_rect)
        assert ui.sim_button.contains(ui.small.render(ui.sim_label, True, "white").get_rect(center=ui.sim_button.center))
        assert set(ui.phone_items) == {'reset', 'language'}
        assert set(ui.nvram_items) == {'delete_nvram', 'import_nvram', 'export_nvram'}
        assert set(ui.sim_items) == {'sim'}
        assert not ui.menu_open
        assert len(ui.buttons) == 28
    finally:
        ui.close()
