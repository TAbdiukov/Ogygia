"""Prepared playback selection never invents a missing live request history."""
from collections import deque
import copy
from dataclasses import replace
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.machine import OT208Machine
from ot208.virtual_initial_playback_ack import VirtualInitialPlaybackAck
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine


ADDRESS, READ_PC = 0x5800041C, 0x08188112


@pytest.fixture
def playback_machine(create_machine):
    base_profile = create_machine().profile
    def create(*, selected=False, captured=False):
        machine = OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],
            replace(base_profile, playback_ack_policy='virtual-initial-ack' if selected else 'strict',
                wt_stop_policy='strict', keytone_start_policy='strict', second_wt_stop_policy='strict',
                second_keytone_start_policy='strict', third_wt_stop_policy='strict',
                keytone_cycle_policy='strict'))
        if not captured:
            return machine
        capture = os.environ.get('OT208_PLAYBACK_ACK_CHECKPOINT')
        if not capture:
            pytest.skip('external complete native playback-poll checkpoint is not configured')
        root = Path(capture)
        assert not (root / 'INVALID-CAPTURE.json').exists()
        diagnostic = json.loads((root / 'diagnostic.json').read_text())
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'actual native playback-poll RAM')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'actual native playback-poll SRAM')
        machine.write(0, (root / 'low-ram.bin').read_bytes())
        machine.write(0x40000000, (root / 'sram.bin').read_bytes())
        state, sherif = diagnostic['known_mcu_sherif'], machine.board.sherif
        sherif._words = {int(address, 16): value for address, value
            in json.loads((root / 'sherif-authored-words.json').read_text()).items()}
        sherif._known_masks = dict.fromkeys(sherif._words, 0xFFFF)
        for address, partial in state['partial_words'].items():
            sherif._words[int(address)] = partial['representative']
            sherif._known_masks[int(address)] = partial['known_mask']
        sherif.active = state['active']
        sherif.counts = copy.deepcopy(state['counts'])
        sherif.seed_sources = copy.deepcopy(state['seed_sources'])
        sherif.last_readiness = state['last_readiness']
        sherif.recent = deque(copy.deepcopy(state['recent']), maxlen=64)
        # Frozen captured parent metadata restores the established handoff.
        # It supplies no response or new word; the authoritative map is real.
        parents = [copy.deepcopy(diagnostic[key]) for key in
            ('dsp_boot_peer', 'dsp_configuration', 'dsp_audio_configuration', 'opaque_dsp_word')]
        sherif._state_callbacks = tuple(lambda state=state: copy.deepcopy(state) for state in parents)
        assert json.loads(json.dumps(sherif.snapshot())) == state
        afe, before_afe = machine.afe_pending_audio_start, diagnostic['afe_pending_audio_start']
        afe._start = copy.deepcopy(before_afe['captured_start'])
        afe._config_read = copy.deepcopy(before_afe['captured_configuration_read'])
        afe._config_write = copy.deepcopy(before_afe['captured_configuration_reassert'])
        machine.board.config.update({int(address, 16): value for address, value
            in diagnostic['afe_configuration']['registers'].items()})
        machine.vbi_pending_audio_notification._request = copy.deepcopy(
            diagnostic['vbi_pending_audio_notification']['captured_request'])
        machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
        for register, value in enumerate(diagnostic['registers']['registers']):
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(READ_PC | 1)
        return machine
    return create


def test_explicit_strict_constructor_has_no_playback_input(playback_machine):
    machine = playback_machine()
    assert machine.profile.playback_ack_policy == 'strict'
    assert machine.virtual_initial_playback_ack is None


def test_explicit_constructor_binds_real_owners_but_rejects_unobserved_request(playback_machine):
    machine = playback_machine(selected=True)
    owner = machine.virtual_initial_playback_ack
    assert isinstance(owner, VirtualInitialPlaybackAck) and owner.enabled
    machine.cpu.branch(READ_PC | 1)
    before = owner.snapshot()
    with pytest.raises(Trap):
        machine.board.read(ADDRESS, 2)
    assert owner.snapshot() == before and before['issued_test_inputs'] == 0


def test_actual_strict_native_poll_reads_its_authored_busy_one_without_acknowledgement(playback_machine):
    machine = playback_machine(captured=True)
    assert machine.board.sherif.known_words[ADDRESS] == 1
    low, sram = machine.read(0, 0x100000), machine.read(0x40000000, 0xA000)
    irq = machine.interrupts.snapshot()

    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_pending_playback_read_one')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=READ_PC + 2, end=READ_PC + 2)
    try:
        assert CoreMachine.run(machine, 1, quantum=100) == 'native_pending_playback_read_one'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(0) == 1
    assert [(row['address'], row['width'], row['value']) for row in machine.board.accesses] == [(ADDRESS, 2, 1)]
    assert machine.board.sherif.known_words[ADDRESS] == 1
    assert machine.virtual_initial_playback_ack is None
    assert machine.read(0, 0x100000) == low and machine.read(0x40000000, 0xA000) == sram
    assert machine.interrupts.snapshot() == irq


def test_actual_held_poll_cannot_reconstruct_a_rolled_off_request(playback_machine):
    machine = playback_machine(selected=True, captured=True)
    owner = machine.virtual_initial_playback_ack
    owner.enabled = False
    before = owner.snapshot()
    state = (machine.board.sherif.snapshot(), machine.afe_pending_audio_start.snapshot(),
        machine.vbi_pending_audio_notification.snapshot(), machine.cpu.snapshot(),
        machine.read(0, 0x100000), machine.read(0x40000000, 0xA000))
    with pytest.raises(Trap, match='history is missing'):
        owner.capture_existing_request()
    assert owner.snapshot() == before
    assert (machine.board.sherif.snapshot(), machine.afe_pending_audio_start.snapshot(),
        machine.vbi_pending_audio_notification.snapshot(), machine.cpu.snapshot(),
        machine.read(0, 0x100000), machine.read(0x40000000, 0xA000)) == state
