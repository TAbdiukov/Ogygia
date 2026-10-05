"""Deterministic OT-715 free-running time and three compare-timer devices.

``advance`` takes abstract peripheral ticks, not ARM cycles. Reads never advance
time: the real firmware explicitly requires matching consecutive counter reads.
Clock division and electrical acknowledgement details remain provisional.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction

from phoneemu.errors import Trap


@dataclass
class TimerChannel:
    control: int = 0
    status: int = 0
    reload: int = 0xFFFF
    counter: int = 0
    compare: list[int] = field(default_factory=lambda: [0, 0])


class Timers:
    BASES = (0x06009000, 0x06009100, 0x06009200)
    SOURCES = (21, 22, 23)
    TIMEBASE = 0x0600D000
    COUNTER_MASK = (1 << 48) - 1

    def __init__(self, irq=None, trace=None, *, free_counter_ratio=1,
                 timer0_board_clock=False):
        if type(timer0_board_clock) is not bool:
            raise ValueError('OT715 timer0 board clock selection must be boolean')
        if type(free_counter_ratio) not in (int, str):
            raise ValueError('OT715 free-counter ratio must be a positive integer or rational string')
        try:
            ratio = Fraction(free_counter_ratio)
        except (ValueError, ZeroDivisionError) as error:
            raise ValueError('OT715 free-counter ratio must be positive') from error
        if not 0 < ratio <= 65536:
            raise ValueError('OT715 free-counter ratio must be positive and <= 65536')
        self.free_counter_numerator, self.free_counter_denominator = ratio.numerator, ratio.denominator
        self.free_counter_remainder = 0
        self.irq = irq
        self.trace = trace
        # Optional compatibility timing domain, not an established prescaler.
        # Timer1's native CPU calibration remains on CPU-work time; timer0's
        # SIM continuation/timeout can instead follow independent board time.
        self.timer0_board_clock = timer0_board_clock
        self.ticks = 0
        self.compare_ticks = 0
        self.counter = 0
        self.channels = [TimerChannel() for _ in self.BASES]
        self.time_registers = {offset: 0 for offset in (0x0C, 0x10, 0x14, 0x18, 0x1C)}
        self.shadow: dict[int, int] = {}

    @classmethod
    def contains(cls, address: int) -> bool:
        return (cls.TIMEBASE <= address < cls.TIMEBASE + 0x20
                or any(base <= address < base + 0x18 for base in cls.BASES))

    handles = contains

    @staticmethod
    def _access(address: int, width: int) -> tuple[int, int]:
        if width not in (1, 2, 4) or address % width:
            raise Trap(f"OT715 timer unsupported access {address:#010x}/{width}")
        return address & ~3, (address & 3) * 8

    def _event(self, event: str, **fields):
        if self.trace:
            self.trace("timer", event, ticks=self.ticks, **fields)

    def _channel(self, address: int):
        for index, base in enumerate(self.BASES):
            if base <= address < base + 0x18:
                return index, self.channels[index], address - base
        return None

    def _sync_irq(self, index: int):
        if self.irq:
            self.irq.set_line(self.SOURCES[index], bool(self.channels[index].status & 6))

    def read(self, address: int, width: int) -> int:
        aligned, shift = self._access(address, width)
        offset = aligned - self.TIMEBASE
        if offset in (0, 4, 8):
            value = (self.counter >> (16 * (offset // 4))) & 0xFFFF
        elif offset in self.time_registers:
            value = self.time_registers[offset]
        elif (found := self._channel(aligned)) is not None:
            _, channel, offset = found
            value = {0: channel.control, 4: channel.status, 8: channel.reload,
                     0xC: channel.counter, 0x10: channel.compare[0],
                     0x14: channel.compare[1]}[offset]
        elif aligned in self.shadow:
            value = self.shadow[aligned]
        else:
            raise Trap(f"OT715 timer unknown read {address:#010x}/{width}")
        return (value >> shift) & ((1 << (width * 8)) - 1)

    def write(self, address: int, width: int, value: int):
        aligned, shift = self._access(address, width)
        offset = aligned - self.TIMEBASE
        if offset in (0, 4, 8):
            raise Trap(f"OT715 timebase counter is read-only: {address:#010x}")
        mask = ((1 << (width * 8)) - 1) << shift
        data = (value << shift) & mask & 0xFFFF
        if offset in self.time_registers:
            old = self.time_registers[offset]
            self.time_registers[offset] = ((old & ~mask) | data) & 0xFFFF
            self._event("timebase_write", address=address, width=width, value=value)
            return
        if (found := self._channel(aligned)) is None:
            raise Trap(f"OT715 timer unknown write {address:#010x}/{width}")
        index, channel, offset = found
        old = self.read(aligned, 2)
        merged = ((old & ~mask) | data) & 0xFFFF
        if offset == 0:
            channel.control = merged
            # Handler acknowledgement is by disabling/rearming that comparator.
            # This is local provisional behavior, not an invented W1C register.
            if not merged & 0x0800:
                channel.status &= ~2
            if not merged & 0x4000:
                channel.status &= ~4
        elif offset == 4:
            raise Trap(f"OT715 timer status write is not established: {address:#010x}")
        elif offset == 8:
            channel.reload = merged
        elif offset == 0xC:
            raise Trap(f"OT715 timer counter write is not established: {address:#010x}")
        else:
            compare = (offset - 0x10) // 4
            channel.compare[compare] = merged
            channel.status &= ~(2 << compare)
        self._sync_irq(index)
        self._event("register_write", timer=index, address=address, width=width, value=value)

    def advance(self, ticks: int, *, compare_ticks=None):
        if not isinstance(ticks, int) or ticks < 0:
            raise ValueError("timer advance must be a nonnegative integer")
        compare_ticks = ticks if compare_ticks is None else compare_ticks
        if type(compare_ticks) is not int or compare_ticks < 0:
            raise ValueError('compare timer advance must be a nonnegative integer')
        self.ticks += ticks
        self.compare_ticks += compare_ticks
        counts, self.free_counter_remainder = divmod(
            ticks * self.free_counter_numerator + self.free_counter_remainder,
            self.free_counter_denominator)
        self.counter = (self.counter + counts) & self.COUNTER_MASK
        for index, channel in enumerate(self.channels):
            channel_ticks = ticks if index == 0 and self.timer0_board_clock else compare_ticks
            if not channel_ticks:
                continue
            if not channel.control & 0x80:
                continue
            # Counter counts down. Compare targets are explicitly programmed as
            # current-delta by the original timer drivers. Prescaler is unknown.
            period = channel.reload + 1
            old = channel.counter % period
            channel.counter = (old - channel_ticks) % period
            for compare, enable in enumerate((0x0800, 0x4000)):
                if not channel.control & enable or channel.compare[compare] >= period:
                    continue
                distance = (old - channel.compare[compare]) % period
                if distance == 0:
                    distance = period
                bit = 2 << compare
                if distance <= channel_ticks and not channel.status & bit:
                    channel.status |= bit
                    self._event("compare_match", timer=index, compare=compare,
                                source=self.SOURCES[index], value=channel.compare[compare])
            self._sync_irq(index)

    def timer0_deadline(self):
        """Board-phase distance to its next new enabled comparator cause.

        A latched cause must not freeze independent devices while firmware
        masks or services that IRQ. Its normal status/disable acknowledgement
        still controls rearming. Equal counter/target means the next wrap,
        consistently with advance(); reads never consume time.
        """
        if not self.timer0_board_clock:
            return None
        channel = self.channels[0]
        if not channel.control & 0x80:
            return None
        period = channel.reload + 1
        distances = [((channel.counter - channel.compare[index]) % period or period)
                     for index, enable in enumerate((0x0800, 0x4000))
                     if channel.control & enable and not channel.status & (2 << index)
                     and channel.compare[index] < period]
        return min(distances, default=None)

    def snapshot(self) -> dict:
        return dict(ticks=self.ticks, compare_ticks=self.compare_ticks, counter=self.counter,
                    timer0_board_clock=self.timer0_board_clock,
                    timer0_clock_domain='board' if self.timer0_board_clock else 'cpu_work',
                    timer0_clock_ticks=self.ticks if self.timer0_board_clock else self.compare_ticks,
                    free_counter_ratio=f'{self.free_counter_numerator}/{self.free_counter_denominator}',
                    free_counter_remainder=self.free_counter_remainder,
                    channels=[dict(control=c.control, status=c.status, reload=c.reload,
                                   counter=c.counter, compare=c.compare[:]) for c in self.channels])


OT715Timers = Timers
