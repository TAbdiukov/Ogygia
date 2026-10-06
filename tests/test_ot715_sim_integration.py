"""OT-only local-card configuration, host controls and real-reset ownership."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot715.display import OT715Display, OT715Window
from ot715.input import Keypad
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.session import restart_with_sim
from phoneemu.sim_card import DEFAULT_OPERATOR_NAME


@pytest.mark.parametrize('fields', [
    {'sim_inserted': 1}, {'sim_inserted': 'yes'}, {'sim_operator_name': ''},
    {'sim_operator_name': 'x' * 17}, {'sim_operator_name': 'Test\n'},
    {'sim_operator_name': 'Test%'}, {'sim_operator_name': 'é'},
    {'sim_inserted': True, 'factory_resource_fallback': False},
])
def test_sim_profile_rejects_invalid_or_unavailable_local_identity(fields):
    with pytest.raises(ValueError):
        OT715Profile(**fields)


@pytest.fixture
def firmware():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original image')
    return Path(filename)


def close(machine):
    machine.flash_bus.close()
    if machine.factory_fallback is not None:
        machine.factory_fallback.close()
    if machine.power_idle is not None:
        machine.power_idle.close()


@pytest.mark.parametrize('inserted', [False, True])
def test_machine_owns_card_routes_only_source8_and_advances_original_reset(firmware, tmp_path, inserted):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                            profile=OT715Profile(sim_inserted=inserted, auto_power_on=False))
    try:
        assert machine.sim_card is machine.aux_serial.card
        assert machine.sim_card.inserted is inserted
        assert machine.sim_card.operator_name == DEFAULT_OPERATOR_NAME
        assert machine.sim_card.transactions == machine.sim_card.resets == 0
        machine.aux_serial.irq(True)
        assert machine.irq.pending == 1 << 8
        machine.aux_serial.irq(False)
        assert machine.irq.pending == 0
        assert machine.run(1, quantum=2) == 'budget_exhausted'
        assert machine.cpu.reg(15) == 0x03C005B0
        assert machine.aux_serial.ticks == machine.time == 1
        assert machine.sim_card.resets == 0  # Insertion alone does not fabricate ATR.
        assert machine.snapshot()['sim']['inserted'] is inserted
    finally:
        close(machine)


def test_strict_machine_has_no_card_backend(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python',
                            profile=OT715Profile(factory_resource_fallback=False))
    try:
        assert machine.sim_card is machine.aux_serial.card is None
        assert machine.snapshot()['sim'] == {'enabled': False}
        with pytest.raises(ValueError, match='local card'):
            restart_with_sim(machine, True)
    finally:
        close(machine)


@pytest.mark.parametrize('read_only', [False, True])
def test_sim_restart_preserves_committed_nor_card_files_and_capture_sequence(firmware, tmp_path, read_only):
    state = tmp_path / 'phone.nv'
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python', nvram=state,
                            fresh_nvram=True, read_only_nvram=read_only,
                            profile=OT715Profile(auto_power_on=False))
    current = machine
    try:
        # Seed already committed persistent state; the NOR device's command
        # lifecycle has separate tests. Reset must not lose these bytes.
        offset = 0x200
        value = bytes(byte & 0x55 for byte in machine.flash.data[offset:offset + 8])
        machine.flash.data[offset:offset + 8] = value
        machine.flash.dirty = True
        machine.display.counts['main'] = 7
        machine.sim_card.files[0x6F46] = b'\x00Test changed file'
        machine.sim_card.pin_required = True
        machine.sim_card.pin_verified = True
        machine.write(0x1000, b'old volatile RAM')
        current = restart_with_sim(machine, True)
        assert current is not machine and current.sim_card.inserted
        assert current.cpu.reg(15) == 0 and current.time == 0
        assert current.read(0x1000, 16) == bytes(16)
        assert current.flash.data[offset:offset + 8] == value
        assert current.read(current.flash.base + offset, 8) == value
        assert current.flash.read_only is read_only
        assert current.display.counts['main'] == 7
        assert current.sim_card.files[0x6F46] == b'\x00Test changed file'
        assert current.sim_card.files is not machine.sim_card.files
        assert not current.sim_card.pin_verified
        assert current.sim_card.transactions == current.sim_card.resets == 0
        assert state.exists() is not read_only
        assert current.run(1, quantum=2) == 'budget_exhausted'
        assert current.cpu.reg(15) == 0x03C005B0
    finally:
        close(current)


@pytest.mark.parametrize('inserted', [False, True])
def test_f9_requests_visible_sim_restart_without_fabricating_key_or_card_event(tmp_path, monkeypatch, inserted):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    card = SimpleNamespace(inserted=inserted, operator_name='Test')
    keypad = Keypad()
    window = OT715Window(OT715Display(tmp_path), keypad, scale=1, sim=card)
    try:
        pg = window.pg
        assert window.sim_label == ('Eject SIM (F9)' if inserted else 'Insert SIM (F9)')
        assert window.sim_operator_name == 'Test'
        assert 'Alcatel OT-715' in pg.display.get_caption()[0]
        for _ in range(2):
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_F9, unicode=''))
        assert window.pump()
        assert window.status.startswith('Restarting phone')
        assert window.take_action() == ('eject_sim_requested' if inserted else 'insert_sim_requested')
        assert window.take_action() is None
        assert not keypad.pressed
        assert card.inserted is inserted
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_F9, unicode=''))
        assert window.pump() and window.take_action() is None
    finally:
        window.close()


def test_machine_yields_restart_before_executing_another_guest_instruction(firmware, tmp_path):
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')
    try:
        ui = SimpleNamespace(pump=lambda: True, take_action=lambda: 'insert_sim_requested')
        assert machine.run(20, ui=ui) == 'insert_sim_requested'
        assert machine.cpu.reg(15) == 0 and machine.time == 0
    finally:
        close(machine)


@pytest.mark.parametrize('queued_keyup', [False, True])
def test_f9_latch_and_event_queue_survive_phone_rebind(tmp_path, monkeypatch, queued_keyup):
    monkeypatch.setenv('SDL_VIDEODRIVER', 'dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER', 'dummy')
    old_keypad, new_keypad = Keypad(), Keypad()
    old_card = SimpleNamespace(inserted=False, operator_name='Test')
    new_card = SimpleNamespace(inserted=True, operator_name='Test')
    display = OT715Display(tmp_path)
    window = OT715Window(display, old_keypad, scale=1, sim=old_card)
    try:
        pg = window.pg
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_1, unicode='1'))
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_F9, unicode=''))
        assert window.pump()
        assert old_keypad.pressed
        assert window.take_action() == 'insert_sim_requested'
        if queued_keyup:
            pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_F9))
        window.rebind(OT715Display(tmp_path), new_keypad, sim=new_card)
        assert not old_keypad.pressed and not new_keypad.pressed
        assert window.sim_label == 'Eject SIM (F9)'
        assert window._sim_key_down
        if not queued_keyup:
            pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_F9, unicode='', repeat=True))
            assert window.pump() and window.take_action() is None
            pg.event.post(pg.event.Event(pg.KEYUP, key=pg.K_F9))
        assert window.pump() and not window._sim_key_down
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_F9, unicode=''))
        assert window.pump() and window.take_action() == 'eject_sim_requested'
        window.rebind(display, old_keypad, sim=old_card)
        pg.event.post(pg.event.Event(pg.WINDOWFOCUSLOST))
        assert window.pump() and not window._sim_key_down
        pg.event.post(pg.event.Event(pg.KEYDOWN, key=pg.K_F9, unicode=''))
        assert window.pump() and window.take_action() == 'insert_sim_requested'
        assert not old_keypad.pressed and not new_keypad.pressed
    finally:
        window.close()


def test_failed_nor_save_does_not_replace_machine_or_change_card_presence(firmware, tmp_path, monkeypatch):
    from ot715 import session
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')
    try:
        before = machine.cpu.snapshot()
        def failed_save():
            raise OSError('state cannot be saved')
        monkeypatch.setattr(machine.flash, 'save', failed_save)
        monkeypatch.setattr(session, 'OT715Machine', lambda *args, **kwargs:
                            pytest.fail('Must preserve the old machine when saving fails'))
        with pytest.raises(OSError, match='state cannot be saved'):
            restart_with_sim(machine, True)
        assert not machine.sim_card.inserted
        assert machine.cpu.snapshot() == before
        assert machine.flash_bus._restore_gate.hook is not None
    finally:
        close(machine)
