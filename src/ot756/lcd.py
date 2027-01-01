"""Guarded native LCD traffic and explicitly virtual logical GRAM projection.

The probe response 0x0773 is a virtual board choice, not recovered physical
panel identity. Original firmware performs initialization and rendering.
Only native-calibrated RGB565 and paired upper-6:6:6 traffic is projected. Physical
orientation, window wrapping and RGB/BGR wiring remain unknown. An image here
is hardware-emulation output under the named virtual policy, never a Home claim.
"""
from collections import deque

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-lcd-0773-gram565-666-virtual-rgb-v3'
SELECTOR_BASE = 0x02400000
DATA_BASE = 0x02480000
DATA_SIZE = 0x14000
VIRTUAL_PROBE_ID = 0x0773
PIXEL_INDEX = 0x22
BUS_CONFIGURATION = 0x06008058
HISTORY_LIMIT = 128
WIDTH, HEIGHT = 128, 160
PROJECTED_ENTRIES = frozenset((0x1030, 0x1230, 0x9030, 0x9230))
PROJECTION_ISSUES = frozenset((
    'no complete validated native frame',
    'uncalibrated wire mode modified GRAM; awaiting complete validated frame',
    'unvalidated native window; awaiting complete validated frame',
    'unvalidated native cursor; awaiting complete validated frame',
))
CONTROL_INDICES = frozenset((0, 1, 2, 3, 4, 5, 6, 7, 11, 12, 13, 14, 15,
                            0x11, 0x14, 0x15, 0x16, 0x17, 0x20, 0x21,
                            *range(0x30, 0x38), 0x3A, 0x3B))
ENTRY_WORDS = frozenset((0x1030, 0x1230, 0x9030, 0x9230))
# Live instruction ranges and independently identified original backing.
# Full comparison sizes include each routine's relevant literal pools.
# Native scatter copies raw FCC624..FE77A0 to low D0C8..28244.
CODE_GUARDS = (
    (0x03BBADF0, 0x03BBAE50, 0xBBADF0, 0x68, 'Thumb'),
    (0x03BBAE7C, 0x03BBAE98, 0xBBAE7C, 0x20, 'Thumb'),
    (0x03BBAF58, 0x03BBAFC2, 0xBBAF58, 0x78, 'Thumb'),
    (0x03BBB238, 0x03BBB2F4, 0xBBB238, 0xBC, 'Thumb'),
    (0x03BBB364, 0x03BBB624, 0xBBB364, 0x2CC, 'Thumb'),
    (0x03BBB630, 0x03BBB758, 0xBBB630, 0x130, 'Thumb'),
    (0x03BBB760, 0x03BBB790, 0xBBB760, 0x38, 'Thumb'),
    (0x13B8C, 0x13C40, 0xFD30E8, 0xC4, 'Thumb'),
    (0x10AA0, 0x10ABC, 0xFCFFFC, 0x1C, 'ARM'),
    (0x10B20, 0x10B9C, 0xFD007C, 0x7C, 'ARM'),
    # Complete original transparency transfers, including their literal pools.
    # R4-R7 and live LR hold pixel data; the native PUSH/POP owns the return.
    (0x10BA4, 0x10C6C, 0xFD0100, 0xD4, 'ARM'),
    (0x10C78, 0x10D40, 0xFD01D4, 0xD4, 'ARM'),
    (0x10D4C, 0x10E80, 0xFD02A8, 0x140, 'ARM'),
)


class LCDController:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None  # Immutable host cache; excluded from saved state.
        self.selected = None
        self.registers = {}
        self.transactions = deque(maxlen=HISTORY_LIMIT)
        self.id_read_count = self.selector_write_count = self.control_write_count = 0
        self.wire_halfword_writes = self.wire_word_writes = 0
        # Every known cell contains raw RGB565 or packed 18-bit components,
        # tagged independently so validated format changes lose no source bits.
        # Unknown
        # initial GRAM is never exported as a manufactured zero-filled image.
        self.gram_pixels = [None] * (WIDTH*HEIGHT)
        self.gram_formats = [None] * (WIDTH*HEIGHT)
        self.gram_cursor = None
        self.gram_written_count = self.gram_pixel_writes = 0
        self.projection_issue = 'no complete validated native frame'
        self.projection_invalidations = 0
        # A paired pixel commits only after both native nine-bit samples arrive.
        self.pending_sample = self.pending_entry = None
        # Host-only RGB normalization cache; excluded/rebuilt by state adapter.
        self._projection_cache = None

    @staticmethod
    def handles(address):
        return address == SELECTOR_BASE or DATA_BASE <= address < DATA_BASE+DATA_SIZE

    def _fail(self, reason):
        raise Trap(f'OT756 LCD: {reason}; {self.machine.context()}')

    def _guard(self):
        context = self.machine.context()
        pc = context['pc']
        firmware = getattr(self.machine, 'firmware', None)
        if self.firmware is None:
            if firmware is None or firmware.sha256 != IMAGE_SHA256:
                self._fail('unsupported firmware identity')
            self.firmware = firmware
        if (firmware is not self.firmware
                or not (type(firmware) is FirmwareImage and type(firmware.data) is bytes
                        and type(firmware.file_data) is bytes) and firmware.sha256 != IMAGE_SHA256):
            self._fail('firmware object/identity changed')
        span = None
        for candidate in CODE_GUARDS:
            if candidate[0] <= pc < candidate[1]:
                span = candidate
                break
        if span is None or context['mode'] != 0x13 or context['state'] != span[4]:
            self._fail('unsupported original execution context')
        start, _, raw, size, _ = span
        if start < 0x03000000 and not getattr(self.machine, 'remapped', False):
            self._fail('copied-code lifetime before native remap')
        if self.machine.read(start, size) != firmware.data[raw:raw+size]:
            self._fail('original/copy code or literal identity')
        return context

    def _record(self, operation, address, width, value, context):
        self.transactions.append(dict(operation=operation, address=address,
            width=width, value=value, index=self.selected,
            pc=context['pc'], cpsr=context['cpsr'], lr=context['lr'], sp=context['sp']))

    def _probe_context(self, context):
        if (context['lr'] != 0x03BBAFAD
                or self.machine.board.configuration.get(BUS_CONFIGURATION) != 3
                or self.machine.read(0x03BBAF90, 0x40) != self.firmware.data[0xBBAF90:0xBBAFD0]):
            self._fail('unsupported initial probe caller/code/bus configuration')

    def read(self, address, width):
        context = self._guard()
        if (address != DATA_BASE or width != 2 or self.selected != 0
                or context['pc'] != 0x03BBAF64):
            self._fail(f'unsupported read {address:#010x} width={width}')
        self._probe_context(context)
        self.id_read_count += 1
        self._record('read', address, width, VIRTUAL_PROBE_ID, context)
        return VIRTUAL_PROBE_ID

    def write(self, address, width, value):
        context = self._guard()
        if type(value) is not int or width not in (2, 4) or not 0 <= value < 1 << (8*width):
            self._fail('unsupported store width/value')
        if address == SELECTOR_BASE:
            if width != 2 or value not in CONTROL_INDICES | {PIXEL_INDEX}:
                self._fail('unsupported selector index/width')
            if self.pending_sample is not None and value != PIXEL_INDEX:
                self._fail('selector change during incomplete packed wire sample')
            if self.id_read_count == 0:
                if context['pc'] != 0x03BBAF5E or value != 0:
                    self._fail('configuration before original initial probe')
                self._probe_context(context)
            self.selected = value
            self.selector_write_count += 1
        elif self.selected in CONTROL_INDICES:
            if address != DATA_BASE or width != 2 or not self.id_read_count:
                self._fail('configuration requires probed exact halfword data port')
            if self.selected == 5 and value not in ENTRY_WORDS:
                self._fail(f'unsupported entry mode {value:#x}')
            if self.selected == 0x21:
                x, y = value & 255, value >> 8
                self.gram_cursor = (x, y) if x < WIDTH and y < HEIGHT else None
            self.registers[self.selected] = value
            self.control_write_count += 1
        elif self.selected == PIXEL_INDEX:
            entry = self.registers.get(5)
            if entry not in ENTRY_WORDS:
                self._fail('wire data before supported native entry mode')
            paired = bool(entry & 0x8000)
            expected_bus = 0x8003 if paired else 3
            if self.machine.board.configuration.get(BUS_CONFIGURATION) != expected_bus:
                self._fail('unsupported bus/entry-mode combination')
            extent = DATA_SIZE if paired else DATA_SIZE//2
            if (width == 2 and address != DATA_BASE or width == 4 and
                    (not DATA_BASE <= address <= DATA_BASE+extent-4 or address & 3)):
                self._fail('unsupported wire extent/alignment')
            if paired and (value & 0x7F or width == 4 and value & 0x007F0000):
                self._fail('unsupported packed nine-bit wire sample')
            samples = [value & 0xFFFF] if width == 2 else [value & 0xFFFF, value >> 16]
            self._project_wire(entry, samples)
            if width == 2:
                self.wire_halfword_writes += 1
            else:
                self.wire_word_writes += 1
        else:
            self._fail('data write before supported selector')
        self._record('write', address, width, value, context)

    def _invalidate_projection(self, reason):
        self._projection_cache = None
        if self.gram_written_count or self.projection_issue != reason:
            self.projection_invalidations += 1
        if self.gram_written_count:
            self.gram_pixels = [None] * (WIDTH*HEIGHT)
            self.gram_formats = [None] * (WIDTH*HEIGHT)
            self.gram_written_count = 0
        self.gram_cursor = None
        self.projection_issue = reason

    def _project_wire(self, entry, samples):
        if entry not in PROJECTED_ENTRIES:
            self._invalidate_projection(
                'uncalibrated wire mode modified GRAM; awaiting complete validated frame')
            if entry & 0x8000:
                for sample in samples:
                    if self.pending_sample is None:
                        self.pending_sample, self.pending_entry = sample >> 7, entry
                    else:
                        self.pending_sample = self.pending_entry = None
            return
        decoded = []
        if entry & 0x8000:
            for sample in samples:
                if self.pending_sample is None:
                    self.pending_sample, self.pending_entry = sample >> 7, entry
                else:
                    decoded.append((self.pending_sample << 9) | (sample >> 7))
                    self.pending_sample = self.pending_entry = None
        else:
            decoded = samples
        horizontal, vertical = self.registers.get(0x16), self.registers.get(0x17)
        if horizontal is None or vertical is None:
            self._invalidate_projection('unvalidated native window; awaiting complete validated frame')
            return
        x0, x1, y0, y1 = horizontal & 255, horizontal >> 8, vertical & 255, vertical >> 8
        if not (0 <= x0 <= x1 < WIDTH and 0 <= y0 <= y1 < HEIGHT):
            self._invalidate_projection('unvalidated native window; awaiting complete validated frame')
            return
        if self.gram_cursor is None or not (x0 <= self.gram_cursor[0] <= x1
                                           and y0 <= self.gram_cursor[1] <= y1):
            self._invalidate_projection('unvalidated native cursor; awaiting complete validated frame')
            return
        x, y = self.gram_cursor
        source_format = 18 if entry & 0x8000 else 16
        for sample in decoded:
            destination = y*WIDTH+x
            old_sample = self.gram_pixels[destination]
            if old_sample is None:
                self.gram_written_count += 1
            if old_sample != sample or self.gram_formats[destination] != source_format:
                self.gram_pixels[destination] = sample
                self.gram_formats[destination] = source_format
                self._projection_cache = None
            # A repeated value remains a real native pixel/bus write. Cursor,
            # coverage and diagnostics do not depend on host normalization work.
            self.gram_pixel_writes += 1
            # Virtual logical orientation/wrap, supported by native source
            # order/window fixtures; physical panel scanout remains unknown.
            x += 1
            if x > x1:
                x, y = x0, y+1
                if y > y1:
                    y = y0
        self.gram_cursor = (x, y)
        if self.gram_written_count == WIDTH*HEIGHT:
            self.projection_issue = None

    def projection(self):
        """Withhold images until every logical cell has known native content."""
        available = (self.gram_written_count == WIDTH*HEIGHT
                     and self.projection_issue is None and self.pending_sample is None)
        rgb = None
        if available and getattr(self, '_projection_cache', None) is None:
            buffer = bytearray(WIDTH*HEIGHT*3)
            for index, sample in enumerate(self.gram_pixels):
                if self.gram_formats[index] == 16:
                    c0, c1, c2 = sample >> 11, (sample >> 5) & 63, sample & 31
                    parts = c0 << 3 | c0 >> 2, c1 << 2 | c1 >> 4, c2 << 3 | c2 >> 2
                else:
                    c0, c1, c2 = sample >> 12, (sample >> 6) & 63, sample & 63
                    parts = c0 << 2 | c0 >> 4, c1 << 2 | c1 >> 4, c2 << 2 | c2 >> 4
                buffer[index*3:index*3+3] = bytes(parts)
            self._projection_cache = bytes(buffer)
        if available:
            rgb = self._projection_cache
        reason = self.projection_issue or ('incomplete packed wire sample' if self.pending_sample is not None else None)
        return dict(available=available, reason=reason,
                    kind='hardware-emulation logical GRAM projection under explicit virtual policy',
                    width=WIDTH, height=HEIGHT, rgb=rgb,
                    native_written_pixels=self.gram_written_count,
                    virtual_policy='x-first inclusive-window wrap; source c0/c1/c2 mapped to RGB',
                    physical_panel_orientation_and_channel_wiring='UNKNOWN')

    def validate_state(self):
        counters = (self.id_read_count, self.selector_write_count,
                    self.control_write_count, self.wire_halfword_writes, self.wire_word_writes)
        if (self.selected is not None and (type(self.selected) is not int
                    or self.selected not in CONTROL_INDICES | {PIXEL_INDEX})
                or type(self.registers) is not dict or not set(self.registers) <= CONTROL_INDICES
                or any(type(k) is not int or type(v) is not int or not 0 <= v <= 0xFFFF
                       for k, v in self.registers.items())
                or 5 in self.registers and self.registers[5] not in ENTRY_WORDS
                or any(type(value) is not int or value < 0 for value in counters)
                or self.id_read_count == 0 and (self.registers or self.control_write_count
                    or self.wire_halfword_writes or self.wire_word_writes
                    or self.selected not in (None, 0))
                or (self.wire_halfword_writes or self.wire_word_writes)
                    and self.registers.get(5) not in ENTRY_WORDS
                or self.control_write_count < len(self.registers)
                or self.selected is None and any(counters)
                or not isinstance(self.transactions, deque) or self.transactions.maxlen != HISTORY_LIMIT
                or len(self.transactions) != min(sum(counters), HISTORY_LIMIT)):
            raise ValueError('Invalid OT756 saved LCD configuration')
        if (type(self.gram_pixels) is not list or len(self.gram_pixels) != WIDTH*HEIGHT
                or type(self.gram_formats) is not list or len(self.gram_formats) != WIDTH*HEIGHT
                or any((value is None) != (source_format is None)
                       or source_format is not None and (type(source_format) is not int
                           or source_format not in (16, 18) or type(value) is not int
                           or not 0 <= value < 1 << source_format)
                       for value, source_format in zip(self.gram_pixels, self.gram_formats))
                or any(type(value) is not int or value < 0 for value in
                       (self.gram_written_count, self.gram_pixel_writes, self.projection_invalidations))
                or self.gram_written_count != sum(value is not None for value in self.gram_pixels)
                or self.gram_pixel_writes < self.gram_written_count
                or self.gram_pixel_writes > self.wire_halfword_writes+2*self.wire_word_writes
                or self.projection_issue is not None and (type(self.projection_issue) is not str
                    or self.projection_issue not in PROJECTION_ISSUES)
                or (self.projection_issue is None) != (self.gram_written_count == WIDTH*HEIGHT)
                or self.gram_cursor is not None and (type(self.gram_cursor) is not tuple
                    or len(self.gram_cursor) != 2 or any(type(value) is not int for value in self.gram_cursor)
                    or not (0 <= self.gram_cursor[0] < WIDTH and 0 <= self.gram_cursor[1] < HEIGHT))
                or (self.pending_sample is None) != (self.pending_entry is None)
                or self.pending_sample is not None and (type(self.pending_sample) is not int
                    or not 0 <= self.pending_sample <= 511
                    or type(self.pending_entry) is not int or self.pending_entry not in (0x9030, 0x9230)
                    or self.registers.get(5) != self.pending_entry or self.selected != PIXEL_INDEX)):
            raise ValueError('Invalid OT756 saved logical GRAM/projection state')
        keys = {'operation', 'address', 'width', 'value', 'index', 'pc', 'cpsr', 'lr', 'sp'}
        for record in self.transactions:
            span = next((span for span in CODE_GUARDS if type(record) is dict
                         and type(record.get('pc')) is int and span[0] <= record['pc'] < span[1]), None)
            if (type(record) is not dict or set(record) != keys
                    or record['operation'] not in ('read', 'write')
                    or type(record['address']) is not int or not self.handles(record['address'])
                    or type(record['width']) is not int or record['width'] not in (2, 4)
                    or type(record['value']) is not int or not 0 <= record['value'] < 1 << (record['width']*8)
                    or type(record['index']) is not int or record['index'] not in CONTROL_INDICES | {PIXEL_INDEX}
                    or any(type(record[k]) is not int or not 0 <= record[k] <= 0xFFFFFFFF
                           for k in ('pc', 'cpsr', 'lr', 'sp'))
                    or span is None or record['cpsr'] & 31 != 0x13
                    or ('Thumb' if record['cpsr'] & 32 else 'ARM') != span[4]
                    or record['operation'] == 'read' and
                    (record['address'] != DATA_BASE or record['width'] != 2
                     or record['index'] != 0 or record['value'] != VIRTUAL_PROBE_ID
                     or record['pc'] != 0x03BBAF64 or record['lr'] != 0x03BBAFAD)
                    or record['operation'] == 'write' and record['address'] == SELECTOR_BASE
                    and (record['width'] != 2 or record['value'] != record['index'])
                    or record['operation'] == 'write' and record['address'] != SELECTOR_BASE
                    and (record['index'] in CONTROL_INDICES
                         and (record['address'] != DATA_BASE or record['width'] != 2)
                         or record['index'] == PIXEL_INDEX
                         and (record['width'] == 2 and record['address'] != DATA_BASE
                              or record['width'] == 4 and (record['address'] & 3
                                  or record['address'] > DATA_BASE+DATA_SIZE-4)))):
                raise ValueError('Invalid OT756 saved LCD transaction')

    def summary(self):
        return dict(policy=POLICY, virtual_probe_id=VIRTUAL_PROBE_ID,
                    selected=self.selected,
                    registers={f'{index:#x}': value for index, value in self.registers.items()},
                    id_read_count=self.id_read_count,
                    selector_write_count=self.selector_write_count,
                    control_write_count=self.control_write_count,
                    wire_halfword_writes=self.wire_halfword_writes,
                    wire_word_writes=self.wire_word_writes,
                    wire_sample_unit='16-bit bus samples, not pixels',
                    wire_samples=self.wire_halfword_writes+2*self.wire_word_writes,
                    recent_transactions=list(self.transactions),
                    gram=dict(native_written_pixels=self.gram_written_count,
                              pixel_writes=self.gram_pixel_writes, cursor=self.gram_cursor,
                              pending_sample=self.pending_sample, pending_entry=self.pending_entry,
                              projection_available=self.projection_issue is None and self.pending_sample is None,
                              projection_issue=self.projection_issue,
                              invalidations=self.projection_invalidations,
                              projected_entries=sorted(PROJECTED_ENTRIES),
                              policy='virtual x-first inclusive-window wrap and c0/c1/c2-to-RGB'),
                    coverage='native wire and virtual logical GRAM; withholds incomplete/unvalidated projection; no Home pass')
