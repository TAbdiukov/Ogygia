"""The second real838 store routes before the retired first WT/VBI owners."""
from collections import deque
import copy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from ot208.vbi_pending_audio_notification import PORT, STORE_PC
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_vbi_second_audio_notification import second_vbi_evidence, second_vbi_fixture
from tests.test_ot208_afe_operation_reassert_machine import captured_operation_machine


def captured_second_vbi_machine(create_machine, f, monkeypatch, *, expected_control=3):
    root = Path(os.environ['OT208_SECOND_VBI_CHECKPOINT'])
    # Reuse the ordinary-memory/finished-parent restore chain with this same
    # complete checkpoint throughout. No earlier timed state is fabricated.
    monkeypatch.setenv('OT208_SECOND_UPSAMPLE_FIR_CHECKPOINT', str(root))
    monkeypatch.setenv('OT208_SECOND_MED_AFE_CHECKPOINT', str(root))
    parents = copy.copy(f)
    parents.analog = copy.deepcopy(f.diagnostic['analog_audio_power_request'])
    m = captured_operation_machine(create_machine, parents)
    operation = m.opaque_afe_audio_operation_reassert
    for attribute, key in (
            ('_issued', 'issued'), ('_completed', 'completed'),
            ('_board_op', 'operation_board_store_validated'), ('_global_op', 'operation_global_store_observed'),
            ('_config_read', 'configuration_read_verified'),
            ('_board_config', 'configuration_board_store_validated'), ('_global_config', 'configuration_global_store_observed')):
        setattr(operation, attribute, f.operation[key])
    assert operation.snapshot() == f.operation and not operation.sequence_pending

    first = m.vbi_pending_audio_notification
    first._request = copy.deepcopy(f.first['captured_request'])
    assert first.snapshot() == f.first
    # The first input is already spent. Restore its actual public history,
    # without manufacturing a past request age or a new eligibility cursor.
    ack_state = f.diagnostic['virtual_initial_playback_ack']
    ack = m.virtual_initial_playback_ack
    ack._request = copy.deepcopy(ack_state['request'])
    ack._issued = copy.deepcopy(ack_state['latest_input'])
    ack._invalidated_write = copy.deepcopy(ack_state['invalidating_native_write'])
    assert ack.snapshot() == ack_state
    sherif = m.board.sherif
    sherif._words = dict(f.words)
    sherif._known_masks = dict.fromkeys(f.words, 0xFFFF)
    for address, partial in f.sherif['partial_words'].items():
        address = int(address)
        sherif._words[address] = partial['representative']
        sherif._known_masks[address] = partial['known_mask']
    sherif.active = f.sherif['active']
    sherif.counts = copy.deepcopy(f.sherif['counts'])
    sherif.seed_sources = copy.deepcopy(f.sherif['seed_sources'])
    sherif.last_readiness = f.sherif['last_readiness']
    sherif.recent = deque(copy.deepcopy(f.sherif['recent']), maxlen=64)
    assert json.loads(json.dumps(sherif.snapshot())) == f.sherif
    assert m.afe_pending_audio_start.snapshot() == f.afe
    assert m.virtual_wt_stop_service.snapshot() == f.wt
    assert m.board.sherif.known_words[0x5800041C] == expected_control
    m.cpu.branch(STORE_PC | 1)
    return m


def test_constructor_binds_real_separate_completed_owner_and_original_pending_histories(create_machine):
    m = create_machine()
    owner = m.vbi_second_audio_notification
    assert owner._read == m.read
    assert owner._operation == m.opaque_afe_audio_operation_reassert.snapshot
    assert owner._second == m.dsp_second_upsample_fir_copy.snapshot
    assert owner._cycle == m.afe_med_configuration_cycle.snapshot
    assert owner._afe == m.afe_pending_audio_start.snapshot
    assert owner._first == m.vbi_pending_audio_notification.snapshot
    assert owner._wt == m.virtual_wt_stop_service.snapshot
    assert owner._sherif == m.board.sherif.snapshot
    before = owner.snapshot(), m.vbi_pending_audio_notification.snapshot()
    assert not owner.write_override(PORT, 2, 0x838, pc=STORE_PC, sp=0)
    assert (owner.snapshot(), m.vbi_pending_audio_notification.snapshot()) == before


def test_actual_single_store_routes_before_spent_wt_without_any_input_or_original_history_change(
        create_machine, second_vbi_fixture, monkeypatch):
    f = second_vbi_fixture
    m = captured_second_vbi_machine(create_machine, f, monkeypatch)
    owners = (m.opaque_afe_audio_operation_reassert, m.dsp_upsample_fir_copy, m.dsp_second_upsample_fir_copy,
              m.afe_med_configuration_cycle, m.afe_pending_audio_start, m.vbi_pending_audio_notification,
              m.virtual_wt_stop_service, m.analog_audio_power_request, m.board.sherif,
              m.dsp_runtime_request, m.virtual_initial_playback_ack, m.interrupts, m.keypad)
    before = [copy.deepcopy(owner.snapshot()) for owner in owners], copy.deepcopy(m.board.afe.backing)
    memory = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    events = []
    m.trace = lambda category, event, **fields: events.append(event)
    # The old token is still genuinely invalid from the new open. Routing
    # through it first would stop, rather than admit this second output.
    with pytest.raises(Trap):
        m.virtual_wt_stop_service.write_override(PORT, 2, 0x838, pc=STORE_PC, sp=f.regs[13])
    def stop(uc, pc, size, user):
        m.pending = ('stop', 'second_vbi_native_store_complete')
        uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=STORE_PC + 2, end=STORE_PC + 2)
    try:
        assert CoreMachine.run(m, 1, quantum=100) == 'second_vbi_native_store_complete'
    finally:
        m.uc.hook_del(hook)
    assert m.cpu.reg(15) == STORE_PC + 2
    assert [(row['address'], row['direction'], row['width'], row['value'], row['pc'])
            for row in m.board.accesses] == [(PORT, 'write', 2, 0x838, STORE_PC)]
    assert m.vbi_second_audio_notification.snapshot()['pending_notification']
    assert [e for e in events if e.startswith('native_second_vbi')] == ['native_second_vbi_audio_notification']
    assert before == ([owner.snapshot() for owner in owners], m.board.afe.backing)
    assert memory == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    assert m.board.sherif.known_words[0x5800041C] == 3 and PORT not in m.board.config
    state = m.vbi_second_audio_notification.snapshot()
    m.vbi_second_audio_notification.enabled = False
    m.cpu.branch(STORE_PC | 1)
    with pytest.raises(Trap): m.board.write(PORT, 2, 0x838)
    with pytest.raises(Trap): m.board.read(PORT, 2)
    assert m.vbi_second_audio_notification.snapshot() == dict(state, enabled=False)


@pytest.mark.parametrize('wrong', ['width', 'value'])
def test_rejected_second_store_cannot_mutate_prior_pending_requests_or_supply_control0(
        create_machine, second_vbi_fixture, monkeypatch, wrong):
    m = captured_second_vbi_machine(create_machine, second_vbi_fixture, monkeypatch)
    before = (m.vbi_second_audio_notification.snapshot(), m.vbi_pending_audio_notification.snapshot(),
              m.afe_pending_audio_start.snapshot(), m.virtual_wt_stop_service.snapshot(), m.board.sherif.snapshot(), m.interrupts.snapshot())
    with pytest.raises(Trap): m.board.write(PORT, 4 if wrong == 'width' else 2, 0x838 if wrong == 'width' else 0x839)
    assert before == (m.vbi_second_audio_notification.snapshot(), m.vbi_pending_audio_notification.snapshot(),
                      m.afe_pending_audio_start.snapshot(), m.virtual_wt_stop_service.snapshot(), m.board.sherif.snapshot(), m.interrupts.snapshot())
    assert m.board.sherif.known_words[0x5800041C] == 3
