"""Handset-independent framebuffer formats, geometry and capture.

Memory addresses and screen declarations are supplied by a handset model. This
module has no CPU, firmware, input, MMIO or host-window dependencies.
"""
from collections.abc import Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
import re

from PIL import Image, ImageChops

MAX_PIXELS = 16 * 1024 * 1024


@dataclass(frozen=True)
class PixelFormat:
    layout: str = "vertical-bitplanes"
    bpp: int = 1
    bit_order: str = "lsb"
    palette: tuple | None = None
    plane_order: tuple | None = None
    byte_order: str = "little"

    def __post_init__(self):
        if self.layout not in ("vertical-bitplanes", "packed", "rgb565"):
            raise ValueError("Unsupported framebuffer layout")
        if self.layout == "rgb565":
            if type(self.bpp) is not int or self.bpp != 16 or self.byte_order not in ("little", "big"):
                raise ValueError("RGB565 requires bpp=16 and little or big byte_order")
            if self.palette is not None or self.plane_order is not None:
                raise ValueError("RGB565 has no palette or separate planes")
            return
        if type(self.bpp) is not int or self.bpp not in (1, 2):
            raise ValueError("Supported grayscale LCD formats have one or two bits per pixel")
        if self.bit_order not in ("lsb", "msb"):
            raise ValueError("bit_order must be lsb or msb")
        if self.plane_order is not None:
            if self.layout == "packed":
                raise ValueError("Packed pixels have no separate planes")
            order = tuple(self.plane_order)
            if any(type(p) is not int for p in order) or sorted(order) != list(range(self.bpp)):
                raise ValueError("plane_order must be a permutation of the physical planes")
            object.__setattr__(self, "plane_order", order)
        if self.palette is not None:
            palette = tuple(self.palette)
            if len(palette) != 1 << self.bpp or any(type(p) is not int or not 0 <= p <= 255 for p in palette):
                raise ValueError("palette must contain one grayscale byte for each possible pixel value")
            object.__setattr__(self, "palette", palette)

    @property
    def is_monochrome(self):
        return self.layout in ("vertical-bitplanes", "packed")

    @property
    def grayscale_palette(self):
        return self.palette if self.palette is not None else ((255, 0) if self.bpp == 1 else (255, 170, 85, 0))

    def byte_size(self, width, height):
        if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
            raise ValueError("LCD width/height must be positive integers")
        if width * height > MAX_PIXELS:
            raise ValueError("Framebuffer exceeds the bounded pixel capacity")
        if self.layout == "vertical-bitplanes":
            if height % 8:
                raise ValueError("Planar LCD height must be a multiple of 8")
            return width * (height // 8) * self.bpp
        if self.layout == "packed":
            return ((width * self.bpp + 7) // 8) * height
        return width * height * 2


@dataclass(frozen=True)
class ScreenDescriptor:
    name: str
    framebuffer: int
    width: int
    height: int
    format: PixelFormat
    pixel_interpretation_confidence: str | None = None

    def __post_init__(self):
        if not isinstance(self.name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", self.name):
            raise ValueError("Screen name must be a safe single filename component")
        if not isinstance(self.format, PixelFormat):
            raise ValueError("Screen format must be a PixelFormat descriptor")
        size = self.format.byte_size(self.width, self.height)
        if type(self.framebuffer) is not int or not 0 <= self.framebuffer <= 0xffffffff or self.framebuffer + size > 0x100000000:
            raise ValueError("Framebuffer extent must fit the 32-bit guest address space")

    @property
    def size(self):
        return self.width, self.height

    @property
    def byte_size(self):
        return self.format.byte_size(self.width, self.height)


@dataclass(frozen=True)
class Frame:
    image: Image.Image
    raw: bytes
    digest: str
    number: int
    secondary: bool
    screen: str = "main"


def decode_framebuffer(raw, width, height, bpp=1, *, bit_order="lsb", palette=None,
                       plane_order=None, layout="vertical-bitplanes", byte_order="little"):
    """Decode an explicitly sized framebuffer without a handset default size."""
    return decode_pixels(raw, width, height, PixelFormat(layout, bpp, bit_order, palette, plane_order, byte_order))


def decode_pixels(raw, width, height, pixel_format):
    expected = pixel_format.byte_size(width, height)
    if len(raw) != expected:
        raise ValueError(f"Expected {expected} framebuffer bytes, received {len(raw)}")
    if pixel_format.layout == "rgb565":
        # Bounded row-major conversion with explicit byte order and bit
        # replication: 5/6-bit maxima become full-scale 8-bit color channels.
        packed = bytes(raw)
        rgb = bytearray(width * height * 3)
        for index in range(width * height):
            lo, hi = packed[index * 2:index * 2 + 2]
            value = lo | hi << 8 if pixel_format.byte_order == "little" else lo << 8 | hi
            red, green, blue = value >> 11, (value >> 5) & 63, value & 31
            offset = index * 3
            rgb[offset:offset + 3] = bytes(((red << 3) | (red >> 2),
                (green << 2) | (green >> 4), (blue << 3) | (blue >> 2)))
        return Image.frombytes("RGB", (width, height), bytes(rgb))
    if pixel_format.layout == "packed":
        packed = bytes(raw)
        stride = (width * pixel_format.bpp + 7) // 8
        if pixel_format.bpp == 2:
            palette = pixel_format.grayscale_palette
            decoder = "L;2"
            if pixel_format.bit_order == "lsb":
                # Pillow reverses all eight bits. Swap the two middle shades
                # to preserve the significance of the bits inside each pair.
                decoder = "L;2R"
                palette = (palette[0], palette[2], palette[1], palette[3])
            image = Image.frombytes("L", (width, height), packed, "raw", decoder, stride)
            shades = [0] * 256
            shades[::85] = palette
            return image.point(shades)
        per_byte = 8 // pixel_format.bpp
        mask = (1 << pixel_format.bpp) - 1
        palette = pixel_format.grayscale_palette
        pixels = bytearray(width * height)
        for y in range(height):
            for x in range(width):
                shift = (x % per_byte) * pixel_format.bpp
                if pixel_format.bit_order == "msb":
                    shift = 8 - pixel_format.bpp - shift
                pixels[y * width + x] = palette[(packed[y * stride + x // per_byte] >> shift) & mask]
        return Image.frombytes("L", (width, height), bytes(pixels))
    plane_size = width * (height // 8)
    order = range(pixel_format.bpp) if pixel_format.plane_order is None else pixel_format.plane_order
    values = None
    for weight, plane in enumerate(order):
        packed = bytes(raw[plane * plane_size:(plane + 1) * plane_size])
        bits = Image.frombytes("1", (height, width), packed, "raw",
                               "1;R" if pixel_format.bit_order == "lsb" else "1")
        weighted = bits.convert("L").point([0] * 255 + [1 << weight])
        values = weighted if values is None else ImageChops.add(values, weighted)
    palette = list(pixel_format.grayscale_palette)
    return values.point(palette + [0] * (256 - len(palette))).transpose(Image.Transpose.TRANSPOSE)


class Display:
    def __init__(self, screens: Iterable[ScreenDescriptor], output_dir, trace=None, *, dump_frames=True):
        declared = list(screens)
        if not declared or any(not isinstance(screen, ScreenDescriptor) for screen in declared):
            raise ValueError("Declare at least one ScreenDescriptor")
        self.screens = {screen.name: screen for screen in declared}
        if len(self.screens) != len(declared):
            raise ValueError("Screen names must be unique")
        self.output_dir = Path(output_dir)
        self.trace = trace or (lambda *args, **kwargs: None)
        self.dump_frames = bool(dump_frames)
        self.frames = {}
        self.counts = {screen.name: 0 for screen in declared}
        self.changed = {screen.name: 0 for screen in declared}
        self._captured_screens = {}
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def screen(self, name="main"):
        """Return a declared screen, or None when an optional screen is absent."""
        return self.screens.get(name)

    def capture(self, memory_read, screen="main"):
        descriptor = self.screen(screen)
        if descriptor is None:
            raise ValueError(f"Screen is not declared: {screen}")
        raw = bytes(memory_read(descriptor.framebuffer, descriptor.byte_size))
        if len(raw) != descriptor.byte_size:
            raise ValueError(f"Expected {descriptor.byte_size} framebuffer bytes, received {len(raw)}")
        old = self.frames.get(screen)
        # Keep the real memory read and flush accounting, but compare the exact
        # immutable bytes before hashing or decoding them again. A descriptor
        # change still needs a new image even when the underlying bytes match.
        same_raw = old is not None and old.raw == raw
        digest = old.digest if same_raw else sha256(raw).hexdigest()
        self.counts[screen] += 1
        different = not same_raw or self._captured_screens.get(screen) != descriptor
        if different:
            image = decode_pixels(raw, descriptor.width, descriptor.height, descriptor.format)
            frame = Frame(image, raw, digest, self.counts[screen], screen == "secondary", screen)
            self.changed[screen] += 1
            self.frames[screen] = frame
            self._captured_screens[screen] = descriptor
            if self.dump_frames:
                stem = f"{screen}-{frame.number:06d}"
                image.save(self.output_dir / (stem + ".png"))
                (self.output_dir / (stem + ".raw")).write_bytes(raw)
                image.save(self.output_dir / (screen + "-latest.png"))
                (self.output_dir / (screen + "-latest.raw")).write_bytes(raw)
                (self.output_dir / (stem + ".json")).write_text(
                    json.dumps(self._metadata(descriptor, frame), indent=2), encoding="utf8")
        self.trace("lcd", "frame", display=screen, number=self.counts[screen],
                   changed=different, digest=digest, width=descriptor.width, height=descriptor.height,
                   framebuffer=descriptor.framebuffer, bytes=len(raw))
        return digest

    @staticmethod
    def _metadata(screen, frame):
        fmt = screen.format
        metadata = {"name": screen.name, "frame": frame.number, "sha256": frame.digest,
                    "address": screen.framebuffer, "width": screen.width, "height": screen.height,
                    "bpp": fmt.bpp}
        if fmt.layout == "vertical-bitplanes":
            metadata.update(layout="column-major vertical 8-pixel pages, contiguous planes",
                bit_order=fmt.bit_order, palette=list(fmt.grayscale_palette),
                plane_order=None if fmt.plane_order is None else list(fmt.plane_order))
        elif fmt.layout == "packed":
            metadata.update(layout="row-major packed grayscale", bit_order=fmt.bit_order,
                palette=list(fmt.grayscale_palette), row_stride=(screen.width * fmt.bpp + 7) // 8)
        else:
            metadata.update(layout="row-major packed RGB565", byte_order=fmt.byte_order)
        if screen.pixel_interpretation_confidence is not None:
            metadata["pixel_interpretation_confidence"] = screen.pixel_interpretation_confidence
        return metadata
