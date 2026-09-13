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
    """Optional host UI. The caller owns CPU scheduling and key injection."""
    def __init__(self, display, controls_config=None):
        import pygame
        from .input import PhysicalKeyMap, VIRTUAL_ROWS, LABELS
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
        self.scale = display.config.get("scale", 4)
        if not isinstance(self.scale, int) or self.scale < 1:
            raise ValueError("display.scale must be a positive integer")
        pygame.display.init()
        pygame.font.init()
        self.font = pygame.font.Font(None, 22)
        self.small = pygame.font.Font(None, 18)
        from .splash import StartupSplash
        self.splash = StartupSplash(pygame) if display.config.get("startup_logo", True) else None
        main_w = display.config.get("width", 128) * self.scale
        main_h = display.config.get("height", 128) * self.scale
        self.main_rect = pygame.Rect(20, 48, main_w, main_h)
        self.secondary_rect = None
        panel_bottom = self.main_rect.bottom
        if display.config.get("show_secondary", False):
            sw = display.config.get("secondary_width", 96) * self.scale
            sh = display.config.get("secondary_height", 64) * self.scale
            self.secondary_rect = pygame.Rect(20, panel_bottom + 38, sw, sh)
            panel_bottom = self.secondary_rect.bottom
            main_w = max(main_w, sw)
        configured_rows = (controls_config or {}).get("virtual_rows")
        rows = [list(row) for row in (configured_rows or VIRTUAL_ROWS)]
        if any(not row or len(row) > 4 for row in rows):
            raise ValueError("Each virtual keypad row must contain one to four logical keys")
        listed = [key for row in rows for key in row]
        if len(set(listed)) != len(listed):
            raise ValueError("Virtual keypad must not repeat logical keys")
        if any(key not in self.keymap.logical_keys for key in listed):
            raise ValueError("Virtual keypad references an unknown logical key")
        known = {key for row in rows for key in row}
        extra = [key for key in self.keymap.logical_keys if key not in known]
        rows.extend([extra[i:i + 3] for i in range(0, len(extra), 3)])
        self.buttons = []
        x = main_w + 44
        for row_index, row in enumerate(rows):
            cell_w = 300 // len(row)
            for column, key in enumerate(row):
                rect = pygame.Rect(x + cell_w * column, 48 + row_index * 43, cell_w - 5, 37)
                self.buttons.append((rect, key, LABELS.get(key, key)))
        window_h = max(panel_bottom + 58, 48 + len(rows) * 43 + 74)
        self.screen = pygame.display.set_mode((x + 316, window_h))
        self.sim_button = pygame.Rect(20, panel_bottom + 18, main_w, 26)
        pygame.display.set_caption("LG W5200 - original firmware")
        self.display.trace("key", "host_controls", policy="emulator UI arrangement, not handset geometry",
                           bindings=[vars(binding) for binding in self.keymap.bindings])
        self.present()

    def set_sim_state(self, inserted, operator_name=""):
        """Reflect machine-owned SIM state without generating a guest event."""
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
        self.sim_key_held = False
        self.sim_mouse_held = False
        events = self.keymap.release_all()
        if self.mouse_key is not None:
            code, physical = self.mouse_key
            events.append((code, 0, physical))
            self.mouse_key = None
        self.dirty = True
        return events

    def poll(self):
        pg = self.pg
        events = []
        for event in pg.event.get():
            if event.type == pg.QUIT:
                events.extend(self._release_all())
                self.closed = True
            elif event.type in (pg.KEYDOWN, pg.KEYUP):
                if getattr(event, "scancode", None) == pg.KSCAN_F9:
                    if event.type == pg.KEYDOWN and not self.sim_key_held:
                        self.host_commands.append("sim_toggle")
                    self.sim_key_held = event.type == pg.KEYDOWN
                    continue
                result = self.keymap.transition(getattr(event, "scancode", None),
                                                1 if event.type == pg.KEYDOWN else 0)
                if result is not None:
                    events.append(result)
                    self.dirty = True
            elif event.type == pg.WINDOWFOCUSLOST:
                events.extend(self._release_all())
            elif event.type == pg.WINDOWEXPOSED:
                self.dirty = True
            elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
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
            pg.draw.rect(self.screen, (55, 62, 70), rect.inflate(6, 6))
            frame = self.display.frames.get(name)
            if frame is not None:
                rgb = frame.image.convert("RGB")
                surface = pg.image.frombytes(rgb.tobytes(), rgb.size, "RGB")
                # Plain scale is nearest-neighbor; never smoothscale.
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
        footer = ["Physical numpad top row -> phone 1 2 3", "Keypad arrangement is emulator UI policy"]
        for i, text in enumerate(footer):
            self.screen.blit(self.small.render(text, True, (177, 187, 201)),
                             (self.buttons[0][0].left, self.screen.get_height() - 48 + i * 18))
        pg.display.flip()

    def close(self):
        self._release_all()
        self.closed = True
        self.pg.display.quit()
