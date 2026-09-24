"""Bounded silent audio/output configuration, without synthetic completions.

The native callers use these halfwords as retained control and PWM settings.
Only the explicitly selected silent profile supplies provisional reset values
for the known read/modify/write controls. No sample, status or IRQ is invented.
"""
from phoneemu.errors import Trap


class AudioControl:
    OSCILLATOR_CONTROL = 0x0600B000
    OSCILLATOR_CONFIG = 0x0600B004
    PATH_CONTROL = 0x060068C0
    PATH_MODE = 0x060068C4
    PATH_ROUTE = 0x060068C8
    PATH_LEVEL = 0x060068CC
    PATH_CONFIG = 0x060068D0
    PWM = (0x06008800, 0x06008804, 0x06008808, 0x0600880C)
    PADS = (0x0600801C, 0x06008020, 0x06008028, 0x06008034, 0x060080AC)
    RMW_CONTROLS = (OSCILLATOR_CONTROL, OSCILLATOR_CONFIG, PATH_CONTROL,
                    PATH_MODE, PATH_ROUTE, PATH_LEVEL, PATH_CONFIG)
    REGISTERS = RMW_CONTROLS + PWM + PADS
    MMIO_RANGES = tuple((address, address + 2) for address in REGISTERS)

    def __init__(self, trace=None, context=None, *, silent=False):
        if type(silent) is not bool:
            raise ValueError('OT715 silent audio selection must be boolean')
        self.silent = silent
        self.trace, self.context = trace, context
        self.values = {address: 0 for address in self.RMW_CONTROLS} if silent else {}
        self.written = set()
        self.writes = 0

    @classmethod
    def contains(cls, address):
        return any(start <= address < end for start, end in cls.MMIO_RANGES)

    handles = contains

    def _check(self, address, width):
        if address not in self.REGISTERS or width != 2:
            raise Trap(f'OT715 audio/output unsupported register/width {address:#010x}/{width}')

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('audio', event, **(context | fields))

    def read(self, address, width):
        self._check(address, width)
        if address not in self.values:
            raise Trap(f'OT715 audio/output unknown initial register {address:#010x}; '
                       'inspect preceding writes or select the explicit silent profile')
        value = self.values[address]
        if address not in self.written:
            self._event('provisional_reset_read', address=address, width=width, value=value,
                        confidence='TENTATIVE zero reset for named RMW configuration only')
        return value

    def write(self, address, width, value):
        self._check(address, width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT715 audio/output register write must fit a halfword')
        previous = self.values.get(address)
        self.values[address] = value
        self.written.add(address)
        self.writes += 1
        self._event('configuration_write', address=address, width=width,
                    value=value, previous=previous,
                    confidence='CONFIRMED native configuration storage; physical output UNKNOWN')
        if address in (self.PATH_CONTROL, self.OSCILLATOR_CONTROL):
            mask = 0x100 if address == self.PATH_CONTROL else 0x8000
            if previous is None or (previous ^ value) & mask:
                self._event('output_enable', address=address, enabled=bool(value & mask),
                            bit=mask, silent=self.silent,
                            confidence='STRONG INFERENCE from paired native enable/disable helpers')

    def snapshot(self):
        return dict(silent=self.silent, writes=self.writes,
                    registers={f'0x{address:08x}': value for address, value in self.values.items()},
                    written=[f'0x{address:08x}' for address in sorted(self.written)],
                    limitation='retained configuration only; no audio samples, completion flags or IRQs')
