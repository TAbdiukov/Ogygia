"""Exact native interrupt-initializer stores, without status/IRQ effects."""
from hashlib import sha256

from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from .firmware import IMAGE_SHA256

POLICY = 'ot756-native-interrupt-setup-write-pair-v1'
CONTROL, GATE = 0x06006010, 0x06004008
VALUES = ((CONTROL, 0x60), (GATE, 1))
SITES = (0x03B76A74, 0x03B76A7A)
HANDLERS = ((0x3C308, 0x16BD5), (0x3C30C, 0x16E35),
            (0x3C314, 0x16E6D), (0x3C320, 0x16F69), (0x3C324, 0x16F85))
SOURCE_CONFIGURATION = ((0, 11), (1, 19), (3, 14), (6, 17), (7, 18))
UNMASKED = 0xCB
# Upper-ROM body and literal pool, followed by its original platform caller.
CODE_SPANS = ((0x03B76A1C, 0xB76A1C, 0x8C), (0x03B48D98, 0xB48D98, 0xC))
# Individually backed source0/1/3/6/7 wrappers, their helpers and literal pools.
COPIED_START, COPIED_RAW, COPIED_SIZE = 0x16BD4, 0xFD6130, 0x3E0


class InterruptSetup:
    def __init__(self, machine):
        self.machine = machine
        self.firmware = None
        # No reset value or readback is supplied: entries appear only on stores.
        self.configuration = {}
        self.step = 0
        self.owner = None
        self.retired_sp = None

    @staticmethod
    def handles(address):
        return address in (CONTROL, GATE)

    def _fail(self, reason):
        raise Trap(f'OT756 interrupt setup: {reason}; {self.machine.context()}')

    def _ram(self, sp):
        from .machine import COPY_RANGES, LOW_RAM_END, MAIN_RAM_END
        return (type(sp) is int and sp & 3 == 0
                and any(start <= sp and sp + 8 <= end
                        for start, end in ((0, LOW_RAM_END), (0x03000000, MAIN_RAM_END)))
                and any(region.base <= sp and sp + 8 <= region.base + region.size
                        and 'r' in region.permissions and 'w' in region.permissions
                        for region in self.machine.memory.descriptors)
                and not any(sp < start + size and start < sp + 8 for start, _, size in COPY_RANGES))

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
        if getattr(self.machine, 'remapped', None) is not True:
            self._fail('native copied-handler lifetime is not active')
        for address, offset, size in CODE_SPANS + ((COPIED_START, COPIED_RAW, COPIED_SIZE),):
            original = data[offset:offset + size]
            if len(original) != size or self.machine.read(address, size) != original:
                self._fail(f'original initializer/caller/copied-handler identity at {address:#x}')

    def _frame(self, sp):
        if not self._ram(sp):
            self._fail('ordinary RAM initializer frame extent')
        frame = self.machine.read(sp, 8)
        if int.from_bytes(frame[4:8], 'little') != 0x03B48DA1:
            self._fail('original platform saved return')
        if self.owner is not None and self.owner != {'sp': sp, 'frame': frame}:
            self._fail('live initializer frame ownership changed')
        return frame

    def _installed(self):
        if any(self.machine.u32(slot) != handler for slot, handler in HANDLERS):
            self._fail('original native handler installation changed')

    def _controller(self, *, quiet):
        from .interrupts import InterruptController, SOURCE_MASK
        irq = getattr(self.machine.board, 'interrupts', None)
        if (type(irq) is not InterruptController
                or type(irq.configuration) is not list or len(irq.configuration) != 28
                or any(type(irq.configuration[source]) is not int or irq.configuration[source] != value
                       for source, value in SOURCE_CONFIGURATION)
                or type(irq.owners) is not dict or irq.owners.get(19) != 'deferred-work'
                or type(irq.initialization_control) is not int or irq.initialization_control != 0
                or type(irq.fiq_selection) is not int or irq.fiq_selection != 0
                or type(irq.depth) is not int or not 0 <= irq.depth <= 0xFFFF
                or type(irq.mask) is not int or not 0 <= irq.mask <= SOURCE_MASK
                or type(irq.causes) is not int or not 0 <= irq.causes <= SOURCE_MASK
                or quiet and (irq.depth != 0 or irq.mask & UNMASKED or irq.causes != 0)):
            self._fail('native controller configuration/unmask/gate/cause ownership')

    def read(self, address, width):
        self._fail(f'readback/status unimplemented at {address:#x} width={width}')

    def write(self, address, width, value):
        c = self.machine.context()
        board = getattr(self.machine, 'board', None)
        if (type(self.step) is not int or not 0 <= self.step < 2
                or address != VALUES[self.step][0] or width != 2
                or type(value) is not int or value != VALUES[self.step][1]
                or c['pc'] != SITES[self.step] or c['lr'] != 0x03B76A71
                or c['state'] != 'Thumb' or c['mode'] != 0x13
                or board is None or getattr(board, 'interrupt_setup', None) is not self
                or board.machine is not self.machine
                or self.machine.cpu.reg(0) != value
                or self.machine.cpu.reg(1) != (0x06006000 if self.step == 0 else 0x06004000)):
            self._fail(f'unsupported ordered store {address:#x} width={width} value={value!r}')
        self._code()
        self._installed()
        self._controller(quiet=True)
        frame = self._frame(c['sp'])
        expected = dict(VALUES[:self.step])
        if (type(self.configuration) is not dict or self.configuration != expected
                or any(type(a) is not int or type(v) is not int for a, v in self.configuration.items())
                or self.retired_sp is not None
                or self.step == 0 and self.owner is not None
                or self.step == 1 and self.owner is None):
            self._fail('stored pair stage/lease changed')
        if self.owner is None:
            self.owner = {'sp': c['sp'], 'frame': frame}
        self.configuration[address] = value
        self.step += 1
        if self.step == 2:
            self.retired_sp = self.owner['sp']
            self.owner = None

    def validate_state(self):
        if (set(vars(self)) != {'machine', 'firmware', 'configuration', 'step', 'owner', 'retired_sp'}
                or type(self.step) is not int or not 0 <= self.step <= 2
                or type(self.configuration) is not dict or self.configuration != dict(VALUES[:self.step])
                or any(type(a) is not int or type(v) is not int for a, v in self.configuration.items())):
            raise ValueError('Invalid OT756 interrupt setup saved pair')
        if self.step == 0:
            if self.owner is not None or self.retired_sp is not None:
                raise ValueError('Unexpected OT756 initial interrupt setup lease')
            return
        if self.step == 2:
            if self.owner is not None or not self._ram(self.retired_sp):
                raise ValueError('Invalid OT756 retired interrupt setup lease')
            return
        if (self.retired_sp is not None or type(self.owner) is not dict
                or set(self.owner) != {'sp', 'frame'} or not self._ram(self.owner['sp'])
                or type(self.owner['frame']) is not bytes or len(self.owner['frame']) != 8):
            raise ValueError('Invalid OT756 live interrupt setup frame')
        try:
            self._code()
            self._installed()
            self._controller(quiet=False)
            self._frame(self.owner['sp'])
        except Trap as error:
            raise ValueError('Invalid OT756 live interrupt setup ownership') from error

    def summary(self):
        owner = None if self.owner is None else dict(sp=self.owner['sp'], frame_hex=self.owner['frame'].hex())
        return dict(policy=POLICY, step=self.step, configuration=dict(self.configuration),
                    owner=owner, retired_sp=self.retired_sp,
                    coverage='original initialization stores only; physical purpose, readback and IRQ/status effects UNKNOWN')
