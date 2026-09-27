"""One provisional row for the original OT-715 key-tone parameter packer.

The seven zero bytes are missing-data HLE, not recovered audio calibration.
Original byte loads, bit packing, state updates and subsequent sound control
remain firmware instructions. Only table1708 row zero is supplied.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


KEY_SOUND_FIELDS = MappingProxyType({0x08: bytes(7)})
SOUND_BASE = 0x0307EB84
LOAD_PC, RESULT_PC = 0x03C04C2A, 0x03C04C6A
WRAPPER_RETURN, CALL_RETURN = 0x03C2188F, 0x03C04C23
PACKED_PARAMETERS = bytes.fromhex('0300020000003e00')


class KeySoundResourceGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x17)
        offsets = self.machine.read(record['index_table'] + 16, 4)
        start, end = (int.from_bytes(offsets[index:index + 2], 'little')
                      for index in (0, 2))
        self.pointer = record['node'] + 4 + start
        if end - start != 7:
            raise Trap('OT715 key sound1708 requires one seven-byte row')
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
            raise Trap('OT715 key sound1708 requires its active factory profile')
        if self.machine.read(self.pointer, 7) != KEY_SOUND_FIELDS[8]:
            raise Trap('OT715 key sound1708 supports only its provisional zero row')
        for address, expected in [self.record, *self.code]:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 key sound1708 record or native code changed at {address:#010x}')

    def _context(self, stack):
        cpu = self.machine.cpu
        state = self.machine.u32(stack + 4)
        if (cpu.cpsr & 0x3F != 0x33 or stack & 3
                or tuple(cpu.reg(index) for index in range(4, 8)) != (
                    SOUND_BASE + 0x60, SOUND_BASE + 0x10,
                    SOUND_BASE + 0x20, SOUND_BASE + 0x50)
                or self.machine.read(SOUND_BASE + 8, 2) != bytes(2)
                or self.machine.u32(stack) != 0 or state not in (0, 3)
                or (state == 3 and self.machine.read(SOUND_BASE + 0x5D, 1) != b'\3')):
            raise Trap('OT715 key sound1708 requires its exact native table1708 row-zero caller')

    def field(self, index, *, length):
        self.validate()
        if index != 8:
            raise Trap('OT715 key sound has no other supplied field')
        if length:
            return  # Metadata does not grant permission to consume the row.
        cpu = self.machine.cpu
        stack = cpu.reg(13)
        if (cpu.reg(1) != 0x1708 or cpu.reg(2) != stack
                or cpu.reg(14) != WRAPPER_RETURN
                or self.machine.u32(stack + 4) != CALL_RETURN):
            raise Trap('OT715 key sound1708 requires its exact native getter caller')
        self._context(stack + 8)
        if self._call is not None:
            raise Trap('OT715 key sound1708 overlaps an unfinished native row consumption')
        self._call = dict(stack=stack + 8, loaded=False)

    def _consumer(self, address):
        self.fallback._context_guard(address)
        self.validate()
        self._context(self.machine.cpu.reg(13))
        if self.machine.cpu.reg(13) != self._call['stack']:
            raise Trap('OT715 key sound1708 native consumer stack changed')

    def load(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        if (self._call['loaded'] or self.machine.cpu.reg(0) != self.pointer
                or self.machine.cpu.reg(1) != self.pointer):
            raise Trap('OT715 key sound1708 native byte-load pointer or sequence changed')
        self._call['loaded'] = True
        self.loads += 1

    def result(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        if (not self._call['loaded']
                or self.machine.read(SOUND_BASE + 0x78, 8) != PACKED_PARAMETERS
                or self.machine.read(SOUND_BASE + 0x1E, 1) != b'\0'):
            raise Trap('OT715 key sound1708 original parameter packing changed')
        self.packed += 1
        self._call = None
        self.machine.trace('hle', 'key_sound_parameters', resource=0x1708, row=0,
                           parameters=[3, 2, 0, 62], level=0,
                           confidence='PROVISIONAL zero row; physical calibration unknown',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x1708, row=0, bytes=7, loads=self.loads, packed=self.packed,
                    active=self._call is not None,
                    limitation='provisional zero key-tone row; no lifecycle or completion substitution')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
