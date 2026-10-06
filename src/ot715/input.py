"""OT-715 active-low keypad matrix and host press/release boundary.

Registers, numeric/Back coordinates and joystick scan patterns are binary-confirmed.
Joystick contact topology is a local inference from the original scan masks.
IRQ2 causes remain latched until the original handler reads its status word.
The read-to-clear interpretation and electrical edge timing are inferences;
the status bits and handler paths are confirmed by original instructions.
"""
from phoneemu.errors import Trap

SENSE = 0x06000820
DRIVE = 0x06000824
EVENT_STATUS = 0x06004014
EVENT_PRESS = 2
EVENT_RELEASE = 1
EVENT_EMPTY = 0x8000
IRQ_SOURCE = 2
DRIVE_LINES = 5
SENSE_LINES = 7

# (drive line, sense line), decoded from the external firmware's table at
# canonical 0x03246f7e / execution alias 0x03c46f7e.
KEY_MATRIX = {
    "0": (1, 0), "1": (2, 3), "2": (1, 3), "3": (0, 3),
    "4": (2, 2), "5": (1, 2), "6": (0, 2), "7": (2, 1),
    "8": (1, 1), "9": (0, 1), "*": (2, 0), "#": (0, 0),
}

# The original scanner first detects drive 3, then selects drive 1 and
# requires three low sense bits. A single crosspoint cannot represent this
# joystick. These atomic contact sets reproduce those two observed phases;
# the electrical topology behind the pattern remains a STRONG INFERENCE.
# (decoded sense row, drive-1 low-bit mask, original logical code)
JOYSTICK_SCANS = {
    "left": (0, 0x13, 19), "up": (1, 0x16, 12),
    "right": (2, 0x1C, 20), "down": (3, 0x19, 13),
}
KEY_CONTACTS = {key: frozenset((position,)) for key, position in KEY_MATRIX.items()}
KEY_CONTACTS["select"] = frozenset(((1, 4),))
# Original matrix -> logical16 -> UI14; a physical press/release returns
# the native SMS submenu to its carousel. Text deletion remains unverified.
KEY_CONTACTS["back"] = frozenset(((2, 4),))
# STRONG INFERENCE: correspondence to the handset's combined phone-symbol
# key. This contact/logical15/UI12 path is binary-confirmed and distinct from
# logical24's configurable shortcut. Native firmware decides its action;
# this name provides no call, hangup, power or networking implementation.
KEY_CONTACTS["phone"] = frozenset(((0, 4),))
# CONFIRMED ordinary table contact/logical24/UI15; the original consumer
# chooses the user's short/long shortcut settings6260/6261. The manufacturer
# calls its configurable shortcut the Personal key; correspondence to the
# user's physical handset is unresolved. This is separate from startup power.
KEY_CONTACTS["personal"] = frozenset(((3, 4),))
KEY_CONTACTS.update({
    key: frozenset(((3, row),)) | frozenset((1, bit) for bit in range(5) if mask & (1 << bit))
    for key, (row, mask, code) in JOYSTICK_SCANS.items()
})
KEY_LOGICAL_CODES = {key: int(key) if key.isdigit() else {"*": 10, "#": 11}[key]
                     for key in KEY_MATRIX}
KEY_LOGICAL_CODES.update({key: code for key, (_, _, code) in JOYSTICK_SCANS.items()})
KEY_LOGICAL_CODES["select"] = 18
KEY_LOGICAL_CODES["back"] = 16
KEY_LOGICAL_CODES["phone"] = 15
KEY_LOGICAL_CODES["personal"] = 24


class Keypad:
    def __init__(self, trace=None, *, irq=None, context=None):
        self.trace = trace or (lambda *args, **kwargs: None)
        self.irq = irq or (lambda source, asserted: None)
        self.context = context or (lambda: {})
        self.drive = 0
        self.pressed = set()
        self.held_keys = set()
        self._manual_contacts = set()
        self.transitions = 0
        self.reads = 0
        self.writes = 0
        self.pending_events = 0
        self.status_reads = 0
        self._last_read = None
        self._repeat_count = 0

    @staticmethod
    def handles(address, width=1):
        return ((address == EVENT_STATUS and width == 2) or
                (width in (1, 2) and any(base <= address and address + width <= base + 2
                                        for base in (SENSE, DRIVE))))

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
        if address == EVENT_STATUS:
            value = self.pending_events or EVENT_EMPTY
            self.pending_events = 0
            self.status_reads += 1
            self.reads += 1
            # The installed original IRQ2 handler has one status read and no
            # other device acknowledgement. Consume only this device's cause;
            # matrix reads and controller pending reads remain nondestructive.
            self.irq(IRQ_SOURCE, False)
            self.trace("keypad", "event_status", address=address, width=width,
                       value=value, pending_events=0,
                       confidence="STRONG INFERENCE read-to-clear; TENTATIVE empty bit15",
                       **self.context())
            return value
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
        if not (width in (1, 2) and DRIVE <= address and address + width <= DRIVE + 2):
            raise Trap(f"Unsupported OT715 keypad write: {address:#010x}, width={width}")
        shift = (address - DRIVE) * 8
        mask = ((1 << (width * 8)) - 1) << shift
        self.drive = (self.drive & ~mask) | ((value << shift) & mask)
        self.writes += 1
        self._last_read = None
        self.trace("keypad", "drive", address=address, width=width, value=value,
                   drive=self.drive, sense=self.sense, **self.context())

    def set_key(self, key, pressed):
        if key not in KEY_CONTACTS:
            raise ValueError(f"OT715 key is not established: {key!r}; use an explicit matrix position")
        if type(pressed) is not bool:
            raise ValueError("Key state must be a boolean")
        if (key in self.held_keys) == pressed:
            return False
        if pressed:
            self.held_keys.add(key)
        else:
            self.held_keys.remove(key)
        return self._update_contacts(key=key, pressed=pressed)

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
        if (position in self._manual_contacts) == pressed:
            return False
        if pressed:
            self._manual_contacts.add(position)
        else:
            self._manual_contacts.remove(position)
        return self._update_contacts(key=key, pressed=pressed,
                                     drive_line=drive, sense_line=sense)

    def _update_contacts(self, **event):
        contacts = self._manual_contacts.copy()
        for key in self.held_keys:
            contacts.update(KEY_CONTACTS[key])
        if contacts == self.pressed:
            return False
        # Publish the whole joystick pattern before notifying the IRQ sink.
        # A released key must not remove contacts still held by another key.
        causes = ((EVENT_PRESS if contacts - self.pressed else 0) |
                  (EVENT_RELEASE if self.pressed - contacts else 0))
        self.pressed = contacts
        self.transitions += 1
        self._last_read = None
        self.pending_events |= causes
        self.trace("key", "matrix", contacts=sorted(contacts), source=IRQ_SOURCE, **event,
                   pending_events=self.pending_events, causes=causes,
                   irq_policy="STRONG INFERENCE latched cause consumed by status read",
                   **self.context())
        self.irq(IRQ_SOURCE, True)
        return True

    def release_all(self):
        self.held_keys.clear()
        self._manual_contacts.clear()
        return self._update_contacts(key=None, pressed=False)

    def snapshot(self):
        return dict(drive=self.drive, sense=self.sense, pressed=sorted(self.pressed),
                    held_keys=sorted(self.held_keys),
                    transitions=self.transitions, reads=self.reads, writes=self.writes,
                    pending_events=self.pending_events, status_reads=self.status_reads,
                    irq_source=IRQ_SOURCE,
                    irq_policy="STRONG INFERENCE latched cause consumed by status read")
