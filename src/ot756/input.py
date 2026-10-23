"""OT756 host keys, separate from native matrix scanning and event routing.

Codes follow the original OT756 matrix and native UI conversion. Physical
names remain inferred; alternate_phone is a context-dependent Call/End alias
whose physical location is unknown. No OT715 contacts/codes, guest messages
or IRQ policy are inherited. See the model's keypad evidence for confidence.
"""
from dataclasses import dataclass
from types import MappingProxyType

from phoneemu.controls import numpad_digit


KEY_LOGICAL_CODES = MappingProxyType({
    **{str(n): n for n in range(10)}, "*": 0x0A, "#": 0x0B,
    "up": 0x0C, "down": 0x0D, "left": 0x13, "right": 0x14,
    "select": 0x12, "back": 0x10, "accept": 0x18, "deny": 0x17,
    "left_soft": 0x15, "right_soft": 0x16, "camera": 0x0F,
    "alternate_phone": 0x19,
})


@dataclass(frozen=True)
class Binding:
    host_physical: str
    phone_key: str
    firmware_code: int


class OT756HostKeyMap:
    """Host transitions only; original firmware still owns key consumption."""

    def __init__(self, config=None):
        import pygame

        self.pg = pygame
        self.config = config if config is not None else {}
        self.numpad_arrangement = self.config.get("numpad_arrangement", "phone")
        # Validate even if a future layout has no digit bindings.
        numpad_digit(0, self.numpad_arrangement)
        self.logical_keys = dict(KEY_LOGICAL_CODES)
        self.bindings = []
        self.by_scancode = {}
        self._keys = {}
        self._keypad_scans = set()
        self.pressed = {}

        def add(key, scan, physical, phone, *, keypad=False):
            binding = Binding(physical, phone, self.logical_keys[phone])
            self.bindings.append(binding)
            self._keys[key] = binding
            self.by_scancode[scan] = binding
            if keypad:
                self._keypad_scans.add(scan)
        for n in range(10):
            add(getattr(pygame, f"K_{n}"), getattr(pygame, f"KSCAN_{n}"),
                f"Digit{n}", str(n))
            add(getattr(pygame, f"K_KP{n}"), getattr(pygame, f"KSCAN_KP{n}"),
                f"Numpad{n}", str(numpad_digit(n, self.numpad_arrangement)), keypad=True)
        for key, scan, physical, phone in (
            ("UP", "UP", "ArrowUp", "up"),
            ("DOWN", "DOWN", "ArrowDown", "down"),
            ("LEFT", "LEFT", "ArrowLeft", "left"),
            ("RIGHT", "RIGHT", "ArrowRight", "right"),
            ("RETURN", "RETURN", "Enter", "select"),
            ("ESCAPE", "ESCAPE", "Escape", "back"),
            ("BACKSPACE", "BACKSPACE", "Backspace", "back"),
            ("F5", "F5", "F5", "left_soft"),
            ("F6", "F6", "F6", "right_soft"),
            ("F7", "F7", "F7", "camera"),
            ("F8", "F8", "F8", "alternate_phone"),
            ("F10", "F10", "F10", "accept"),
            ("F11", "F11", "F11", "deny"),
        ):
            add(getattr(pygame, "K_" + key), getattr(pygame, "KSCAN_" + scan),
                physical, phone)
        add(pygame.K_c, pygame.KSCAN_C, "C", "back")
        for key, physical, phone in (
            ("KP_ENTER", "NumpadEnter", "select"),
            ("KP_MULTIPLY", "NumpadMultiply", "*"),
            ("KP_PERIOD", "NumpadDecimal", "#"),
        ):
            add(getattr(pygame, "K_" + key), getattr(pygame, "KSCAN_" + key),
                physical, phone, keypad=True)

    @staticmethod
    def _identity(event):
        scan = getattr(event, "scancode", None)
        if type(scan) is int and scan > 0:
            return "scan", scan
        key = getattr(event, "key", None)
        return ("key", key) if type(key) is int else None

    def _binding(self, event):
        scan = getattr(event, "scancode", None)
        key = getattr(event, "key", None)
        binding = self.by_scancode.get(scan) or self._keys.get(key)
        if scan in self._keypad_scans or binding is not None and binding.host_physical.startswith("Numpad"):
            return binding  # Physical keypad wins even with Num Lock off.
        symbol = getattr(event, "unicode", "")
        if self.config.get("allow_any", False) and (
                symbol and symbol.isprintable()
                or binding is not None and (binding.host_physical.startswith("Digit")
                                           or binding.host_physical == "C")):
            return None  # SDL TEXTINPUT owns printable main-keyboard input.
        if symbol in ("*", "#"):
            physical = binding.host_physical if binding is not None else (
                f"Scancode:{scan}" if type(scan) is int and scan > 0 else f"Key:{key}")
            return Binding(physical, symbol, self.logical_keys[symbol])
        return binding

    def is_bound(self, event):
        identity = self._identity(event)
        return identity in self.pressed or self._binding(event) is not None

    def transition_event(self, event):
        if event.type not in (self.pg.KEYDOWN, self.pg.KEYUP):
            return None
        identity = self._identity(event)
        if identity is None:
            return None
        if event.type == self.pg.KEYDOWN:
            if identity in self.pressed or getattr(event, "repeat", False):
                return None
            binding = self._binding(event)
            if binding is None:
                return None
            self.pressed[identity] = binding
            action = 1
        else:
            # Release the delivered binding, even if Unicode/layout/config
            # changed while held. A release never resolves a new phone key.
            binding = self.pressed.pop(identity, None)
            if binding is None:
                return None
            action = 0
        return binding.firmware_code, action, binding.host_physical

    def release_all(self):
        events = [(binding.firmware_code, 0, binding.host_physical)
                  for binding in self.pressed.values()]
        self.pressed.clear()
        return events
