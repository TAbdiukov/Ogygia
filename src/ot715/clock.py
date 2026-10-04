"""Explicit OT-715 virtual-board CPU work per peripheral tick.

The native calibration compares the new measurement times six with its old
baseline (03C1C1E6..03C1C1F8): a sixfold rate change is a STRONG INFERENCE.
Selecting that rate with field value 0010 is a PROVISIONAL virtual-board
policy, not a recovered hardware frequency/encoding. Absolute Hz are UNKNOWN.
Only the OT compatibility machine should instantiate this component.
"""
from types import MappingProxyType

from phoneemu.errors import Trap


class VirtualClock:
    # STRONG INFERENCE from original counter>>15 and software-timer unit
    # conversions: 32768 counter counts per 650/3 frames, eight phases/frame.
    # Compare counters and CPU calibration remain in their existing domain.
    FREE_COUNTER_PER_PHASE = '6144/325'
    FRAME_HZ = '650/3'
    CPU_SELECTOR_MASK = 0x0070
    UNKNOWN_SOURCE_MODE = 0x8000
    SELECTOR_MULTIPLIERS = MappingProxyType({0x0000: 1, 0x0010: 6})

    @staticmethod
    def instruction_budget(quantum, clock_control):
        """Scale CPU work only; the caller advances peripherals once per slice.

        Other retained register fields do not select this CPU work ratio. In
        particular, this method makes no frequency claim for bits 0007/0700.
        Bit8000 is excluded because its effect on the CPU clock is unknown.
        Reads and calls do not advance time or substitute firmware results.
        """
        if type(quantum) is not int or quantum <= 0:
            raise ValueError('OT715 clock instruction quantum must be a positive integer')
        if type(clock_control) is not int or not 0 <= clock_control <= 0xFFFF:
            raise Trap('OT715 clock-control value must be a halfword')
        if clock_control & VirtualClock.UNKNOWN_SOURCE_MODE:
            raise Trap('OT715 virtual CPU clock source/mode bit8000 is unsupported')
        selector = clock_control & VirtualClock.CPU_SELECTOR_MASK
        multiplier = VirtualClock.SELECTOR_MULTIPLIERS.get(selector)
        if multiplier is None:
            raise Trap(f'OT715 virtual CPU clock selector {selector:#06x} is unsupported')
        return quantum * multiplier
