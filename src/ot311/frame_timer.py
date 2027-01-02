"""OT-311 frame interrupt and native software/action countdowns.

Native 0x03C1627E installs source-0 handler 0x03C16262 and source-1
handler 0x03C1605A, then writes 0x60 to 0x06006010 and 1 to 0x06004008.
Source 1 reads 0x06004010 bit 0 and reprograms 0x0600601C/20. Source 0
reads 0x0600400C; bit 3 calls 0x03C24246 and bit 2 walks the action queue.
The abstract frame period is one machine quantum. Physical frequency
remains UNKNOWN.

Native 0x03C164BC reconstructs 1326*T1 + 51*((T3-T2phase) mod 26) + T3
and native 0x03C178C0 wraps the software copy at 0x297000. T1/T2/T3
therefore publish the same abstract count as 0x06006000/04. 4008.bit0 is
cleared by native ring publication at 0x03C1696E, so that bit does not
gate the compatibility clock.
"""
from phoneemu.errors import Trap

FRAME_MODULUS = 0x297000


def packed_frame_components(frames):
    """Encode T1, T2 and T3 from the abstract frame count."""
    frames %= FRAME_MODULUS
    t1 = (frames // 1326) & 0x07FF
    half, low = divmod(frames % 26, 13)
    packed_t2 = low | (half << 4) | (half << 8)
    return t1, packed_t2, frames % 51


class FrameTimer:
    CONTROL = 0x06004008
    TIMER_STATUS = 0x0600400C
    FRAME_STATUS = 0x06004010
    FRAME_COUNTER_LOW = 0x06006000
    FRAME_COUNTER_HIGH = 0x06006004
    FRAME_CONFIG = 0x06006010
    ACTION_COUNT_LOW = 0x06006014
    ACTION_COUNT_HIGH = 0x06006018
    COUNT_LOW = 0x0600601C
    COUNT_HIGH = 0x06006020
    REGISTERS = (
        CONTROL, TIMER_STATUS, FRAME_STATUS,
        FRAME_COUNTER_LOW, FRAME_COUNTER_HIGH, FRAME_CONFIG,
        ACTION_COUNT_LOW, ACTION_COUNT_HIGH, COUNT_LOW, COUNT_HIGH,
    )
    FRAME_SOURCE, TIMER_SOURCE = 1, 0
    COUNT_MASK = 0x1FFFFFF
    ACTION_COUNT_MASK = 0x3FFFF

    def __init__(self, irq=None, trace=None):
        self.irq = irq
        self.trace = trace
        self.ticks = 0
        self.control = None
        self.configuration = None
        self.low_latch = None
        self.remaining = None
        self.action_low_latch = None
        self.action_remaining = None
        self.frame_pending = False
        self.timer_pending = False
        self.action_pending = False
        self.frame_events = 0
        self.expirations = 0
        self.action_expirations = 0
        self.arms = 0
        self.action_arms = 0

    @classmethod
    def contains(cls, address):
        return address in cls.REGISTERS

    @property
    def enabled(self):
        # Native init writes 0x60 then 1. Later 0x03C1696E clears bit 0
        # while publishing a ring entry; gating the clock on that bit
        # deadlocks the same path. Values 0-3 are retained. Bit 1 remains
        # UNKNOWN. The clock starts only after the observed configuration.
        return self.control is not None and self.configuration == 0x60

    def _event(self, event, **fields):
        if self.trace:
            self.trace('timer', event, ticks=self.ticks, **fields)

    def _sync_irq(self):
        if self.irq is None:
            return
        self.irq.set_line(self.FRAME_SOURCE, self.frame_pending)
        self.irq.set_line(self.TIMER_SOURCE,
                          self.timer_pending or self.action_pending)

    def read(self, address, width):
        if width != 2 or address not in self.REGISTERS:
            raise Trap(f'OT311 frame timer unsupported read {address:#010x}/{width}')
        if address == self.CONTROL:
            if self.control is None:
                raise Trap(f'OT311 frame timer unknown configuration reset {address:#010x}')
            return self.control
        if address in (self.FRAME_COUNTER_LOW, self.FRAME_COUNTER_HIGH):
            # Native 0x03C165D4 returns low | high<<16 and stores that word
            # in 0x0304BC08. The abstract count follows elapsed frames and
            # wraps at the native 0x297000 modulus. Physical frequency
            # remains UNKNOWN.
            frames = self.frame_events % FRAME_MODULUS
            return (frames >> (16 if address == self.FRAME_COUNTER_HIGH else 0)) & 0xFFFF
        if address == self.FRAME_CONFIG:
            if self.configuration is None:
                raise Trap(f'OT311 frame timer unknown configuration reset {address:#010x}')
            return self.configuration
        if address == self.FRAME_STATUS:
            value = 1 if self.frame_pending else 0x8000
            if self.frame_pending:
                self.frame_pending = False
                self._sync_irq()
                self._event('frame_status_consumed', value=value)
            return value
        if address == self.TIMER_STATUS:
            value = (8 * int(self.timer_pending)) | (4 * int(self.action_pending))
            pending = bool(value)
            value = value if pending else 0x8000
            if pending:
                self.timer_pending = False
                self.action_pending = False
                self._sync_irq()
                self._event('service_status_consumed', value=value)
            return value
        if address in (self.ACTION_COUNT_LOW, self.ACTION_COUNT_HIGH):
            if self.action_remaining is None:
                return 0x8000 if address == self.ACTION_COUNT_HIGH else 0
            return (self.action_remaining >> (
                16 if address == self.ACTION_COUNT_HIGH else 0)) & 0xFFFF
        if self.remaining is None:
            return 0x8000 if address == self.COUNT_HIGH else 0
        return (self.remaining >> (16 if address == self.COUNT_HIGH else 0)) & 0xFFFF

    def write(self, address, width, value):
        if width != 2 or address not in self.REGISTERS:
            raise Trap(f'OT311 frame timer unsupported write {address:#010x}/{width}')
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT311 frame timer value must fit a halfword')
        if address in (self.TIMER_STATUS, self.FRAME_STATUS,
                       self.FRAME_COUNTER_LOW, self.FRAME_COUNTER_HIGH):
            raise Trap(f'OT311 frame timer status write is not established: {address:#010x}')
        if address == self.CONTROL:
            # Native init writes 1. Handler 0x03C1607E RMWs bit 0.
            if value & ~0x3:
                raise Trap(f'OT311 frame timer unknown control {address:#010x}={value:#06x}')
            self.control = value
            self._event('frame_control', value=value, enabled=self.enabled)
            return
        if address == self.FRAME_CONFIG:
            if value not in (0, 0x60):
                raise Trap(f'OT311 frame timer unknown configuration {address:#010x}={value:#06x}')
            self.configuration = value
            self._event('frame_configuration', value=value, enabled=self.enabled)
            return
        if address == self.ACTION_COUNT_LOW:
            self.action_low_latch = value
            return
        if address == self.ACTION_COUNT_HIGH:
            if self.action_low_latch is None:
                raise Trap('OT311 action timer high write requires a preceding low halfword')
            if value & 0x8000:
                if value != 0x8000 or self.action_low_latch != 0:
                    raise Trap('OT311 action timer unsupported disabled countdown encoding')
                self.action_remaining = self.action_low_latch = None
                self.action_pending = False
                self._sync_irq()
                self._event('action_countdown_disabled')
                return
            if value & ~0x3:
                raise Trap(f'OT311 action timer unsupported countdown high bits {value:#06x}')
            self.action_remaining = ((value & 0x3) << 16) | self.action_low_latch
            self.action_low_latch = None
            self.action_arms += 1
            self.action_pending = False
            self._sync_irq()
            self._event('action_countdown_armed', remaining=self.action_remaining)
            return
        if address == self.COUNT_LOW:
            self.low_latch = value
            return
        if value & ~0x81FF:
            raise Trap(f'OT311 frame timer unsupported countdown high bits {value:#06x}')
        if value & 0x8000:
            if value != 0x8000 or self.low_latch != 0:
                raise Trap('OT311 frame timer unsupported disabled countdown encoding')
            self.remaining = self.low_latch = None
            self._event('countdown_disabled')
            return
        if self.low_latch is None:
            raise Trap('OT311 frame timer high write requires a preceding low halfword')
        self.remaining = ((value & 0x1FF) << 16) | self.low_latch
        self.low_latch = None
        self.arms += 1
        self._event('countdown_armed', remaining=self.remaining)

    def advance(self, frames=1):
        if type(frames) is not int or frames < 0:
            raise ValueError('OT311 frame timer advancement must be a nonnegative frame count')
        self.ticks += frames
        if not self.enabled or not frames:
            return
        self.frame_events = (self.frame_events + frames) % FRAME_MODULUS
        self.frame_pending = True
        if self.remaining is not None:
            if frames > self.remaining:
                self.remaining = None
                self.timer_pending = True
                self.expirations += 1
                self._event('countdown_expired', source=self.TIMER_SOURCE)
            else:
                self.remaining -= frames
        if self.action_remaining is not None:
            if frames > self.action_remaining:
                self.action_remaining = None
                self.action_pending = True
                self.action_expirations += 1
                self._event('action_countdown_expired', source=self.TIMER_SOURCE)
            else:
                self.action_remaining -= frames
        self._sync_irq()

    def snapshot(self):
        return dict(ticks=self.ticks, enabled=self.enabled, control=self.control,
                    configuration=self.configuration, remaining=self.remaining,
                    action_remaining=self.action_remaining,
                    frame_pending=self.frame_pending, timer_pending=self.timer_pending,
                    action_pending=self.action_pending, frame_events=self.frame_events,
                    expirations=self.expirations, action_expirations=self.action_expirations,
                    arms=self.arms, action_arms=self.action_arms,
                    limitation='abstract one-frame-per-quantum clock; physical frequency UNKNOWN')
