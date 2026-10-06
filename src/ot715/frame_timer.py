"""Offline frame IRQ, 18-bit action timer and 25-bit software timer.

This is an explicit OT-715 compatibility device, not a physical GSM clock.
Native IRQ dispatch, countdown programming, task wakeup and callbacks execute
unchanged. See docs/devices/alcatel-ot715/ot715-frame-timer.md for the observed register consumers.
"""
from phoneemu.errors import Trap


class FrameTimer:
    CONTROL = 0x06004008
    TIMER_STATUS = 0x0600400C
    FRAME_STATUS = 0x06004010
    FRAME_CONFIG = 0x06006010
    ACTION_COUNT_LOW = 0x06006014
    ACTION_COUNT_HIGH = 0x06006018
    COUNT_LOW = 0x0600601C
    COUNT_HIGH = 0x06006020
    REGISTERS = (CONTROL, TIMER_STATUS, FRAME_STATUS, FRAME_CONFIG,
                 ACTION_COUNT_LOW, ACTION_COUNT_HIGH, COUNT_LOW, COUNT_HIGH)
    MMIO_RANGES = tuple((address, address + 2) for address in REGISTERS)
    FRAME_SOURCE, TIMER_SOURCE = 1, 0
    COUNT_MASK = 0x1FFFFFF
    ACTION_COUNT_MASK = 0x3FFFF
    SERVICE_READ = 0x63F8
    SERVICE_DRAIN = 0x640C
    SERVICE_SIGNATURES = (
        (0x63F2, bytes.fromhex(
            'b0b5224c203ca089264d288028f023fd2888c00b01d1fff7f7fea0890004fcd5b0bd')),
        (0x6480, bytes.fromhex('20400006')),
        (0x6494, bytes.fromhex('06090803')),
    )

    def __init__(self, irq=None, trace=None, context=None, *, offline=False, frame_ticks=8,
                 clock=None, code_reader=None):
        if type(offline) is not bool:
            raise ValueError('OT715 frame timer offline selection must be boolean')
        if type(frame_ticks) is not int or frame_ticks <= 0:
            raise ValueError('OT715 frame timer period must be a positive integer')
        self.irq, self.trace, self.context = irq, trace, context
        self.code_reader = code_reader
        self.offline, self._frame_ticks, self.clock = offline, frame_ticks, clock
        self.ticks = 0
        self.control = self.configuration = None
        self.low_latch = None
        self.remaining = None
        self.action_low_latch = self.action_remaining = None
        self.action_pending = False
        self.action_arms = self.action_expirations = 0
        self.frame_pending = self.timer_pending = False
        self.command_service = self.command_pending = False
        self.command_ready = None  # Derived host wiring; never saved as guest data.
        self.response_pending = False
        self.service_snapshot_open = False
        self.command_events = 0
        self.frame_events = self.expirations = self.arms = 0

    @classmethod
    def contains(cls, address):
        return any(start <= address < end for start, end in cls.MMIO_RANGES)

    handles = contains

    @property
    def frame_ticks(self):
        # Share the explicitly provisional DSP phase ratio when machine-wired.
        # The standalone period is convenient for deterministic device tests.
        return 8 * self.clock.phase_ticks if self.clock is not None else self._frame_ticks

    @property
    def enabled(self):
        # Native low 6414 installs the handlers before these two writes.
        # 4008.bit0 is subsequently cleared when publishing a command-ring
        # entry (5AC8), and set when its flags become empty (62E8): it cannot
        # gate the frame clock needed to process that very entry. Its precise
        # meaning remains unknown. Only initialized, observed configurations
        # activate this compatibility clock; no electrical enable is claimed.
        return self.offline and self.control is not None and self.configuration == 0x60

    def _check(self, address, width):
        if address not in self.REGISTERS or width != 2:
            raise Trap(f'OT715 frame timer unsupported register/width {address:#010x}/{width}')

    def _offline(self):
        if not self.offline:
            raise Trap('OT715 frame timer response requires explicit offline profile')

    def _event(self, event, **fields):
        if self.trace:
            context = dict(self.context()) if self.context else {}
            self.trace('timer', event, **(context | dict(ticks=self.ticks) | fields))

    def _sync_irq(self):
        if self.irq:
            self.irq.set_line(self.FRAME_SOURCE, self.frame_pending)
            self.irq.set_line(self.TIMER_SOURCE,
                              self.timer_pending or self.command_eligible or self.response_pending
                              or self.action_pending)

    @property
    def command_eligible(self):
        # Native status.bit0 admits TX work without a per-word busy poll.
        # Preserve its unread cause while the wired mailbox owns TX/RX;
        # unrelated countdown/action/frame/response causes stay eligible.
        return (self.command_pending
                and (self.command_ready is None or self.command_ready()))

    def bind_command_ready(self, callback):
        if callback is not None and not callable(callback):
            raise ValueError('OT715 command readiness must be a callable or None')
        self.command_ready = callback
        self.refresh_command_ready()

    def refresh_command_ready(self):
        """Recompute only IRQ eligibility after real mailbox ownership changes."""
        self._sync_irq()

    def raise_response(self):
        """Called only when a modeled mailbox transaction has a real reply."""
        self._offline()
        self.response_pending = True
        self._sync_irq()
        self._event('mailbox_response_pending', source=self.TIMER_SOURCE)

    def _native_service_read(self):
        # Original63F8 caches and dispatches one snapshot. Its640C tail only
        # drains that snapshot; it cannot dispatch a cause arriving during the
        # worker. Preserve such fresh causes for the next native entry instead
        # of losing a sole software-timer wakeup. This acknowledgement boundary
        # is a STRONG runtime inference, not a recovered chip FIFO protocol.
        # Unwired component/debugger reads retain ordinary consume-on-read.
        if self.context is None or self.code_reader is None:
            return None
        context = self.context()
        pc = context.get('pc')
        if pc not in (self.SERVICE_READ, self.SERVICE_DRAIN):
            return None
        if (context.get('state') != 'Thumb' or context.get('mode') != 0x13
                or any(self.code_reader(address, len(expected)) != expected
                       for address, expected in self.SERVICE_SIGNATURES)):
            raise Trap('OT715 service snapshot requires the original Thumb source-zero handler')
        if pc == self.SERVICE_READ:
            if self.service_snapshot_open:
                raise Trap('OT715 source-zero snapshot reentry before native drain')
            self.service_snapshot_open = True
            return 'initial'
        if not self.service_snapshot_open:
            raise Trap('OT715 source-zero drain requires an initial native snapshot')
        self.service_snapshot_open = False
        return 'drain'

    def read(self, address, width):
        self._check(address, width)
        if address in (self.CONTROL, self.FRAME_CONFIG):
            value = self.control if address == self.CONTROL else self.configuration
            if value is None:
                raise Trap(f'OT715 frame timer unknown configuration reset {address:#010x}')
            return value
        self._offline()
        if address in (self.FRAME_STATUS, self.TIMER_STATUS):
            # Both original handlers consume the first value, then read until
            # bit15 says empty. Source0 combines independent command/countdown
            # causes; neither may overwrite the other before consumption.
            frame = address == self.FRAME_STATUS
            if not frame and self._native_service_read() == 'drain':
                deferred = ((8 * int(self.timer_pending)) | int(self.command_eligible)
                            | (2 * int(self.response_pending)) | (4 * int(self.action_pending)))
                if deferred:
                    self._event('service_status_deferred', value=deferred,
                                confidence='STRONG runtime inference native snapshot/drain boundary')
                return 0x8000
            command = self.command_eligible
            value = (int(self.frame_pending) if frame else
                     (8 * int(self.timer_pending)) | int(command) |
                     (2 * int(self.response_pending)) | (4 * int(self.action_pending)))
            pending = bool(value)
            value = value if pending else 0x8000
            if frame:
                self.frame_pending = False
            else:
                self.timer_pending = False
                if command:
                    self.command_pending = False
                self.response_pending = False
                self.action_pending = False
            self._sync_irq()
            if pending:
                self._event('frame_status_consumed' if frame else 'service_status_consumed',
                            value=value)
            return value
        if address in (self.ACTION_COUNT_LOW, self.ACTION_COUNT_HIGH):
            if self.action_remaining is None:
                return 0x8000 if address == self.ACTION_COUNT_HIGH else 0
            return (self.action_remaining >> (16 if address == self.ACTION_COUNT_HIGH else 0)) & 0xFFFF
        if self.remaining is None:
            return 0x8000 if address == self.COUNT_HIGH else 0
        return (self.remaining >> (16 if address == self.COUNT_HIGH else 0)) & 0xFFFF

    def write(self, address, width, value):
        self._check(address, width)
        if type(value) is not int or not 0 <= value <= 0xFFFF:
            raise Trap('OT715 frame timer value must fit a halfword')
        if address in (self.CONTROL, self.FRAME_CONFIG):
            # Native 03C0B298 schedules a real no-op timer callback, writes3
            # here, then enters its power-idle handshake. Retain that observed
            # configuration. The original command publisher preserves bit1
            # when clearing bit0, so 3 -> 2 and completion 2 -> 3 are also
            # established RMW values; bit1's physical effects remain unknown.
            allowed = (0, 1, 2, 3) if address == self.CONTROL else (0, 0x60)
            if value not in allowed:
                raise Trap(f'OT715 frame timer unknown configuration {address:#010x}={value:#06x}')
            if address == self.CONTROL:
                previous = self.control
                self.control = value
                if value & 1:
                    self.command_service = False
                elif previous is not None and previous & 1:
                    # Native5AC8 clears bit0 when publishing queued work.
                    # Native62E8 sets it after software flags become empty.
                    # A cold, uninitialized zero is not a transaction request.
                    self.command_service = True
                    self._event('command_service_requested',
                                confidence='native publication; next-frame timing TENTATIVE')
            else:
                self.configuration = value
            self._event('frame_configuration', address=address, value=value, enabled=self.enabled)
            return
        if address in (self.FRAME_STATUS, self.TIMER_STATUS):
            raise Trap(f'OT715 frame timer status write is not established: {address:#010x}')
        self._offline()
        if address in (self.ACTION_COUNT_LOW, self.ACTION_COUNT_HIGH):
            # Original copied 877A/C commits low then high; 8808..881C reads
            # a stable pair and keeps only high bits1:0 (18-bit countdown).
            # The event scheduler subtracts one before the observed write2
            # for its frame+3 request. Its expiry has a distinct bit2 cause.
            if address == self.ACTION_COUNT_LOW:
                self.action_low_latch = value
                return
            if value & ~0x8003:
                raise Trap(f'OT715 action timer unsupported countdown high bits {value:#06x}')
            if value & 0x8000:
                if value != 0x8000 or self.action_low_latch != 0:
                    raise Trap('OT715 action timer unsupported disabled countdown encoding')
                self.action_remaining = self.action_low_latch = None
                # Native8716 can remove the last action while a frame IRQ
                # precedes an unread bit2 expiry. Leaving that expiry latched
                # makes original8622 reject the now-empty queue (10002003).
                # STRONG runtime inference: this exact no-head disable cancels
                # only the unread action cause; delivered status and other
                # service causes are independent. Electrical semantics unknown.
                cancelled_expiry, self.action_pending = self.action_pending, False
                self._sync_irq()
                self._event('action_countdown_disabled', cancelled_expiry=cancelled_expiry)
                return
            if self.action_low_latch is None:
                raise Trap('OT715 action timer high write requires a preceding low halfword')
            self.action_remaining = (value << 16) | self.action_low_latch
            self.action_low_latch = None
            self.action_arms += 1
            # Original8716 commits the current queue head and clears its dirty
            # flags. If an older, cancelled head's unread expiry survives this
            # commit, original8622 treats it as this new head's expiry, forces
            # its remaining delay to zero and dispatches it prematurely. Cold
            # boot traces prove action0 running two frames before its target,
            # losing the native action1/6 sound restart. Like the exact disable
            # above, reprogramming replaces only the unread action cause;
            # a status already returned to the native handler is unaffected.
            # STRONG runtime inference; electrical acknowledgement is unknown.
            cancelled_expiry, self.action_pending = self.action_pending, False
            self._sync_irq()
            self._event('action_countdown_armed', remaining=self.action_remaining,
                        frames=self.action_remaining + 1,
                        cancelled_expiry=cancelled_expiry,
                        confidence='CONFIRMED native fields; abstract frame latency TENTATIVE')
            return
        if address == self.COUNT_LOW:
            self.low_latch = value
            return
        if value & ~0x81FF:
            raise Trap(f'OT715 frame timer unsupported countdown high bits {value:#06x}')
        if value & 0x8000:
            # Original no-head branch writes low=0, high=8000. Other disabled
            # encodings have not been established.
            if value != 0x8000 or self.low_latch != 0:
                raise Trap('OT715 frame timer unsupported disabled countdown encoding')
            self.remaining = None
            self.low_latch = None
            self._event('countdown_disabled')
            return
        if self.low_latch is None:
            raise Trap('OT715 frame timer high write requires a preceding low halfword')
        self.remaining = ((value & 0x1FF) << 16) | self.low_latch
        self.low_latch = None
        self.arms += 1
        # An unread earlier expiry stays pending. Reprogramming the counter is
        # not an inferred acknowledgement of its separate status register.
        self._event('countdown_armed', remaining=self.remaining, frames=self.remaining + 1)

    def advance(self, ticks):
        if type(ticks) is not int or ticks < 0:
            raise ValueError('OT715 frame timer advancement must be nonnegative integer ticks')
        old = self.ticks
        self.ticks += ticks
        if not self.enabled:
            return
        frames = self.ticks // self.frame_ticks - old // self.frame_ticks
        if not frames:
            return
        self.frame_events += frames
        newly_pending = not self.frame_pending
        self.frame_pending = True
        if self.command_service:
            self.command_events += frames
            newly_command_pending = not self.command_pending
            self.command_pending = True
            if newly_command_pending:
                self._event('command_service_pending', source=self.TIMER_SOURCE,
                            confidence='STRONG INFERENCE native publication/status bit0')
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
                self._event('action_countdown_expired', source=self.TIMER_SOURCE,
                            status_bit=4)
            else:
                self.action_remaining -= frames
        self._sync_irq()
        if newly_pending:
            self._event('frame_pending', source=self.FRAME_SOURCE,
                        confidence='offline abstract frame period; physical frequency UNKNOWN')

    def snapshot(self):
        return dict(offline=self.offline, ticks=self.ticks, frame_ticks=self.frame_ticks,
                    enabled=self.enabled, control=self.control, configuration=self.configuration,
                    low_latch=self.low_latch, remaining=self.remaining,
                    action_low_latch=self.action_low_latch,
                    action_remaining=self.action_remaining,
                    action_pending=self.action_pending,
                    action_arms=self.action_arms, action_expirations=self.action_expirations,
                    frame_pending=self.frame_pending, timer_pending=self.timer_pending,
                    command_service=self.command_service, command_pending=self.command_pending,
                    command_eligible=self.command_eligible,
                    response_pending=self.response_pending,
                    service_snapshot_open=self.service_snapshot_open,
                    command_events=self.command_events,
                    frame_events=self.frame_events, expirations=self.expirations, arms=self.arms,
                    limitation='abstract frame clock, coalesced pending causes; other status bits UNKNOWN')
