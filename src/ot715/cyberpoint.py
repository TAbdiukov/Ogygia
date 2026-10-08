"""Opt-in visible native Cyberpoint chooser; immutable firmware and NOR.

The supported image hides engine2 in the shared chooser. Guarded ARRAY-view
overrides admit a third named banner and original Enter dispatch to state0C.
The two existing engines retain their original menu actions and setup calls.
"""
from hashlib import sha256

from phoneemu.errors import Trap
from .hardware import IMAGE_BASE


POLICY = 'native-games-visible-cyberpoint-v2'
FIRMWARE_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
FLASH_BASE = 0x03A00000
TRANSITION_MAP = 0x03F3F888
TRANSITION_SIZE = 22
DESTINATION = TRANSITION_MAP + 5
ORIGINAL = b'\x0f'
ENABLED = b'\x0c'

# Exact original windows, with every byte checked in restored guest aliases.
# The tiny name prefix occupies original alignment padding after "save\0";
# its following "cyberpoint\0" already supplies the firmware's game name.
NAME = 0x03EE3527
CHOOSER_INIT = 0x03EEC58A
CHOOSER_INPUT = 0x03EEC5C6
CHOOSER_RENDER = 0x03EEC62C
TITLE = 0x03F0B6F8
WINDOWS = (
    (0x03EE3520, bytes.fromhex('73617665000000006379626572706f696e740000'),
     bytes.fromhex('736176650000000a6379626572706f696e740000')),
    # Keep game2; its chooser is a banner tile without the other games' list.
    (CHOOSER_INIT, bytes.fromhex('022901d101210171'),
     bytes.fromhex('022901d100212170')),
    # Thumb selector tail: cycle 0/1/2 on Up/Down; engine2 Enter returns5.
    # Existing engine0/1 options still return23..29 and call original setup
    # 03EE500E/03EEE34C for options23/24. Saved r4/r5/r7/LR ABI is preserved.
    (CHOOSER_INPUT, bytes.fromhex(
        '5948052c04d1017900291ed1012105e0042c06d10179012917d100210171062413e0'
        '072c11d1a97817310c06240e172c01d0182c09d10079002802d1f8f704fd03e00128'
        '01d101f09efe201cb0bd'), bytes.fromhex(
        '59480179052c19d0042c13d0072c1bd102290dd0a97817310c1c182c14d800790028'
        '02d1f8f710fd0ee001f0acfe0be0052409e0013905d5022103e00131032900d30021'
        '01710624201cb0bdc046')),
    # Original banner renderer accepts all three supported game indices.
    (CHOOSER_RENDER, bytes.fromhex('002900d101e0012902d10430fcf78ffc'),
     bytes.fromhex('002900d101e0022902d80430fcf78ffc')),
    # Third banner uses native length-prefixed text, independent of language.
    (TITLE, bytes.fromhex('480000000000000000000000'),
     bytes.fromhex('48000000010000002735ee03')),
    (TRANSITION_MAP, bytes.fromhex('010b063e050f173f185e19431a511b581c591d5b0000'),
     bytes.fromhex('010b063e050c173f185e19431a511b581c591d5b0000')),
)


def _patches():
    """Store whole guarded windows so unrelated saved bytes cannot differ."""
    return tuple((DESTINATION, ENABLED) if address == TRANSITION_MAP
                 else (address, replacement)
                 for address, _, replacement in WINDOWS)


def expected_overlays(machine):
    """Derive the only permitted override from the selected immutable policy."""
    enabled = getattr(machine.profile, 'enable_cyberpoint', False)
    if type(enabled) is not bool:
        raise Trap('OT715 Cyberpoint selection must be boolean')
    if not enabled:
        return ()
    image = machine.firmware.data
    if (len(image) != 0x600000 or machine.firmware.sha256 != FIRMWARE_SHA256
            or sha256(image).hexdigest() != FIRMWARE_SHA256
            or any(image[address-FLASH_BASE:address-FLASH_BASE+len(original)] != original
                   for address, original, _ in WINDOWS)):
        raise Trap('OT715 Cyberpoint hack requires the exact supported firmware image')
    if any(address < end and start < address + len(original)
           for address, original, _ in WINDOWS
           for start, end in machine.flash.writable_ranges):
        raise Trap('OT715 Cyberpoint hack requires protected original ROM windows')
    return _patches()


def install(machine):
    for address, data in expected_overlays(machine):
        # The bus applies this protected ARRAY view across both ROM aliases,
        # including reset synchronization, without writing its physical array.
        machine.flash_bus.install_array_overlay(address, data)
        machine.trace('host', 'cyberpoint_enabled', policy=POLICY,
                      address=address, replacement=data.hex(),
                      firmware_sha256=FIRMWARE_SHA256,
                      behavior='visible native Cyberpoint chooser and Enter dispatch')


def validate_restored(machine):
    """Bind saved guest views to the original image and current hack selection."""
    overlays = expected_overlays(machine)
    factory = getattr(machine, 'factory_fallback', None)
    expected = overlays + ((factory.expected_factory_overlay(),) if factory is not None else ())
    machine.flash_bus.validate_array_overlays(expected)
    if not overlays:
        # A disabled saved phone cannot smuggle in the enabled ROM view while
        # keeping its checkmark off. Other images and explicitly writable ROM
        # experiments retain the strict model's existing storage behavior.
        if (machine.firmware.sha256 != FIRMWARE_SHA256
                or any(address < end and start < address + len(original)
                       for address, original, _ in WINDOWS
                       for start, end in machine.flash.writable_ranges)):
            return
    for address, original, replacement in WINDOWS:
        offset = address - FLASH_BASE
        if bytes(machine.flash.data[offset:offset+len(original)]) != original:
            raise Trap('OT715 Cyberpoint hack must not modify physical NOR')
        chosen = replacement if overlays else original
        # Physical ROM and the initialized executable alias both feed native
        # execution/scatterload. Check code, title and transition bytes alike.
        for alias in (address, IMAGE_BASE + offset):
            if machine.read(alias, len(original)) != chosen:
                raise Trap('OT715 saved Cyberpoint view differs from its selected policy')
