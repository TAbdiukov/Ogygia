"""Startup observer/lifecycle fixtures and separately named original-reset evidence."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import zipfile

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR

from ot756.machine import OT756Machine
from ot756.power import BASE, ENTRY_LR, OFF_PC, POLL_LR, PREPARE_PC, STATUS, STATUS_PC
from ot756.profile import OT756Profile
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401


ADMISSION, ACCEPTED_FLAG, CONTACT = 0x03B48F5C, 0x031680BE, 22


@pytest.fixture
def held_machine(firmware, tmp_path):
    return OT756Machine(firmware,
        OT756Profile(hold_startup_contact=True, startup_latch=0x10),
        output=tmp_path / 'session', fresh=True, read_only=True)


def cpu_state(machine):
    return export_context(machine.cpu.save(), machine.cpu)


def ram_digest(machine):
    digest = sha256()
    for region in machine.memory.descriptors:
        if 'w' in region.permissions:
            digest.update(region.base.to_bytes(4, 'little'))
            digest.update(machine.read(region.base, region.size))
    return digest.hexdigest()


def live_state(machine):
    return (cpu_state(machine), ram_digest(machine), machine.flash.snapshot(),
            list(machine.board.keypad.contacts), machine.startup_contact_phase,
            deepcopy(machine.milestones), deepcopy(machine.board.power.summary()))


def enter_instruction(machine, pc, lr=None):
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    if lr is not None:
        machine.cpu.set_reg(14, lr)
    machine.cpu.branch(pc | 1)


def original_accepted_store_fixture(machine):
    """Manually enter one original STRH; this is not native startup admission."""
    for mode in (0x11, 0x12, 0x17, 0x1B):
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000020 | mode)
        machine.cpu.set_reg(13, 0x41000 + mode * 0x100)
        machine.cpu.set_reg(14, 0x03004001 + mode * 0x100)
        machine.uc.reg_write(UC_ARM_REG_SPSR, 0xA0000013 + mode)
    enter_instruction(machine, 0x03B48F5A)
    machine.cpu.set_reg(0, 1)
    machine.cpu.set_reg(5, ACCEPTED_FLAG - 2)
    machine.cpu.set_reg(13, 0x2A00)
    machine.cpu.run(1)
    assert machine.cpu.reg(15) == ADMISSION
    assert machine.read(ACCEPTED_FLAG, 2) == b'\x01\x00'
    assert machine.last_instruction == (0x03B48F5A, 2)
    assert 'STARTUP_ADMISSION' not in machine.milestones


def observe_controlled_admission(machine):
    original_accepted_store_fixture(machine)
    machine.stop_at = 'STARTUP_ADMISSION'
    before = cpu_state(machine), ram_digest(machine)
    machine.cpu.run(1)  # The pre-instruction observer stops before original POP.
    assert (cpu_state(machine), ram_digest(machine)) == before
    assert machine.pending == ('stop', 'STARTUP_ADMISSION')
    machine.pending = None  # Same consumption performed by the normal run loop.


def prepare_off_fixture(machine):
    """Controlled power endpoint sequence; original reset is tested separately."""
    stack = 0x29EC
    machine.cpu.set_reg(13, stack)
    machine.w32(stack + 12, ENTRY_LR)
    machine.cpu.set_reg(4, 0x060028C0)
    machine.cpu.set_reg(5, BASE)
    machine.board.configuration[BASE] = 0x14
    machine.board.interrupts.depth = 2
    enter_instruction(machine, PREPARE_PC, ENTRY_LR)
    machine.board.power.write(BASE, 2, 0x10)
    machine.board.interrupts.depth = 1
    machine.board.power.advance(2)
    enter_instruction(machine, STATUS_PC, POLL_LR)
    assert machine.board.power.read(STATUS, 2) == 0
    machine.cpu.set_reg(0, 1)
    enter_instruction(machine, OFF_PC, POLL_LR)


def test_configured_contact_and_cancelled_input_survive_load_without_reassertion(held_machine, tmp_path):
    machine = held_machine
    assert machine.startup_contact_phase == 'held' and machine.board.keypad.contacts == [CONTACT]
    path = tmp_path / 'held-contact.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.board.keypad.machine is restored and restored.board.power.machine is restored
    assert restored.board.keypad.firmware is restored.firmware
    assert live_state(restored) == live_state(machine)
    restored.board.keypad.set_contact(4, 2, False)  # A legitimate early user cancellation.
    cancelled = tmp_path / 'cancelled-contact.ppst'
    save_state(restored, cancelled)
    resumed = load_state(restored, cancelled)
    assert resumed.startup_contact_phase == 'held' and resumed.board.keypad.contacts == []
    reset = resumed.reset()
    assert reset.startup_contact_phase == 'held' and reset.board.keypad.contacts == [CONTACT]
    assert reset.board.power.phase == 'idle' and reset.cpu.reg(15) == 0
    assert resumed.board.keypad.contacts == []


def test_passive_admission_boundary_releases_only_contact_and_preserves_guest_state(held_machine):
    machine = held_machine
    machine.board.keypad.set_contact(1, 1, True)
    observe_controlled_admission(machine)
    assert machine.startup_contact_phase == 'released-native-admission'
    assert machine.board.keypad.contacts == [6]
    assert machine.milestones == {'STARTUP_ADMISSION': True}
    assert machine.read(ACCEPTED_FLAG, 2) == b'\x01\x00'


def test_recorded_admission_does_not_own_native_flag_forever_or_repress_user_input(held_machine, tmp_path):
    machine = held_machine
    observe_controlled_admission(machine)
    # A history record must not impose immutable RAM or forbid a later contact.
    machine.write(ACCEPTED_FLAG, b'\x00\x00')
    machine.board.keypad.set_contact(4, 2, True)
    path = tmp_path / 'later-contact.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.startup_contact_phase == 'released-native-admission'
    assert restored.milestones['STARTUP_ADMISSION'] is True
    assert restored.read(ACCEPTED_FLAG, 2) == b'\x00\x00'
    assert restored.board.keypad.contacts == [CONTACT]


@pytest.mark.parametrize('corruption', ['predecessor', 'arm-state', 'width', 'original-code'])
def test_admission_boundary_guard_failure_cannot_release_the_contact(held_machine, corruption):
    machine = held_machine
    original_accepted_store_fixture(machine)
    width = 2
    if corruption == 'predecessor': machine.last_instruction = (0x03B48F58, 2)
    elif corruption == 'arm-state': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000013)
    elif corruption == 'width': width = 4
    else: machine.write(0x03B48F40, bytes(2))
    before = cpu_state(machine), ram_digest(machine)
    with pytest.raises(Trap, match='startup-admission boundary guard'):
        machine._instruction(machine.uc, ADMISSION, width, None)
    assert (cpu_state(machine), ram_digest(machine)) == before
    assert machine.board.keypad.contacts == [CONTACT]
    assert machine.startup_contact_phase == 'held' and not machine.milestones


def test_power_off_observer_stops_after_original_command_without_claiming_home(held_machine, tmp_path):
    machine = held_machine
    prepare_off_fixture(machine)
    before = cpu_state(machine), ram_digest(machine)
    assert machine.run(1, quantum=2) == 'POWER_OFF'
    expected = deepcopy(before[0])
    expected['pc'] = 0x03B427B0
    assert (cpu_state(machine), ram_digest(machine)) == (expected, before[1])
    assert machine.pending is None and machine.board.power.phase == 'off'
    assert machine.milestones == {'POWER_OFF': True}
    stopped = live_state(machine), machine.requested_instructions, machine.quanta
    assert machine.run(3) == 'POWER_OFF'
    assert (live_state(machine), machine.requested_instructions, machine.quanta) == stopped
    path = tmp_path / 'off.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    assert restored.run(1) == 'POWER_OFF'
    assert restored.board.power.machine is restored
    assert restored.board.power.phase == 'off' and 'HOME' not in restored.milestones
    reset = restored.reset()
    assert reset.board.power.phase == 'idle' and reset.board.power.owner is None
    assert reset.cpu.reg(15) == 0 and not reset.milestones


def test_external_original_cold_reset_reaches_native_power_off_not_home(firmware, tmp_path):
    machine = OT756Machine(firmware, output=tmp_path, fresh=True, read_only=True)
    assert machine.run(10000) == 'POWER_OFF'
    assert machine.cpu.reg(15) == 0x03B427B0 and machine.cpu.cpsr & 0x3F == 0x33
    assert machine.profile.startup_latch == 0 and not machine.profile.hold_startup_contact
    assert machine.milestones['POWER_OFF'] is True and 'STARTUP_ADMISSION' not in machine.milestones
    assert machine.rom_library.calls >= 8
    # Default board-control SPI owns these native startup wire exchanges.
    # Its calls counter advances only on original completed-transfer cleanup.
    assert machine.board.serial.adc.calls >= 6
    assert machine.board.serial.transfer_count == 0
    assert machine.board.serial.adc.phase == 'idle' and machine.board.serial.adc.pending is None
    assert machine.pending is None and not machine.flash.path.exists()
    before = live_state(machine), machine.requested_instructions, machine.quanta
    assert machine.run(100) == 'POWER_OFF'
    assert (live_state(machine), machine.requested_instructions, machine.quanta) == before
    reset = machine.reset()
    assert reset.board.power.phase == 'idle' and reset.board.power.pending is None
    assert reset.flash.sectors == machine.flash.sectors and reset.flash.path == machine.flash.path
    assert reset.cpu.reg(15) == 0 and not reset.milestones


@pytest.mark.parametrize('corruption', ['phase-value', 'unowned-phase', 'release-without-admission',
    'held-after-admission', 'false-milestone', 'unknown-milestone', 'keypad-owner',
    'power-owner', 'off-with-idle-power'])
def test_malformed_startup_archive_rejects_before_live_session_effects(held_machine, tmp_path, corruption):
    machine = held_machine
    path = tmp_path / 'valid-startup.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    nodes = manifest['graph']['nodes']
    core = next(node for node in nodes if node.get('cls') == 'ot756.machine.OT756Machine')
    milestones = nodes[core['attrs']['milestones']['ref']]
    if corruption == 'phase-value': core['attrs']['startup_contact_phase'] = 'invalid'
    elif corruption == 'unowned-phase': core['attrs']['startup_contact_phase'] = 'unused'
    elif corruption == 'release-without-admission': core['attrs']['startup_contact_phase'] = 'released-native-admission'
    elif corruption == 'held-after-admission': milestones['items'] = [['STARTUP_ADMISSION', True]]
    elif corruption == 'false-milestone': milestones['items'] = [['RESET_VECTOR', False]]
    elif corruption == 'unknown-milestone': milestones['items'] = [['HOME', True]]
    elif corruption in ('keypad-owner', 'power-owner'):
        name = 'ot756.keypad.Keypad' if corruption == 'keypad-owner' else 'ot756.power.PowerControl'
        owner = next(node for node in nodes if node.get('cls') == name)
        board = next(i for i, node in enumerate(nodes) if node.get('cls') == 'ot756.board.Board')
        owner['attrs']['machine'] = {'ref': board}
    else: milestones['items'] = [['POWER_OFF', True]]
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path / 'invalid-startup.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    before = live_state(machine)
    with pytest.raises(ValueError, match='OT756'):
        load_state(machine, bad)
    assert live_state(machine) == before and not machine.flash.path.exists()


@pytest.mark.parametrize('corruption', ['pc', 'mode'])
def test_saved_power_off_requires_its_native_terminal_cpu_boundary(held_machine, tmp_path, corruption):
    machine = held_machine
    prepare_off_fixture(machine)
    assert machine.run(1, quantum=2) == 'POWER_OFF'
    path = tmp_path / 'terminal.ppst'
    save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    if corruption == 'pc': manifest['cpu']['pc'] += 2
    else: manifest['cpu']['cpsr'] = (manifest['cpu']['cpsr'] & ~31) | 0x12
    members['manifest.json'] = json.dumps(manifest).encode()
    bad = tmp_path / 'invalid-terminal.ppst'
    with zipfile.ZipFile(bad, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    before = live_state(machine)
    with pytest.raises(ValueError, match='power-off boundary'):
        load_state(machine, bad)
    assert live_state(machine) == before
