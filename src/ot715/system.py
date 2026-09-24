"""OT-715 reset cause and bounded retained board configuration words."""
from phoneemu.errors import Trap


class SystemControl:
    CLOCK_CONTROL = 0x06000000
    CLOCK_MODE = 0x06000004
    RESET_CAUSE = 0x06000818
    AUX_CONTROL = 0x06000008
    IO_CONTROL = 0x0600081C
    MISC_CONTROL = 0x06000810
    MISC_RMW_PC = 0x03C1FBFA
    MISC_RMW_SIGNATURES = (
        (0x03C1FBF8, bytes.fromhex('1548018a154a114001310182')),
        (0x03C1FC50, bytes.fromhex('00080006feff0000')),
    )

    def __init__(self, *, reset_cause=1, clock_control_reset=0, clock_mode_reset=None,
                 aux_control_reset=None, io_control_reset=None, misc_control_reset=None,
                 context=None, code_reader=None, trace=None):
        if type(reset_cause) is not int or not 0 <= reset_cause <= 0xFFFF:
            raise ValueError("reset_cause must be a 16-bit unsigned value")
        if type(clock_control_reset) is not int or not 0 <= clock_control_reset <= 0xFFFF:
            raise ValueError("clock_control_reset must be a 16-bit unsigned value")
        for name, value in (("clock_mode_reset", clock_mode_reset),
                            ("aux_control_reset", aux_control_reset),
                            ("io_control_reset", io_control_reset),
                            ("misc_control_reset", misc_control_reset)):
            if value is not None and (type(value) is not int or not 0 <= value <= 0xFFFF):
                raise ValueError(f"{name} must be None or a 16-bit unsigned value")
        # Only the explicit OT factory profile supplies tentative reset zero.
        # Without it, an unwritten read remains unknown; real writes establish
        # retained configuration without manufacturing completion/status bits.
        self.clock_mode = clock_mode_reset
        self.aux_control = aux_control_reset
        self.io_control = io_control_reset
        self.misc_control = misc_control_reset
        self.misc_written = False
        self.context, self.code_reader = context, code_reader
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
                or cls.CLOCK_MODE <= address < cls.CLOCK_MODE + 2
                or cls.RESET_CAUSE <= address < cls.RESET_CAUSE + 4
                or cls.AUX_CONTROL <= address < cls.AUX_CONTROL + 2
                or cls.IO_CONTROL <= address < cls.IO_CONTROL + 2
                or cls.MISC_CONTROL <= address < cls.MISC_CONTROL + 2)

    handles = contains

    def read(self, address, width):
        if self.MISC_CONTROL <= address < self.MISC_CONTROL + 2:
            if address != self.MISC_CONTROL or width != 2:
                raise Trap(f'OT715 misc control unsupported read {address:#010x}/{width}')
            if self.misc_control is None:
                raise Trap('OT715 misc control initial value is unknown')
            if not self.misc_written:
                context = self.context() if self.context else {}
                if (context.get('pc') != self.MISC_RMW_PC or context.get('state') != 'Thumb'
                        or self.code_reader is None or any(
                            self.code_reader(pc, len(expected)) != expected
                            for pc, expected in self.MISC_RMW_SIGNATURES)):
                    raise Trap('OT715 misc control provisional reset requires the original bit-zero RMW')
            if self.trace:
                self.trace('mmio', 'misc_control_read', address=address, width=width,
                           value=self.misc_control, established_by_write=self.misc_written,
                           confidence='TENTATIVE initial storage; no status or electrical effects')
            return self.misc_control
        configuration = {self.CLOCK_MODE: "clock_mode", self.AUX_CONTROL: "aux_control",
                         self.IO_CONTROL: "io_control"}
        if address in configuration and width == 2:
            name = configuration[address]
            value = getattr(self, name)
            if value is None:
                raise Trap(f"OT715 system unknown read {address:#010x}/{width}: {name} reset")
            if self.trace:
                self.trace("mmio", name, address=address, width=width, value=value,
                           confidence="TENTATIVE retained configuration; electrical meaning unknown")
            return value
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
        if self.MISC_CONTROL <= address < self.MISC_CONTROL + 2:
            if address != self.MISC_CONTROL or width != 2:
                raise Trap(f'OT715 misc control unsupported write {address:#010x}/{width}')
            if type(value) is not int or not 0 <= value <= 0xFFFF:
                raise Trap('OT715 misc control value must be a halfword')
            previous = self.misc_control
            self.misc_control, self.misc_written = value, True
            if self.trace:
                self.trace('mmio', 'misc_control_write', address=address, width=width,
                           value=value, previous=previous,
                           confidence='retained configuration; electrical effects UNKNOWN')
            return
        configuration = {self.CLOCK_MODE: "clock_mode", self.AUX_CONTROL: "aux_control",
                         self.IO_CONTROL: "io_control"}
        for base, name in configuration.items():
            if base <= address < base + 2:
                if address != base or width != 2:
                    raise Trap(f"OT715 {name} unsupported write {address:#010x}/{width}")
                if type(value) is not int or not 0 <= value <= 0xFFFF:
                    raise Trap(f"OT715 {name} value must be a halfword")
                previous = getattr(self, name)
                setattr(self, name, value)
                if self.trace:
                    self.trace("mmio", name + "_write", address=address, width=width,
                               value=value, previous=previous, confidence="TENTATIVE retained configuration")
                return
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
                    clock_mode=self.clock_mode,
                    aux_control=self.aux_control, io_control=self.io_control,
                    misc_control=self.misc_control, misc_written=self.misc_written,
                    clock_frequency="unknown", confidence="TENTATIVE")
