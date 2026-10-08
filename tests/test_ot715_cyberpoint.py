"""Opt-in native Cyberpoint routing with external original firmware evidence."""
from dataclasses import replace
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R4, UC_ARM_REG_R5,
    UC_ARM_REG_R7, UC_ARM_REG_SP,
)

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


def test_external_all_native_code_title_and_transition_views(enabled_machine):
    machine = enabled_machine
    for address, original, chosen in cyberpoint.WINDOWS:
        offset = address-cyberpoint.FLASH_BASE
        assert machine.firmware.data[offset:offset+len(original)] == original
        assert bytes(machine.flash.data[offset:offset+len(original)]) == original
        for alias in (address, IMAGE_BASE+offset):
            assert machine.read(alias, len(chosen)) == chosen
        machine.flash_bus._sync(address, bytes(machine.flash.data[offset:offset+len(original)]))
        for alias in (address, IMAGE_BASE+offset):
            assert machine.read(alias, len(chosen)) == chosen
    # The banner uses the original native length-prefixed text copier. Only
    # alignment padding after the unrelated "save" string gains a prefix.
    assert machine.read(cyberpoint.NAME, 11) == b'\x0acyberpoint'
    assert machine.read(cyberpoint.TITLE, 12) == struct.pack('<3I', 0x48, 1, cyberpoint.NAME)
    assert machine.read(0x03EE3520, 5) == b'save\0'
    assert machine.read(0x03EEC614, 8) == machine.firmware.data[0x03EEC614-cyberpoint.FLASH_BASE:0x03EEC61C-cyberpoint.FLASH_BASE]
    cyberpoint.validate_restored(machine)


@pytest.mark.parametrize('address', [row[0] for row in cyberpoint.WINDOWS])
@pytest.mark.parametrize('mutation', ('guest_view', 'physical_nor'))
def test_external_every_hack_window_rejects_forged_archive_bytes(enabled_machine, address, mutation):
    machine = enabled_machine
    if mutation == 'guest_view':
        alias = IMAGE_BASE + address-cyberpoint.FLASH_BASE
        machine.write(alias, bytes((machine.read(alias, 1)[0] ^ 1,)))
    else:
        machine.flash.data[address-cyberpoint.FLASH_BASE] ^= 1
    with pytest.raises(Trap, match='Cyberpoint|ARRAY overlay'):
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
        for address, original, _ in cyberpoint.WINDOWS:
            for alias in (address, IMAGE_BASE+address-cyberpoint.FLASH_BASE):
                assert machine.read(alias, len(original)) == original
        cyberpoint.validate_restored(machine)
    finally:
        dispose(machine)


def test_external_disabled_archive_cannot_smuggle_code_or_name(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    try:
        for address, original, replacement in cyberpoint.WINDOWS:
            machine.write(address, replacement)
            with pytest.raises(Trap, match='Cyberpoint'):
                cyberpoint.validate_restored(machine)
            machine.write(address, original)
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


@pytest.mark.parametrize('address', [row[0] for row in cyberpoint.WINDOWS])
def test_external_hack_requires_every_code_and_title_window_protected(firmware, tmp_path, address):
    profile = OT715Profile(enable_cyberpoint=True, factory_resource_fallback=False,
                          flash_writable_ranges=((address, address+2),))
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


class NativeChooserFixture:
    """Execute native Thumb selector/list code with isolated callee fixtures.

    Only framework data access, memset and unrelated game initialization are
    fixture endpoints. No selector/list/branch instructions are substituted.
    Fresh physical-key/LCD runtime validation remains a separate script.
    """
    menu, engine, stack, end = 0x030DA5C8, 0x030DA064, 0x03010000, 0x03011000

    def __init__(self, machine):
        self.machine, self.calls, self.hooks = machine, [], []
        for pc in (0x03EE8A7C, 0x03EE8A6E, 0x03EF150C,
                   0x03EEF5DC, 0x03EE500E, 0x03EEE34C):
            self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self.fixture,
                                                 begin=pc, end=pc))

    def fixture(self, uc, pc, size, data):
        if pc == 0x03EE8A7C:
            uc.reg_write(UC_ARM_REG_R0, self.menu)
        elif pc == 0x03EE8A6E:
            uc.reg_write(UC_ARM_REG_R0, 0x03F0B720)
        elif pc == 0x03EF150C:
            uc.mem_write(uc.reg_read(UC_ARM_REG_R0),
                         bytes((uc.reg_read(UC_ARM_REG_R1) & 255,)) * uc.reg_read(UC_ARM_REG_R2))
        else:
            self.calls.append((pc, uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)))
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def execute(self, action, engine, *, selected=0, count=None, initialize=False):
        m = self.machine
        if count is None:
            count = 0 if engine == 2 else 7
        m.write(self.menu, bytes((count, 3, selected, 0, 0, 255)))
        m.write(self.engine, bytes((engine,)))
        self.calls.clear()
        saved = (0x44444444, 0x55555555, 0x77777777)
        for register, value in ((UC_ARM_REG_CPSR, 0x33), (UC_ARM_REG_R0, action),
                (UC_ARM_REG_SP, self.stack), (UC_ARM_REG_LR, self.end | 1),
                (UC_ARM_REG_R4, saved[0]), (UC_ARM_REG_R5, saved[1]), (UC_ARM_REG_R7, saved[2])):
            m.uc.reg_write(register, value)
        m.uc.emu_start(0x03EEC565 if initialize else 0x03EEC5B5, self.end, count=10000)
        assert m.cpu.reg(15) == self.end
        assert m.cpu.reg(13) == self.stack
        assert tuple(m.cpu.reg(i) for i in (4, 5, 7)) == saved
        return m.cpu.reg(0), m.read(self.engine, 1)[0], m.read(self.menu, 6), tuple(self.calls)

    def close(self):
        for hook in self.hooks:
            self.machine.uc.hook_del(hook)


def test_external_native_three_game_cycle_and_enter_dispatch(enabled_machine):
    fixture = NativeChooserFixture(enabled_machine)
    try:
        for engine in range(3):
            result, chosen, _, calls = fixture.execute(5, engine)
            assert (result, chosen, calls) == (6, (engine+1) % 3, ())
            result, chosen, _, calls = fixture.execute(4, engine)
            assert (result, chosen, calls) == (6, (engine-1) % 3, ())
        for action in (2, 3, 1):
            result, chosen, menu, calls = fixture.execute(action, 2)
            assert (result, chosen, calls) == (action, 2, ())
            assert menu == bytes((0, 3, 0, 0, 0, 255))
        result, chosen, _, calls = fixture.execute(7, 2)
        assert (result, chosen, calls) == (5, 2, ())
        assert enabled_machine.read(cyberpoint.DESTINATION, 1) == b'\x0c'
    finally:
        fixture.close()


def test_external_native_original_game_options_and_list_navigation(enabled_machine):
    fixture = NativeChooserFixture(enabled_machine)
    try:
        for engine, setup in ((0, 0x03EE500E), (1, 0x03EEE34C)):
            for selected in range(7):
                result, chosen, menu, calls = fixture.execute(7, engine, selected=selected)
                assert (result, chosen, menu[2]) == (23+selected, engine, selected)
                expected = ((setup, engine, 23+selected),) if selected < 2 else ()
                assert calls == expected
            result, chosen, menu, calls = fixture.execute(3, engine)
            assert (result, chosen, menu[2], calls) == (3, engine, 1, ())
            result, chosen, menu, calls = fixture.execute(2, engine)
            assert (result, chosen, menu[2], calls) == (2, engine, 6, ())
    finally:
        fixture.close()


def test_external_native_initializer_keeps_third_tile_and_first_two_lists(enabled_machine):
    fixture = NativeChooserFixture(enabled_machine)
    try:
        for engine in range(3):
            result, chosen, menu, calls = fixture.execute(0, engine, initialize=True)
            assert (result, chosen, menu[0], menu[2]) == (1, engine, 0 if engine == 2 else 7, 0)
            assert (len(calls), calls[0][0] if calls else None) == ((1, 0x03EEF5DC) if engine < 2 else (0, None))
    finally:
        fixture.close()
