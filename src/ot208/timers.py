"""Narrow GPT configuration and gated instruction-clock channel 3 counter.

CONFIRMED: native 0x0818FC84 uses halfword period/control registers;
0x0818FCFE writes halfword prescalers; 0x0818FD0A reads counter +0x20.
Channel 3 start/stop paths use control +0x1C bit0. Other control bits and
prescale values are retained without inventing a frequency interpretation.

Zero reset, a retained fractional tick across gate stops and the configurable
instruction/tick ratio are EMULATOR POLICY, not calibrated physical timing.
Channel 1/2 pending status and acknowledgement are UNKNOWN. Starting either
periodic channel stops diagnostically until those essential effects are modeled.
"""
from phoneemu.errors import Trap


BASE = 0x80100000


class GPTTimers:
    LATCH_OFFSETS = frozenset((0, 4, 8, 0x0C, 0x14, 0x18, 0x1C, 0x24))

    def __init__(self, clock, *, instructions_per_tick=32, base=BASE):
        if not callable(clock):
            raise ValueError('GPT clock must be callable and return a monotonic instruction count')
        if type(instructions_per_tick) is not int or instructions_per_tick <= 0:
            raise ValueError('instructions_per_tick must be a positive integer')
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x24:
            raise ValueError('GPT base must be word aligned within the 32-bit address space')
        self.clock = clock
        self.instructions_per_tick = instructions_per_tick
        self.base = base
        self.reset()

    def _now(self, now=None):
        now = self.clock() if now is None else now
        if type(now) is not int or now < 0:
            raise Trap('GPT instruction clock must return a nonnegative integer')
        return now

    def reset(self):
        """Apply explicit host reset policy; no unproved guest reset bit exists."""
        now = self._now()
        self.registers = {offset: 0 for offset in self.LATCH_OFFSETS}
        self.counter = 0
        self.phase = 0
        self.last_clock = now

    @property
    def enabled(self):
        return bool(self.registers[0x1C] & 1)

    def advance(self, now=None):
        now = self._now(now)
        if now < self.last_clock:
            raise Trap(f'GPT instruction clock moved backwards: {now} < {self.last_clock}')
        elapsed = now - self.last_clock
        if self.enabled:
            ticks, self.phase = divmod(self.phase + elapsed, self.instructions_per_tick)
            self.counter = (self.counter + ticks) & 0xFFFF
        self.last_clock = now
        return self.counter

    def _reject(self, address, width, operation, value=None):
        raise Trap(f'Unsupported OT208 GPT {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}; status/IRQ semantics unestablished')

    def _offset(self, address, width, operation, value=None):
        if (type(address) is not int or address & 1 or
                type(width) is not int or width != 2):
            self._reject(address, width, operation, value)
        if value is not None and (type(value) is not int or not 0 <= value <= 0xFFFF):
            self._reject(address, width, operation, value)
        return address - self.base

    def read(self, address, width):
        offset = self._offset(address, width, 'read')
        if offset not in self.LATCH_OFFSETS and offset != 0x20:
            self._reject(address, width, 'read')
        self.advance()
        return self.counter if offset == 0x20 else self.registers[offset]

    def write(self, address, width, value):
        offset = self._offset(address, width, 'write', value)
        if offset not in self.LATCH_OFFSETS:
            self._reject(address, width, 'write', value)
        if offset in (0, 8) and value & 0x8000:
            raise Trap(f'Unsupported OT208 periodic GPT channel {1 if offset == 0 else 2} start; '
                       'pending status and IRQ acknowledgement are unestablished')
        self.advance()
        self.registers[offset] = value

    def snapshot(self):
        self.advance()
        return dict(registers=dict(self.registers), counter=self.counter,
                    phase=self.phase, last_clock=self.last_clock, enabled=self.enabled,
                    instructions_per_tick=self.instructions_per_tick,
                    policy='instruction-clock; zero-reset; gated16-counter; retained-fraction',
                    physical_frequency_and_periodic_irq='UNKNOWN')
