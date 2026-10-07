"""Bounded rows for the original OT-715 key-tone parameter packer.

1708 remains missing-data zero HLE.1709 is an explicit acoustic model fit,
not recovered factory calibration or an original instrument identity.
Original byte loads, bit packing, state updates and subsequent sound control
remain firmware instructions. Only table1708/1709 row zero is supplied.
"""
from types import MappingProxyType

from phoneemu.errors import Trap
from .key_sound_synthesis import CUE_FIELD_ROW, CUE_PACKED_PARAMETERS


KEY_SOUND_FIELDS = MappingProxyType({0x08: bytes(7), 0x09: CUE_FIELD_ROW})
SOUND_BASE = 0x0307EB84
LOAD_PC, RESULT_PC = 0x03C04C2A, 0x03C04C6A
WRAPPER_RETURN, CALL_RETURN = 0x03C2188F, 0x03C04C23
PACKED_PARAMETERS = bytes.fromhex('0300020000003e00')
KEY_SOUND_PARAMETERS = MappingProxyType({0: PACKED_PARAMETERS, 1: CUE_PACKED_PARAMETERS})


class KeySoundResourceGuard:
    CODE_RANGES = ((0x03C04B78, 0x03C04C80), (0x03C04C80, 0x03C04C9C),
                   (0x03C21880, 0x03C21892), (0x03C218EC, 0x03C218F0),
                   (0x03C4652C, 0x03C46530))
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x17)
        self.pointers = {}
        for index in KEY_SOUND_FIELDS:
            offsets = self.machine.read(record['index_table'] + 2 * index, 4)
            start, end = (int.from_bytes(offsets[position:position + 2], 'little')
                          for position in (0, 2))
            self.pointers[index] = record['node'] + 4 + start
            if end - start != 7:
                raise Trap(f'OT715 key sound{0x1700 + index:04x} requires one seven-byte row')
        self.pointer = self.pointers[8]
        self.record = (record['node'], self.machine.read(record['node'], record['size']))
        self.code = [(start, fallback._original(start, end - start)) for start, end in self.CODE_RANGES]
        self._call = None
        self.loads = self.packed = 0
        self.last_selector = self.last_source = None
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, LOAD_PC), (self.result, RESULT_PC))]

    def validate(self):
        if not self.fallback.active:
            raise Trap('OT715 key sound1708/1709 requires its active factory profile')
        if (type(self.packed) is not int or self.packed < 0
                or self.packed == 0 and (self.last_selector is not None or self.last_source is not None)
                or self.packed > 0 and (type(self.last_selector) is not int
                    or self.last_selector not in KEY_SOUND_PARAMETERS
                    or type(self.last_source) is not bytes
                    or self.last_source != KEY_SOUND_PARAMETERS[self.last_selector])):
            raise Trap('OT715 key sound last native packed row ownership is malformed')
        for index, pointer in self.pointers.items():
            if self.machine.read(pointer, 7) != KEY_SOUND_FIELDS[index]:
                raise Trap(f'OT715 key sound{0x1700 + index:04x} supports only its declared row-zero policy')
        original = [(start, self.fallback._original(start, end-start)) for start, end in self.CODE_RANGES]
        for address, expected in [self.record, *original]:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 key sound1708/1709 record or native code changed at {address:#010x}')

    def _context(self, stack):
        cpu = self.machine.cpu
        state = self.machine.u32(stack + 4)
        selector = self.machine.read(SOUND_BASE + 8, 1)[0]
        row = self.machine.read(SOUND_BASE + (9 if selector == 0 else 10), 1)[0]
        if (cpu.cpsr & 0x3F != 0x33 or stack & 3
                or tuple(cpu.reg(index) for index in range(4, 8)) != (
                    SOUND_BASE + 0x60, SOUND_BASE + 0x10,
                    SOUND_BASE + 0x20, SOUND_BASE + 0x50)
                or selector not in (0, 1) or row != 0
                or self.machine.u32(stack) != 0 or state not in (0, 3)
                or (state == 3 and self.machine.read(SOUND_BASE + 0x5D, 1) != b'\3')):
            raise Trap('OT715 key sound1708/1709 requires its exact native table selector and row-zero caller')
        return selector

    def field(self, index, *, length):
        self.validate()
        if index not in KEY_SOUND_FIELDS:
            raise Trap('OT715 key sound has no other supplied field')
        if length:
            return  # Metadata does not grant permission to consume the row.
        cpu = self.machine.cpu
        stack = cpu.reg(13)
        if (cpu.reg(1) != 0x1700 + index or cpu.reg(2) != stack
                or cpu.reg(14) != WRAPPER_RETURN
                or self.machine.u32(stack + 4) != CALL_RETURN):
            raise Trap('OT715 key sound1708/1709 requires its exact native getter caller')
        selector = self._context(stack + 8)
        if index != 8 + selector:
            raise Trap('OT715 key sound1708/1709 native selector and resource differ')
        if self._call is not None:
            raise Trap('OT715 key sound1708/1709 overlaps an unfinished native row consumption')
        self._call = dict(stack=stack + 8, loaded=False, selector=selector,
                          pointer=self.pointers[index])

    def _consumer(self, address):
        self.fallback._context_guard(address)
        self.validate()
        selector = self._context(self.machine.cpu.reg(13))
        if selector != self._call['selector']:
            raise Trap('OT715 key sound1708/1709 native consumer selector changed')
        if self.machine.cpu.reg(13) != self._call['stack']:
            raise Trap('OT715 key sound1708/1709 native consumer stack changed')

    def load(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        pointer = self._call['pointer']
        if (self._call['loaded'] or self.machine.cpu.reg(0) != pointer
                or self.machine.cpu.reg(1) != pointer):
            raise Trap('OT715 key sound1708/1709 native byte-load pointer or sequence changed')
        self._call['loaded'] = True
        self.loads += 1

    def result(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        selector = self._call['selector']
        packed = KEY_SOUND_PARAMETERS[selector]
        if (not self._call['loaded']
                or self.machine.read(SOUND_BASE + 0x78, 8) != packed
                or self.machine.read(SOUND_BASE + 0x1E, 1) != b'\0'):
            raise Trap('OT715 key sound1708/1709 original parameter packing changed')
        self.packed += 1
        self.last_selector, self.last_source = selector, packed
        resource = 0x1708 + selector
        self._call = None
        self.machine.trace('hle', 'key_sound_parameters', resource=resource, row=0,
                           parameters=[int.from_bytes(packed[n:n+2], 'little') for n in range(0, 8, 2)],
                           gain_column=0,
                           confidence=('model_fit1709; physical calibration unknown' if selector
                                       else 'PROVISIONAL zero1708; physical calibration unknown'),
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x1708, resources=[0x1708, 0x1709], row=0, bytes=7,
                    loads=self.loads, packed=self.packed,
                    last_selector=self.last_selector,
                    last_source=self.last_source.hex() if self.last_source is not None else None,
                    active=self._call is not None,
                    limitation='1708 provisional zero;1709 model fit; original packing, no completion substitution')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
