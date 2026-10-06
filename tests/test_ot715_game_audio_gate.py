"""Execute original Games admission/reply branches from external firmware.

Only ordinary caller-owned RAM data is supplied. Accepted requests stop at the
original allocator, before any allocation/publication; no successful transport,
completion, codec or playback is substituted. The shared fixture checks that
the complete protected firmware image remains unchanged after every test.
"""
import pytest
from unicorn import UC_HOOK_CODE

from test_ot715_keypad_firmware import native_keypad  # noqa: F401


PLAY = 0x03EE875C
ALLOCATE, PUBLISH = 0x03EF02A6, 0x03EF034C
ENABLE, GATE, SLOTS = 0x030DA10B, 0x030DA110, 0x030DA2A0
PACKET, RETURN = 0x03000200, 0x00100000
SOURCE = 0x90A6A60E  # Original slot7, shoot_1.vox; not injected audio.
REARM_STATUS = {0x00, 0x81, 0x85}


def observe_stops(core, addresses):
    """Observe an original instruction boundary without executing past it."""
    visits = []

    def stop(uc, address, size, data):
        visits.append(address)
        core.pending = ('stop', address)
        uc.emu_stop()

    for address in addresses:
        core.uc.hook_add(UC_HOOK_CODE, stop, begin=address, end=address)
    return visits


def request_state(core, source, enabled, gate):
    core.w32(SLOTS + 7 * 4, source)
    core.write(ENABLE, bytes((enabled,)))
    core.write(GATE, bytes((gate,)))


def reply_state(core, status, gate, *, message_type=0, category=1, subtype=4):
    packet = bytearray(0x20)
    # Original 03D0D5BA/E4/F2 extract bits6..7 of+10, bits0..5 of+11,
    # and bits2..7 of+12. Execute these getters rather than replacing them.
    packet[0x10] = message_type << 6
    packet[0x11] = subtype
    packet[0x12] = category << 2
    packet[0x13] = status
    core.write(PACKET, packet)
    core.write(GATE, bytes((gate,)))
    return bytes(packet)


@pytest.mark.parametrize('source,enabled,gate', [
    (0xFFFFFFFF, 1, 1), (0xFFFFFFFF, 0, 0),
    (SOURCE, 0, 1), (SOURCE, 2, 1), (SOURCE, 0xFF, 1),
    (SOURCE, 1, 0), (SOURCE, 0, 0), (SOURCE, 2, 0),
])
def test_external_game_request_rejection_returns_without_allocation_or_publication(
        native_keypad, source, enabled, gate):
    core, _, _ = native_keypad
    visits = observe_stops(core, (ALLOCATE, PUBLISH))
    request_state(core, source, enabled, gate)
    before = core.read(ENABLE, SLOTS + 8 * 4 - ENABLE)
    assert core.call(PLAY, 7, 5) == RETURN
    assert visits == []
    assert core.read(ENABLE, len(before)) == before


@pytest.mark.parametrize('gate', [1, 2, 0xFF])
def test_external_game_request_admission_reaches_original_allocator(native_keypad, gate):
    core, _, _ = native_keypad
    visits = observe_stops(core, (ALLOCATE, PUBLISH))
    request_state(core, SOURCE, 1, gate)
    assert core.call(PLAY, 7, 5) == ALLOCATE
    assert visits == [ALLOCATE]
    assert core.cpu.reg(0) == 0x10C
    assert core.read(GATE, 1) == bytes((gate,))
    # The original code has not allocated a packet, cleared ownership or
    # published work yet. This is admission evidence, not successful audio.


@pytest.mark.parametrize('initial_gate', [0, 1])
def test_external_reply_type4_rearm_status_exhaustive(native_keypad, initial_gate):
    core, _, _ = native_keypad
    for status in range(256):
        packet = reply_state(core, status, initial_gate)
        assert core.call(0x03EF0CA4, PACKET) == RETURN
        expected = 1 if status in REARM_STATUS else initial_gate
        assert core.read(GATE, 1) == bytes((expected,)), hex(status)
        assert core.read(PACKET, len(packet)) == packet


@pytest.mark.parametrize('initial_gate', [0, 1])
@pytest.mark.parametrize('subtype', [0, 1, 2, 3, 4, 7, 8, 63])
def test_external_reply_classifier_uses_original_metadata_and_status(
        native_keypad, subtype, initial_gate):
    core, _, _ = native_keypad
    for status in (0, 1, 0x80, 0x81, 0x82, 0x83, 0x84, 0x85, 0x86, 0xFF):
        packet = reply_state(core, status, initial_gate, subtype=subtype)
        assert core.call(0x03EF0CE2, PACKET) == RETURN
        if subtype == 0:
            expected = int(status == 0)
        elif subtype == 1:
            expected = 0
        elif subtype == 4 and status in REARM_STATUS:
            expected = 1
        else:
            expected = initial_gate
        assert core.read(GATE, 1) == bytes((expected,)), (subtype, hex(status))
        assert core.read(PACKET, len(packet)) == packet


@pytest.mark.parametrize('message_type,category,status,initial_gate,expected', [
    (0, 1, 0x00, 0, 1), (0, 1, 0x81, 0, 1),
    (0, 1, 0x84, 0, 0), (0, 1, 0x85, 0, 1),
    (0, 1, 0x82, 1, 1),
    (1, 1, 0x00, 0, 0), (2, 1, 0x81, 0, 0), (3, 1, 0x85, 0, 0),
    (0, 2, 0x00, 0, 0), (0, 63, 0x00, 0, 0),
])
def test_external_reply_parent_requires_original_category_and_message_type(
        native_keypad, message_type, category, status, initial_gate, expected):
    core, _, _ = native_keypad
    packet = reply_state(core, status, initial_gate, message_type=message_type,
                         category=category)
    assert core.call(0x03EF0D34, PACKET) == RETURN
    assert core.read(GATE, 1) == bytes((expected,))
    assert core.read(PACKET, len(packet)) == packet


@pytest.mark.parametrize('category,target', [(0, 0x03EF0C30), (14, 0x03EF0BD4)])
def test_external_reply_parent_routes_other_categories_without_rearm(native_keypad, category, target):
    core, _, _ = native_keypad
    visits = observe_stops(core, (target, 0x03EF0CE2))
    reply_state(core, 0, 0, category=category)
    assert core.call(0x03EF0D34, PACKET) == target
    assert visits == [target]
    assert core.read(GATE, 1) == b'\x00'
