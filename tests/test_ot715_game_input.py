"""Original Killer Expo configuration and input, with external firmware bytes."""
import struct

import pytest

from ot715.input import KEY_LOGICAL_CODES
from test_ot715_keypad_firmware import native_keypad  # noqa: F401


def configure_game(core):
    # Caller-owned runtime data isolates the configuration observed after real
    # New game initialization; no original instructions/resources are copied
    # into this test. The resource flag comes from the external original image.
    core.write(0x030DA7B0, b'\x40')
    core.w32(0x030E4DD4 + 32 * 64 + 4, 0x33)
    core.write(0x030DA10C, b'\0')
    core.w32(0x030DA230, 0x03AF1F23)
    assert core.read(0x03AF1F23, 1) == b'\x01'
    core.write(0x030DA119, bytes((15, 13, 11, 17, 14)))
    core.write(0x030DA040, struct.pack('<hh', 20, 96))
    core.write(0x030DA058, struct.pack('<hh', 0, 46))


@pytest.mark.parametrize('key,action,xy', [
    ('6', 15, (20, 94)), ('4', 13, (20, 98)),
    ('2', 11, (18, 96)), ('8', 17, (22, 96)),
    ('up', 4, (20, 96)), ('left', 3, (20, 96)),
])
def test_external_killer_config_uses_numeric_actions_without_joystick_fallback(
        native_keypad, key, action, xy):
    core, _, _ = native_keypad
    configure_game(core)
    assert core.call(0x03EE8A9E, KEY_LOGICAL_CODES[key]) == 0x00100000
    assert core.cpu.reg(0) == action
    assert core.call(0x03EE519A, action) == 0x00100000
    assert core.cpu.reg(0) == action
    assert struct.unpack('<hh', core.read(0x030DA040, 4)) == xy


def test_external_killer_input_respects_reassigned_runtime_key(native_keypad):
    core, _, _ = native_keypad
    configure_game(core)
    core.write(0x030DA119, b'\x0a')
    assert core.call(0x03EE519A, 15) == 0x00100000
    assert struct.unpack('<hh', core.read(0x030DA040, 4)) == (20, 96)
    assert core.call(0x03EE519A, 10) == 0x00100000
    assert struct.unpack('<hh', core.read(0x030DA040, 4)) == (20, 94)
