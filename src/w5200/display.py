"""Read and render guest-owned LCD buffers without replacing guest drawing.

Layout is CONFIRMED by the flush loop and graphics writers in the handoff.
Bit order, intensity order, and the host window layout remain emulator policy.
"""
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
from PIL import Image, ImageChops


@dataclass(frozen=True)
class Frame:
    image: Image.Image
    raw: bytes
    digest: str
    number: int
    secondary: bool


def decode_framebuffer(raw, width=128, height=128, bpp=2, *, bit_order="lsb",
                       palette=None, plane_order=None):
    """Decode column-major vertical pages and separately contiguous bitplanes."""
    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0 or height % 8:
        raise ValueError("LCD width/height must be positive integers; height must be a multiple of 8")
    if bpp not in (1, 2):
        raise ValueError("Supported LCD formats are one or two separate bitplanes")
    if bit_order not in ("lsb", "msb"):
        raise ValueError("bit_order must be lsb or msb")
    pages = height // 8
    plane_size = width * pages
    if len(raw) != plane_size * bpp:
        raise ValueError(f"Expected {plane_size * bpp} framebuffer bytes, received {len(raw)}")
    order = list(range(bpp)) if plane_order is None else list(plane_order)
    if sorted(order) != list(range(bpp)):
        raise ValueError("plane_order must be a permutation of the physical planes")
    palette = ([255, 0] if bpp == 1 else [255, 170, 85, 0]) if palette is None else list(palette)
    if len(palette) != 1 << bpp or any(not isinstance(p, int) or not 0 <= p <= 255 for p in palette):
        raise ValueError("palette must contain one grayscale byte for each possible pixel value")
    # Each physical column is a contiguous row of vertical bits. Decode those
    # rows with Pillow's native one-bit unpacker, combine the plane weights,
    # then transpose once into ordinary LCD coordinates. The reversed raw mode
    # changes bit order within a byte only; plane and intensity policies remain
    # exactly the same. This avoids a Python generator for every LCD pixel.
    values = None
    for weight, plane in enumerate(order):
        packed = bytes(raw[plane * plane_size:(plane + 1) * plane_size])
        bits = Image.frombytes("1", (height, width), packed, "raw",
                               "1;R" if bit_order == "lsb" else "1")
        weighted = bits.convert("L").point([0] * 255 + [1 << weight])
        values = weighted if values is None else ImageChops.add(values, weighted)
    return values.point(palette + [0] * (256 - len(palette))).transpose(Image.Transpose.TRANSPOSE)


class Display:
    def __init__(self, config, output_dir, trace=None):
        self.config = dict(config)
        self.output_dir = Path(output_dir)
        self.trace = trace or (lambda *args, **kwargs: None)
        self.frames = {}
        self.counts = {"main": 0, "secondary": 0}
        self.changed = {"main": 0, "secondary": 0}
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def capture(self, memory_read, secondary=False):
        cfg = self.config
        name = "secondary" if secondary else "main"
        prefix = "secondary_" if secondary else ""
        width = cfg.get(prefix + "width", 96 if secondary else 128)
        height = cfg.get(prefix + "height", 64 if secondary else 128)
        bpp = cfg.get(prefix + "bpp", 1 if secondary else 2)
        address = cfg.get(prefix + "framebuffer", 0xFEF880 if secondary else 0xFEE880)
        bit_order = cfg.get(prefix + "bit_order", cfg.get("bit_order", "lsb"))
        palette = cfg.get(prefix + "palette", [255, 0] if secondary else [255, 170, 85, 0])
        plane_order = cfg.get(prefix + "plane_order")
        if width <= 0 or height <= 0 or height % 8 or bpp not in (1, 2):
            raise ValueError("Invalid LCD geometry/format")
        raw = bytes(memory_read(address, width * (height // 8) * bpp))
        digest = sha256(raw).hexdigest()
        self.counts[name] += 1
        old = self.frames.get(name)
        different = old is None or old.digest != digest
        if different:
            self.changed[name] += 1
            image = decode_framebuffer(raw, width, height, bpp, bit_order=bit_order,
                                       palette=palette, plane_order=plane_order)
            frame = Frame(image, raw, digest, self.counts[name], secondary)
            self.frames[name] = frame
            if cfg.get("dump_frames", True):
                stem = f"{name}-{frame.number:06d}"
                image.save(self.output_dir / (stem + ".png"))
                (self.output_dir / (stem + ".raw")).write_bytes(raw)
                image.save(self.output_dir / (name + "-latest.png"))
                (self.output_dir / (name + "-latest.raw")).write_bytes(raw)
                metadata = {"name": name, "frame": frame.number, "sha256": digest,
                            "address": address, "width": width, "height": height, "bpp": bpp,
                            "layout": "column-major vertical 8-pixel pages, contiguous planes",
                            "bit_order": bit_order, "palette": palette, "plane_order": plane_order,
                            "pixel_interpretation_confidence": "TENTATIVE"}
                (self.output_dir / (stem + ".json")).write_text(json.dumps(metadata, indent=2), encoding="utf8")
        self.trace("lcd", "frame", display=name, number=self.counts[name],
                   changed=different, digest=digest, width=width, height=height,
                   framebuffer=address, bytes=len(raw))
        return digest


class PygameUI:
    """Resizable host UI; all guest input still belongs to the machine."""
    def __init__(self, display, controls_config=None, emulation_config=None):
        import pygame
        from .input import PhysicalKeyMap, VIRTUAL_ROWS, LABELS
        from .config import validate_scale
        self.pg = pygame
        self.display = display
        self.keymap = PhysicalKeyMap(controls_config)
        self.closed = False
        self.mouse_key = None
        self.host_commands = deque()
        self.sim_inserted = False
        self.sim_operator_name = ""
        self.sim_mouse_held = False
        self.sim_key_held = False
        self.presented = None
        self.dirty = True
        self.scale_mode = display.config.get("scale", "auto")
        validate_scale(self.scale_mode)
        self.show_secondary = bool(display.config.get("show_secondary", True))
        self.allow_any = bool((controls_config or {}).get("allow_any", False))
        self.at_enabled = bool((emulation_config or {}).get("at", {}).get("enabled", True))
        self.menu_open = False
        self.menu_focus = 0
        self.scale_editing = False
        self.scale_text = ""
        self.scale_replace = False
        self.scale_error = ""
        self.text_suppressed = False
        self.notice = ""
        pygame.display.init()
        pygame.font.init()
        self.font = pygame.font.Font(None, 22)
        self.small = pygame.font.Font(None, 18)
        from .splash import StartupSplash
        self.splash = StartupSplash(pygame) if display.config.get("startup_logo", True) else None
        configured_rows = (controls_config or {}).get("virtual_rows")
        self.rows = [list(row) for row in (configured_rows or VIRTUAL_ROWS)]
        if any(not row or len(row) > 4 for row in self.rows):
            raise ValueError("Each virtual keypad row must contain one to four logical keys")
        listed = [key for row in self.rows for key in row]
        if len(set(listed)) != len(listed):
            raise ValueError("Virtual keypad must not repeat logical keys")
        if any(key not in self.keymap.logical_keys for key in listed):
            raise ValueError("Virtual keypad references an unknown logical key")
        extra = [key for key in self.keymap.logical_keys if key not in listed]
        self.rows.extend([extra[i:i + 3] for i in range(0, len(extra), 3)])
        self.labels = LABELS
        desktop = pygame.display.get_desktop_sizes()[0]
        available = (max(1, desktop[0] - 80), max(1, desktop[1] - 100))
        self.scale = self.fit_scale(available) if self.scale_mode == "auto" else self.scale_mode
        self.screen = pygame.display.set_mode(self.layout_size(self.scale), pygame.RESIZABLE)
        self._layout()
        self._sync_text_input()
        pygame.display.set_caption("LG W5200 - original firmware")
        self.display.trace("key", "host_controls", policy="emulator UI arrangement, not handset geometry",
                           bindings=[vars(binding) for binding in self.keymap.bindings])
        self.present()

    def layout_size(self, scale):
        """Natural size at an integer LCD zoom, including all host controls."""
        cfg = self.display.config
        width = cfg.get("width", 128) * scale
        bottom = 48 + cfg.get("height", 128) * scale
        if self.show_secondary:
            width = max(width, cfg.get("secondary_width", 96) * scale)
            bottom += 38 + cfg.get("secondary_height", 64) * scale
        return width + 360, max(bottom + 58, 48 + len(self.rows) * 43 + 74)

    def fit_scale(self, size):
        """Largest crisp whole-pixel zoom fitting both LCDs and the keypad."""
        for scale in range(16, 0, -1):
            width, height = self.layout_size(scale)
            if width <= size[0] and height <= size[1]:
                return scale
        return 1

    def _layout(self):
        pg, cfg, scale = self.pg, self.display.config, self.scale
        self.main_rect = pg.Rect(20, 48, cfg.get("width", 128) * scale,
                                 cfg.get("height", 128) * scale)
        self.secondary_rect = None
        bottom, panel_width = self.main_rect.bottom, self.main_rect.width
        if self.show_secondary:
            self.secondary_rect = pg.Rect(20, bottom + 38,
                cfg.get("secondary_width", 96) * scale, cfg.get("secondary_height", 64) * scale)
            bottom = self.secondary_rect.bottom
            panel_width = max(panel_width, self.secondary_rect.width)
        self.sim_button = pg.Rect(20, bottom + 18, panel_width, 26)
        self.buttons = []
        x = panel_width + 44
        for row_index, row in enumerate(self.rows):
            cell_w = 300 // len(row)
            for column, key in enumerate(row):
                rect = pg.Rect(x + cell_w * column, 48 + row_index * 43, cell_w - 5, 37)
                self.buttons.append((rect, key, self.labels.get(key, key)))
        self.menu_button = pg.Rect(self.screen.get_width() - 150, 8, 130, 30)
        self.menu_rect = pg.Rect(self.screen.get_width() - 324, 43, 304, 242)
        mx, my = self.menu_rect.topleft
        self.menu_rows = [pg.Rect(mx + 8, my + 10 + i * 48, 288, 36) for i in range(4)]
        self.scale_auto_rect = pg.Rect(mx + 75, my + 60, 52, 30)
        self.scale_minus_rect = pg.Rect(mx + 133, my + 60, 28, 30)
        self.scale_edit_rect = pg.Rect(mx + 167, my + 60, 76, 30)
        self.scale_plus_rect = pg.Rect(mx + 249, my + 60, 28, 30)
        self.dirty = True

    def resize(self, size):
        """Auto follows the client size; fixed zoom retains its minimum canvas."""
        scale = self.fit_scale(size) if self.scale_mode == "auto" else self.scale_mode
        minimum = self.layout_size(scale)
        target = max(int(size[0]), minimum[0]), max(int(size[1]), minimum[1])
        if self.screen.get_size() != target:
            self.screen = self.pg.display.set_mode(target, self.pg.RESIZABLE)
        self.scale = scale
        self._layout()

    def set_option(self, path, value, *, notify=True):
        """Apply host presentation options immediately, then inform the machine."""
        if path == "display.scale":
            from .config import validate_scale
            validate_scale(value)
            self.scale_mode = value
            self.display.config["scale"] = value
            if value == "auto":
                self.resize(self.screen.get_size())
            else:
                self.scale = value
                self.screen = self.pg.display.set_mode(self.layout_size(value), self.pg.RESIZABLE)
                self._layout()
        elif path == "display.show_secondary":
            self.show_secondary = bool(value)
            self.display.config["show_secondary"] = self.show_secondary
            if self.scale_mode == "auto":
                self.resize(self.screen.get_size())
            else:
                self.screen = self.pg.display.set_mode(self.layout_size(self.scale), self.pg.RESIZABLE)
                self._layout()
        elif path == "input.allow_any":
            self.allow_any = bool(value)
            self.text_suppressed = False
            self._sync_text_input()
        elif path == "at.enabled":
            self.at_enabled = bool(value)
        else:
            raise ValueError(f"Unknown live UI option: {path}")
        self.dirty = True
        if notify:
            self.host_commands.append(("set_option", path, value))

    def set_at_io_enabled(self, enabled):
        if self.at_enabled != bool(enabled):
            self.set_option("at.enabled", bool(enabled), notify=False)

    def set_notice(self, message):
        if self.notice != str(message):
            self.notice = str(message)
            self.dirty = True

    def set_sim_state(self, inserted, operator_name=""):
        value = bool(inserted), str(operator_name)
        if value != (self.sim_inserted, self.sim_operator_name):
            self.sim_inserted, self.sim_operator_name = value
            self.dirty = True

    @property
    def sim_label(self):
        label = "Eject SIM [F9]" if self.sim_inserted else "Insert SIM [F9]"
        if self.sim_inserted and self.sim_operator_name:
            candidate = label + " | " + self.sim_operator_name
            while self.small.size(candidate)[0] > self.sim_button.width - 16:
                candidate = candidate[:-1]
            if len(candidate) > len(label) + 3:
                label = candidate
        return label

    def _release_all(self):
        self.sim_key_held = self.sim_mouse_held = False
        events = self.keymap.release_all()
        if self.mouse_key is not None:
            code, physical = self.mouse_key
            events.append((code, 0, physical))
            self.mouse_key = None
        self.dirty = True
        return events

    def _sync_text_input(self):
        if self.scale_editing or (self.allow_any and not self.menu_open):
            self.pg.key.start_text_input()
        else:
            self.pg.key.stop_text_input()

    def _close_menu(self):
        self.menu_open = self.scale_editing = False
        self.scale_error = ""
        self.text_suppressed = False
        self._sync_text_input()
        self.dirty = True

    def _edit_scale(self):
        self.scale_editing = True
        self.scale_text = str(self.scale)
        self.scale_replace = True
        self.scale_error = ""
        self.menu_focus = 1
        self._sync_text_input()
        self.dirty = True

    def _commit_scale(self):
        if not self.scale_text.isascii() or not self.scale_text.isdecimal() or not 1 <= int(self.scale_text) <= 16:
            self.scale_error = "Choose a scale from 1 to 16."
            self.dirty = True
            return False
        self.set_option("display.scale", int(self.scale_text))
        self.scale_editing = False
        self.scale_error = ""
        self._sync_text_input()
        return True

    def _activate_menu_row(self, row):
        self.menu_focus = row
        if row == 0:
            self.set_option("display.show_secondary", not self.show_secondary)
        elif row == 1:
            self._edit_scale()
        elif row == 2:
            self.set_option("input.allow_any", not self.allow_any)
        elif row == 3:
            self.set_option("at.enabled", not self.at_enabled)

    def _menu_click(self, pos):
        if not self.menu_rect.collidepoint(pos):
            self._close_menu()
            return
        if self.scale_auto_rect.collidepoint(pos):
            self.scale_editing = False
            self.scale_error = ""
            self.set_option("display.scale", "auto")
            self._sync_text_input()
        elif self.scale_minus_rect.collidepoint(pos) or self.scale_plus_rect.collidepoint(pos):
            delta = 1 if self.scale_plus_rect.collidepoint(pos) else -1
            self.scale_editing = False
            self.scale_error = ""
            self.set_option("display.scale", min(16, max(1, self.scale + delta)))
            self._sync_text_input()
        elif self.scale_edit_rect.collidepoint(pos):
            self._edit_scale()
        else:
            for index, rect in enumerate(self.menu_rows):
                if rect.collidepoint(pos):
                    self.scale_editing = False
                    self.scale_error = ""
                    self._activate_menu_row(index)
                    self._sync_text_input()
                    break
        self.dirty = True

    def _menu_key(self, event):
        pg = self.pg
        if event.type != pg.KEYDOWN:
            return
        key = getattr(event, "key", None)
        if key == pg.K_ESCAPE:
            if self.scale_editing:
                self.scale_editing = False
                self.scale_error = ""
                self._sync_text_input()
                self.dirty = True
            else:
                self._close_menu()
        elif self.scale_editing:
            if key in (pg.K_RETURN, pg.K_KP_ENTER):
                self._commit_scale()
            elif key in (pg.K_BACKSPACE, pg.K_DELETE):
                self.scale_text = "" if self.scale_replace or key == pg.K_DELETE else self.scale_text[:-1]
                self.scale_replace = False
                self.dirty = True
        elif key in (pg.K_UP, pg.K_DOWN, pg.K_TAB):
            self.menu_focus = (self.menu_focus + (-1 if key == pg.K_UP else 1)) % 4
            self.dirty = True
        elif key in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
            self._activate_menu_row(self.menu_focus)

    def poll(self):
        pg, events = self.pg, []
        for event in pg.event.get():
            if event.type == pg.QUIT:
                events.extend(self._release_all())
                self.closed = True
            elif event.type == pg.WINDOWFOCUSLOST:
                events.extend(self._release_all())
                self._close_menu()
            elif event.type == pg.WINDOWEXPOSED:
                self.dirty = True
            elif event.type == pg.VIDEORESIZE:
                self.resize(event.size)
            elif event.type in (pg.WINDOWRESIZED, pg.WINDOWSIZECHANGED):
                self.resize((event.x, event.y))
            elif event.type == pg.TEXTINPUT:
                if self.scale_editing:
                    typed = "".join(c for c in event.text if c in "0123456789")
                    if typed:
                        self.scale_text = (("" if self.scale_replace else self.scale_text) + typed)[:2]
                        self.scale_replace = False
                        self.scale_error = ""
                        self.dirty = True
                elif self.allow_any and not self.menu_open and not self.text_suppressed:
                    self.host_commands.append(("text_input", event.text))
            elif event.type in (pg.KEYDOWN, pg.KEYUP):
                if self.menu_open:
                    self._menu_key(event)
                    continue
                scan = getattr(event, "scancode", None)
                if event.type == pg.KEYDOWN:
                    # SDL TEXTINPUT already handles layout, modifiers and IME.
                    # Suppress only keys consumed by the handset/host controls;
                    # treating AltGr as Ctrl+Alt would discard legitimate text.
                    self.text_suppressed = scan in self.keymap.by_scancode or scan == pg.KSCAN_F9
                if scan == pg.KSCAN_F9:
                    if event.type == pg.KEYDOWN and not self.sim_key_held:
                        self.host_commands.append("sim_toggle")
                    self.sim_key_held = event.type == pg.KEYDOWN
                    continue
                result = self.keymap.transition(scan, 1 if event.type == pg.KEYDOWN else 0)
                if result is not None:
                    events.append(result)
                    self.dirty = True
            elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                if self.menu_button.collidepoint(event.pos):
                    events.extend(self._release_all())
                    if self.menu_open:
                        self._close_menu()
                    else:
                        self.menu_open = True
                        self.menu_focus = 0
                        self._sync_text_input()
                    self.dirty = True
                    continue
                if self.menu_open:
                    self._menu_click(event.pos)
                    continue
                if self.sim_button.collidepoint(event.pos):
                    if self.mouse_key is None and not self.sim_mouse_held:
                        self.sim_mouse_held = True
                        self.host_commands.append("sim_toggle")
                        self.dirty = True
                    continue
                for rect, key, _ in self.buttons:
                    if rect.collidepoint(event.pos) and self.mouse_key is None and not self.sim_mouse_held:
                        self.mouse_key = self.keymap.logical_keys[key], "Virtual:" + key
                        events.append((self.mouse_key[0], 1, self.mouse_key[1]))
                        self.dirty = True
                        break
            elif event.type == pg.MOUSEBUTTONUP and event.button == 1:
                self.sim_mouse_held = False
                self.dirty = True
                if self.mouse_key is not None:
                    events.append((self.mouse_key[0], 0, self.mouse_key[1]))
                    self.mouse_key = None
        return events

    def _draw_menu(self):
        pg = self.pg
        pg.draw.rect(self.screen, (68, 112, 132) if self.menu_open else (48, 59, 74),
                     self.menu_button, border_radius=5)
        label = self.small.render("Emulation  " + ("-" if self.menu_open else "+"), True, (242, 244, 248))
        self.screen.blit(label, label.get_rect(center=self.menu_button.center))
        if not self.menu_open:
            return
        pg.draw.rect(self.screen, (12, 17, 24), self.menu_rect.move(3, 4), border_radius=7)
        pg.draw.rect(self.screen, (38, 48, 61), self.menu_rect, border_radius=7)
        for index, (label, enabled) in enumerate([
                ("Show secondary screen", self.show_secondary), ("Scale", None),
                ("Allow any input", self.allow_any), ("AT input / output", self.at_enabled)]):
            rect = self.menu_rows[index]
            if index == self.menu_focus:
                pg.draw.rect(self.screen, (49, 64, 80), rect, border_radius=4)
            if enabled is not None:
                box = pg.Rect(rect.left + 8, rect.centery - 8, 16, 16)
                pg.draw.rect(self.screen, (102, 203, 191) if enabled else (81, 95, 111), box, 0 if enabled else 2, border_radius=3)
                if enabled:
                    pg.draw.lines(self.screen, (22, 44, 48), False,
                                  [(box.left + 3, box.top + 8), (box.left + 7, box.top + 12),
                                   (box.left + 13, box.top + 4)], 2)
            text = self.small.render(label, True, (238, 242, 249))
            self.screen.blit(text, (rect.left + (36 if enabled is not None else 8), rect.centery - text.get_height() // 2))
        for rect, text, selected in [
                (self.scale_auto_rect, "Auto", self.scale_mode == "auto"),
                (self.scale_minus_rect, "-", False),
                (self.scale_edit_rect, self.scale_text if self.scale_editing else f"{self.scale}x", self.scale_editing),
                (self.scale_plus_rect, "+", False)]:
            pg.draw.rect(self.screen, (54, 115, 133) if selected else (65, 78, 94), rect, border_radius=4)
            rendered = self.small.render(text, True, (242, 244, 248))
            self.screen.blit(rendered, rendered.get_rect(center=rect.center))
        hint = self.scale_error or ("Enter applies scale; Esc cancels." if self.scale_editing else "Changes apply immediately.")
        rendered = self.small.render(hint, True, (255, 183, 143) if self.scale_error else (178, 192, 209))
        self.screen.blit(rendered, (self.menu_rect.left + 16, self.menu_rect.bottom - 26))

    def present(self):
        if self.closed:
            return
        splash_index = self.splash.frame_index() if self.splash and "main" not in self.display.frames else None
        signature = (tuple((name, frame.digest) for name, frame in sorted(self.display.frames.items())), splash_index)
        if signature == self.presented and not self.dirty:
            return
        self.presented = signature
        self.dirty = False
        pg = self.pg
        self.screen.fill((26, 31, 39))
        title = "LG W5200 | startup" if splash_index is not None else "LG W5200 | firmware LCD"
        self.screen.blit(self.font.render(title, True, (237, 241, 246)), (20, 18))
        for name, rect in (("main", self.main_rect), ("secondary", self.secondary_rect)):
            if rect is None:
                continue
            if name == "secondary":
                self.screen.blit(self.small.render("Secondary LCD", True, (177, 187, 201)), (rect.left, rect.top - 24))
            pg.draw.rect(self.screen, (55, 62, 70), rect.inflate(6, 6))
            frame = self.display.frames.get(name)
            if frame is not None:
                rgb = frame.image.convert("RGB")
                surface = pg.image.frombytes(rgb.tobytes(), rgb.size, "RGB")
                self.screen.blit(pg.transform.scale(surface, rect.size), rect)
            elif name == "main" and splash_index is not None:
                self.screen.blit(pg.transform.scale(self.splash.render(splash_index), rect.size), rect)
            else:
                pg.draw.rect(self.screen, (10, 13, 18), rect)
                lines = ["Waiting for firmware LCD flush"] if rect.width >= 240 else ["Waiting for", "firmware LCD flush"]
                clip = self.screen.get_clip()
                self.screen.set_clip(rect)
                for line, text in enumerate(lines):
                    self.screen.blit(self.small.render(text, True, (180, 189, 203)),
                                     (rect.left + 8, rect.top + 12 + line * 18))
                self.screen.set_clip(clip)
        pg.draw.rect(self.screen, (64, 129, 145) if self.sim_mouse_held else (43, 54, 68), self.sim_button, border_radius=5)
        sim_text = self.small.render(self.sim_label, True, (219, 228, 239))
        self.screen.blit(sim_text, sim_text.get_rect(center=self.sim_button.center))
        held = {b.firmware_code for b in self.keymap.pressed.values()}
        if self.mouse_key:
            held.add(self.mouse_key[0])
        for rect, key, label in self.buttons:
            color = (64, 129, 145) if self.keymap.logical_keys[key] in held else (58, 67, 80)
            pg.draw.rect(self.screen, color, rect, border_radius=5)
            text = self.small.render(label, True, (242, 244, 248))
            self.screen.blit(text, text.get_rect(center=rect.center))
        footer = ["Physical numpad top row -> phone 1 2 3", self.notice or "Keypad arrangement is emulator UI policy"]
        clip = self.screen.get_clip()
        self.screen.set_clip(pg.Rect(self.buttons[0][0].left, self.screen.get_height() - 48, 310, 48))
        for i, text in enumerate(footer):
            self.screen.blit(self.small.render(text, True, (177, 187, 201)),
                             (self.buttons[0][0].left, self.screen.get_height() - 48 + i * 18))
        self.screen.set_clip(clip)
        self._draw_menu()
        pg.display.flip()

    def close(self):
        self._release_all()
        self.closed = True
        self.pg.key.stop_text_input()
        self.pg.display.quit()
