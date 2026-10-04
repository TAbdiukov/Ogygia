"""Provisional zero delays for two original analog deferred-event requests.

1117/1118 are unsigned-byte magnitudes. Zero executes the native no-schedule
branch; the physical purpose and recovered factory default remain unknown.
"""
from types import MappingProxyType

from phoneemu.errors import Trap

ANALOG_DELAY_FIELDS = MappingProxyType({0x17: b'\0', 0x18: b'\0'})
DELAY_LOAD, REQUEST_HELPER, ZERO_RETURN = 0x03C07150, 0x03C070DE, 0x03C07118
TIMER_HANDLES, CALL_RETURN = 0x0307FF7A, 0x03C0715B
TIMER_SLOT, EVENT_ID = 9, 0x160D
DELAY17_LOAD, CALL17_RETURN = 0x03C0717A, 0x03C07185
DELAY_CONTEXTS = MappingProxyType({
    0x18: (DELAY_LOAD, CALL_RETURN, TIMER_SLOT, EVENT_ID),
    0x17: (DELAY17_LOAD, CALL17_RETURN, 8, 0x160E),
})


class AnalogDelayGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.pointer, self.length = fallback.analog_fields[0x18]
        self.fields = {index: fallback.analog_fields[index] for index in ANALOG_DELAY_FIELDS}
        self.active = False
        self.loads = self.disabled_requests = 0
        self._load_sp = self._request_sp = None
        self._load_index = self._request_index = None
        self.code = [(pc, fallback._original(pc, size)) for pc, size in (
            (REQUEST_HELPER, 0xC2), (0x03C07430, 0x34),
            (0x03C46B8C, 10), (0x03C2184A, 0x12), (0x03C218EC, 4),
        )]
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, DELAY_LOAD), (self.load, DELAY17_LOAD), (self.request, REQUEST_HELPER),
            (self.zero_return, ZERO_RETURN),
        )]

    def validate(self):
        for index, (pointer, length) in self.fields.items():
            if self.machine.read(pointer, length) != ANALOG_DELAY_FIELDS[index]:
                raise Trap(f'OT715 analog delay {0x1100 + index:04x} supports only the provisional zero magnitude')
        metadata, expected = self.fallback._metadata_guards[0x11]
        if self.machine.read(metadata, len(expected)) != expected:
            raise Trap('OT715 analog delay original resource metadata changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 analog delay native code changed at {address:#010x}')

    def field(self, index=0x18, *, length):
        self.validate()
        if index == 0x17 and not length:
            cpu = self.machine.cpu
            stack = cpu.reg(13)
            if (cpu.cpsr & 0x3F != 0x33 or stack & 3 or cpu.reg(2) != stack
                    or cpu.reg(14) != 0x03C21859 or cpu.reg(4) != TIMER_HANDLES
                    or (cpu.reg(5), cpu.reg(6)) != (0xFFFF, 0xFFFF)
                    or self.machine.u32(stack + 4) != DELAY17_LOAD - 1):
                raise Trap('OT715 analog delay 1117 requires its exact native inactive-slot caller')
        if not length:
            self.active = True

    def _context(self, address):
        self.fallback._context_guard(address)
        self.validate()

    def load(self, uc, address, size, data):
        if not self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        index = 0x17 if address == DELAY17_LOAD else 0x18
        slot = DELAY_CONTEXTS[index][2]
        if (cpu.reg(0) != self.fields[index][0] or cpu.reg(4) != TIMER_HANDLES or
                cpu.reg(5) != 0xFFFF or
                self.machine.read(TIMER_HANDLES + 2 * slot, 2) != b'\xff\xff'):
            raise Trap('OT715 analog delay native pointer or inactive timer slot changed')
        self._load_sp = cpu.reg(13)
        self._load_index = index
        self.loads += 1

    def request(self, uc, address, size, data):
        cpu = self.machine.cpu
        # This helper also serves unrelated native timers. They keep their
        # ordinary behavior; only the established 1117/1118 calls are constrained.
        index = next((index for index, context in DELAY_CONTEXTS.items()
                      if cpu.reg(14) == context[1]), None)
        if not self.active or index is None:
            return
        self._context(address)
        _, _, slot, event = DELAY_CONTEXTS[index]
        if (self._load_sp is None or self._load_index != index or cpu.reg(13) != self._load_sp or
                (cpu.reg(0), cpu.reg(1), cpu.reg(2)) != (slot, 0, event)):
            raise Trap('OT715 analog delay lost its original zero-magnitude request')
        self._request_sp = self._load_sp
        self._request_index = index
        self._load_sp = None
        self._load_index = None

    def zero_return(self, uc, address, size, data):
        if self._request_sp is None:
            return
        cpu = self.machine.cpu
        # A preemption may invoke the shared helper from another native caller.
        # Only the saved frame of our verified call completes this observation.
        if cpu.reg(13) != self._request_sp - 24:
            return
        self._context(address)
        index = self._request_index
        _, returned, slot, event = DELAY_CONTEXTS[index]
        if ((cpu.reg(4), cpu.reg(5), cpu.reg(6)) != (slot, 0, event) or
                self.machine.u32(cpu.reg(13) + 20) != returned or
                self.machine.read(TIMER_HANDLES + 2 * slot, 2) != b'\xff\xff'):
            raise Trap('OT715 analog delay native no-schedule return changed')
        self._request_sp = None
        self._request_index = None
        self.disabled_requests += 1
        self.machine.trace('hle', 'analog_delay_disabled', resource=0x1100 + index,
                           timer_slot=slot, event_id=event,
                           policy='original zero-magnitude branch', **self.machine.context())

    def snapshot(self):
        return dict(profile='PROVISIONAL no delayed analog events 160D/160E', active=self.active,
                    resources=[0x1117, 0x1118], magnitude=0, loads=self.loads,
                    disabled_requests=self.disabled_requests,
                    limitation='physical purpose and factory delays unknown; 1117 requires exact native caller')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
