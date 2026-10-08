"""Opt-in native Cyberpoint routing with external original firmware evidence."""
from dataclasses import replace
import os
from pathlib import Path
import struct

import pytest

from ot715 import cyberpoint
from ot715.hardware import IMAGE_BASE
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.state import configuration, dispose
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    return Path(filename)


@pytest.fixture
def enabled_machine(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(enable_cyberpoint=True))
    try:
        yield machine
    finally:
        dispose(machine)


def test_cyberpoint_is_opt_in_and_requires_boolean_profile_values():
    assert OT715Profile().enable_cyberpoint is False
    assert OT715Profile(enable_cyberpoint=True).enable_cyberpoint is True
    for value in (1, 0, None, 'true'):
        with pytest.raises(ValueError, match='enable_cyberpoint.*boolean'):
            OT715Profile(enable_cyberpoint=value)


def test_external_transition_and_existing_native_menu_descriptor(enabled_machine):
    machine = enabled_machine
    offset = cyberpoint.TRANSITION_MAP - cyberpoint.FLASH_BASE
    original = machine.firmware.data[offset:offset+cyberpoint.TRANSITION_SIZE]
    assert original.hex() == '010b063e050f173f185e19431a511b581c591d5b0000'
    # This original ROM row is copied to the native state table during reset.
    # The destinations refer to existing native menus, not replacement code.
    row = struct.unpack_from('<8I', machine.firmware.data,
                             0x03F3FB24-cyberpoint.FLASH_BASE)
    assert row == (0x030E4B46, 0x1E, 0x03EE96E9, 0x03EE978F,
                   0x03EE9719, 0x03EE9765, 0x03F0B4C8, 0x030DA3D0)
    patched = bytearray(original)
    patched[5] = 0x0C
    for address in (cyberpoint.TRANSITION_MAP, IMAGE_BASE+offset):
        assert machine.read(address, len(original)) == bytes(patched)
    assert bytes(machine.flash.data[offset:offset+len(original)]) == original
    assert machine.firmware.path.read_bytes() == machine.firmware.data
    cyberpoint.validate_restored(machine)


def test_external_bus_resynchronization_keeps_hack_out_of_nor(enabled_machine):
    machine = enabled_machine
    offset = cyberpoint.DESTINATION-cyberpoint.FLASH_BASE
    baseline = machine.firmware.data[offset-8:offset+9]
    machine.flash_bus._sync(cyberpoint.DESTINATION-8,
                            bytes(machine.flash.data[offset-8:offset+9]))
    expected = baseline[:8] + cyberpoint.ENABLED + baseline[9:]
    assert machine.read(cyberpoint.DESTINATION-8, 17) == expected
    assert machine.read(IMAGE_BASE+offset-8, 17) == expected
    assert bytes(machine.flash.data[offset-8:offset+9]) == baseline
    cyberpoint.validate_restored(machine)


def test_external_default_retains_original_game_route(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile())
    try:
        offset = cyberpoint.TRANSITION_MAP-cyberpoint.FLASH_BASE
        original = machine.firmware.data[offset:offset+cyberpoint.TRANSITION_SIZE]
        assert cyberpoint.expected_overlays(machine) == ()
        assert not any(address == cyberpoint.DESTINATION
                       for address, _ in machine.flash_bus._array_overlays)
        for address in (cyberpoint.TRANSITION_MAP, IMAGE_BASE+offset):
            assert machine.read(address, len(original)) == original
        assert bytes(machine.flash.data[offset:offset+len(original)]) == original
        cyberpoint.validate_restored(machine)
    finally:
        dispose(machine)


@pytest.mark.parametrize('mutation', ('reported_hash', 'payload_hash', 'size'))
def test_external_hack_rejects_changed_firmware_even_with_original_metadata(
        enabled_machine, mutation):
    machine = enabled_machine
    image = machine.firmware
    changed = image.data[:-1] if mutation == 'size' else bytes((image.data[0]^1,))+image.data[1:]
    machine.firmware = replace(image,
        data=image.data if mutation == 'reported_hash' else changed,
        file_data=changed if mutation == 'reported_hash' else image.file_data)
    with pytest.raises(Trap, match='exact supported firmware'):
        cyberpoint.expected_overlays(machine)


@pytest.mark.parametrize('mutation', ('guest_view', 'physical_nor', 'overlay_bytes', 'extra_overlay'))
def test_external_restored_hack_rejects_inconsistent_policy_views(enabled_machine, mutation):
    machine = enabled_machine
    if mutation == 'guest_view':
        machine.write(cyberpoint.DESTINATION, cyberpoint.ORIGINAL)
    elif mutation == 'physical_nor':
        machine.flash.data[cyberpoint.DESTINATION-cyberpoint.FLASH_BASE] = 0x0C
    elif mutation == 'overlay_bytes':
        machine.flash_bus._array_overlays = tuple(
            (address, cyberpoint.ORIGINAL if address == cyberpoint.DESTINATION else data)
            for address, data in machine.flash_bus._array_overlays)
    else:
        machine.flash_bus._array_overlays += ((cyberpoint.DESTINATION+1, b'\0'),)
    with pytest.raises(Trap, match='Cyberpoint|ARRAY overlay'):
        cyberpoint.validate_restored(machine)


def test_external_hack_rejects_custom_writable_game_transition(firmware, tmp_path):
    profile = OT715Profile(enable_cyberpoint=True, factory_resource_fallback=False,
                          flash_writable_ranges=((cyberpoint.DESTINATION-1,
                                                  cyberpoint.DESTINATION+3),))
    with pytest.raises(Trap, match='protected'):
        OT715Machine(firmware, native_hooks='python', output_dir=tmp_path, profile=profile)


def test_external_enabled_state_configuration_requires_matching_hack(enabled_machine):
    machine = enabled_machine
    enabled = configuration(machine)
    assert enabled['enable_cyberpoint'] == cyberpoint.POLICY
    machine.profile = replace(machine.profile, enable_cyberpoint=False)
    disabled = configuration(machine)
    assert 'enable_cyberpoint' not in disabled
    assert {key: value for key, value in enabled.items() if key != 'enable_cyberpoint'} == disabled
    with pytest.raises(Trap, match='ARRAY overlay'):
        cyberpoint.validate_restored(machine)
