"""Virtual half-second cadence for the original display/caret phase timer.

The factory byte is missing. Fifty native unit-three counts convert to 109 GSM
frames (about 503 ms). This is explicit compatibility timing, not recovered
handset configuration. Native scheduling, phase toggling and drawing still run.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


DISPLAY_TIMER_POLICY = 'virtual-caret-half-second-v1'
DISPLAY_TIMER_DELAY, DISPLAY_TIMER_UNIT = 50, 3
DISPLAY_TIMER_FIELDS = MappingProxyType({0x0C: bytes((DISPLAY_TIMER_DELAY,))})
TIMER_HANDLE, DISPLAY_STATE = 0x03084164, 0x03092B1C
DISPLAY_BASE, DISPLAY_FLAG = 0x03092B18, 0x03092B1E
EVENT_ID = 0x1302
PRODUCER_PC = 0x03C31E98
LOAD_PC, TIMER_CALL = 0x03C1FAB2, 0x03C1FAC0
WRAPPER_RETURN, CALL_RETURN, PRODUCER_RETURN = 0x03C2187D, 0x03C1FAB3, 0x03C31EA1


class DisplayTimerResourceGuard:
    CODE_RANGES = (
        (0x03C1FA8C, 0x50), (0x03C1FB24, 0x14),
        (0x03C31E78, 0x56), (0x03C31EF4, 0x10),
        (0x03C2186E, 0x12), (0x03C218EC, 4),
        (0x03C38DE4, 0x22), (0x03C413C0, 0x10),
        (0x03C1FADE, 0x46), (0x03C47214, 12),
    )
    LOW_RANGES = ((0xAF30, 0x8A), (0xB310, 0x28))

    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        record = next(row for row in fallback.records if row['tag'] == 0x13)
        offsets = self.machine.read(record['index_table'] + 2 * 0x0C, 4)
        start, end = (int.from_bytes(offsets[position:position + 2], 'little')
                      for position in (0, 2))
        if end - start != 1:
            raise Trap('OT715 display timer130C requires exactly one byte')
        self.pointer = record['node'] + 4 + start
        self.record = record['node'], self.machine.read(record['node'], record['size'])
        self.code, self.low_code = self._original_code()
        self._call = None
        self._producer_stack = None
        self.loads = self.timer_requests = 0
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.producer, PRODUCER_PC), (self.load, LOAD_PC), (self.timer, TIMER_CALL))]

    def _original_code(self):
        fallback = self.fallback
        return ([(pc, fallback._original(pc, size)) for pc, size in self.CODE_RANGES],
                [(pc, fallback.raw[0x507188 + pc:0x507188 + pc + size])
                 for pc, size in self.LOW_RANGES])

    def validate(self, *, copied=False):
        if not self.fallback.active:
            raise Trap('OT715 display timer130C requires its active factory profile')
        if (self.code, self.low_code) != self._original_code():
            raise Trap('OT715 display timer130C saved native code provenance changed')
        address, expected = self.record
        if (self.machine.read(self.pointer, 1) != DISPLAY_TIMER_FIELDS[0x0C]
                or self.machine.read(address, len(expected)) != expected):
            raise Trap('OT715 display timer130C owned byte or resource record changed')
        for address, expected in self.code + (self.low_code if copied else []):
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 display timer130C native code changed at {address:#010x}')

    def _caller(self, stack):
        cpu = self.machine.cpu
        if (cpu.cpsr & 0x3F != 0x33 or stack & 3 or not self._ram(stack, 16)
                or tuple(cpu.reg(i) for i in (4, 5, 6)) != (TIMER_HANDLE, DISPLAY_BASE, 1)
                or self.machine.read(DISPLAY_STATE, 1) != b'\1'
                or self.machine.read(TIMER_HANDLE, 2) != b'\xff\xff'
                or self.machine.u32(stack + 8) != DISPLAY_FLAG
                or self.machine.u32(stack + 12) != PRODUCER_RETURN):
            raise Trap('OT715 display timer130C requires its exact native state-one display caller')
        packet = self.machine.u32(stack + 4)
        source = self.machine.read(TIMER_HANDLE + 8, 2)
        if (packet & 3 or not 0x03000000 <= packet <= 0x031FFFEC
                or not self._ram(packet, 20)
                or self.machine.read(packet + 6, 2) != b'\x14\0'
                or self.machine.read(packet + 8, 4) != b'\xff\xff' + source
                or self.machine.u32(packet + 12) != EVENT_ID):
            raise Trap('OT715 display timer130C original event packet changed')
        return packet

    def _ram(self, address, size):
        # AddressSpace descriptors contain ordinary mapped storage, not MMIO.
        # Check before any stack or packet load, including malformed contexts.
        return any('r' in region.permissions and 'w' in region.permissions
                   and region.base <= address and address + size <= region.base + region.size
                   for region in self.machine.memory.descriptors)

    def producer(self, uc, address, size, data):
        self.fallback._context_guard(address)
        self.validate(copied=True)
        cpu = self.machine.cpu
        if (cpu.cpsr & 0x3F != 0x33 or cpu.reg(13) & 3 or not self._ram(cpu.reg(13), 16)
                or tuple(cpu.reg(i) for i in (4, 5, 6)) != (DISPLAY_FLAG, DISPLAY_BASE, 1)
                or self.machine.read(DISPLAY_STATE, 1) != b'\1'
                or self._producer_stack is not None or self._call is not None):
            raise Trap('OT715 display timer130C requires its exact native state-one producer')
        self._producer_stack = cpu.reg(13)

    def field(self, *, length):
        self.validate()
        if length:
            return
        cpu = self.machine.cpu
        stack = cpu.reg(13)
        if (stack & 3 or not self._ram(stack, 32)
                or cpu.reg(2) != stack or cpu.reg(14) != WRAPPER_RETURN
                or self.machine.u32(stack + 4) != CALL_RETURN or self._call is not None
                or self._producer_stack != stack + 24):
            raise Trap('OT715 display timer130C requires its exact native getter stack')
        self.validate(copied=True)
        packet = self._caller(stack + 8)
        self._call = dict(stack=stack + 8, packet=packet, loaded=False)

    def _consumer(self, address):
        self.fallback._context_guard(address)
        self.validate(copied=True)
        stack = self.machine.cpu.reg(13)
        if stack != self._call['stack'] or self._caller(stack) != self._call['packet']:
            raise Trap('OT715 display timer130C original consumer stack or packet changed')

    def load(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        if self._call['loaded'] or self.machine.cpu.reg(0) != self.pointer:
            raise Trap('OT715 display timer130C original byte-load pointer or order changed')
        self.loads += 1
        self._call['loaded'] = True

    def timer(self, uc, address, size, data):
        if self._call is None:
            return
        self._consumer(address)
        cpu = self.machine.cpu
        if (not self._call['loaded']
                or tuple(cpu.reg(i) for i in range(4)) != (
                    TIMER_HANDLE, self._call['packet'], DISPLAY_TIMER_DELAY, DISPLAY_TIMER_UNIT)
                or self.machine.u32(self._call['stack']) != 0):
            raise Trap('OT715 display timer130C original timer arguments changed')
        self.timer_requests += 1
        self._call = None
        self._producer_stack = None
        self.machine.trace('hle', 'display_timer_request', resource=0x130C,
                           event_id=EVENT_ID, delay=DISPLAY_TIMER_DELAY, unit=DISPLAY_TIMER_UNIT,
                           policy=DISPLAY_TIMER_POLICY,
                           confidence='virtual half-second cadence; physical factory byte unknown',
                           **self.machine.context())

    def snapshot(self):
        return dict(resource=0x130C, policy=DISPLAY_TIMER_POLICY,
                    delay=DISPLAY_TIMER_DELAY, unit=DISPLAY_TIMER_UNIT,
                    event_id=EVENT_ID, loads=self.loads, timer_requests=self.timer_requests,
                    active=self._call is not None or self._producer_stack is not None,
                    limitation='virtual caret cadence; native scheduling and drawing unchanged')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
