"""Two provisional rows for the original OT-715 key-tone parameter packer.

The seven zero bytes are missing-data HLE, not recovered audio calibration.
Original byte loads, bit packing, state updates and subsequent sound control
remain firmware instructions. Only table1708/1709 row zero is supplied.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


KEY_SOUND_FIELDS = MappingProxyType({0x08: bytes(7), 0x09: bytes(7)})
SOUND_BASE = 0x0307EB84
LOAD_PC, RESULT_PC = 0x03C04C2A, 0x03C04C6A
WRAPPER_RETURN, CALL_RETURN = 0x03C2188F, 0x03C04C23
PACKED_PARAMETERS = bytes.fromhex('0300020000003e00')


class KeySoundResourceGuard:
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
        self.code = [(start, fallback._original(start, end - start)) for start, end in (
            (0x03C04B78, 0x03C04C80), (0x03C04C80, 0x03C04C9C),
            (0x03C21880, 0x03C21892), (0x03C218EC, 0x03C218F0),
            (0x03C4652C, 0x03C46530),
        )]
        self._call = None
        self.loads = self.packed = 0
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, LOAD_PC), (self.result, RESULT_PC))]

    def validate(self):
        if not self.fallback.active:
            raise Trap('OT715 key sound1708/1709 requires its active factory profile')
        for index, pointer in self.pointers.items():
            if self.machine.read(pointer, 7) != KEY_SOUND_FIELDS[index]:
                raise Trap(f'OT715 key sound{0x1700 + index:04x} supports only its provisional zero row')
        for address, expected in [self.record, *self.code]:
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
        if (not self._call['loaded']
                or self.machine.read(SOUND_BASE + 0x78, 8) != PACKED_PARAMETERS
                or self.machine.read(SOUND_BASE + 0x1E, 1) != b'\0'):
            raise Trap('OT715 key sound1708/1709 original parameter packing changed')
        self.packed += 1
        resource = 0x1708 + self._call['selector']
        self._call = None
        self.machine.trace('hle', 'key_sound_parameters', resource=resource, row=0,
                           parameters=[3, 2, 0, 62], level=0,
                           confidence='PROVISIONAL zero row; physical calibration unknown',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x1708, resources=[0x1708, 0x1709], row=0, bytes=7,
                    loads=self.loads, packed=self.packed,
                    active=self._call is not None,
                    limitation='provisional zero key-tone row; no lifecycle or completion substitution')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
