"""Provisional sound parameters for observed channel-zero and mode10/11 consumers.

The original factory calibration is absent. Zero retains the original table
selection path; it is not an audio completion or a recovered hardware value.
"""
from types import MappingProxyType

from phoneemu.errors import Trap

# Only rows10/11 (eleven bytes each) are supplied in1700. Their preceding zero
# storage is inaccessible through the guarded original consumer, not a model
# of any other mode's calibration. Only bits10/11 of1702 are consumed here.
SOUND_MODES = (10, 11)
SOUND_FIELDS = MappingProxyType({0x00: bytes(132), 0x02: bytes(4), 0x06: b'\0'})
LOAD_PC, CALL_RETURN = 0x03C04782, 0x03C04781


class SoundResourceGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x17)
        self.fields = {}
        for index, value in SOUND_FIELDS.items():
            offset = int.from_bytes(self.machine.read(record['index_table'] + 2 * index, 2), 'little')
            self.fields[index] = (record['node'] + 4 + offset, len(value))
        self.pointer = self.fields[6][0]
        if self.fields[2][0] % 4:
            raise Trap('OT715 sound resource1702 requires aligned native word access')
        self.active = set()
        self.loads = 0
        self.mask_loads = self.row_loads = 0
        self.signed_requests = 0
        self.signed_candidate = None
        self.signed_queue = []
        self.signed_enqueued = 0
        self.code = [(pc, fallback._original(pc, length)) for pc, length in (
            (0x03C0447C, 0x418), (0x03C21880, 0x12), (0x03C218EC, 4),
            (0x03C05188, 0x308), (0x03C465D2, 0x50),
            (0x03C029E2, 0x20), (0x03C02B64, 4),
            (0x03C02CE0, 0x46),
        )]
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, LOAD_PC), (self.mask_load, 0x03C05224),
            (self.row_index, 0x03C05250), (self.row_load, 0x03C0525A),
            (self.row_load, 0x03C05284), (self.row_load, 0x03C052C4),
            (self.signed_parameter, 0x03C029E2),
            (self.parameter_copied, 0x57C6), (self.parameter_returned, 0x03C052CC))]

    def validate(self):
        for index, (pointer, length) in self.fields.items():
            if self.machine.read(pointer, length) != SOUND_FIELDS[index]:
                raise Trap(f'OT715 sound resource{0x1700 + index:04x} supports only its provisional zero data')
        address, expected = self.fallback._board_record_guard
        if self.machine.read(address, len(expected)) != expected:
            raise Trap('OT715 sound resource1706 record changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 sound resource1706 native code changed at {address:#010x}')

    def field(self, index, *, length):
        self.validate()
        if length:
            return
        cpu = self.machine.cpu
        callers = {0: 0x03C0524D, 2: 0x03C05225, 6: CALL_RETURN}
        if (cpu.cpsr & 31 != 0x13 or cpu.reg(14) != 0x03C2188F
                or cpu.reg(2) != cpu.reg(13)
                or self.machine.u32(cpu.reg(13) + 4) != callers[index]
                or (index in (0, 2) and cpu.reg(4) not in SOUND_MODES)):
            raise Trap(f'OT715 sound resource{0x1700 + index:04x} requires its exact native sound caller')
        self.active.add(index)

    def load(self, uc, address, size, data):
        if 6 not in self.active:
            return
        self.fallback._context_guard(address)
        self.validate()
        cpu = self.machine.cpu
        if cpu.cpsr & 31 != 0x13 or cpu.reg(0) != self.pointer or cpu.reg(1) != 0:
            raise Trap('OT715 sound resource1706 has an unsupported pointer or channel index')
        self.loads += 1
        self.machine.trace('hle', 'sound_routing_byte', resource=0x1706, index=0,
                           value=0, confidence='PROVISIONAL native table-selection path',
                           **self.machine.context())

    def signed_parameter(self, uc, address, size, data):
        # Only this original caller authorizes the bounded DSP0243 write.
        # Other producers are left to the strict mailbox boundary.
        cpu = self.machine.cpu
        if cpu.reg(14) != 0x03C052CD:
            return
        self._mode_context(address)
        if (not {0, 2}.issubset(self.active) or cpu.reg(4) != 11
                or cpu.reg(0) != 1 or cpu.reg(1) != 0
                or cpu.reg(6) != self.fields[0][0] + 121):
            raise Trap('OT715 signed sound parameter requires its original mode-eleven zero row')
        self.signed_requests += 1
        if self.signed_candidate is not None:
            raise Trap('OT715 signed sound producer overlaps an unfinished enqueue')
        self.signed_candidate = (cpu.reg(13), False)

    def parameter_copied(self, uc, address, size, data):
        if self.signed_candidate is None:
            return
        cpu = self.machine.cpu
        stack, copied = self.signed_candidate
        if cpu.reg(13) != stack - 40:
            return  # A different task can enqueue while this caller is suspended.
        self.fallback._context_guard(address)
        if (copied or self.machine.u32(cpu.reg(13) + 4) != stack - 8
                or self.machine.u32(cpu.reg(13) + 8) != 2
                or self.machine.u32(cpu.reg(13) + 28) != 0x03C02A01
                or self.machine.read(cpu.reg(4), 4) != bytes.fromhex('430200e1')):
            raise Trap('OT715 signed sound parameter native enqueue changed')
        self.signed_queue.append(cpu.reg(4))
        self.signed_enqueued += 1
        self.signed_candidate = (stack, True)

    def parameter_returned(self, uc, address, size, data):
        if self.signed_candidate is None:
            return
        stack, copied = self.signed_candidate
        cpu = self.machine.cpu
        self.fallback._context_guard(address)
        if cpu.reg(13) != stack or (cpu.reg(0) == 0) != copied:
            raise Trap('OT715 signed sound parameter native enqueue result changed')
        # A full queue returns nonzero without reaching the copy observer.
        # Such a failed producer grants no permission to a later transaction.
        self.signed_candidate = None

    def _mode_context(self, address):
        self.fallback._context_guard(address)
        self.validate()
        if self.machine.cpu.cpsr & 31 != 0x13 or self.machine.cpu.reg(4) not in SOUND_MODES:
            raise Trap('OT715 sound parameters support only the observed modes ten and eleven')

    def mask_load(self, uc, address, size, data):
        if 2 not in self.active:
            return
        self._mode_context(address)
        if self.machine.cpu.reg(0) != self.fields[2][0]:
            raise Trap('OT715 sound mask1702 pointer changed')
        self.mask_loads += 1

    def row_index(self, uc, address, size, data):
        if 0 not in self.active:
            return
        self._mode_context(address)
        cpu = self.machine.cpu
        if cpu.reg(0) != self.fields[0][0] or cpu.reg(1) != 11 * cpu.reg(4):
            raise Trap('OT715 sound table1700 references an unsupplied row')

    def row_load(self, uc, address, size, data):
        if 0 not in self.active:
            return
        self._mode_context(address)
        cpu = self.machine.cpu
        index = 9 if address == 0x03C0525A else cpu.reg(0)
        if cpu.reg(6) != self.fields[0][0] + 11 * cpu.reg(4) or not 0 <= index < 11:
            raise Trap('OT715 sound table1700 references an unsupplied byte')
        self.row_loads += 1
        self.machine.trace('hle', 'sound_mode_parameter', resource=0x1700, sound_mode=cpu.reg(4),
                           index=index, value=0, confidence='PROVISIONAL zero parameter row',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x1706, bytes=1, value=0, active=sorted(self.active), loads=self.loads,
                    mask_loads=self.mask_loads, row_loads=self.row_loads,
                    signed_requests=self.signed_requests,
                    signed_enqueued=self.signed_enqueued, signed_queue=list(self.signed_queue),
                    limitation='provisional channel-zero routing, mode10/11 zero mask/rows; other consumers unknown')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
