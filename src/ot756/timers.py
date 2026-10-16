"""Bounded OT-756 timebase services, independent of the other phones.

The original reload routine at runtime 0x03B477A0 masks its argument to eleven
bits, sets 0xA800 and performs one STRH to 0x0600D01C. Its purpose resembles a
watchdog service, but the reload units, expiry and reset effect are unknown.
Accepting this write records the command; it creates no completion or ready
status, interrupt, or power event. The independent 48-bit counter advances only
when the board supplies explicit raw ticks. Reset counter zero and this epoch
interface are virtual policy, not recovered physical frequency or reset values.
"""
from phoneemu.errors import Trap


POLICY = 'ot756-keyed-service-explicit-epoch-bank-config-v1'


class Timers:
    COUNTER_BASE = 0x0600D000
    COUNTER_MASK = (1 << 48) - 1
    COUNTER_POLICY = 'ot756-explicit-epoch-48bit-v1'
    SERVICE = 0x0600D01C
    BANKS = (0x06009000, 0x06009100, 0x06009200)
    CONFIG_OFFSETS = (0, 8, 0x10, 0x14)

    def __init__(self, trace=None):
        self.trace = trace
        self.service_word = None
        self.service_payload = None
        self.service_writes = 0
        self.counter = 0
        self.elapsed_ticks = 0
        self.epochs = 0
        self.configuration = {}

    @classmethod
    def handles(cls, address):
        return (address in (cls.COUNTER_BASE, cls.COUNTER_BASE + 4,
                            cls.COUNTER_BASE + 8, cls.SERVICE)
                or any(address == base + offset for base in cls.BANKS
                       for offset in (0, 4, 8, 0xC, 0x10, 0x14)))

    def read(self, address, width):
        if width == 2 and address in (self.COUNTER_BASE, self.COUNTER_BASE + 4,
                                      self.COUNTER_BASE + 8):
            # Original 03B5E5EC..F6 reads low/mid/high/low and retries unless
            # the two low halves match. Every read within this epoch sees the
            # same counter; reads themselves never create time progression.
            return self.counter >> (4 * (address - self.COUNTER_BASE)) & 0xFFFF
        if width == 2 and address in self.configuration:
            return self.configuration[address]
        raise Trap(f'OT756 timebase read semantics unimplemented {address:#010x} width={width}')

    def advance(self, ticks):
        """Advance one virtual epoch by explicit raw counter ticks.

        The caller owns the relationship to CPU work and board time. This API
        supplies no default rate and has no dependency on host elapsed time.
        """
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT756 counter advance requires nonnegative integer ticks')
        if ticks:
            self.counter = (self.counter + ticks) & self.COUNTER_MASK
            self.elapsed_ticks += ticks
            self.epochs += 1

    def validate_state(self):
        """Reject malformed saved device data without changing live state."""
        if (type(self.counter) is not int or not 0 <= self.counter <= self.COUNTER_MASK
                or type(self.elapsed_ticks) is not int or self.elapsed_ticks < 0
                or type(self.epochs) is not int or not 0 <= self.epochs <= self.elapsed_ticks
                or self.counter != self.elapsed_ticks & self.COUNTER_MASK
                or (self.epochs == 0) != (self.elapsed_ticks == 0)):
            raise ValueError('OT756 saved counter epoch is invalid')
        if type(self.service_writes) is not int or self.service_writes < 0:
            raise ValueError('OT756 saved reload service count is invalid')
        if self.service_writes == 0:
            if self.service_word is not None or self.service_payload is not None:
                raise ValueError('OT756 saved reload service has no owning command')
        elif (type(self.service_word) is not int or not 0 <= self.service_word <= 0xFFFF
              or self.service_word & 0xF800 != 0xA800
              or type(self.service_payload) is not int
              or self.service_payload != self.service_word & 0x7FF):
            raise ValueError('OT756 saved reload service command is invalid')
        allowed = {base + offset for base in self.BANKS for offset in self.CONFIG_OFFSETS}
        if (type(self.configuration) is not dict
                or any(type(address) is not int or address not in allowed
                       or type(value) is not int or not 0 <= value <= 0xFFFF
                       for address, value in self.configuration.items())):
            raise ValueError('OT756 saved timer configuration is invalid')

    def write(self, address, width, value):
        if (width == 2 and type(value) is int and 0 <= value <= 0xFFFF
                and any(address == base + offset for base in self.BANKS
                        for offset in self.CONFIG_OFFSETS)):
            # Original 03B41D3C..64 initializes these bank registers with
            # STRH. Native 03B41DA6 reads control; 03B42188 reads and adjusts
            # reload/compare. Counter/status accesses remain unimplemented:
            # accepted configuration is not proof of a running comparator.
            self.configuration[address] = value
            return
        if (address != self.SERVICE or width != 2 or type(value) is not int
                or not 0 <= value <= 0xFFFF or value & 0xF800 != 0xA800):
            raise Trap(f'OT756 unsupported timebase command {address:#010x} '
                       f'width={width} value={value:#x}')
        self.service_word = value
        self.service_payload = value & 0x7FF
        self.service_writes += 1
        if self.trace:
            self.trace('timer', 'reload_service', value=value,
                       payload=self.service_payload, writes=self.service_writes,
                       timing_effect='UNKNOWN; command recorded without expiry or completion')
