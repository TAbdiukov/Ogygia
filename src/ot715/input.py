"""OT-715 active-low keypad matrix and host press/release boundary.

Registers and numeric coordinates are binary-confirmed. IRQ polarity/edge
semantics remain tentative: physical transitions emit an IRQ2 pulse, leaving
pending/masking/acknowledgement entirely to the interrupt controller.
"""
from phoneemu.errors import Trap

SENSE = 0x06000820
DRIVE = 0x06000824
IRQ_SOURCE = 2
DRIVE_LINES = 5
SENSE_LINES = 7

# (drive line, sense line), decoded from the external firmware's table at
# canonical 0x03246f7e / execution alias 0x03c46f7e. Navigation is not guessed.
KEY_MATRIX = {
    "0": (1, 0), "1": (2, 3), "2": (1, 3), "3": (0, 3),
    "4": (2, 2), "5": (1, 2), "6": (0, 2), "7": (2, 1),
    "8": (1, 1), "9": (0, 1), "*": (2, 0), "#": (0, 0),
}


class Keypad:
    def __init__(self, trace=None, *, irq=None, context=None):
        self.trace = trace or (lambda *args, **kwargs: None)
        self.irq = irq or (lambda source, asserted: None)
        self.context = context or (lambda: {})
        self.drive = 0
        self.pressed = set()
        self.transitions = 0
        self.reads = 0
        self.writes = 0
        self._last_read = None
        self._repeat_count = 0

    @staticmethod
    def handles(address, width=1):
        return width in (1, 2) and any(base <= address and address + width <= base + 2
                                      for base in (SENSE, DRIVE))

    @property
    def sense(self):
        value = (1 << SENSE_LINES) - 1
        for drive, sense in self.pressed:
            if not (self.drive & (1 << drive)):
                value &= ~(1 << sense)
        return value

    def read(self, address, width):
        if not self.handles(address, width):
            raise Trap(f"Unsupported OT715 keypad read: {address:#010x}, width={width}")
        base = SENSE if address < DRIVE else DRIVE
        value = self.sense if base == SENSE else self.drive
        value = (value >> (8 * (address - base))) & ((1 << (width * 8)) - 1)
        self.reads += 1
        context = self.context()
        repeated = (context.get("pc"), address, width, value)
        self._repeat_count = self._repeat_count + 1 if self._last_read == repeated else 1
        self._last_read = repeated
        if self._repeat_count == 1 or self._repeat_count % 10000 == 0:
            self.trace("keypad", "read", address=address, width=width, value=value,
                       drive=self.drive, repeat_count=self._repeat_count, **context)
        return value

    def write(self, address, width, value):
        if not self.handles(address, width) or address < DRIVE:
            raise Trap(f"Unsupported OT715 keypad write: {address:#010x}, width={width}")
        shift = (address - DRIVE) * 8
        mask = ((1 << (width * 8)) - 1) << shift
        self.drive = (self.drive & ~mask) | ((value << shift) & mask)
        self.writes += 1
        self._last_read = None
        self.trace("keypad", "drive", address=address, width=width, value=value,
                   drive=self.drive, sense=self.sense, **self.context())

    def set_key(self, key, pressed):
        if key not in KEY_MATRIX:
            raise ValueError(f"OT715 key is not established: {key!r}; use an explicit matrix position")
        return self.set_matrix(*KEY_MATRIX[key], pressed, key=key)

    def press(self, key):
        return self.set_key(key, True)

    def release(self, key):
        return self.set_key(key, False)

    def set_matrix(self, drive, sense, pressed, *, key=None):
        if (type(drive) is not int or not 0 <= drive < DRIVE_LINES or
                type(sense) is not int or not 0 <= sense < SENSE_LINES):
            raise ValueError("OT715 matrix position must have drive 0..4 and sense 0..6")
        if type(pressed) is not bool:
            raise ValueError("Key state must be a boolean")
        position = (drive, sense)
        if (position in self.pressed) == pressed:
            return False
        if pressed:
            self.pressed.add(position)
        else:
            self.pressed.remove(position)
        self.transitions += 1
        self._last_read = None
        self.trace("key", "matrix", key=key, drive_line=drive, sense_line=sense,
                   pressed=pressed, source=IRQ_SOURCE,
                   irq_policy="TENTATIVE physical-transition pulse", **self.context())
        self.irq(IRQ_SOURCE, True)
        self.irq(IRQ_SOURCE, False)
        return True

    def release_all(self):
        for drive, sense in sorted(self.pressed):
            self.set_matrix(drive, sense, False)

    def snapshot(self):
        return dict(drive=self.drive, sense=self.sense, pressed=sorted(self.pressed),
                    transitions=self.transitions, reads=self.reads, writes=self.writes,
                    irq_source=IRQ_SOURCE, irq_policy="TENTATIVE physical-transition pulse")
