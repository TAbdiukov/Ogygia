"""Host Reset retains phone/card storage but executes the original reset vector."""
import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.session import restart_phone, restart_with_serial_cable, restart_without_serial_cable
from test_ot715_sim_integration import close, firmware  # noqa: F401


def test_reset_retires_standalone_audio_hooks_without_retiring_replacement(firmware, tmp_path):
    from ot715.state import dispose
    current = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
        profile=OT715Profile(sim_inserted=True, auto_power_on=False))
    try:
        for _ in range(2):
            old = current
            old_guard = old.dsp_mailbox.guard
            assert old_guard.vox_stream.hooks and old_guard.radio_transport.hooks
            assert old_guard.shutdown.hooks
            current = restart_phone(old)
            assert not old_guard.vox_stream.hooks and not old_guard.radio_transport.hooks
            assert not old_guard.shutdown.hooks
            assert old.host_audio.closed and not current.host_audio.closed
            assert current.dsp_mailbox.guard.vox_stream.hooks
            assert current.dsp_mailbox.guard.radio_transport.hooks
            assert current.dsp_mailbox.guard.shutdown.hooks
            assert current.time == 0 and current.cpu.reg(15) == 0
            # Repeated retirement is harmless and cannot touch the new CPU hooks.
            old_guard.vox_stream.close()
            old_guard.radio_transport.close()
            old_guard.shutdown.close()
            assert current.dsp_mailbox.guard.vox_stream.hooks
            assert current.dsp_mailbox.guard.radio_transport.hooks
    finally:
        dispose(current)


@pytest.mark.parametrize('failure', ['save', 'construct'])
def test_failed_reset_keeps_standalone_audio_hooks_owned(firmware, tmp_path, monkeypatch, failure):
    from ot715 import session
    from ot715.state import dispose
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
        profile=OT715Profile(auto_power_on=False))
    try:
        guard = machine.dsp_mailbox.guard
        before = (tuple(guard.vox_stream.hooks), tuple(guard.radio_transport.hooks))
        def refuse(*args, **kwargs):
            raise OSError('reset refused')
        monkeypatch.setattr(machine.flash if failure == 'save' else session,
                            'save' if failure == 'save' else 'OT715Machine', refuse)
        with pytest.raises(OSError, match='reset refused'):
            restart_phone(machine)
        assert (tuple(guard.vox_stream.hooks), tuple(guard.radio_transport.hooks)) == before
        assert not machine.host_audio.closed
    finally:
        dispose(machine)


@pytest.mark.parametrize('mode', ['absent', 'inserted', 'strict'])
@pytest.mark.parametrize('read_only', [False, True])
def test_phone_reset_preserves_committed_storage_and_card_without_volatile_state(
        firmware, tmp_path, mode, read_only):
    original = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
        nvram=tmp_path / 'phone.nv', read_only_nvram=read_only, fresh_nvram=True,
        profile=OT715Profile(factory_resource_fallback=mode != 'strict',
                            sim_inserted=mode == 'inserted', auto_power_on=False))
    current = original
    try:
        # Already committed data models a user setting. Flash command semantics
        # are covered separately; this test checks ownership across Reset.
        saved = bytes(original.flash.data[0x200:0x208])
        if mode != 'strict':  # Strict default deliberately has no writable NOR range.
            saved = bytes(value & 0x55 for value in saved)
            original.flash.data[0x200:0x208] = saved
            original.flash.dirty = True
        original.display.counts['main'] = 9
        original.write(0x1000, b'old volatile RAM')
        if original.sim_card:
            original.sim_card.files[0x6F46] = b'\0Saved operator'
            original.sim_card.pin_required = True
            original.sim_card.pin_verified = True
        current = restart_phone(original)
        assert current is not original
        assert original.poll_reads._wait_gate.hook is None
        assert current.poll_reads._wait_gate.hook is not None
        assert current.time == 0 and current.cpu.reg(15) == 0
        assert current.read(0x1000, 16) == bytes(16)
        assert current.flash.data[0x200:0x208] == saved
        assert current.read(current.flash.base + 0x200, 8) == saved
        assert current.flash.read_only is read_only
        assert current.display.counts['main'] == 9
        assert current.profile.factory_resource_fallback is (mode != 'strict')
        if mode == 'strict':
            assert current.sim_card is None
        else:
            assert current.sim_card.inserted is (mode == 'inserted')
            assert current.sim_card.files[0x6F46] == b'\0Saved operator'
            assert current.sim_card.files is not original.sim_card.files
            assert not current.sim_card.pin_verified
            assert current.sim_card.transactions == current.sim_card.resets == 0
        assert current.run(1, quantum=1 if mode == 'strict' else 2) == 'budget_exhausted'
        assert current.cpu.reg(15) == 0x03C005B0
    finally:
        close(current)


def test_reset_save_failure_preserves_original_machine(firmware, tmp_path, monkeypatch):
    from ot715 import session
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')
    try:
        before = machine.cpu.snapshot()

        def refuse():
            raise OSError('cannot save phone settings')

        monkeypatch.setattr(machine.flash, 'save', refuse)
        monkeypatch.setattr(session, 'OT715Machine', lambda *args, **kwargs:
                            pytest.fail('No replacement before a successful save'))
        with pytest.raises(OSError, match='cannot save'):
            restart_phone(machine)
        assert machine.cpu.snapshot() == before
        assert machine.flash_bus._restore_gate.hook is not None
    finally:
        close(machine)


@pytest.mark.parametrize('stale_state', [b'not valid JSON', b'{"format":"obsolete-nor-state"}'])
def test_read_only_fresh_reset_uses_current_committed_bytes_not_stale_state(
        firmware, tmp_path, stale_state):
    state = tmp_path / 'phone.nv'
    state.write_bytes(stale_state)
    original = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
        nvram=state, fresh_nvram=True, read_only_nvram=True,
        profile=OT715Profile(auto_power_on=False))
    current = original
    try:
        saved = bytes(value & 0x55 for value in original.flash.data[0x200:0x208])
        original.flash.data[0x200:0x208] = saved
        original.flash.dirty = True
        current = restart_phone(original)
        assert current is not original and current.flash.read_only
        assert current.flash.path == state and current.flash.dirty
        assert current.flash.data[0x200:0x208] == saved
        assert current.read(current.flash.base + 0x200, 8) == saved
        assert state.read_bytes() == stale_state
        assert current.time == 0 and current.cpu.reg(15) == 0
        assert current.run(1, quantum=2) == 'budget_exhausted'
        assert current.cpu.reg(15) == 0x03C005B0
    finally:
        close(current)


def test_attach_serial_cable_restarts_native_guest_and_preserves_storage(firmware, tmp_path):
    from phoneemu.at_interfaces import ATInterfaceManager
    original = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
        nvram=tmp_path / 'phone.nv', fresh_nvram=True,
        profile=OT715Profile(sim_inserted=True, auto_power_on=False))
    current = original
    interfaces = ATInterfaceManager(original)
    try:
        assert interfaces.preparation_action('wired') == 'attach_at_cable_requested'
        saved = bytes(value & 0x55 for value in original.flash.data[0x200:0x208])
        original.flash.data[0x200:0x208] = saved
        original.flash.dirty = True
        original.sim_card.files[0x6F46] = b'\0Saved operator'
        current = restart_with_serial_cable(original)
        assert current.profile.serial_cable and current.profile.factory_resource_fallback
        assert current.profile.sim_inserted and current.flash.data[0x200:0x208] == saved
        assert current.sim_card.files[0x6F46] == b'\0Saved operator'
        assert current.serial_accessory_pins is not None
        assert current.factory_fallback.serial_accessory is not None
        assert current.time == 0 and current.cpu.reg(15) == 0
        assert interfaces.machine is current and original.at_interfaces is None
        assert interfaces.preparation_action('wired') == 'detach_at_cable_requested'
        assert interfaces.availability('wired') is None
        assert interfaces.state('wired')['endpoint'] == 'off'
        assert current.run(1, quantum=2) == 'budget_exhausted'
        assert current.cpu.reg(15) == 0x03C005B0
    finally:
        from ot715.state import dispose
        dispose(current)


@pytest.mark.parametrize('read_only', [False, True])
def test_serial_cable_attach_detach_cycles_reset_native_guest_and_close_endpoints(
        firmware, tmp_path, read_only):
    from phoneemu.at_interfaces import ATInterfaceManager
    from ot715.state import dispose
    current = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
        nvram=tmp_path / 'phone.nv', fresh_nvram=True, read_only_nvram=read_only,
        profile=OT715Profile(sim_inserted=True, auto_power_on=False))
    interfaces = ATInterfaceManager(current)
    saved = bytes(value & 0x55 for value in current.flash.data[0x200:0x208])
    current.flash.data[0x200:0x208] = saved
    current.flash.dirty = True
    current.sim_card.files[0x6F46] = b'\0Saved operator'
    try:
        for _ in range(2):
            old = current
            old_profile = old.profile
            current = restart_with_serial_cable(old)
            assert old.profile is old_profile and not old.profile.serial_cable
            assert current.profile.serial_cable
            address = interfaces.enable_socket('wired', host='127.0.0.1', port=0)
            endpoint = interfaces._endpoints['wired'][1]
            assert address[1] and not endpoint.closed
            current.wired_serial.rx_wire.extend(b'old input')
            old = current
            old_profile = old.profile
            current = restart_without_serial_cable(old)
            assert old.profile is old_profile and old.profile.serial_cable
            assert not current.profile.serial_cable
            assert endpoint.closed and interfaces.state('wired')['endpoint'] == 'off'
            assert interfaces.machine is current and old.at_interfaces is None
            assert interfaces.preparation_action('wired') == 'attach_at_cable_requested'
            assert current.time == 0 and current.cpu.reg(15) == 0
            assert not current.wired_serial.rx_wire and not current.wired_serial.rx
            assert current.flash.data[0x200:0x208] == saved
            assert current.flash.read_only is read_only
            assert current.sim_card.files[0x6F46] == b'\0Saved operator'
            assert current.sim_card.files is not old.sim_card.files
            assert current.run(1, quantum=2) == 'budget_exhausted'
            assert current.cpu.reg(15) == 0x03C005B0
    finally:
        dispose(current)


@pytest.mark.parametrize('failure', ['save', 'construct'])
def test_cable_detach_failure_preserves_attached_guest_and_active_endpoint(
        firmware, tmp_path, monkeypatch, failure):
    from ot715 import session
    from phoneemu.at_interfaces import ATInterfaceManager
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
        profile=OT715Profile(serial_cable=True, auto_power_on=False))
    interfaces = ATInterfaceManager(machine)
    try:
        interfaces.enable_socket('wired', host='127.0.0.1', port=0)
        endpoint = interfaces._endpoints['wired'][1]
        before, profile = machine.cpu.snapshot(), machine.profile

        def refuse(*args, **kwargs):
            raise OSError('cannot save or reconstruct phone')

        if failure == 'save':
            monkeypatch.setattr(machine.flash, 'save', refuse)
        else:
            monkeypatch.setattr(session, 'OT715Machine', refuse)
        with pytest.raises(OSError, match='cannot save or reconstruct'):
            restart_without_serial_cable(machine)
        assert machine.profile is profile and profile.serial_cable
        assert machine.cpu.snapshot() == before
        assert interfaces.machine is machine and machine.at_interfaces is interfaces
        assert interfaces.state('wired')['endpoint'] == 'socket' and not endpoint.closed
    finally:
        from ot715.state import dispose
        dispose(machine)


def test_detach_session_does_not_require_factory_compatibility(monkeypatch):
    from types import SimpleNamespace
    from ot715 import session
    calls = []
    machine = SimpleNamespace(profile=SimpleNamespace(factory_resource_fallback=False,
                                                     serial_cable=True), sim_card=None)
    monkeypatch.setattr(session, '_restart', lambda *args, **kwargs:
                        calls.append((args, kwargs)) or 'replacement')
    assert restart_without_serial_cable(machine) == 'replacement'
    assert calls == [((machine, False), {'sim_action': False, 'serial_cable': False})]
