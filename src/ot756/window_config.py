"""Sparse native address-field configuration; physical engine unknown."""
from hashlib import sha256
import struct

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-native-startup-address-fields-v1'
CONTROL, ENABLE = 0x06004800, 0x06004844
DESCRIPTOR, INPUT = 0x0316979C, 0x03169790
PROVIDER, PROVIDER_POINTER = 0x031697D0, 0x0316980C
ADDRESS_A, ADDRESS_B = 0x03BEB000, 0x03BFD380
RANGE_STORES = ((0x06004824, 0xB000, 0x03BB90F6),
                (0x06004834, 0x03BE, 0x03BB9100),
                (0x06004804, 0xD380, 0x03BB910A),
                (0x06004814, 0x03BF, 0x03BB9114))
TABLE_START, TABLE_RAW, TABLE_SIZE = 0x03BBBBC0, 0xBBBBC0, 0x40
CODE_SPANS = ((0x03BB90BC, 0xC8), (TABLE_START, TABLE_SIZE),
              (0x03B4CFDE, 0x48), (0x03B4D1C8, 0x10), (0x03B4D1E0, 0x38),
              (0x03B4D260, 0xC8), (0x03B4D350, 0xC), (0x03B4D41C, 0x2C),
              (0x03B4D460, 0x3E), (0x03B4D500, 8), (0x03B48DAC, 0x10))


class WindowConfig:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        # Explicit virtual reset storage, readable only by the admitted RMW.
        self.configuration = {ENABLE: 0}
        self.phase = 'control'
        self.step = 0
        self.pending = None
        self.owner = None
        self.control_token = None
        self.retired_control_sp = None
        self.retired_range_sp = None

    @staticmethod
    def handles(address):
        return address in (CONTROL, ENABLE) or any(address == a for a, _, _ in RANGE_STORES)

    def _fail(self, reason):
        raise Trap(f'OT756 address-field configuration: {reason}; {self.machine.context()}')

    def _ordinary(self, address, size, *, frame=False):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        if (type(address) is not int or address & 3 or type(size) is not int or size <= 0
                or not any(start <= address and address + size <= end
                           for start, end in ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                or not any(r.base <= address and address + size <= r.base + r.size
                           and 'r' in r.permissions and 'w' in r.permissions
                           for r in self.machine.memory.descriptors)
                or any(address < start + length and start < address + size for start, _, length in COPY_RANGES)):
            return False
        return not frame or not any(address < start + length and start < address + size
            for start, length in ((DESCRIPTOR, 0x34), (INPUT, 0xC), (PROVIDER, 0x28), (PROVIDER_POINTER, 4)))

    def _code(self):
        image = getattr(self.machine, 'firmware', None)
        data, raw = getattr(image, 'data', None), getattr(image, 'file_data', None)
        immutable = type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is raw
        cached = self.firmware
        if cached is not None and (type(cached) is not tuple or len(cached) != 4
                or image is not cached[0] or data is not cached[1] or raw is not cached[2]
                or immutable is not cached[3]):
            self._fail('image/raw backing identity changed')
        if cached is None or not immutable:
            if (type(data) not in (bytes, bytearray) or type(raw) not in (bytes, bytearray)
                    or type(image) is FirmwareImage and type(data) is bytes and type(raw) is bytes and data is not raw
                    or sha256(raw).hexdigest() != IMAGE_SHA256 or data is not raw and data != raw
                    or not immutable and getattr(image, 'sha256', None) != IMAGE_SHA256):
                self._fail('unsupported actual image identity')
            self.firmware = (image, data, raw, immutable)
        for address, size in CODE_SPANS:
            offset = address - 0x03000000
            original = data[offset:offset + size]
            if len(original) != size or self.machine.read(address, size) != original:
                self._fail(f'original helper/table/provider/caller identity at {address:#x}')

    def _frames(self, sp, *, control=False):
        if not self._ordinary(sp, 0x70 if control else 0x60, frame=True):
            self._fail('ordinary RAM helper/caller extent')
        frame = self.machine.read(sp, 0x50)
        original = self.firmware[1][TABLE_RAW:TABLE_RAW + TABLE_SIZE]
        tables = b''.join(original[offset:offset + 0x10] for offset in (0x30, 0x20, 0x10, 0))
        if frame[:0x40] != tables:
            self._fail('original native register-table copies')
        word = lambda offset: self.machine.u32(sp + offset)
        if control:
            if (word(0x40) != 0 or word(0x44) != DESCRIPTOR + 0x20 or word(0x48) != DESCRIPTOR
                    or word(0x4C) != 0x03B4D31D or word(0x58) != 0x02FFDD56
                    or word(0x6C) != 0x03B48DB5):
                self._fail('original resource-initializer caller fields/returns')
            return frame, self.machine.read(sp + 0x50, 0x20)
        outer = self.machine.read(sp + 0x50, 0x10)
        if (word(0x4C) != 0x03B4D211 or word(0x54) != 0x03B4D01B or word(0x5C) != 0x03B48DB9
                or sp != self.retired_control_sp + 0x10):
            self._fail('original following startup range caller/lineage')
        if self.owner is not None and self.owner != dict(sp=sp, frame=frame, outer=outer, token=self.control_token):
            self._fail('live range programmer frame ownership changed')
        return frame, outer

    def _descriptor(self, *, control=False):
        if (not self._ordinary(DESCRIPTOR, 0x34) or not self._ordinary(PROVIDER, 0x28)
                or not self._ordinary(PROVIDER_POINTER, 4)):
            self._fail('native descriptor/provider extents')
        fields = self.firmware[1][0x7FDD54:0x7FDD57]
        if (fields != bytes((1, 2, 0)) or self.machine.read(DESCRIPTOR + 0x22, 3) != fields
                or self.machine.read(0x02FFDD54, 3) != fields
                or self.machine.read(DESCRIPTOR + 0x33, 1)[0] != (2 if control else 1)):
            self._fail('native resource fields/descriptor phase')
        token = self.machine.u32(DESCRIPTOR + 0x2C)
        if (type(token) is not int or not 0 <= token < 5 or self.machine.u32(PROVIDER_POINTER) != PROVIDER
                or int.from_bytes(self.machine.read(PROVIDER + token * 8, 2), 'little') != 0xA8
                or self.machine.u32(PROVIDER + token * 8 + 4) != 0x03B4D261
                or not control and token != self.control_token):
            self._fail('native five-record callback allocation ownership')
        if not control:
            if (not self._ordinary(INPUT, 0xC)
                    or self.machine.read(INPUT, 8) != struct.pack('<II', ADDRESS_A, ADDRESS_B)
                    or self.machine.read(INPUT + 8, 1) != b'\x01'
                    or int.from_bytes(self.machine.read(DESCRIPTOR + 0x20, 2), 'little') != 0
                    or self.machine.u32(DESCRIPTOR) != ADDRESS_A
                    or self.machine.u32(DESCRIPTOR + 0x10) != ADDRESS_B
                    or not any(r.base <= ADDRESS_A < ADDRESS_B <= r.base + r.size
                               and 'r' in r.permissions and 'x' in r.permissions and 'w' not in r.permissions
                               for r in self.machine.memory.descriptors)):
                self._fail('original consumed range/index and existing ROM RX backing')
        return token

    @staticmethod
    def enable_value(old):
        if type(old) is not int or not 0 <= old <= 0xFFFF:
            raise ValueError('OT756 address-field enable requires a halfword')
        return (old & 0xFFFE) + 1

    def _shape(self):
        if (set(vars(self)) != {'machine', 'firmware', 'configuration', 'phase', 'step', 'pending', 'owner',
                'control_token', 'retired_control_sp', 'retired_range_sp'}
                or type(self.phase) is not str or self.phase not in ('control', 'range', 'done')
                or type(self.step) is not int or not 0 <= self.step <= 5
                or type(self.configuration) is not dict
                or any(type(a) is not int or type(v) is not int for a, v in self.configuration.items())):
            raise ValueError('Invalid OT756 address-field saved shape')
        expected = {ENABLE: 1 if self.phase == 'done' else 0}
        if self.phase != 'control':
            expected[CONTROL] = 0x11
            expected.update((a, value) for a, value, _ in RANGE_STORES[:min(self.step, 4)])
        if self.configuration != expected:
            raise ValueError('Invalid OT756 stage-specific address-field backing')
        if self.phase == 'control':
            if self.step != 0 or any(v is not None for v in (self.pending, self.owner, self.control_token,
                    self.retired_control_sp, self.retired_range_sp)):
                raise ValueError('Unexpected OT756 initial address-field lease')
            return
        if (type(self.control_token) is not int or not 0 <= self.control_token < 5
                or not self._ordinary(self.retired_control_sp, 0x70, frame=True)):
            raise ValueError('Invalid OT756 retired control metadata')
        if self.phase == 'done':
            if (self.step != 5 or self.owner is not None or self.pending is not None
                    or self.retired_range_sp != self.retired_control_sp + 0x10
                    or not self._ordinary(self.retired_range_sp, 0x60, frame=True)):
                raise ValueError('Invalid OT756 retired range metadata')
            return
        if self.step > 4 or self.retired_range_sp is not None:
            raise ValueError('Invalid OT756 active address-field phase')
        if self.pending is not None and (self.step != 4 or type(self.pending) is not dict
                or set(self.pending) != {'old'} or type(self.pending['old']) is not int
                or self.pending['old'] != 0):
            raise ValueError('Invalid OT756 pending native enable RMW')
        if self.step == 0:
            if self.owner is not None or self.pending is not None:
                raise ValueError('Unexpected OT756 unstarted range lease')
        elif (type(self.owner) is not dict or set(self.owner) != {'sp', 'frame', 'outer', 'token'}
                or self.owner['sp'] != self.retired_control_sp + 0x10
                or not self._ordinary(self.owner['sp'], 0x60, frame=True)
                or type(self.owner['frame']) is not bytes or len(self.owner['frame']) != 0x50
                or type(self.owner['outer']) is not bytes or len(self.owner['outer']) != 0x10
                or type(self.owner['token']) is not int or self.owner['token'] != self.control_token):
            raise ValueError('Invalid OT756 captured range frame')

    def _guard(self, address, width, pc, *, control=False):
        c = self.machine.context()
        board = getattr(self.machine, 'board', None)
        if (width != 2 or c['pc'] != pc or c['lr'] != (0x03B4D31D if control else 0x03B4D211)
                or c['state'] != 'Thumb' or c['mode'] != 0x13 or board is None
                or getattr(board, 'window_config', None) is not self or board.machine is not self.machine
                or board.interrupts.depth != 0 or self.machine.cpu.reg(4) != (2 if control else 1)):
            self._fail(f'unsupported native access {address:#x} width={width}')
        try:
            self._shape()
        except ValueError as error:
            self._fail(str(error))
        self._code()
        frame, outer = self._frames(c['sp'], control=control)
        token = self._descriptor(control=control)
        return c, frame, outer, token

    def read(self, address, width):
        if address != ENABLE or self.phase != 'range' or self.step != 4 or self.pending is not None:
            self._fail(f'readback/status unimplemented at {address:#x} width={width}')
        self._guard(address, width, 0x03BB9134)
        if (self.machine.cpu.reg(0) != DESCRIPTOR or self.machine.cpu.reg(1) != 0
                or self.machine.cpu.reg(3) != 0x06004840):
            self._fail('native index-zero enable read registers')
        self.pending = {'old': self.configuration[ENABLE]}
        return self.pending['old']

    def write(self, address, width, value):
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            self._fail('native configuration requires halfword value')
        if self.phase == 'control' and address == CONTROL:
            c, _, _, token = self._guard(address, width, 0x03BB9174, control=True)
            expected = {0: 0x11, 1: CONTROL, 2: 0x10, 3: 0x0600481C, 5: 0x06004820,
                        6: c['sp'] + 0x10, 7: DESCRIPTOR + 0x30}
            if value != 0x11 or any(self.machine.cpu.reg(r) != v for r, v in expected.items()):
                self._fail('native resource-derived control source/base')
            self.configuration[CONTROL] = value
            self.control_token, self.retired_control_sp = token, c['sp']
            self.phase = 'range'
            return
        if self.phase != 'range' or not 0 <= self.step <= 4:
            self._fail('unexpected/repeated configuration store')
        if self.step < 4:
            target, expected_value, pc = RANGE_STORES[self.step]
            if address != target or value != expected_value or self.pending is not None:
                self._fail('native range stores reordered/changed')
            c, frame, outer, token = self._guard(address, width, pc)
            registers = (
                {0: DESCRIPTOR, 1: 0, 2: 0, 3: ADDRESS_A, 5: target, 6: c['sp'] + 0x10},
                {0: DESCRIPTOR, 1: 0, 2: 0, 3: ADDRESS_A >> 16, 5: target, 6: c['sp'] + 0x10},
                {0: DESCRIPTOR, 1: 0, 2: 0, 3: DESCRIPTOR, 5: ADDRESS_B, 6: target},
                {0: DESCRIPTOR, 1: 0, 2: target, 3: ADDRESS_B >> 16, 5: c['sp'], 6: 0x06004804})[self.step]
            if any(self.machine.cpu.reg(r) != v for r, v in registers.items()):
                self._fail('native full source/base and STRH narrowing')
            if self.owner is None:
                self.owner = dict(sp=c['sp'], frame=frame, outer=outer, token=token)
            self.configuration[address] = value
            self.step += 1
            return
        if address != ENABLE or self.pending is None:
            self._fail('native enable store has no matching read')
        self._guard(address, width, 0x03BB9156)
        if (value != self.enable_value(self.pending['old']) or self.machine.cpu.reg(0) != DESCRIPTOR
                or self.machine.cpu.reg(1) != value or self.machine.cpu.reg(2) != 0xFFFFFFFE
                or self.machine.cpu.reg(3) != 0x06004840):
            self._fail('native enable RMW source/base/value')
        self.configuration[ENABLE] = value
        self.retired_range_sp = self.owner['sp']
        self.owner = self.pending = None
        self.phase, self.step = 'done', 5

    def validate_state(self):
        self._shape()
        if self.owner is not None:
            try:
                self._code()
                self._frames(self.owner['sp'])
                self._descriptor()
            except Trap as error:
                raise ValueError('Invalid OT756 live address-field ownership') from error

    def summary(self):
        owner = None if self.owner is None else dict(sp=self.owner['sp'], token=self.owner['token'],
                    frame_hex=self.owner['frame'].hex(), outer_hex=self.owner['outer'].hex())
        return dict(policy=POLICY, phase=self.phase, step=self.step, configuration=dict(self.configuration),
                    pending=None if self.pending is None else dict(self.pending), owner=owner,
                    control_token=self.control_token, retired_control_sp=self.retired_control_sp,
                    retired_range_sp=self.retired_range_sp,
                    coverage='original startup address fields only; physical bounds, transfer, status and IRQ behavior UNKNOWN')
