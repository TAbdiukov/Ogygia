"""One provisional serial baud selector, consumed by original OT instructions.

Selector seven chooses the same divisor as the observed native port opener.
It supplies configuration data, never received bytes or transaction success.
"""
from types import MappingProxyType

from phoneemu.errors import Trap

SERIAL_BAUD_FIELDS = MappingProxyType({0x1E: b'\x07'})
LOAD_PC, APPLY_PC, RETURN_PC = 0x03C1FEC0, 0x03C41800, 0x03C1FED0
WRAPPER_RETURN, CALL_RETURN = 0x03C2187D, 0x03C1FEC1
CALLER_REGISTERS = (0x030842B8, 0x030841A2, 0x03084188, 0)
HANDLE_GLOBAL = 0x030841A8
PORT_STATE, PORT_MMIO = 0x0308302C, 0x0600A800


class SerialBaudGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x13)
        indices = self.machine.read(record['index_table'] + 2 * 0x1E, 4)
        offset, end = (int.from_bytes(indices[i:i + 2], 'little') for i in (0, 2))
        self.pointer = record['node'] + 4 + offset
        if end - offset != 1:
            raise Trap('OT715 serial baud131E requires exactly one byte')
        self.record = record['node'], self.machine.read(record['node'], record['size'])
        self.code = [(pc, fallback._original(pc, length)) for pc, length in (
            (0x03C1FEBA, 0x18), (0x03C20174, 4),
            (0x03C2186E, 0x12), (0x03C218EC, 4), (APPLY_PC, 0x10),
        )]
        self.low_code = [(pc, fallback.raw[0x507188 + pc:0x507188 + pc + length])
                         for pc, length in ((0x6DFC, 0x12C), (0x7128, 0x18),
                                            (0x6738, 8), (0x7498, 0x1D4),
                                            (0x767C, 0x1C), (0x7942, 0x26),
                                            (0x7A40, 8), (0x30F58, 24))]
        self.loads = self.applications = 0
        self._stack = None
        self._phase = None
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, LOAD_PC), (self.apply, APPLY_PC), (self.returned, RETURN_PC))]

    def validate(self, *, copied=False):
        address, expected = self.record
        if (self.machine.read(self.pointer, 1) != SERIAL_BAUD_FIELDS[0x1E] or
                self.machine.read(address, len(expected)) != expected):
            raise Trap('OT715 serial baud131E synthetic byte or record changed')
        for address, expected in self.code + (self.low_code if copied else []):
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 serial baud131E native code changed at {address:#010x}')

    def _caller(self):
        cpu = self.machine.cpu
        if (cpu.cpsr & 0x3F != 0x33 or
                tuple(cpu.reg(i) for i in range(4, 8)) != CALLER_REGISTERS or
                self.machine.u32(HANDLE_GLOBAL) != 1 or
                self.machine.u32(PORT_STATE) != PORT_MMIO or
                self.machine.read(PORT_STATE + 0x1082, 1) != b'\0'):
            raise Trap('OT715 serial baud131E requires its exact native serial caller')

    def field(self, *, length):
        self.validate()
        if length:
            return
        self._caller()
        cpu = self.machine.cpu
        stack = cpu.reg(13)
        if (stack & 3 or cpu.reg(2) != stack or cpu.reg(14) != WRAPPER_RETURN or
                self.machine.u32(stack + 4) != CALL_RETURN or self._phase is not None):
            raise Trap('OT715 serial baud131E requires its exact native serial caller and output slot')
        self.validate(copied=True)
        self._stack, self._phase = stack + 8, 'getter'

    def _consumer(self, address):
        self.fallback._context_guard(address)
        self._caller()
        self.validate(copied=True)
        if self.machine.cpu.reg(13) != self._stack:
            raise Trap('OT715 serial baud131E original consumer stack changed')

    def load(self, uc, address, size, data):
        if self._phase is None:
            return
        self._consumer(address)
        if self._phase != 'getter' or self.machine.cpu.reg(0) != self.pointer:
            raise Trap('OT715 serial baud131E original byte pointer changed')
        self.loads += 1
        self._phase = 'loaded'

    def apply(self, uc, address, size, data):
        cpu = self.machine.cpu
        # The original configuration thunk also serves other serial users.
        if self._phase is None or cpu.reg(14) != RETURN_PC + 1:
            return
        self._consumer(address)
        if (self._phase != 'loaded' or tuple(cpu.reg(i) for i in range(4)) != (1, 3, 0, 0)
                or self.machine.u32(self._stack) != 7):
            raise Trap('OT715 serial baud131E original configuration arguments changed')
        self._phase = 'applying'

    def returned(self, uc, address, size, data):
        if self._phase is None:
            return
        self._consumer(address)
        if self._phase != 'applying' or self.machine.cpu.reg(0) != 0:
            raise Trap('OT715 serial baud131E original configuration did not complete')
        self.applications += 1
        self._phase = self._stack = None
        self.machine.trace('hle', 'serial_baud_configured', resource=0x131E, selector=7,
                           baud=19200, divisor=0x29, confidence='PROVISIONAL board default',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x131E, bytes=1, selector=7, baud=19200, divisor=0x29,
                    loads=self.loads, applications=self.applications, phase=self._phase,
                    limitation='provisional exact-caller configuration; no serial input or completion HLE')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
