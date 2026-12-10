"""Hidden SDL integration checks and reproducible host-window QA capture.

The standalone capture command takes an external raw LCD dump. Unit tests use
an explicitly blank initialization buffer, never a fabricated firmware UI.
"""
from hashlib import sha256
import json
from pathlib import Path

from PIL import Image
import pytest

from w5200.display import Display, PygameUI
from w5200.input import LOGICAL_KEYS


@pytest.fixture
def host_ui(tmp_path, monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    import pygame
    pygame.display.quit()
    display = Display({"scale": 4, "dump_frames": False}, tmp_path)
    display.capture(lambda address, size: bytes(size))
    ui = PygameUI(display)
    pygame.event.clear()
    try:
        yield ui
    finally:
        ui.close()


def post_key(ui, kind, **fields):
    ui.pg.event.post(ui.pg.event.Event(kind, scancode=ui.pg.KSCAN_KP7, **fields))


def test_lg_emulation_has_no_ot_cyberpoint_hack_section(host_ui, monkeypatch):
    rendered, original = [], host_ui.small.render

    def observe(text, *args, **kwargs):
        rendered.append(text)
        return original(text, *args, **kwargs)

    monkeypatch.setattr(host_ui.small, 'render', observe)
    host_ui.menu_open = True
    host_ui.dirty = True
    host_ui.present()
    assert host_ui.hack_heading_rect is None and not host_ui.hack_items
    assert not any(name.startswith('hack:') for name in host_ui.MENU_NAMES)
    assert 'Hack' not in rendered and 'Enable Cyberpoint game' not in rendered


@pytest.mark.parametrize("numlock", [False, True])
def test_physical_numpad_identity_repeat_and_focus_lifecycle(host_ui, numlock):
    ui, pg = host_ui, host_ui.pg
    modifier = pg.KMOD_NUM if numlock else 0
    # Both the translated key symbol and text deliberately contradict KP7.
    post_key(ui, pg.KEYDOWN, key=pg.K_z, unicode="9", mod=modifier, repeat=False)
    post_key(ui, pg.KEYDOWN, key=pg.K_0, unicode="0", mod=modifier, repeat=True)
    assert ui.poll() == [(6, 1, "Numpad7")]
    assert len(ui.keymap.pressed) == 1
    pg.event.post(pg.event.Event(pg.WINDOWFOCUSLOST))
    assert ui.poll() == [(6, 0, "Numpad7")]
    assert not ui.keymap.pressed
    # A late OS release after focus loss cannot duplicate the firmware release.
    post_key(ui, pg.KEYUP, key=pg.K_a, mod=modifier)
    assert ui.poll() == []
    post_key(ui, pg.KEYDOWN, key=pg.K_HOME, unicode="x", mod=modifier)
    post_key(ui, pg.KEYUP, key=pg.K_END, mod=modifier)
    assert ui.poll() == [(6, 1, "Numpad7"), (6, 0, "Numpad7")]


def test_virtual_key_capture_release_and_visual_transition(host_ui):
    ui, pg = host_ui, host_ui.pg
    rect = next(rect for rect, key, _ in ui.buttons if key == "Digit1")
    sample = (rect.left + 10, rect.top + 8)
    assert ui.screen.get_at(sample)[:3] == (58, 67, 80)
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert ui.poll() == [(6, 1, "Virtual:Digit1")]
    ui.present()
    assert ui.screen.get_at(sample)[:3] == (64, 129, 145)
    # Release outside the button still releases the captured virtual key.
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=(0, 0)))
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONUP, button=1, pos=rect.center))
    assert ui.poll() == [(6, 0, "Virtual:Digit1")]
    ui.present()
    assert ui.screen.get_at(sample)[:3] == (58, 67, 80)
    assert ui.mouse_key is None


@pytest.mark.parametrize("ending", ["focus", "quit"])
def test_focus_and_quit_release_keyboard_and_mouse_together(host_ui, ending):
    ui, pg = host_ui, host_ui.pg
    rect = next(rect for rect, key, _ in ui.buttons if key == "Confirm")
    post_key(ui, pg.KEYDOWN, key=pg.K_z, unicode="?", mod=0)
    pg.event.post(pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert ui.poll() == [(6, 1, "Numpad7"), (24, 1, "Virtual:Confirm")]
    pg.event.post(pg.event.Event(pg.WINDOWFOCUSLOST if ending == "focus" else pg.QUIT))
    assert ui.poll() == [(6, 0, "Numpad7"), (24, 0, "Virtual:Confirm")]
    assert not ui.keymap.pressed and ui.mouse_key is None
    assert ui.closed is (ending == "quit")
    assert ui.poll() == []


def assert_render_geometry(ui):
    """Check pixel preservation and clipping against the actual SDL surface."""
    pg = ui.pg
    window = ui.screen.get_rect()
    frames = [("main", ui.main_rect), ("secondary", ui.secondary_rect)]
    for name, rect in frames:
        if rect is None:
            continue
        assert window.contains(rect.inflate(6, 6))
        frame = ui.display.frames[name]
        expected = frame.image.convert("RGB").resize(rect.size, Image.Resampling.NEAREST)
        observed = pg.image.tobytes(ui.screen.subsurface(rect), "RGB")
        assert observed == expected.tobytes()
        assert rect.size == tuple(value * ui.scale for value in frame.image.size)
    assert {key for _, key, _ in ui.buttons} == set(LOGICAL_KEYS)
    for index, (rect, _, label) in enumerate(ui.buttons):
        assert window.contains(rect)
        assert all(other is None or not rect.colliderect(other.inflate(6, 6))
                   for _, other in frames)
        assert all(not rect.colliderect(other) for other, _, _ in ui.buttons[index + 1:])
        text_rect = ui.small.render(label, True, "white").get_rect(center=rect.center)
        assert rect.contains(text_rect), label
    assert ui.FOOTER_TEXT == "With 🩶 by Tim Abdiukov"
    assert window.contains(ui.footer_rect)
    assert max(rect.bottom for rect, _, _ in ui.buttons) < ui.footer_rect.top
    assert all(not ui.footer_rect.colliderect(rect) for _, rect in frames if rect)



@pytest.mark.parametrize("scale,secondary", [(1, False), (4, False), (1, True), (4, True)])
def test_lcd_scale_all_controls_and_footer_fit(tmp_path, monkeypatch, scale, secondary):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    display = Display({"scale": scale, "show_secondary": secondary, "dump_frames": False}, tmp_path)
    # A documented blank initial RAM sample, not a replacement handset screen.
    display.capture(lambda address, size: bytes(size))
    if secondary:
        display.capture(lambda address, size: bytes(size), secondary=True)
    ui = PygameUI(display, host_settings={"screen_palette": "grayscale"})
    try:
        assert_render_geometry(ui)
    finally:
        ui.close()


def render_host_qa(frame_path, output_path):
    """Render an external firmware-owned LCD dump with provenance metadata."""
    import os
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    frame_path, output_path = Path(frame_path).resolve(), Path(output_path).resolve()
    raw = frame_path.read_bytes()
    if len(raw) != 4096:
        raise ValueError("Expected a 4096-byte 128x128 two-plane LCD dump")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    display = Display({"scale": 4, "dump_frames": False}, output_path.parent)
    display.capture(lambda address, size: raw)
    ui = PygameUI(display, host_settings={"screen_palette": "grayscale"})
    try:
        assert_render_geometry(ui)
        ui.pg.image.save(ui.screen, str(output_path))
        metadata = {"source_frame": str(frame_path), "source_sha256": sha256(raw).hexdigest(),
                    "lcd_size": [128, 128], "integer_scale": ui.scale,
                    "window_size": list(ui.screen.get_size()), "keypad_buttons": len(ui.buttons),
                    "sdl_video_driver": ui.pg.display.get_driver(),
                    "validation": "LCD pixels match nearest-neighbor scaling; all buttons, labels and footer fit",
                    "source_policy": "External runtime framebuffer; no host-generated handset UI"}
        output_path.with_suffix(".json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
        return metadata
    finally:
        ui.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Capture hidden host UI from an external raw firmware LCD dump")
    parser.add_argument("frame", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(render_host_qa(args.frame, args.output), indent=2))


def test_unchanged_firmware_frame_does_not_convert_or_flip_again(host_ui, monkeypatch):
    ui = host_ui
    def forbidden(*args, **kwargs):
        raise AssertionError("Unchanged LCD must not be converted or presented again")
    monkeypatch.setattr(ui.pg.image, "frombytes", forbidden)
    monkeypatch.setattr(ui.pg.display, "flip", forbidden)
    for _ in range(10):
        assert ui.poll() == []
        ui.present()
    # Even a repeated guest flush preserves the displayed image and avoids SDL.
    ui.display.capture(lambda address, size: bytes(size))
    ui.present()
