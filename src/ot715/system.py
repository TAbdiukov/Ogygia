"""Explicit OT-715 reset cause and provisional clock-control storage."""
from phoneemu.errors import Trap


class SystemControl:
    CLOCK_CONTROL = 0x06000000
    RESET_CAUSE = 0x06000818

    def __init__(self, *, reset_cause=1, clock_control_reset=0, trace=None):
        if type(reset_cause) is not int or not 0 <= reset_cause <= 0xFFFF:
            raise ValueError("reset_cause must be a 16-bit unsigned value")
        if type(clock_control_reset) is not int or not 0 <= clock_control_reset <= 0xFFFF:
            raise ValueError("clock_control_reset must be a 16-bit unsigned value")
        # STRONG INFERENCE: bit 0 invalidates retained boot state. Choosing bit
        # 0 for cold power-on is TENTATIVE and deliberately configurable.
        self.reset_cause = reset_cause
        # STRONG INFERENCE: clock-selection/control register. Reset zero is a
        # TENTATIVE board choice; no PLL status or frequency ratio is invented.
        self.clock_control = clock_control_reset
        self.trace = trace

    @classmethod
    def contains(cls, address):
        return (cls.CLOCK_CONTROL <= address < cls.CLOCK_CONTROL + 2
                or cls.RESET_CAUSE <= address < cls.RESET_CAUSE + 4)

    handles = contains

    def read(self, address, width):
        if address == self.CLOCK_CONTROL and width == 2:
            if self.trace:
                self.trace("mmio", "clock_control", address=address, width=width,
                           value=self.clock_control, confidence="TENTATIVE")
            return self.clock_control
        if (width not in (1, 2, 4) or address % width
                or not self.RESET_CAUSE <= address < self.RESET_CAUSE + 4
                or address + width > self.RESET_CAUSE + 4):
            raise Trap(f"OT715 system unknown read {address:#010x}/{width}")
        value = (self.reset_cause >> (8 * (address - self.RESET_CAUSE))) & ((1 << (8 * width)) - 1)
        if self.trace:
            self.trace("mmio", "reset_cause", address=address, width=width, value=value,
                       confidence="TENTATIVE", policy="cold reset invalidates retained boot state")
        return value

    def write(self, address, width, value):
        if address == self.CLOCK_CONTROL and width == 2:
            if type(value) is not int or not 0 <= value <= 0xFFFF:
                raise Trap("OT715 clock-control value must be a halfword")
            previous = self.clock_control
            self.clock_control = value
            if self.trace:
                self.trace("mmio", "clock_control_write", address=address,
                           width=width, value=value, previous=previous,
                           confidence="TENTATIVE")
            return
        if self.CLOCK_CONTROL <= address < self.CLOCK_CONTROL + 4:
            raise Trap(f"OT715 clock-control unsupported write {address:#010x}/{width}")
        raise Trap(f"OT715 reset-cause write is not established: {address:#010x}/{width}")

    def snapshot(self):
        return dict(reset_cause=self.reset_cause, clock_control=self.clock_control,
                    clock_frequency="unknown", confidence="TENTATIVE")
