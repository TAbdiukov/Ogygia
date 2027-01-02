"""OT-311 LCD observation from native serial pixel writes.

Firmware 0x03C1B680 walks nine 96-byte pages at 0x03000320 and sends dirty
spans through 0x03C22372. Visible height 65 sits inside those nine pages.
Unchanged packed bytes are left alone, matching the OT-715 LCD observer.
"""
from hashlib import sha256

from PIL import Image

from phoneemu.display import Display, Frame, PixelFormat, ScreenDescriptor, decode_pixels
from phoneemu.screen_palettes import SCREEN_PALETTES


WIDTH = 96
HEIGHT = 65
PAGES = 9
PAGE_STRIDE = 96
RAW_SIZE = PAGES * PAGE_STRIDE
FRAMEBUFFER = 0x03000320
PALETTE_NAME = 'ot311'
PALETTE = SCREEN_PALETTES[PALETTE_NAME][1]


def decode_ot311_pages(raw):
    """Decode nine vertical 1-bpp pages and crop to the visible 96x65 panel."""
    if len(raw) != RAW_SIZE:
        raise ValueError(f'Expected {RAW_SIZE} OT-311 page bytes, got {len(raw)}')
    image = decode_pixels(
        raw, WIDTH, PAGES * 8,
        PixelFormat(layout='vertical-bitplanes', bpp=1, bit_order='lsb',
                    palette=(0, 255)))
    visible = image.crop((0, 0, WIDTH, HEIGHT))
    colored = Image.new('RGB', (WIDTH, HEIGHT))
    dark, light = PALETTE
    pixels = visible.load()
    out = colored.load()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            out[x, y] = dark if pixels[x, y] else light
    return colored


class OT311Display(Display):
    def __init__(self, output_dir, trace=None, *, dump_frames=True):
        descriptor = ScreenDescriptor(
            'main', FRAMEBUFFER, WIDTH, PAGES * 8,
            PixelFormat(layout='vertical-bitplanes', bpp=1, bit_order='lsb',
                        palette=(0, 255)),
            pixel_interpretation_confidence='STRONG INFERENCE')
        super().__init__([descriptor], output_dir, trace, dump_frames=dump_frames)
        self.lcd_raw = bytearray(RAW_SIZE)
        self.lcd_writes = 0
        self.dirty = False
        self.source = None
        self.machine = None

    def attach(self, machine):
        self.machine = machine

    def observe_lcd_bytes(self, data):
        """Record one native serial pixel payload at the current panel cursor."""
        if not data or self.machine is None:
            return
        cursor = self.machine.memory.read(0x0304C754, 2)
        x, page = cursor[0], cursor[1]
        if page >= PAGES or x >= PAGE_STRIDE:
            return
        offset = page * PAGE_STRIDE + x
        changed = False
        for index, value in enumerate(data):
            position = offset + index
            if position >= RAW_SIZE:
                break
            if self.lcd_raw[position] != value:
                self.lcd_raw[position] = value
                changed = True
        self.lcd_writes += 1
        if changed or self.source != 'lcd_serial':
            self.dirty = True
            self.source = 'lcd_serial'

    def refresh_framebuffer(self, memory_read):
        """Publish the firmware page buffer after a native flush."""
        raw = bytes(memory_read(FRAMEBUFFER, RAW_SIZE))
        if raw != bytes(self.lcd_raw):
            # Span bytes live inside the same RAM range. Prefer serial pixels
            # once the native drive path has written any LCD payload.
            if self.source != 'lcd_serial':
                self.lcd_raw[:] = raw
                self.dirty = True
                self.source = 'framebuffer'

    def capture(self, memory_read, screen='main'):
        if screen != 'main':
            return super().capture(memory_read, screen)
        if self.source is None:
            self.refresh_framebuffer(memory_read)
        if self.source is None:
            return None
        image = decode_ot311_pages(bytes(self.lcd_raw))
        raw = bytes(self.lcd_raw)
        old = self.frames.get(screen)
        same_raw = old is not None and old.raw == raw
        digest = old.digest if same_raw else sha256(raw).hexdigest()
        self.counts[screen] += 1
        descriptor = self.screen(screen)
        different = not same_raw or self._captured_screens.get(screen) != descriptor
        if different:
            frame = Frame(image, raw, digest, self.counts[screen], False, screen)
            self.changed[screen] += 1
            self.frames[screen] = frame
            self._captured_screens[screen] = descriptor
            if self.dump_frames:
                stem = f'{screen}-{frame.number:06d}'
                image.save(self.output_dir / (stem + '.png'))
                (self.output_dir / (stem + '.raw')).write_bytes(raw)
                image.save(self.output_dir / (screen + '-latest.png'))
                (self.output_dir / (screen + '-latest.raw')).write_bytes(raw)
        self.trace('lcd', 'frame', display=screen, number=self.counts[screen],
                   changed=different, digest=digest, width=WIDTH, height=HEIGHT,
                   framebuffer=FRAMEBUFFER, bytes=len(raw), source=self.source,
                   palette=PALETTE_NAME)
        self.dirty = False
        return digest

    def capture_if_dirty(self, memory_read):
        if not self.dirty:
            return None
        return self.capture(memory_read)
