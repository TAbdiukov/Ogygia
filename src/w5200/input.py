"""Firmware logical key events and host physical controls.

Codes are CONFIRMED by the handoff or runtime evidence except the two
accessory opposites marked below. Host adjacency and the virtual keypad arrangement are emulator UI policy.
No binding uses event.key, text, Unicode, NumLock, or a keyboard layout symbol.
"""
from dataclasses import dataclass, replace
import struct
from phoneemu.controls import numpad_digit, numpad_volume

LOGICAL_KEYS = {
    "EndPower": 0, "VolumeUp": 5, "Digit1": 6, "Digit4": 7,
    "Digit7": 8, "Star": 9, "VolumeDown": 10, "Digit2": 11,
    "Digit5": 12, "Digit8": 13, "Digit0": 14, "Back": 15,
    "Digit3": 16, "Digit6": 17, "Digit9": 18, "Hash": 19,
    "Soft2": 21, "SendCall": 22, "Soft1": 23, "Confirm": 24, "Up": 26,
    "Right": 27, "Left": 28, "Down": 29,
    "HookOff": 250, "HookOn": 251, "FlipOpen": 252, "FlipClosed": 253,
}
# STRONG INFERENCE: HookOff and FlipOpen are opposite accessory states.
# CONFIRMED at runtime: Soft2/raw 21 produces semantic 0x218F and opens Names.
# Back/raw 15 is Clear/C; at idle it invokes the separate Voice Memo shortcut.
LABELS = {**{f"Digit{i}": str(i) for i in range(10)},
    "EndPower": "End/Power", "VolumeUp": "Volume +", "VolumeDown": "Volume -",
    "Star": "*", "Hash": "#", "SendCall": "Call",
    "Soft1": "Left softkey", "Soft2": "Right softkey",
    "Confirm": "OK", "Up": "Up", "Down": "Down", "Left": "Left", "Right": "Right",
    "Back": "Clear/C", "HookOff": "Hook off", "HookOn": "Hook on",
    "FlipOpen": "Flip open", "FlipClosed": "Flip closed"}
# Row placement is ergonomic UI policy, not historical handset coordinates.
VIRTUAL_ROWS = [
    ["Soft1", "Up", "Soft2"], ["Left", "Confirm", "Right"], [None, "Down", None],
    ["SendCall", "Back", "EndPower"],
    ["Digit1", "Digit2", "Digit3"], ["Digit4", "Digit5", "Digit6"],
    ["Digit7", "Digit8", "Digit9"], ["Star", "Digit0", "Hash"],
    ["VolumeUp", "VolumeDown"], ["HookOn", "HookOff"], ["FlipOpen", "FlipClosed"],
]

@dataclass(frozen=True)
class Binding:
    host_physical: str
    phone_key: str
    firmware_code: int
    host_position: tuple[int, int] | None = None
    host_adjacency: str = "separate function/navigation cluster"


NUMPAD_ARRANGEMENTS = {"phone": "Phone layout", "original": "Original"}


def validate_numpad_arrangement(value):
    if not isinstance(value,str) or value not in NUMPAD_ARRANGEMENTS:
        raise ValueError('input.numpad_arrangement must be phone or original')
    return value


def default_bindings(arrangement="phone"):
    validate_numpad_arrangement(arrangement)
    bindings = []
    for host, phone, position in [
        (7, 1, (-1, 1)), (8, 2, (0, 1)), (9, 3, (1, 1)),
        (4, 4, (-1, 0)), (5, 5, (0, 0)), (6, 6, (1, 0)),
        (1, 7, (-1, -1)), (2, 8, (0, -1)), (3, 9, (1, -1)),
    ]:
        key = f"Digit{numpad_digit(host, arrangement)}"
        bindings.append(Binding(f"Numpad{host}", key, LOGICAL_KEYS[key], position))
    for host, key, adjacency in [
        ("Numpad0", "Digit0", "below numpad digit grid"),
        ("NumpadDecimal", "Hash", "right of Numpad0"),
        ("NumpadMultiply", "Star", "above numpad digit grid, middle operation key"),
        ("NumpadEnter", "Confirm", "right of numpad digit grid, lower tall key"),
        ("NumpadAdd", "Volume" + numpad_volume("+", arrangement).title(),
         "right of numpad digit grid, lower operation key"),
        ("NumpadSubtract", "Volume" + numpad_volume("-", arrangement).title(),
         "right of numpad digit grid, upper operation key"),
        ("ArrowUp", "Up", "navigation cluster, upper key"),
        ("ArrowDown", "Down", "navigation cluster, lower middle key"),
        ("ArrowLeft", "Left", "navigation cluster, lower left key"),
        ("ArrowRight", "Right", "navigation cluster, lower right key"),
        ("Enter", "Confirm", "main typing cluster, right edge return position"),
        ("Escape", "EndPower", "top function row, far left key"),
        ("Backspace", "Back", "typing cluster, upper right erase position"),
        ("F1", "Soft1", "function row, first key after Escape"),
        ("F10", "SendCall", "function row, tenth function key; call"),
        ("F11", "Soft2", "function row, eleventh function key; right softkey"),
        ("PageUp", "VolumeUp", "editing cluster, upper right key"),
        ("PageDown", "VolumeDown", "editing cluster, below PageUp"),
        ("F5", "FlipOpen", "function row, fifth function position"),
        ("F6", "FlipClosed", "function row, right of F5"),
        ("F7", "HookOff", "function row, right of F6"),
        ("F8", "HookOn", "function row, right of F7"),
    ]:
        bindings.append(Binding(host, key, LOGICAL_KEYS[key], host_adjacency=adjacency))
    return bindings


def scancode_names():
    """Resolve public pygame physical identities without requiring a window."""
    import pygame
    names = {f"Numpad{i}": getattr(pygame, f"KSCAN_KP{i}") for i in range(10)}
    names.update({f"F{i}": getattr(pygame, f"KSCAN_F{i}") for i in range(1, 13)})
    for name, constant in {
        "NumpadDecimal": "KP_PERIOD", "NumpadEnter": "KP_ENTER",
        "NumpadMultiply": "KP_MULTIPLY", "NumpadDivide": "KP_DIVIDE",
        "NumpadAdd": "KP_PLUS", "NumpadSubtract": "KP_MINUS",
        "ArrowUp": "UP", "ArrowDown": "DOWN", "ArrowLeft": "LEFT",
        "ArrowRight": "RIGHT", "Enter": "RETURN", "Escape": "ESCAPE",
        "Backspace": "BACKSPACE", "PageUp": "PAGEUP", "PageDown": "PAGEDOWN",
        "Home": "HOME", "End": "END", "Insert": "INSERT", "Delete": "DELETE",
        "Space": "SPACE", "Tab": "TAB", "Pause": "PAUSE",
    }.items():
        names[name] = getattr(pygame, "KSCAN_" + constant)
    return names


class PhysicalKeyMap:
    def __init__(self, config=None):
        config = config or {}
        self.numpad_arrangement = validate_numpad_arrangement(config.get("numpad_arrangement", "phone"))
        rows = config.get("bindings", [])
        self.bindings = default_bindings(self.numpad_arrangement) if not rows else [self._parse(row) for row in rows]
        used = {binding.host_physical for binding in self.bindings}
        if 'F12' in used:
            alternates = ('Insert', 'Home', 'End', 'Delete', 'NumpadDivide', 'Tab', 'Space', 'Pause')
            replacement = next((name for name in alternates if name not in used), None)
            if replacement is None:
                raise ValueError('F12 is reserved for screenshots. Choose an unused physical key for its phone action.')
            self.bindings = [replace(binding, host_physical=replacement, host_position=None,
                                     host_adjacency='alternate for the reserved F12 key')
                             if binding.host_physical == 'F12' else binding for binding in self.bindings]
        self.logical_keys = dict(LOGICAL_KEYS)
        names = scancode_names()
        self.by_scancode = {}
        self.pressed = {}
        for binding in self.bindings:
            if binding.host_physical not in names:
                raise ValueError(f"Unknown physical key: {binding.host_physical}")
            code = names[binding.host_physical]
            if code in self.by_scancode:
                raise ValueError(f"Duplicate physical binding: {binding.host_physical}")
            if binding.phone_key in self.logical_keys and self.logical_keys[binding.phone_key] != binding.firmware_code:
                # A profile may override a logical code; reject contradictory bindings.
                prior = [b for b in self.by_scancode.values() if b.phone_key == binding.phone_key]
                if prior and prior[0].firmware_code != binding.firmware_code:
                    raise ValueError(f"Conflicting logical code for {binding.phone_key}")
            self.logical_keys[binding.phone_key] = binding.firmware_code
            self.by_scancode[code] = binding

    @staticmethod
    def _parse(row):
        allowed = {"host_physical", "phone_key", "firmware_code", "host_position", "host_adjacency"}
        unknown = set(row) - allowed
        if unknown:
            raise ValueError(f"Unknown key binding fields: {sorted(unknown)}")
        name = row["phone_key"]
        value = row.get("firmware_code", LOGICAL_KEYS.get(name))
        if value is None or not isinstance(value, int) or not 0 <= value <= 65535:
            raise ValueError(f"An explicit u16 firmware code is required for {name}")
        position = row.get("host_position")
        if position is not None and (len(position) != 2 or not all(isinstance(n, int) for n in position)):
            raise ValueError("host_position must contain two integer coordinates")
        return Binding(row["host_physical"], name, value,
                       tuple(position) if position is not None else None,
                       row.get("host_adjacency", "profile-defined physical position"))

    def transition(self, scancode, action):
        """Return a key tuple once per transition; OS repeat events are ignored."""
        if action not in (0, 1):
            raise ValueError("Key action must be 0 (up) or 1 (down)")
        binding = self.by_scancode.get(scancode)
        if binding is None:
            return None
        if action:
            if scancode in self.pressed:
                return None
            self.pressed[scancode] = binding
        elif self.pressed.pop(scancode, None) is None:
            return None
        return binding.firmware_code, action, binding.host_physical

    def release_all(self):
        events = [(b.firmware_code, 0, b.host_physical) for b in self.pressed.values()]
        self.pressed.clear()
        return events


def key_payload(logical_code, action):
    if not isinstance(logical_code, int) or not 0 <= logical_code <= 65535:
        raise ValueError("logical_code must be a u16")
    if action not in (0, 1):
        raise ValueError("Key action must be 0 (up) or 1 (down)")
    # C evidence sub_4C678 requests length 4; the last byte is padding.
    return struct.pack("<HBB", logical_code, action, 0)


def build_key_message(logical_code, action, *, pool_class, ownership=1,
                      source=0, destination=64, message_id=0x1A01):
    """Encode into an allocation owned by the caller's real guest memory pool.

    This function does not allocate, bypass firmware free accounting, or enqueue.
    pool_class must identify the actual backing pool used by the HLE allocator.
    """
    payload = key_payload(logical_code, action)
    header = bytearray(12)
    for offset, value in [(0, pool_class), (1, ownership), (2, 1),
                          (4, source), (5, destination)]:
        if not isinstance(value, int) or not 0 <= value <= 255:
            raise ValueError("Message byte fields must fit u8")
        header[offset] = value
    if not isinstance(message_id, int) or not 0 <= message_id <= 65535:
        raise ValueError("message_id must fit u16")
    struct.pack_into("<HH", header, 8, len(payload), message_id)
    return bytes(header) + payload
