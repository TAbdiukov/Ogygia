"""Documented GPT countdown/status and a gated instruction-clock counter.

MT6223 section3.15 and native E3882 establish EN15, repeat14, deferred
period reload, prescaler2^p and read-clear status. Fresh periodic-start phase
and a shared instruction clock are EMULATOR POLICY; physical timing is UNKNOWN.
"""
from phoneemu.errors import Trap

BASE = 0x80100000


class GPTTimers:
    LATCH_OFFSETS = frozenset((0, 4, 8, 0x0C, 0x14, 0x18, 0x1C, 0x24))
    PRESCALERS = (0x14, 0x18, 0x24)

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
        now = self._now()
        self.registers = {offset: 0 for offset in self.LATCH_OFFSETS}
        self.registers.update({4: 0xFFFF, 0x0C: 0xFFFF, 0x14: 4, 0x18: 4, 0x24: 4})
        self.counter = 0
        # Scaled numerators preserve the common-clock fraction at all prescalers.
        self.phases = [0, 0, 0]
        self.running = [False, False]
        self.remaining = [0, 0]
        self.expirations = [0, 0]
        self.status = 0
        self.last_clock = now

    @property
    def phase(self):
        value = self.phases[2]
        return value // 16 if not value % 16 else value / 16

    @property
    def enabled(self):
        return bool(self.registers[0x1C] & 1)

    @property
    def irq_asserted(self):
        return bool(self.status)

    def instructions_until_timeout(self):
        """Bound a CPU slice by the next modeled countdown deadline."""
        self.advance()
        deadlines = []
        for channel in range(2):
            if self.running[channel]:
                divisor = self.instructions_per_tick << (self.registers[self.PRESCALERS[channel]] & 7)
                numerator = self.remaining[channel] * divisor - self.phases[channel]
                deadlines.append((numerator + 15) // 16)
        return min(deadlines) if deadlines else None

    def advance(self, now=None):
        now = self._now(now)
        if now < self.last_clock:
            raise Trap(f'GPT instruction clock moved backwards: {now} < {self.last_clock}')
        elapsed = now - self.last_clock
        for channel in range(3):
            if not (self.enabled if channel == 2 else self.running[channel]):
                continue
            divisor = self.instructions_per_tick << (self.registers[self.PRESCALERS[channel]] & 7)
            ticks, self.phases[channel] = divmod(self.phases[channel] + elapsed * 16, divisor)
            if channel == 2:
                self.counter = (self.counter + ticks) & 0xFFFF
                continue
            if ticks < self.remaining[channel]:
                self.remaining[channel] -= ticks
                continue
            ticks -= self.remaining[channel]
            self.status |= 1 << channel
            self.expirations[channel] += 1
            if self.registers[channel * 8] & 0x4000:
                period = self.registers[channel * 8 + 4]
                count, leftover = divmod(ticks, period)
                self.expirations[channel] += count
                self.remaining[channel] = period - leftover
            else:
                # Halt at zero; retain the programmed EN field. A new start
                # requires disable/enable, an explicit phase policy.
                self.running[channel] = False
                self.remaining[channel] = 0
                self.phases[channel] = 0
        self.last_clock = now
        return self.counter

    def _reject(self, address, width, operation, value=None):
        raise Trap(f'Unsupported OT208 GPT {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}')

    def _offset(self, address, width, operation, value=None):
        if (type(address) is not int or address & 1 or
                type(width) is not int or width != 2):
            self._reject(address, width, operation, value)
        if value is not None and (type(value) is not int or not 0 <= value <= 0xFFFF):
            self._reject(address, width, operation, value)
        return address - self.base

    def read(self, address, width):
        offset = self._offset(address, width, 'read')
        if offset not in self.LATCH_OFFSETS and offset not in (0x10, 0x20):
            self._reject(address, width, 'read')
        self.advance()
        if offset == 0x10:
            status, self.status = self.status, 0
            return status
        return self.counter if offset == 0x20 else self.registers[offset]

    def write(self, address, width, value):
        offset = self._offset(address, width, 'write', value)
        if offset not in self.LATCH_OFFSETS:
            self._reject(address, width, 'write', value)
        if offset in self.PRESCALERS and value & ~7:
            self._reject(address, width, 'reserved prescaler bits', value)
        if offset in (4, 0x0C) and not value:
            raise Trap('Unsupported OT208 GPT zero period; hardware behavior UNKNOWN')
        self.advance()
        previous = self.registers[offset]
        self.registers[offset] = value
        if offset in (0, 8):
            channel = offset // 8
            if not value & 0x8000:
                self.running[channel] = False
            elif not previous & 0x8000:
                self.running[channel] = True
                self.remaining[channel] = self.registers[offset + 4]
                self.phases[channel] = 0
        elif offset in self.PRESCALERS and previous != value:
            # Live prescaler phase is explicit virtual policy.
            channel = self.PRESCALERS.index(offset)
            self.phases[channel] %= self.instructions_per_tick << value

    def snapshot(self):
        self.advance()
        return dict(registers=dict(self.registers), counter=self.counter,
                    phase=self.phase, phase_numerators=list(self.phases),
                    last_clock=self.last_clock, enabled=self.enabled,
                    status=self.status, irq_asserted=self.irq_asserted,
                    running=list(self.running), remaining=list(self.remaining),
                    expirations=list(self.expirations),
                    instructions_per_tick=self.instructions_per_tick,
                    policy='instruction-clock; fresh-periodic-start; retained-counter-fraction; one-shot-retains-EN',
                    physical_frequency_and_periodic_irq='physical frequency UNKNOWN; documented level request')
