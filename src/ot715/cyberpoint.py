"""Opt-in native Games transition; never modify firmware or persistent NOR.

The shared chooser already produces action5 after Down on Run Run Run.
Its original destination0F is an information screen. Destination0C opens the
existing Cyberpoint menu, which selects engine2 through original instructions.
"""
from hashlib import sha256

from phoneemu.errors import Trap
from .hardware import IMAGE_BASE


POLICY = 'native-games-down-to-cyberpoint-v1'
FIRMWARE_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
FLASH_BASE = 0x03A00000
TRANSITION_MAP = 0x03F3F888
TRANSITION_SIZE = 22
DESTINATION = TRANSITION_MAP + 5
ORIGINAL = b'\x0f'
ENABLED = b'\x0c'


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
            or image[DESTINATION-FLASH_BASE:DESTINATION-FLASH_BASE+1] != ORIGINAL):
        raise Trap('OT715 Cyberpoint hack requires the exact supported firmware image')
    return ((DESTINATION, ENABLED),)


def install(machine):
    for address, data in expected_overlays(machine):
        # The bus applies this protected ARRAY view across both ROM aliases,
        # including reset synchronization, without writing its physical array.
        machine.flash_bus.install_array_overlay(address, data)
        machine.trace('host', 'cyberpoint_enabled', policy=POLICY,
                      address=address, original=ORIGINAL.hex(), replacement=data.hex(),
                      firmware_sha256=FIRMWARE_SHA256,
                      behavior='native Games Down transition to existing Cyberpoint menu')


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
                or any(TRANSITION_MAP < end and start < TRANSITION_MAP + TRANSITION_SIZE
                       for start, end in machine.flash.writable_ranges)):
            return
    offset = TRANSITION_MAP - FLASH_BASE
    original = machine.firmware.data[offset:offset+TRANSITION_SIZE]
    if bytes(machine.flash.data[offset:offset+TRANSITION_SIZE]) != original:
        raise Trap('OT715 Cyberpoint hack must not modify physical NOR')
    patched = bytearray(original)
    if overlays:
        patched[DESTINATION-TRANSITION_MAP] = ENABLED[0]
    # Physical ROM and the initialized executable alias both feed the native
    # scatterload. Reject a saved patched-view mismatch before replacing a phone.
    for address in (TRANSITION_MAP, IMAGE_BASE + offset):
        if machine.read(address, TRANSITION_SIZE) != bytes(patched):
            raise Trap('OT715 saved Cyberpoint transition differs from its selected policy')
