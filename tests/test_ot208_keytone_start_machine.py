"""Isolated Board execution of the real first keypad-tone idle/request prefix."""
import copy
from dataclasses import replace
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_second_vbi_machine import captured_second_vbi_machine


ADDRESS, IDLE_PC, REQUEST_PC, POLL_PC, SLEEP_PC = (
    0x5800041C, 0x081880E6, 0x08188108, 0x08188112, 0x08188136)


@pytest.fixture(scope='module')
def keytone_board_evidence():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_KEYTONE_START_CHECKPOINT')
    if not image or not capture:
        pytest.skip('external unlocked image and complete real keytone idle checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    return root, load_unlocked(image)[0].data, diagnostic


def captured_keytone_machine(create_machine, evidence, monkeypatch):
    root, image, diagnostic = evidence
    monkeypatch.setenv('OT208_SECOND_VBI_CHECKPOINT', str(root))
    def sidecar(name):
        return json.loads((root / name).read_text())
    f = SimpleNamespace(image=image, diagnostic=diagnostic,
        low=bytearray((root / 'low-ram.bin').read_bytes()),
        sram=bytearray((root / 'sram.bin').read_bytes()),
        operation=sidecar('second-operation-echo-snapshot.json'),
        second=sidecar('second-native-fir-snapshot.json'),
        cycle=sidecar('second-med-cycle-snapshot.json'),
        afe=copy.deepcopy(diagnostic['afe_pending_audio_start']),
        first=copy.deepcopy(diagnostic['vbi_pending_audio_notification']),
        wt=copy.deepcopy(diagnostic['virtual_wt_stop_service']),
        sherif=copy.deepcopy(diagnostic['known_mcu_sherif']),
        words={int(k, 16): v for k, v in sidecar('sherif-authored-words.json').items()},
        regs=diagnostic['registers']['registers'][:])
    m = captured_second_vbi_machine(create_machine, f, monkeypatch)
    second_vbi = sidecar('second-vbi-output-snapshot.json')
    m.vbi_second_audio_notification._request = copy.deepcopy(second_vbi['captured_request'])
    assert m.vbi_second_audio_notification.snapshot() == second_vbi
    m.virtual_keytone_start.enabled = False  # Explicit isolated strict fixture.
    # The short CoreMachine replay restores the actual completed handoff
    # metadata; it does not reconstruct a live DSP peer or timed checkpoint.
    parents = [copy.deepcopy(diagnostic[key]) for key in
        ('dsp_boot_peer', 'dsp_configuration', 'dsp_audio_configuration', 'opaque_dsp_word')]
    m.board.sherif._state_callbacks = tuple(lambda state=state: copy.deepcopy(state) for state in parents)
    assert json.loads(json.dumps(m.board.sherif.snapshot())) == f.sherif
    m.cpu.branch(IDLE_PC | 1)
    assert m.cpu.reg(13) == 0x27FA4 and m.cpu.reg(5) == 0
    return m


def run_until(m, pc):
    def stop(uc, address, width, user):
        if m.pending is None:
            m.pending = ('stop', 'isolated_keytone_prefix_boundary')
        uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=pc, end=pc)
    try:
        assert CoreMachine.run(m, 1, quantum=100) == 'isolated_keytone_prefix_boundary'
    finally:
        m.uc.hook_del(hook)


def test_explicit_strict_constructor_keeps_candidate_disabled_and_binds_real_parents(create_machine):
    base = create_machine()
    m = OT208Machine(base.firmware.path, replace(base.profile, keytone_start_policy='strict',
        second_wt_stop_policy='strict', second_keytone_start_policy='strict',
        third_wt_stop_policy='strict', keytone_cycle_policy='strict'))
    owner = m.virtual_keytone_start
    assert m.profile.keytone_start_policy == 'strict' and not owner.enabled
    assert owner._read == m.read
    assert len(m._keytone_start_code_hooks) == 2
    before = owner.snapshot()
    assert owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=0) is None
    assert owner.snapshot() == before


def test_explicit_isolated_selection_still_delegates_earlier_startup(create_machine):
    base = create_machine()
    m = OT208Machine(base.firmware.path,
        replace(base.profile, keytone_start_policy='virtual-first-keytone-start'))
    owner = m.virtual_keytone_start
    assert owner.enabled
    before = owner.snapshot()
    assert owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=0) is None
    assert owner.snapshot() == before


def test_actual_idle_boundary_remains_diagnostic_while_candidate_is_disabled(
        create_machine, keytone_board_evidence, monkeypatch):
    m = captured_keytone_machine(create_machine, keytone_board_evidence, monkeypatch)
    before = (m.virtual_keytone_start.snapshot(), m.virtual_wt_stop_service.snapshot(),
              m.virtual_initial_playback_ack.snapshot(), m.board.sherif.snapshot())
    with pytest.raises(Trap): m.board.read(ADDRESS, 2)
    assert before == (m.virtual_keytone_start.snapshot(), m.virtual_wt_stop_service.snapshot(),
                      m.virtual_initial_playback_ack.snapshot(), m.board.sherif.snapshot())
    assert m.board.sherif.known_words[ADDRESS] == 3


def test_isolated_native_idle0_then_real_request1_then_retained_initial_poll1(
        create_machine, keytone_board_evidence, monkeypatch):
    m = captured_keytone_machine(create_machine, keytone_board_evidence, monkeypatch)
    owner = m.virtual_keytone_start
    owner.enabled = True  # Isolated candidate test, not active profile selection.
    old_ack = copy.deepcopy(m.virtual_initial_playback_ack.snapshot())
    before = (m.vbi_second_audio_notification.snapshot(), m.virtual_wt_stop_service.snapshot(),
              m.afe_pending_audio_start.snapshot(), m.interrupts.snapshot())
    memory = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    run_until(m, REQUEST_PC)
    assert m.cpu.reg(0) == 1 and m.board.sherif.known_words[ADDRESS] == 3
    assert [(r['direction'], r['value']) for r in m.board.accesses] == [('read', 0)]
    assert owner.snapshot()['issued_test_inputs'] == 1
    assert owner.snapshot()['recorded_native_requests'] == 0
    run_until(m, SLEEP_PC)
    assert m.cpu.reg(0) == 2 and m.cpu.reg(5) == 0
    assert m.board.sherif.known_words[ADDRESS] == 1
    state = owner.snapshot()
    assert state['issued_idle_inputs'] == state['recorded_native_requests'] == state['initial_authored_polls'] == 1
    assert state['issued_start_replies'] == 0
    assert state['native_sleep_call']['pc'] == SLEEP_PC and state['native_sleep_return'] is None
    assert [(r['address'], r['direction'], r['width'], r['value']) for r in m.board.accesses] == [
        (ADDRESS, 'read', 2, 0), (ADDRESS, 'write', 2, 1), (ADDRESS, 'read', 2, 1)]
    current_ack = m.virtual_initial_playback_ack.snapshot()
    assert current_ack['request'] == old_ack['request']
    assert current_ack['latest_input'] == old_ack['latest_input']
    assert current_ack['issued_test_inputs'] == 1
    assert current_ack['invalidating_native_write'] == dict(address=ADDRESS, width=2, value=1, pc=REQUEST_PC)
    assert before == (m.vbi_second_audio_notification.snapshot(), m.virtual_wt_stop_service.snapshot(),
                      m.afe_pending_audio_start.snapshot(), m.interrupts.snapshot())
    assert memory == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    # No actual native sleep return or response2 has been fabricated here.


def test_wrong_width_cannot_spend_idle_input_or_change_control(
        create_machine, keytone_board_evidence, monkeypatch):
    m = captured_keytone_machine(create_machine, keytone_board_evidence, monkeypatch)
    owner = m.virtual_keytone_start
    owner.enabled = True
    before = owner.snapshot(), m.board.sherif.snapshot(), m.virtual_wt_stop_service.snapshot()
    with pytest.raises(Trap): m.board.read(ADDRESS, 4)
    assert before == (owner.snapshot(), m.board.sherif.snapshot(), m.virtual_wt_stop_service.snapshot())
    assert m.board.sherif.known_words[ADDRESS] == 3
