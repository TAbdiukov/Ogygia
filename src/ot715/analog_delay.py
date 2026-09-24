"""Provisional zero delay for one original analog deferred-event request.

1118 is an unsigned-byte magnitude. Zero executes the native no-schedule
branch; the physical purpose and recovered factory default remain unknown.
"""
from types import MappingProxyType

from phoneemu.errors import Trap

ANALOG_DELAY_FIELDS = MappingProxyType({0x18: b'\0'})
DELAY_LOAD, REQUEST_HELPER, ZERO_RETURN = 0x03C07150, 0x03C070DE, 0x03C07118
TIMER_HANDLES, CALL_RETURN = 0x0307FF7A, 0x03C0715B
TIMER_SLOT, EVENT_ID = 9, 0x160D


class AnalogDelayGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.pointer, self.length = fallback.analog_fields[0x18]
        self.active = False
        self.loads = self.disabled_requests = 0
        self._load_sp = self._request_sp = None
        self.code = [(pc, fallback._original(pc, size)) for pc, size in (
            (REQUEST_HELPER, 0x7E), (0x03C07430, 0x34),
            (0x03C46B8C, 10), (0x03C2184A, 0x12), (0x03C218EC, 4),
        )]
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.load, DELAY_LOAD), (self.request, REQUEST_HELPER),
            (self.zero_return, ZERO_RETURN),
        )]

    def validate(self):
        if self.machine.read(self.pointer, self.length) != ANALOG_DELAY_FIELDS[0x18]:
            raise Trap('OT715 analog delay 1118 supports only the provisional zero magnitude')
        metadata, expected = self.fallback._metadata_guards[0x11]
        if self.machine.read(metadata, len(expected)) != expected:
            raise Trap('OT715 analog delay original resource metadata changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 analog delay native code changed at {address:#010x}')

    def field(self, *, length):
        self.validate()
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
        if (cpu.reg(0) != self.pointer or cpu.reg(4) != TIMER_HANDLES or
                cpu.reg(5) != 0xFFFF or
                self.machine.read(TIMER_HANDLES + 2 * TIMER_SLOT, 2) != b'\xff\xff'):
            raise Trap('OT715 analog delay native pointer or inactive timer slot changed')
        self._load_sp = cpu.reg(13)
        self.loads += 1

    def request(self, uc, address, size, data):
        cpu = self.machine.cpu
        # This helper also serves unrelated native timers. They keep their
        # ordinary behavior; only the established 1118 call is constrained.
        if not self.active or cpu.reg(14) != CALL_RETURN:
            return
        self._context(address)
        if (self._load_sp is None or cpu.reg(13) != self._load_sp or
                (cpu.reg(0), cpu.reg(1), cpu.reg(2)) != (TIMER_SLOT, 0, EVENT_ID)):
            raise Trap('OT715 analog delay lost its original zero-magnitude request')
        self._request_sp = self._load_sp
        self._load_sp = None

    def zero_return(self, uc, address, size, data):
        if self._request_sp is None:
            return
        cpu = self.machine.cpu
        # A preemption may invoke the shared helper from another native caller.
        # Only the saved frame of our verified call completes this observation.
        if cpu.reg(13) != self._request_sp - 24:
            return
        self._context(address)
        if ((cpu.reg(4), cpu.reg(5), cpu.reg(6)) != (TIMER_SLOT, 0, EVENT_ID) or
                self.machine.u32(cpu.reg(13) + 20) != CALL_RETURN or
                self.machine.read(TIMER_HANDLES + 2 * TIMER_SLOT, 2) != b'\xff\xff'):
            raise Trap('OT715 analog delay native no-schedule return changed')
        self._request_sp = None
        self.disabled_requests += 1
        self.machine.trace('hle', 'analog_delay_disabled', resource=0x1118,
                           timer_slot=TIMER_SLOT, event_id=EVENT_ID,
                           policy='original zero-magnitude branch', **self.machine.context())

    def snapshot(self):
        return dict(profile='PROVISIONAL no delayed analog event 160D', active=self.active,
                    resource=0x1118, magnitude=0, loads=self.loads,
                    disabled_requests=self.disabled_requests,
                    limitation='physical purpose and factory delay unknown; 1117 remains unsupported')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
