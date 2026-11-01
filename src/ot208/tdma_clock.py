"""Continuous TDMA counter with explicit instruction-clock timing policy.

MT6223 Rev2.10 section7.1 describes inclusive counting through TDMA_WRAP;
its register map documents 14-bit TQCNT and WRAP/WRAPIMD reset4999. The
counter's initial phase and instructions/qbit ratio here are virtual policy.
Event timing, changed latched wraps, pause and IRQ generation are unmodeled.
"""
from phoneemu.errors import Trap


BASE = 0x80200000
DEFAULT_WRAP = 4999
INACTIVE_EVENT_POSITION = 10000
INACTIVE_EVENT_OFFSETS = frozenset((0x10, 0x14, 0x18))
# Only configuration is retained. Event enable registers and radio events are
# unsupported; these fields cannot synthesize a transmit/receive completion.
PASSIVE_CONFIG_MASKS = {0x180: 0xF, 0x188: 0xFF3F, 0x18C: 0xFFFF, 0x190: 0xFF}


class TDMAClock:
    def __init__(self, clock, *, instructions_per_qbit=32, base=BASE):
        if not callable(clock):
            raise ValueError('TDMA clock requires a monotonic instruction-count callback')
        if type(instructions_per_qbit) is not int or instructions_per_qbit <= 0:
            raise ValueError('instructions_per_qbit must be a positive integer')
        if type(base) is not int or base < 0 or base & 3 or base > 0xFFFFFFFF - 0x190:
            raise ValueError('TDMA base must be word aligned within the 32-bit address space')
        self.clock, self.base = clock, base
        self.instructions_per_qbit = instructions_per_qbit
        self.wrap = DEFAULT_WRAP
        self.counter = self.phase = 0
        self.inactive_events = {}
        self.passive_configuration = {}
        self.event_validation_position = 0  # Documented TDMA_EVTVAL reset.
        self.epoch_instruction = self.last_instruction = self._now()

    def _now(self, now=None):
        value = self.clock() if now is None else now
        if type(value) is not int or value < 0:
            raise Trap('TDMA instruction clock must return a nonnegative integer')
        return value

    def advance(self, now=None):
        now = self._now(now)
        if now < self.last_instruction:
            raise Trap(f'TDMA instruction clock moved backwards: {now} < {self.last_instruction}')
        ticks, self.phase = divmod(self.phase + now - self.last_instruction,
                                  self.instructions_per_qbit)
        self.counter = (self.counter + ticks) % (self.wrap + 1)
        self.last_instruction = now
        return self.counter

    def _access(self, address, width, direction):
        if type(address) is not int or address - self.base not in (
                0, 4, 8, 0xC, *INACTIVE_EVENT_OFFSETS, *PASSIVE_CONFIG_MASKS):
            raise Trap(f'Unknown essential TDMA {direction}: address={address!r}, width={width!r}')
        if type(width) is not int or width != 2:
            raise Trap(f'Unsupported TDMA access width: address={address:#010x}, width={width!r}')
        return address - self.base

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset in PASSIVE_CONFIG_MASKS:
            if offset not in self.passive_configuration:
                raise Trap('TDMA passive configuration has no prior native programmed value')
            self.advance()
            return self.passive_configuration[offset]
        if offset in INACTIVE_EVENT_OFFSETS:
            if offset not in self.inactive_events:
                raise Trap('TDMA interrupt event has no prior native programmed position')
            self.advance()
            return self.inactive_events[offset]
        self.advance()
        if offset == 0xC:
            return self.event_validation_position
        return self.counter if offset == 0 else self.wrap

    def write(self, address, width, value):
        offset = self._access(address, width, 'write')
        if offset in PASSIVE_CONFIG_MASKS:
            if type(value) is not int or value < 0 or value & ~PASSIVE_CONFIG_MASKS[offset]:
                raise Trap('Unsupported TDMA passive configuration: reserved or invalid fields')
            self.advance()
            self.passive_configuration[offset] = value
            return
        if offset == 0:
            raise Trap('TDMA TQCNT is read-only')
        if offset == 0xC:
            if type(value) is not int or value != 4939:
                raise Trap('Unsupported TDMA event validation position')
            self.advance()
            self.event_validation_position = value
            return
        if offset in INACTIVE_EVENT_OFFSETS:
            if type(value) is not int or value != INACTIVE_EVENT_POSITION or value <= self.wrap:
                raise Trap('Unsupported TDMA interrupt event: only the native inactive position is modeled')
            self.advance()
            self.inactive_events[offset] = value
            return
        if type(value) is not int or value != DEFAULT_WRAP:
            raise Trap('Unsupported TDMA wrap change: latched/deferred event semantics require evidence')
        # Reasserting the documented existing value creates no event, resets
        # no phase, and cannot be used as a synthetic completion handshake.
        self.advance()

    def snapshot(self):
        self.advance()
        return dict(counter=self.counter, wrap=self.wrap, wrap_immediate=self.wrap,
                    event_validation_position=self.event_validation_position,
                    programmed_inactive_events={self.base + offset: value
                                                for offset, value in self.inactive_events.items()},
                    passive_configuration={self.base + offset: value
                                           for offset, value in self.passive_configuration.items()},
                    phase_instructions=self.phase,
                    instructions_per_qbit=self.instructions_per_qbit,
                    epoch_instruction=self.epoch_instruction,
                    last_instruction=self.last_instruction,
                    policy='EMULATOR POLICY: continuous instruction-clock TDMA counter; zero phase at construction',
                    physical_clock_calibration='UNKNOWN',
                    rtccount_relationship='separate RTC/slow-clock domain; no calibrated ratio established',
                    events_and_interrupts='unsupported')
