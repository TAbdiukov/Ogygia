"""OT-715 RAM and original LCD-write observation; no replacement drawing.

The handoff's fixed 0x55430000 surface is only a candidate: binary code loads
the live pointer from 0x030da06c after an allocator call. See the evidence doc.
"""
from dataclasses import replace
from collections import deque
from hashlib import sha256
import struct

from unicorn import UC_HOOK_MEM_WRITE, UcError

from phoneemu.cpu import UnicornCPU
from phoneemu.display import Display, PixelFormat, ScreenDescriptor
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory_write_counter import create as create_write_counter

CANDIDATE_FRAMEBUFFER = 0x55430000
FRAMEBUFFER_POINTER = 0x030DA06C
WIDTH = 160
HEIGHT = 104
ROW_STRIDE = 40
SURFACE_SIZE = ROW_STRIDE * HEIGHT
LCD_COMMAND_PORT = 0x02800000
LCD_DATA_PORT = 0x02880000
LCD_PORT_PAGE_SIZE = 0x1000
LCD_PANEL_DESCRIPTOR = 0x03CF13A8
LCD_WIDTH = 100
LCD_HEIGHT = 150
LCD_ROW_STRIDE = LCD_WIDTH // 4
GUI_DESCRIPTOR = 0x03093078
GUI_HANDLE = 0x030AB090
GUI_OWNER = 0x030931D4
GUI_TOP_PADDING = 2
GUI_NATIVE_BYTES = 2 * LCD_WIDTH * ((LCD_HEIGHT + GUI_TOP_PADDING + 7) // 8)
GUI_IMAGE_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
# Original allocator/clear, pixel writer, drawing-origin adjustment, submitter
# and the UI's descriptor handle. Expected bytes come from the external image.
GUI_CODE_RANGES = ((0x03C363A2, 0x03C36590), (0x03C3121E, 0x03C31288),
                   (0x03C35328, 0x03C3541E), (0x03C36180, 0x03C363A2),
                   (0x03DF011C, 0x03DF0130))


def decode_gui_surface(raw):
    """Normalize native vertical halfwords to the host's packed 2-bpp rows.

    Native visible (x,y) occupies pair 14-2*((y+2)&7), in little-endian
    halfword ((y+2)//8)*100+x. The first two physical rows are hidden.
    """
    if len(raw) != GUI_NATIVE_BYTES:
        raise ValueError(f'Expected {GUI_NATIVE_BYTES} native GUI bytes, got {len(raw)}')
    words = struct.unpack(f'<{GUI_NATIVE_BYTES // 2}H', raw)
    packed = bytearray(LCD_ROW_STRIDE * LCD_HEIGHT)
    for y in range(LCD_HEIGHT):
        row, shift = (y + GUI_TOP_PADDING) // 8, 14 - 2 * ((y + GUI_TOP_PADDING) & 7)
        for x in range(LCD_WIDTH):
            pixel = words[row * LCD_WIDTH + x] >> shift & 3
            packed[y * LCD_ROW_STRIDE + x // 4] |= pixel << (6 - 2 * (x & 3))
    return bytes(packed)


class LCDWriteBus:
    """Capture evidenced LCD stores without inventing panel read/status data.

    Register framing is decoded only when an attached observer's selected
    descriptor matches the binary-evidenced 100x150 driver. The alternative
    single-byte panel protocol remains a raw write sink.
    """
    def __init__(self, trace=None, *, context=None):
        self.trace = trace or (lambda *args, **kwargs: None)
        self.context = context or (lambda: {})
        self.writes = self.read_attempts = 0
        self.command_writes = self.data_writes = 0
        self.command_bytes = self.data_bytes = 0
        self.widths = {1: 0, 2: 0}
        self.recent = deque(maxlen=64)
        self._stream_digest = sha256()
        self.display = None
        self.selected_panel = lambda: None
        self._panel = None
        self._partial = {}
        self.command = None
        self.registers = {}
        self.cursor = None
        self.gram = {}
        self.gram_writes = 0

    def attach_display(self, display, *, selected_panel):
        if self.display is not None:
            raise ValueError('LCD display observer is already attached')
        self.display, self.selected_panel = display, selected_panel

    def _observe_transfer(self, port, width, value, *, panel=None):
        panel = self.selected_panel() if panel is None else panel
        if panel != self._panel:
            self._partial.clear()
            self.command = self.cursor = None
            self.registers.clear()
            self._panel = panel
        if self.display is None or panel != LCD_PANEL_DESCRIPTOR:
            return
        other = 'data' if port == 'command' else 'command'
        if other in self._partial or (width == 2 and port in self._partial):
            raise Trap('OT715 LCD transfer interrupts an incomplete high/low word')
        if width == 1:
            if port not in self._partial:
                self._partial[port] = value
                return
            value |= self._partial.pop(port) << 8
        if port == 'command':
            self.command = value
            return
        if self.command is None:
            raise Trap('OT715 LCD data has no preceding controller command')
        if self.command != 0x12:
            # Shadow original initialization/control writes for diagnostics.
            # They never provide guest readback or invented optical effects.
            self.registers[self.command] = value
            if self.command == 0x11:
                self.cursor = value
            return
        if self.registers.get(5) != 4:
            raise Trap('OT715 LCD GRAM cursor mode is not established (expected register 5 = 4)')
        if self.cursor is None or 0x10 not in self.registers:
            raise Trap('OT715 LCD GRAM write requires original address and mask setup')
        address = self.cursor
        if not (0 <= address >> 5 < LCD_WIDTH and 0 <= (address & 31) <= 18):
            raise Trap(f'OT715 LCD GRAM cursor outside evidenced geometry: {address:#x}; wrap unknown')
        mask = self.registers[0x10]
        old = self.gram.get(address, 0)
        updated = (old & mask) | (value & ~mask & 0xFFFF)
        self.gram[address] = updated
        self.gram_writes += 1
        self.display.observe_lcd_word(address, updated, ~mask & 0xFFFF)
        # Native 03C1AD20 sends successive source words and advances logical X.
        # No wrapping behavior is inferred beyond the final visible column.
        self.cursor -= 32

    @staticmethod
    def handles(address, width):
        return address in (LCD_COMMAND_PORT, LCD_DATA_PORT) and width in (1, 2)

    def read(self, address, width):
        self.read_attempts += 1
        self.trace('lcd', 'unimplemented_read', address=address, width=width, **self.context())
        raise Trap(f'Unimplemented OT715 LCD read: {address:#010x}, width={width}; '
                   'no panel status or ID value is established')

    def write(self, address, width, value):
        self._write(address, width, value)

    def _write(self, address, width, value, *, context=None, panel=None):
        """Apply a port store with its captured architectural observation.

        Native passive transport supplies these only for an already accepted,
        fully guarded GRAM payload byte. Ordinary writes read current context
        and panel ownership here, preserving their original error boundaries.
        """
        if not self.handles(address, width):
            raise Trap(f'Unsupported OT715 LCD write: {address:#010x}, width={width}')
        if type(value) is not int or not 0 <= value < 1 << (8 * width):
            raise ValueError('LCD transfer value must fit its access width')
        port = 'command' if address == LCD_COMMAND_PORT else 'data'
        self.writes += 1
        self.widths[width] += 1
        if port == 'command':
            self.command_writes += 1
            self.command_bytes += width
            count = self.command_writes
        else:
            self.data_writes += 1
            self.data_bytes += width
            count = self.data_writes
        row = dict(address=address, width=width, value=value, port=port,
                   sequence=self.writes, port_count=count,
                   **(self.context() if context is None else context))
        self.recent.append(row)
        # Digest records include width/address: two STRB transfers remain
        # distinguishable from one STRH, without retaining an unbounded stream.
        self._stream_digest.update(struct.pack('<IBI', address, width, value))
        if count <= 8 or count & (count - 1) == 0:
            self.trace('lcd', 'port_write_sample', **row)
        self.trace('lcd_bytes', 'port_write', **row)
        self._observe_transfer(port, width, value, panel=panel)

    def snapshot(self):
        return dict(command_port=LCD_COMMAND_PORT, data_port=LCD_DATA_PORT,
                    writes=self.writes, read_attempts=self.read_attempts,
                    command_writes=self.command_writes, data_writes=self.data_writes,
                    command_bytes=self.command_bytes, data_bytes=self.data_bytes,
                    widths=dict(self.widths), recent=list(self.recent),
                    stream_sha256=self._stream_digest.hexdigest(),
                    selected_panel=self._panel, command=self.command,
                    registers=dict(self.registers), cursor=self.cursor,
                    gram_writes=self.gram_writes, gram_words=len(self.gram),
                    policy='Write-only transfers; selected 100x150 driver GRAM observer; no readback')


class OT715Display(Display):
    def __init__(self, output_dir, trace=None, *, framebuffer=CANDIDATE_FRAMEBUFFER,
                 bit_order="msb", palette=(255, 170, 85, 0), dump_frames=True):
        descriptor = ScreenDescriptor("main", framebuffer, WIDTH, HEIGHT,
            PixelFormat(layout="packed", bpp=2, bit_order=bit_order, palette=palette),
            "STRONG INFERENCE geometry and MSB packing; UNKNOWN optical palette/panel path")
        super().__init__([descriptor], output_dir, trace, dump_frames=dump_frames)
        self.ram_surface = descriptor
        self.source = 'ram_surface'
        self.lcd_raw = bytearray(LCD_ROW_STRIDE * LCD_HEIGHT)
        self.lcd_writes = 0
        self.lcd_written_pixels = set()
        self.dirty = False
        self.write_count = 0
        self.dirty_rows = set()
        self._core = None
        self._hook = None
        self._ram_write_counter = None
        self.gui_surface = None
        self._gui_write_counter = None
        self.gui_writes = 0
        self.gui_bindings = 0
        self._gui_hook = None
        self._gui_code = ()
        self._gui_supported = False
        self._gui_code_generation = -1
        self._gui_code_dirty = True
        self._gui_code_valid = False
        self._gui_code_hooks = []
        self._gui_pointer_dirty = True
        self._gui_pointer_generation = -1
        self._gui_pointer_regions = ()
        self._gui_pointer_cached = None
        self._gui_pointer_owner = None
        self._gui_capture_descriptor = None
        self._gui_capture_native = None
        self._gui_capture_packed = None

    def attach(self, core):
        """Observe mapped guest storage without copying or replacing stores."""
        if self._core is not None:
            raise ValueError("Display is already attached")
        self._core = core
        self._install_hook()
        firmware = getattr(core, 'firmware', None)
        if firmware is not None:
            image = firmware.data
            self._gui_supported = (len(image) == 0x600000 and
                firmware.sha256 == GUI_IMAGE_SHA256 and sha256(image).hexdigest() == GUI_IMAGE_SHA256)
            if self._gui_supported:
                self._gui_code = tuple((start, image[start - 0x03A00000:end - 0x03A00000])
                                       for start, end in GUI_CODE_RANGES)
                for start, end in GUI_CODE_RANGES:
                    for address in (start, start - 0xA00000):
                        self._gui_code_hooks.append(core.uc.hook_add(UC_HOOK_MEM_WRITE,
                            self._gui_code_changed, begin=address, end=address + end-start - 1))
                # Ownership changes independently of pixel stores. Include
                # preceding bytes so an overlapping ARM transfer invalidates
                # the guard before any later observed store uses the cache.
                for address, size in ((GUI_DESCRIPTOR, 0x54), (GUI_HANDLE, 2), (GUI_OWNER, 2)):
                    self._gui_code_hooks.append(core.uc.hook_add(UC_HOOK_MEM_WRITE,
                        self.invalidate_gui_pointer, begin=address - 7, end=address + size - 1))

    def _gui_code_changed(self, *args):
        self._gui_code_dirty = True

    def invalidate_gui_pointer(self, *args):
        """Discard only host observation data, never guest descriptor bytes."""
        self._gui_pointer_dirty = True
        self._invalidate_gui_capture()

    def _invalidate_gui_capture(self):
        """Discard host-only normalization results; never change guest storage."""
        self._gui_capture_descriptor = None
        self._gui_capture_native = None
        self._gui_capture_packed = None

    def _gui_code_matches(self):
        generation = self._core.memory.host_write_generation
        if self._gui_code_dirty or generation != self._gui_code_generation:
            self._gui_code_valid = all(self._core.read(start, len(expected)) == expected
                                      for start, expected in self._gui_code)
            self._gui_code_dirty = False
            self._gui_code_generation = generation
        return self._gui_code_valid

    def _gui_pointer(self, *, check_code=True):
        """Accept only the original main GUI's active, owned RAM descriptor."""
        if not self._gui_supported:
            return None
        core = self._core
        try:
            generation = core.memory.host_write_generation
            regions = tuple(core.memory.descriptors)
            if (self._gui_pointer_dirty or generation != self._gui_pointer_generation
                    or len(regions) != len(self._gui_pointer_regions)
                    or any(region is not previous for region, previous in
                           zip(regions, self._gui_pointer_regions))):
                # Equal immutable descriptors can still describe distinct
                # backing storage after a remap. Retain the actual records
                # and compare identity; their equality describes geometry.
                if (len(regions) != len(self._gui_pointer_regions) or
                        any(region is not previous for region, previous in
                            zip(regions, self._gui_pointer_regions))):
                    self._invalidate_gui_capture()
                self._gui_pointer_cached = self._read_gui_pointer()
                self._gui_pointer_generation = generation
                self._gui_pointer_regions = regions
                self._gui_pointer_dirty = False
            address = self._gui_pointer_cached
            if address is not None and check_code and not self._gui_code_matches():
                return None
            return address
        except (Trap, UcError):
            self.invalidate_gui_pointer()
            return None

    def _read_gui_pointer(self):
        """Read ownership after a guest/host write or mapped-region change."""
        core = self._core
        self._gui_pointer_owner = None
        try:
            descriptor = core.read(GUI_DESCRIPTOR, 0x54)
            owner = core.read(GUI_OWNER, 2)
            handle = core.read(GUI_HANDLE, 2)
            if (handle != b'\x00\x01' or
                    descriptor[8:14] != bytes((100, 150, 0, 1, 0, 0)) or
                    descriptor[0x40:0x42] != owner or owner == b'\xff\xff' or
                    descriptor[0x43:0x45] != b'\x01\x01' or descriptor[0x51] != 0):
                return None
            address = int.from_bytes(descriptor[:4], 'little')
            # NOR also has backend write permission for command decoding.
            # Only actual initialized RAM can own this allocation.
            if address & 1 or not 0x03000000 <= address <= 0x03200000 - GUI_NATIVE_BYTES:
                return None
            if not any(region.base <= address and address + GUI_NATIVE_BYTES <= region.base + region.size
                       and 'r' in region.permissions and 'w' in region.permissions
                       for region in core.memory.descriptors):
                return None
            self._gui_pointer_owner = (bytes(descriptor), bytes(handle), bytes(owner))
            return address
        except (Trap, UcError):
            return None

    @property
    def gui_writes(self):
        counter = getattr(self, '_gui_write_counter', None)
        return counter.value if counter is not None else self.__dict__['gui_writes']

    @gui_writes.setter
    def gui_writes(self, value):
        counter = getattr(self, '_gui_write_counter', None)
        if counter is not None:
            if type(value) is int and 0 <= value < 1 << 64:
                counter.value = value
            else:
                counter.revoke()
                # Keep the installed fallback hook, but an unbounded host
                # injection no longer uses its bounded native count storage.
                self._gui_write_counter = None
        self.__dict__['gui_writes'] = value

    def _drop_gui_hook(self):
        counter = self._gui_write_counter
        if counter is not None:
            self.__dict__['gui_writes'] = counter.value
            counter.close()
            self._gui_write_counter = None
        elif self._gui_hook is not None:
            self._core.uc.hook_del(self._gui_hook)
        self._gui_hook = None

    def refresh_gui_surface(self):
        """Follow descriptor ownership, without allocating or writing guest RAM."""
        address = self._gui_pointer()
        previous = self.gui_surface.framebuffer if self.gui_surface is not None else None
        if address == previous:
            return False
        self._invalidate_gui_capture()
        if self._gui_hook is not None:
            self._drop_gui_hook()
        self.gui_surface = None
        if address is None:
            if self.source == 'gui_surface':
                self.source = 'ram_surface'
                self.screens['main'] = self.ram_surface
                self.dirty = False
                self.dirty_rows.clear()
            self.trace('framebuffer', 'gui_surface_released', previous=previous)
            return True
        self.gui_surface = ScreenDescriptor('main', address, LCD_WIDTH, LCD_HEIGHT,
            PixelFormat(layout='packed', bpp=2, bit_order='msb', palette=self.ram_surface.format.palette),
            'CONFIRMED native 100x150 vertical 2-bit halfwords with two hidden rows; '
            'host capture normalized to packed rows; UNKNOWN optical palette')
        observer = getattr(getattr(self._core, 'lcd_writes', None), 'gui', None)
        counter = observer.install(address) if observer is not None else None
        if counter is not None:
            self._gui_write_counter, self._gui_hook = counter, counter.hook
        else:
            self._gui_hook = self._core.uc.hook_add(UC_HOOK_MEM_WRITE, self._gui_guest_write,
                begin=address, end=address + GUI_NATIVE_BYTES - 1)
        self.gui_bindings += 1
        if self.source != 'lcd_gram':
            self.source = 'gui_surface'
            self.screens['main'] = self.gui_surface
            self.dirty = True
            self.dirty_rows = set(range(LCD_HEIGHT))
        self.trace('framebuffer', 'gui_surface_pointer', address=address, previous=previous,
                   descriptor=GUI_DESCRIPTOR, native_bytes=GUI_NATIVE_BYTES)
        # A live descriptor or an initial blank capture is not a pixel store.
        return True

    def _gui_guest_write(self, uc, access, address, width, value, data):
        surface = self.gui_surface
        if surface is None or (self._core.pending and self._core.pending[0] == 'trap'):
            return
        offset = address - surface.framebuffer
        if (width <= 0 or offset < 0 or offset + width > GUI_NATIVE_BYTES or
                self._gui_pointer() != surface.framebuffer):
            return
        self.gui_writes += 1
        if self.source == 'gui_surface':
            rows = set()
            for word in range(offset // 2, (offset + width - 1) // 2 + 1):
                first = (word // LCD_WIDTH) * 8 - GUI_TOP_PADDING
                rows.update(range(max(0, first), min(LCD_HEIGHT, first + 8)))
            first = not self.dirty
            self.dirty = True
            self.dirty_rows.update(rows)
            if first:
                self.trace('framebuffer', 'gui_dirty', address=address, width=width,
                           value=value, writes=self.gui_writes, **self._core.context())
        self._core.mark('MILESTONE_FIRST_FRAMEBUFFER_WRITE', address=address,
                        framebuffer=surface.framebuffer, source='gui_surface')
        observer = getattr(getattr(self._core, 'lcd_writes', None), 'gui', None)
        if observer is not None:
            observer.after_write()

    def _drop_ram_hook(self):
        if self._ram_write_counter is not None:
            self.flush_ram_writes()
            self._ram_write_counter.close()
            self._ram_write_counter = None
        elif self._hook is not None:
            self._core.uc.hook_del(self._hook)
        self._hook = None

    def _install_hook(self):
        self._drop_ram_hook()
        screen = self.ram_surface
        core = self._core
        if getattr(core, 'lcd_writes', None) is not None and self._ram_span_is_writable():
            self._ram_write_counter = create_write_counter(core.cpu.native_hooks, core.uc,
                self._guest_write, begin=screen.framebuffer, size=screen.byte_size, fixed_span=True)
        if self._ram_write_counter is not None:
            self._hook = self._ram_write_counter.hook
        else:
            self._hook = core.uc.hook_add(UC_HOOK_MEM_WRITE, self._guest_write,
                begin=screen.framebuffer, end=screen.framebuffer + screen.byte_size - 1)

    def _ram_span_is_writable(self):
        # Game drawing uses initialized RAM. The observer is bound to this
        # address until refresh_surface installs a new hook between slices.
        memory = self._core.memory
        mapping = memory._shared.get(0x03000000)
        if mapping is None:
            return False
        region = mapping[0]
        address = self.ram_surface.framebuffer
        return (region in memory.descriptors and 'w' in region.permissions
                and region.base <= address
                and address + SURFACE_SIZE <= region.base + region.size)

    def arm_ram_writes(self, context):
        counter, core = self._ram_write_counter, self._core
        if (counter is not None and type(self) is OT715Display
                and core.display is self and self.source == 'lcd_gram' and core.pending is None
                and type(self.ram_surface) is ScreenDescriptor
                and self.ram_surface.framebuffer == counter.begin
                and self.ram_surface.byte_size == SURFACE_SIZE
                and type(self.write_count) is int
                and type(core.milestones) is dict
                and 'MILESTONE_FIRST_FRAMEBUFFER_WRITE' in core.milestones
                and getattr(core.mark, '__func__', None) is _RAM_MARK
                and getattr(core.context, '__func__', None) is context
                and getattr(core.cpu.execution_position, '__func__', None) is _RAM_POSITION
                and getattr(self._guest_write, '__func__', None) is _RAM_GUEST_WRITE
                and getattr(self.observe_write, '__func__', None) is _RAM_OBSERVE_WRITE
                and self._ram_span_is_writable()):
            counter.resume()

    def flush_ram_writes(self):
        counter = self._ram_write_counter
        if counter is None or not counter.active:
            return False
        counter.revoke()
        count = counter.value
        if count:
            self.write_count += count
            counter.value = 0
        return True

    def _guest_write(self, uc, access, address, width, value, data):
        # Unicorn also invokes this pre-write hook for unmapped/protected
        # stores. A candidate address or rounded page padding is not evidence
        # of a committed framebuffer write; let the normal bus fault report
        # it without dirtying a surface that cleanup cannot read.
        writable = any(region.base <= address and address + width <= region.base + region.size
                       and 'w' in region.permissions for region in self._core.memory.descriptors)
        if not writable or (self._core.pending and self._core.pending[0] == 'trap'):
            return
        try:
            self.observe_write(address, width, value, **self._core.context())
        except Trap as error:
            self._core.pending = ("trap", str(error))
            uc.emu_stop()
            return
        self._core.mark("MILESTONE_FIRST_FRAMEBUFFER_WRITE", address=address,
                        framebuffer=self.ram_surface.framebuffer)

    def observe_write(self, address, width, value=0, **context):
        screen = self.ram_surface
        offset = address - screen.framebuffer
        if width <= 0 or offset < 0 or offset + width > screen.byte_size:
            raise Trap(f"OT715 surface write outside bounds: {address:#010x}, width={width}")
        self.write_count += 1
        if self.source != 'ram_surface':
            return
        first = not self.dirty
        self.dirty = True
        self.dirty_rows.update(range(offset // ROW_STRIDE, (offset + width - 1) // ROW_STRIDE + 1))
        # One record per dirty interval keeps ordinary graphics traces bounded.
        if first:
            self.trace("framebuffer", "dirty", address=address, width=width, value=value,
                       write_count=self.write_count, **context)

    def bind_surface(self, address):
        """Follow an evidenced live pointer; this never allocates guest memory."""
        current = self.ram_surface
        if address == current.framebuffer:
            return False
        self._invalidate_gui_capture()
        self.ram_surface = replace(current, framebuffer=address)
        if self.source == 'ram_surface':
            self.screens["main"] = self.ram_surface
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
        gui_changed = self.refresh_gui_surface()
        read = memory_read or self._core.read
        try:
            raw = bytes(read(pointer, 4))
        except (Trap, UcError):
            return gui_changed
        if len(raw) != 4:
            return gui_changed
        address = int.from_bytes(raw, "little")
        if address in (0, CANDIDATE_FRAMEBUFFER):
            return gui_changed
        valid = any(region.base <= address and address + SURFACE_SIZE <= region.base + region.size
                    and "r" in region.permissions and "w" in region.permissions
                    for region in self._core.memory.descriptors)
        if not valid:
            return gui_changed
        if self.bind_surface(address):
            # The allocation and first clear may happen in one CPU quantum.
            if self.source == 'ram_surface':
                self.dirty = True
                self.dirty_rows.update(range(HEIGHT))
            return True
        return gui_changed

    def observe_lcd_word(self, address, value, written_mask, **context):
        """Observe eight vertical 2-bit pixels from the selected native driver.

        Address inversion and the two-row offset come from original 03CF01A4.
        Masked/unwritten values are diagnostic zero until firmware writes them;
        neither this image nor register shadows are readable by guest code.
        """
        x = 99 - (address >> 5)
        first_y = (18 - (address & 31)) * 8 - 2
        rows = set()
        visible = False
        for index in range(8):
            y = first_y + index
            shift = 2 * (7 - index)
            if not (written_mask & (3 << shift)) or not (0 <= y < LCD_HEIGHT):
                continue
            if not 0 <= x < LCD_WIDTH:
                raise Trap('OT715 LCD observed pixel outside evidenced geometry')
            visible = True
            pixel = value >> shift & 3
            offset = y * LCD_ROW_STRIDE + x // 4
            packed_shift = 6 - (x % 4) * 2
            old = self.lcd_raw[offset]
            updated = (old & ~(3 << packed_shift)) | pixel << packed_shift
            if updated != old:
                self.lcd_raw[offset] = updated
                rows.add(y)
            self.lcd_written_pixels.add(y * LCD_WIDTH + x)
        self.lcd_writes += 1
        if not visible:
            return
        if self.source != 'lcd_gram':
            self._invalidate_gui_capture()
            self.source = 'lcd_gram'
            self.screens['main'] = ScreenDescriptor('main', LCD_DATA_PORT, LCD_WIDTH, LCD_HEIGHT,
                PixelFormat(layout='packed', bpp=2, bit_order='msb',
                            palette=self.ram_surface.format.palette),
                'CONFIRMED native 100x150 coordinates; STRONG INFERENCE GRAM cursor/mask; '
                'UNKNOWN optical palette; address denotes write port, not readable framebuffer')
            self.dirty_rows.clear()
            self.dirty = True
            rows.update(first_y + index for index in range(8)
                        if written_mask & (3 << (2 * (7 - index)))
                        and 0 <= first_y + index < LCD_HEIGHT)
            self.trace('framebuffer', 'source_selected', source=self.source,
                       width=LCD_WIDTH, height=LCD_HEIGHT)
        if rows:
            self.dirty = True
            self.dirty_rows.update(rows)
        if self._core is not None:
            self._core.mark('MILESTONE_FIRST_FRAMEBUFFER_WRITE', address=LCD_DATA_PORT,
                            framebuffer=LCD_DATA_PORT, source='lcd_gram')

    def capture(self, memory_read, screen='main'):
        if self.source == 'lcd_gram' and screen == 'main':
            return super().capture(lambda address, size: bytes(self.lcd_raw), screen)
        if self.source == 'gui_surface' and screen == 'main':
            # Trap cleanup can capture before the usual per-quantum refresh.
            # Do not expose a freed/reused allocation as the previous GUI.
            self.refresh_gui_surface()
            if self.source != 'gui_surface':
                return None
            descriptor = self.screen(screen)
            native = bytes(memory_read(descriptor.framebuffer, GUI_NATIVE_BYTES))
            owned = (descriptor, self._gui_pointer_owner)
            if (self._gui_capture_descriptor != owned or
                    self._gui_capture_native != native):
                packed = decode_gui_surface(native)
                self._gui_capture_descriptor = owned
                self._gui_capture_native = native
                self._gui_capture_packed = packed
            return super().capture(lambda address, size: self._gui_capture_packed, screen)
        return super().capture(memory_read, screen)

    def capture_if_dirty(self, memory_read):
        if not self.dirty:
            return None
        digest = self.capture(memory_read)
        if digest is None:
            return None
        self.trace("framebuffer", "capture", rows=len(self.dirty_rows),
                   writes=self.write_count, digest=digest)
        self.dirty = False
        self.dirty_rows.clear()
        return digest

    def snapshot(self):
        screen = self.screen()
        return dict(framebuffer=screen.framebuffer, width=screen.width, height=screen.height,
                    row_stride=(screen.width + 3) // 4, bytes=screen.byte_size, dirty=self.dirty,
                    writes=self.write_count, captures=self.counts["main"],
                    changed=self.changed["main"], live_pointer=FRAMEBUFFER_POINTER,
                    source=self.source, ram_surface=self.ram_surface.framebuffer,
                    ram_width=WIDTH, ram_height=HEIGHT, lcd_writes=self.lcd_writes,
                    gui_surface=self.gui_surface.framebuffer if self.gui_surface else None,
                    gui_descriptor=GUI_DESCRIPTOR, gui_supported_image=self._gui_supported,
                    gui_native_bytes=GUI_NATIVE_BYTES, gui_top_padding=GUI_TOP_PADDING,
                    gui_writes=self.gui_writes, gui_bindings=self.gui_bindings,
                    lcd_written_pixels=len(self.lcd_written_pixels),
                    lcd_unwritten_pixel_policy='diagnostic zero; never guest-readable')

    def close(self):
        self._invalidate_gui_capture()
        if self._core is not None:
            self._drop_ram_hook()
            self._drop_gui_hook()
            for hook in self._gui_code_hooks:
                self._core.uc.hook_del(hook)
            self._gui_code_hooks.clear()


_RAM_GUEST_WRITE = OT715Display._guest_write
_RAM_OBSERVE_WRITE = OT715Display.observe_write
_RAM_MARK = CoreMachine.mark
_RAM_POSITION = UnicornCPU.execution_position

# Compatibility import: host controls are independent of LCD emulation.
from .window import OT715Window
