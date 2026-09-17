"""Guarded state-one analog configuration and disabled periodic request.

1159 clears an unidentified two-bit board-control field; it is not a claim
that charging is disabled. 114E=0 selects the original no-submit branch.
All selected bytes and native transactions still execute in the firmware.
"""
from types import MappingProxyType

from phoneemu.errors import Trap

ANALOG_CONTROL_FIELDS = MappingProxyType({0x59: bytes(4), 0x4E: b'\0'})
CONTROL_LOAD, CONTROL_APPLY = 0x03C08404, 0x03C1B4BC
PERIOD_LOAD, PERIOD_READY = 0x03C0839A, 0x03C083C0
REQUEST_SUBMIT, REQUEST_ZERO = 0x03C095A0, 0x03C095B0
SELECTOR, BATTERY_TYPE = 0x0307FF9D, 0x0307FFA4
CONTROL_PACKET = 0x0307DFA3
REQUEST, PERIOD_DESCRIPTOR = 0x0307FF20, 0x0307FF4C


class AnalogControlGuard:
    def __init__(self, fallback):
        self.fallback, self.machine = fallback, fallback.machine
        self.fields = {index: fallback.analog_fields[index] for index in ANALOG_CONTROL_FIELDS}
        self.active = set()
        self.control_reads = self.control_applications = self.period_reads = self.zero_submissions = 0
        self.period_initialized = False
        self._control_sp = self._period_sp = None
        self._submitting = False
        self.code = [(pc, fallback._original(pc, size)) for pc, size in (
            (0x03C08366, 0xB8), (0x03C0861C, 0x4C),
            (CONTROL_APPLY, 0x26), (0x03C1B604, 0x10),
            (REQUEST_SUBMIT, 0x64), (0x03C2184A, 0x12), (0x03C218EC, 4),
        )]
        self.hooks = [self.machine._code_hook(observer, pc) for observer, pc in (
            (self.control_load, CONTROL_LOAD), (self.control_apply, CONTROL_APPLY),
            (self.period_load, PERIOD_LOAD), (self.period_ready, PERIOD_READY),
            (self.request_submit, REQUEST_SUBMIT), (self.request_zero, REQUEST_ZERO),
        )]

    def validate(self):
        for index, (pointer, length) in self.fields.items():
            if self.machine.read(pointer, length) != ANALOG_CONTROL_FIELDS[index]:
                raise Trap(f'OT715 analog control resource {0x1100 + index:#06x} changed')
        metadata, expected = self.fallback._metadata_guards[0x11]
        if self.machine.read(metadata, len(expected)) != expected:
            raise Trap('OT715 analog control original resource metadata changed')
        for address, expected in self.code:
            if self.machine.read(address, len(expected)) != expected:
                raise Trap(f'OT715 analog control native code changed at {address:#010x}')

    def field(self, index, *, length):
        self.validate()
        if not length:
            self.active.add(index)

    def _context(self, address):
        self.fallback._context_guard(address)
        self.validate()
        if self.machine.read(SELECTOR, 1) != b'\1':
            raise Trap('OT715 analog control only native selector state 1 is established')

    def _packet(self):
        packet = self.machine.read(CONTROL_PACKET, 2)
        if packet[0] != 0xCE or packet[1] & 0x10:
            raise Trap('OT715 analog control requires the native CE cache with ADC-start bit clear')
        return packet

    def control_load(self, uc, address, size, data):
        if 0x59 not in self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        if cpu.reg(0) != self.fields[0x59][0]:
            raise Trap('OT715 analog control 1159 pointer changed')
        selected = cpu.reg(1)
        if selected >= 4 or selected != self.machine.read(BATTERY_TYPE, 1)[0]:
            raise Trap('OT715 analog control battery type exceeds its four rows')
        self._packet()
        self._control_sp = cpu.reg(13)
        self.control_reads += 1

    def control_apply(self, uc, address, size, data):
        if 0x59 not in self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        if (self._control_sp is None or cpu.reg(13) != self._control_sp or
                cpu.reg(14) != 0x03C0840B or cpu.reg(0) != 0):
            raise Trap('OT715 analog control lost the native indexed-load/call contract')
        self._packet()
        self._control_sp = None
        self.control_applications += 1

    def _descriptor(self, *, configured):
        if self.machine.u32(REQUEST + 8) != PERIOD_DESCRIPTOR:
            raise Trap('OT715 analog control period descriptor pointer changed')
        if configured and (self.machine.u32(PERIOD_DESCRIPTOR) != 0 or
                           self.machine.read(PERIOD_DESCRIPTOR + 6, 2) != b'\5\1'):
            raise Trap('OT715 analog control zero period descriptor changed')

    def period_load(self, uc, address, size, data):
        if 0x4E not in self.active:
            return
        self._context(address)
        cpu = self.machine.cpu
        if (cpu.reg(0) != self.fields[0x4E][0] or cpu.reg(4) != REQUEST or cpu.reg(5) != 5):
            raise Trap('OT715 analog control 114E pointer or native descriptor consumer changed')
        self._descriptor(configured=False)
        self._period_sp = cpu.reg(13)
        self.period_initialized = False
        self.period_reads += 1

    def period_ready(self, uc, address, size, data):
        if self._period_sp is None:
            return
        self._context(address)
        cpu = self.machine.cpu
        if (cpu.reg(13) != self._period_sp or cpu.reg(0) != PERIOD_DESCRIPTOR or
                cpu.reg(4) != REQUEST or cpu.reg(5) != 5):
            raise Trap('OT715 analog control period initialization consumer changed')
        self._descriptor(configured=True)
        self._period_sp = None
        self.period_initialized = True

    def request_submit(self, uc, address, size, data):
        if 0x4E not in self.active or self.machine.cpu.reg(0) != REQUEST:
            return
        self._context(address)
        if not self.period_initialized:
            raise Trap('OT715 analog control period was not initialized by the original consumer')
        self._descriptor(configured=True)
        self._submitting = True

    def request_zero(self, uc, address, size, data):
        if not self._submitting:
            return
        self._context(address)
        cpu = self.machine.cpu
        if cpu.reg(0) != REQUEST or cpu.reg(2) != PERIOD_DESCRIPTOR or cpu.reg(3) != 0:
            raise Trap('OT715 analog control native no-submit branch changed')
        self._descriptor(configured=True)
        self._submitting = False
        self.zero_submissions += 1

    def snapshot(self):
        return dict(profile='PROVISIONAL cleared state-one board field and no periodic request',
                    control_1159=[0, 0, 0, 0], period_114e=0, active=sorted(self.active),
                    control_reads=self.control_reads, control_applications=self.control_applications,
                    period_reads=self.period_reads, period_initialized=self.period_initialized,
                    zero_submissions=self.zero_submissions,
                    limitation='C0 electrical meaning unknown; ADC-start contexts and other selectors stop')

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
