"""Cyberpoint opt-in survives real resets without contaminating durable NOR."""
from hashlib import sha256

import pytest

from ot715 import cyberpoint, session, state
from ot715.cyberpoint import DESTINATION, ENABLED, ORIGINAL, POLICY, TRANSITION_MAP, expected_overlays
from ot715.hardware import IMAGE_BASE
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.savestates import export_context, load_state, save_state
from test_ot715_factory_resources import firmware  # noqa: F401


NOR_BASE = 0x03A00000


def make_phone(firmware, output, *, enabled=False, read_only=False):
    return OT715Machine(firmware, native_hooks='python', output_dir=output,
                        nvram=output / 'phone.nv', fresh_nvram=True,
                        read_only_nvram=read_only,
                        profile=OT715Profile(sim_inserted=True, auto_power_on=False,
                                            enable_cyberpoint=enabled),
                        audio_config={'playback': False})


def aliases(phone, physical, size):
    for mapping in phone.flash_bus.mappings:
        if mapping.physical_base <= physical < physical + size <= mapping.physical_base + mapping.size:
            yield mapping.guest_base + physical - mapping.physical_base


def assert_game_views(phone, overlays):
    assert expected_overlays(phone) == overlays
    for address, patch in overlays:
        original = phone.firmware.data[address - NOR_BASE:address - NOR_BASE + len(patch)]
        assert patch != original
        views = tuple(aliases(phone, address, len(patch)))
        assert len(views) >= 2  # Physical NOR and executable image alias agree.
        for view in views:
            assert phone.read(view, len(patch)) == patch
        assert bytes(phone.flash.data[address - NOR_BASE:address - NOR_BASE + len(patch)]) == original


def assert_original_game_views(phone, overlays):
    assert expected_overlays(phone) == ()
    for address, patch in overlays:
        original = phone.firmware.data[address - NOR_BASE:address - NOR_BASE + len(patch)]
        for view in aliases(phone, address, len(patch)):
            assert phone.read(view, len(patch)) == original


def guest_identity(phone):
    return (export_context(phone.cpu.save(), phone.cpu), phone.time,
            sha256(phone.read(0x03000000, 0x200000)).hexdigest(),
            sha256(phone.flash.data).hexdigest(), phone.flash.state,
            phone.irq.snapshot(), phone.timers.snapshot(),
            phone.flash_bus._array_overlays, phone.profile,
            dict(phone.sim_card.files), phone.sim_card.inserted)


@pytest.mark.parametrize('read_only', [False, True])
def test_enable_normal_sim_cable_and_disable_resets_keep_data_and_original_input(
        firmware, tmp_path, read_only):
    external = firmware.read_bytes()
    current = make_phone(firmware, tmp_path, read_only=read_only)
    phones = [current]
    # This committed byte pattern stands for an existing phone setting. Guest
    # program/erase semantics have their own tests; reset must preserve every
    # committed byte even when the backing state file is read-only.
    current.flash.data[0x200:0x208] = bytes(value & 0x55 for value in current.flash.data[0x200:0x208])
    current.flash.dirty = True
    current.flash_bus._sync(NOR_BASE, bytes(current.flash.data))
    committed = bytes(current.flash.data)
    current.sim_card.files[0x6F46] = b'\0Saved operator'
    try:
        current = session.restart_with_cyberpoint(current, True)
        phones.append(current)
        patches = expected_overlays(current)
        assert patches
        for change in (None, session.restart_phone,
                       lambda phone: session.restart_with_sim(phone, False),
                       lambda phone: session.restart_with_sim(phone, True),
                       session.restart_with_serial_cable, session.restart_without_serial_cable):
            if change is not None:
                previous = current
                current = change(current)
                phones.append(current)
                assert previous.host_audio.closed
            assert current.profile.enable_cyberpoint
            assert current.time == 0 and current.cpu.reg(15) == 0
            assert bytes(current.flash.data) == committed
            assert current.flash.read_only is read_only
            assert current.firmware.data == external
            assert current.sim_card.files[0x6F46] == b'\0Saved operator'
            assert_game_views(current, patches)
            # Verify each replacement still starts at the original vector.
            assert current.run(1, quantum=2) == 'budget_exhausted'
            assert current.cpu.reg(15) == 0x03C005B0
        current = session.restart_with_cyberpoint(current, False)
        phones.append(current)
        assert not current.profile.enable_cyberpoint
        assert current.time == 0 and current.cpu.reg(15) == 0
        assert_original_game_views(current, patches)
        assert bytes(current.flash.data) == committed
        assert current.firmware.data == external and firmware.read_bytes() == external
        assert current.sim_card.files[0x6F46] == b'\0Saved operator'
    finally:
        for phone in reversed(phones):
            state.dispose(phone)


def test_matching_enabled_state_restores_guest_and_overrides_without_changing_input(firmware, tmp_path):
    phone = make_phone(firmware, tmp_path / 'original', enabled=True)
    clone = None
    external = firmware.read_bytes()
    try:
        phone.write(0x03074000, b'Cyberpoint checkpoint')
        assert phone.run(1, quantum=2) == 'budget_exhausted'
        before = guest_identity(phone)
        assert state.configuration(phone)['enable_cyberpoint'] == POLICY
        path = tmp_path / 'enabled.ppst'
        save_state(phone, path)
        clone = load_state(phone, path)
        assert clone is not phone and clone.profile.enable_cyberpoint
        assert guest_identity(clone) == before
        assert_game_views(clone, expected_overlays(phone))
        assert clone.flash.path == phone.flash.path
        assert bytes(clone.flash.data) == external
        assert clone.firmware.data == external and firmware.read_bytes() == external
        # Resuming the matching state preserves original instruction execution.
        assert phone.run(1, quantum=4) == clone.run(1, quantum=4) == 'budget_exhausted'
        assert guest_identity(clone) == guest_identity(phone)
    finally:
        if clone is not None:
            state.dispose(clone)
        state.dispose(phone)


@pytest.mark.parametrize('saved_enabled', [False, True])
def test_opposite_hack_setting_rejects_state_before_constructing_or_mutating_active_guest(
        firmware, tmp_path, monkeypatch, saved_enabled):
    saved = make_phone(firmware, tmp_path / 'saved', enabled=saved_enabled)
    active = make_phone(firmware, tmp_path / 'active', enabled=not saved_enabled)
    try:
        active.write(0x03074000, b'active guest retained')
        path = tmp_path / 'opposite.ppst'
        save_state(saved, path)
        before = guest_identity(active)

        def forbidden(_):
            pytest.fail('A different Cyberpoint setting must reject before constructing a replacement')

        monkeypatch.setattr(state, 'construct', forbidden)
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            load_state(active, path)
        assert guest_identity(active) == before
        assert not active.host_audio.closed
        if active.profile.enable_cyberpoint:
            assert_game_views(active, expected_overlays(active))
    finally:
        state.dispose(active)
        state.dispose(saved)


def test_previous_enabled_policy_rejects_state_without_replacing_active_guest(
        firmware, tmp_path, monkeypatch):
    phone = make_phone(firmware, tmp_path / 'active', enabled=True)
    try:
        phone.write(0x03074000, b'current chooser retained')
        path = tmp_path / 'previous-enabled-policy.ppst'
        current_policy = cyberpoint.POLICY
        with monkeypatch.context() as previous:
            previous.setattr(cyberpoint, 'POLICY', 'native-games-down-to-cyberpoint-v1')
            save_state(phone, path)
        assert current_policy != 'native-games-down-to-cyberpoint-v1'
        before = guest_identity(phone)

        def forbidden(_):
            pytest.fail('An old enabled chooser must reject before replacement construction')

        monkeypatch.setattr(state, 'construct', forbidden)
        with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
            load_state(phone, path)
        assert guest_identity(phone) == before
        assert not phone.host_audio.closed
    finally:
        state.dispose(phone)


@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.parametrize('failure', ['save', 'construct'])
def test_failed_hack_reset_preserves_active_guest_and_overrides(
        firmware, tmp_path, monkeypatch, enabled, failure):
    phone = make_phone(firmware, tmp_path, enabled=enabled)
    try:
        phone.write(0x03074000, b'current guest retained')
        before = guest_identity(phone)

        def refuse(*args, **kwargs):
            raise OSError('Cyberpoint reset refused')

        monkeypatch.setattr(phone.flash if failure == 'save' else session,
                            'save' if failure == 'save' else 'OT715Machine', refuse)
        with pytest.raises(OSError, match='Cyberpoint reset refused'):
            session.restart_with_cyberpoint(phone, not enabled)
        assert guest_identity(phone) == before
        assert not phone.host_audio.closed
        assert phone.flash_bus._restore_gate.hook is not None
        if enabled:
            assert_game_views(phone, expected_overlays(phone))
    finally:
        state.dispose(phone)


@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.parametrize('damage', ['overlay_graph', 'physical_nor', 'physical_view', 'image_view'])
def test_matching_manifest_rejects_forged_game_graph_or_rom_views_and_keeps_active_guest(
        firmware, tmp_path, enabled, damage):
    saved = make_phone(firmware, tmp_path / 'forged', enabled=enabled)
    active = make_phone(firmware, tmp_path / 'active', enabled=enabled)
    try:
        opposite = ORIGINAL if enabled else ENABLED
        if damage == 'overlay_graph':
            if enabled:
                # The manifest still selects enabled, but its graph claims no
                # hack overlay while memory retains the enabled view.
                saved.flash_bus._array_overlays = tuple(
                    row for row in saved.flash_bus._array_overlays if row[0] != DESTINATION)
            else:
                # A disabled archive cannot acquire an undeclared game view.
                saved.flash_bus._array_overlays = ((DESTINATION, ENABLED),) + saved.flash_bus._array_overlays
        elif damage == 'physical_nor':
            saved.flash.data[DESTINATION - NOR_BASE] = ENABLED[0]
        elif damage == 'physical_view':
            # Check the whole transition map, including an unchanged neighbor.
            address = TRANSITION_MAP + 6
            value = saved.read(address, 1)[0] ^ 1
            saved.write(address, bytes((value,)))
        else:
            saved.write(IMAGE_BASE + DESTINATION - NOR_BASE, opposite)
        active.write(0x03074000, b'clean active guest retained')
        path = tmp_path / ('forged-' + damage + '.ppst')
        save_state(saved, path)
        before = guest_identity(active)
        # Matching settings force the graph/view validation path instead of
        # letting the ordinary opposite-setting identity check reject first.
        assert state.configuration(saved) == state.configuration(active)
        with pytest.raises(ValueError, match='virtual ARRAY overlay|physical NOR|saved Cyberpoint view'):
            load_state(active, path)
        assert guest_identity(active) == before
        assert not active.host_audio.closed
        if enabled:
            assert_game_views(active, expected_overlays(active))
        else:
            assert active.read(DESTINATION, 1) == ORIGINAL
    finally:
        state.dispose(active)
        state.dispose(saved)
