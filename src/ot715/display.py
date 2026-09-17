"""OT-715 firmware surface observation; no replacement drawing or LCD protocol.

The handoff's fixed 0x55430000 surface is only a candidate: binary code loads
the live pointer from 0x030da06c after an allocator call. See the evidence doc.
"""
from dataclasses import replace

from unicorn import UC_HOOK_MEM_WRITE, UcError

from phoneemu.display import Display, PixelFormat, ScreenDescriptor
from phoneemu.errors import Trap

CANDIDATE_FRAMEBUFFER = 0x55430000
FRAMEBUFFER_POINTER = 0x030DA06C
WIDTH = 160
HEIGHT = 104
ROW_STRIDE = 40
SURFACE_SIZE = ROW_STRIDE * HEIGHT


class OT715Display(Display):
    def __init__(self, output_dir, trace=None, *, framebuffer=CANDIDATE_FRAMEBUFFER,
                 bit_order="msb", palette=(255, 170, 85, 0), dump_frames=True):
        descriptor = ScreenDescriptor("main", framebuffer, WIDTH, HEIGHT,
            PixelFormat(layout="packed", bpp=2, bit_order=bit_order, palette=palette),
            "STRONG INFERENCE geometry and MSB packing; UNKNOWN optical palette/panel path")
        super().__init__([descriptor], output_dir, trace, dump_frames=dump_frames)
        self.dirty = False
        self.write_count = 0
        self.dirty_rows = set()
        self._core = None
        self._hook = None

    def attach(self, core):
        """Observe mapped guest storage without copying or replacing stores."""
        if self._core is not None:
            raise ValueError("Display is already attached")
        self._core = core
        self._install_hook()

    def _install_hook(self):
        if self._hook is not None:
            self._core.uc.hook_del(self._hook)
        screen = self.screen()
        self._hook = self._core.uc.hook_add(UC_HOOK_MEM_WRITE, self._guest_write,
            begin=screen.framebuffer, end=screen.framebuffer + screen.byte_size - 1)

    def _guest_write(self, uc, access, address, width, value, data):
        try:
            self.observe_write(address, width, value, **self._core.context())
        except Trap as error:
            self._core.pending = ("trap", str(error))
            uc.emu_stop()
            return
        self._core.mark("MILESTONE_FIRST_FRAMEBUFFER_WRITE", address=address,
                        framebuffer=self.screen().framebuffer)

    def observe_write(self, address, width, value=0, **context):
        screen = self.screen()
        offset = address - screen.framebuffer
        if width <= 0 or offset < 0 or offset + width > screen.byte_size:
            raise Trap(f"OT715 surface write outside bounds: {address:#010x}, width={width}")
        first = not self.dirty
        self.dirty = True
        self.write_count += 1
        self.dirty_rows.update(range(offset // ROW_STRIDE, (offset + width - 1) // ROW_STRIDE + 1))
        # One record per dirty interval keeps ordinary graphics traces bounded.
        if first:
            self.trace("framebuffer", "dirty", address=address, width=width, value=value,
                       write_count=self.write_count, **context)

    def bind_surface(self, address):
        """Follow an evidenced live pointer; this never allocates guest memory."""
        current = self.screen()
        if address == current.framebuffer:
            return False
        self.screens["main"] = replace(current, framebuffer=address)
        self.dirty = False
        self.dirty_rows.clear()
        if self._core is not None:
            self._install_hook()
        self.trace("framebuffer", "surface_pointer", address=address, previous=current.framebuffer)
        return True

    def refresh_surface(self, memory_read=None, *, pointer=FRAMEBUFFER_POINTER):
        """Follow the firmware allocation only when its full extent is RAM.

        A per-quantum call is sufficient during bring-up. The initial sentinel
        is deliberately ignored, and arbitrary guest pointers never add maps.
        """
        if self._core is None:
            raise ValueError("Attach before following guest pointers")
        read = memory_read or self._core.read
        try:
            raw = bytes(read(pointer, 4))
        except (Trap, UcError):
            return False
        if len(raw) != 4:
            return False
        address = int.from_bytes(raw, "little")
        if address in (0, CANDIDATE_FRAMEBUFFER):
            return False
        valid = any(region.base <= address and address + SURFACE_SIZE <= region.base + region.size
                    and "r" in region.permissions and "w" in region.permissions
                    for region in self._core.memory.descriptors)
        if not valid:
            return False
        if self.bind_surface(address):
            # The allocation and first clear may happen in one CPU quantum.
            self.dirty = True
            self.dirty_rows.update(range(HEIGHT))
            return True
        return False

    def capture_if_dirty(self, memory_read):
        if not self.dirty:
            return None
        digest = self.capture(memory_read)
        self.trace("framebuffer", "capture", rows=len(self.dirty_rows),
                   writes=self.write_count, digest=digest)
        self.dirty = False
        self.dirty_rows.clear()
        return digest

    def snapshot(self):
        return dict(framebuffer=self.screen().framebuffer, width=WIDTH, height=HEIGHT,
                    row_stride=ROW_STRIDE, bytes=SURFACE_SIZE, dirty=self.dirty,
                    writes=self.write_count, captures=self.counts["main"],
                    changed=self.changed["main"], live_pointer=FRAMEBUFFER_POINTER)


class OT715Window:
    """Small host framebuffer window with only the established numeric keys."""
    def __init__(self, display, keypad, *, scale=4):
        if type(scale) is not int or not 1 <= scale <= 12:
            raise ValueError("Display scale must be between 1 and 12")
        import pygame
        self.pg = pygame
        self.display, self.keypad = display, keypad
        try:
            pygame.display.init()
            self.screen = pygame.display.set_mode((WIDTH * scale, HEIGHT * scale))
            pygame.display.set_caption("Alcatel OT-715 — firmware surface")
        except pygame.error as error:
            # The caller cannot close a window whose constructor did not
            # return. Release SDL here and preserve its useful error message.
            pygame.display.quit()
            raise OSError(f"OT715 display initialization failed: {error}") from error
        self.closed = False
        self.held = {}
        self._digest = None
        self._keys = {getattr(pygame, f"K_{n}"): str(n) for n in range(10)}
        self._keys.update({getattr(pygame, f"K_KP{n}"): str(n) for n in range(10)})
        self._keys[pygame.K_KP_MULTIPLY] = "*"

    def pump(self):
        for event in self.pg.event.get():
            if event.type == self.pg.QUIT:
                self.close()
                break
            elif event.type == self.pg.KEYDOWN and event.key not in self.held:
                key = getattr(event, "unicode", "")
                if key not in ("*", "#"):
                    key = self._keys.get(event.key)
                if key is not None:
                    self.held[event.key] = key
                    self.keypad.set_key(key, True)
            elif event.type == self.pg.KEYUP and event.key in self.held:
                key = self.held.pop(event.key)
                if key not in self.held.values():
                    self.keypad.set_key(key, False)
            elif event.type == self.pg.WINDOWFOCUSLOST:
                self._release_keys()
        return not self.closed

    def present(self):
        frame = self.display.frames.get("main")
        if self.closed or frame is None or frame.digest == self._digest:
            return
        surface = self.pg.image.frombytes(frame.image.convert("RGB").tobytes(), frame.image.size, "RGB")
        self.screen.blit(self.pg.transform.scale(surface, self.screen.get_size()), (0, 0))
        self.pg.display.flip()
        self._digest = frame.digest

    def _release_keys(self):
        for key in set(self.held.values()):
            self.keypad.set_key(key, False)
        self.held.clear()

    def close(self):
        if not self.closed:
            self._release_keys()
            self.pg.display.quit()
            self.closed = True
