"""Captured third audio packet uses one partial operation echo, not status."""
import copy

import pytest
from unicorn import UC_HOOK_CODE

from ot208.opaque_afe_audio_operation_reassert import OPERATION, CONFIGURATION, READ_PC, PATH
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_opaque_afe_audio_operation_reassert import operation_evidence, operation_fixture
from tests.test_ot208_afe_med_configuration_machine import captured_config_machine


def captured_operation_machine(create_machine, f):
    m = captured_config_machine(create_machine, f)
    cycle = m.afe_med_configuration_cycle
    cycle._records = copy.deepcopy(f.cycle['captured_accesses'])
    cycle._parents = f.cycle['predecessor_history_sha256']
    assert cycle.snapshot() == f.cycle
    m.cpu.branch(READ_PC | 1)
    return m


def test_constructor_binds_actual_pending_control_and_completed_med_cycle(create_machine):
    m = create_machine()
    owner = m.opaque_afe_audio_operation_reassert
    assert owner.backing is m.board.afe.backing
    assert owner._cycle == m.afe_med_configuration_cycle.snapshot
    assert owner._afe == m.afe_pending_audio_start.snapshot
    before = owner.snapshot()
    assert owner.read_override(OPERATION, 2, pc=0, sp=0) is None
    assert owner.snapshot() == before and m._active_opaque_control is None


def test_actual_operation_echo_and_known_config_tail_share_one_exclusive_lifecycle(create_machine, operation_fixture):
    m = captured_operation_machine(create_machine, operation_fixture)
    owner = m.opaque_afe_audio_operation_reassert
    before = copy.deepcopy(m.board.afe.backing), m.afe_pending_audio_start.snapshot(), m.afe_med_configuration_cycle.snapshot(), m.virtual_wt_stop_service.snapshot(), m.interrupts.snapshot()
    memory = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    events = []
    m.trace = lambda category, event, **fields: events.append(event)
    def stop(uc, pc, size, user):
        m.pending = ('stop', 'native_operation_reassert_tail_complete'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=PATH[-1], end=PATH[-1])
    try:
        assert CoreMachine.run(m, 1, quantum=100) == 'native_operation_reassert_tail_complete'
    finally:
        m.uc.hook_del(hook)
    assert [(row['address'], row['direction'], row['width'], row['value']) for row in m.board.accesses] == [
        (OPERATION, 'read', 2, 1), (OPERATION, 'write', 2, 1),
        (CONFIGURATION, 'read', 2, 0x900), (CONFIGURATION, 'write', 2, 0x900)]
    state = owner.snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['operation_partial_word'] == dict(representative=1, known_mask=1, unknown_mask=0xFFFE)
    assert state['operation_board_store_validated'] and state['operation_global_store_observed']
    assert state['configuration_read_verified'] and state['configuration_board_store_validated'] and state['configuration_global_store_observed']
    assert [e for e in events if e.startswith('opaque_afe_operation_reassert')] == [
        'opaque_afe_operation_reassert', 'opaque_afe_operation_reassert_completed']
    assert m._active_opaque_control is None and m._opaque_debug_write_hook is None
    assert before == (m.board.afe.backing, m.afe_pending_audio_start.snapshot(), m.afe_med_configuration_cycle.snapshot(), m.virtual_wt_stop_service.snapshot(), m.interrupts.snapshot())
    assert memory == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    with pytest.raises(Trap): m.board.read(OPERATION, 2)


@pytest.mark.parametrize('operation', ['width', 'unrelated_store'])
def test_failure_cannot_mutate_shared_controls_or_original_request_history(create_machine, operation_fixture, operation):
    m = captured_operation_machine(create_machine, operation_fixture)
    before = copy.deepcopy(m.board.afe.backing), m.afe_pending_audio_start.snapshot()
    with pytest.raises(Trap):
        if operation == 'width': m.board.read(OPERATION, 4)
        else:
            assert m.board.read(OPERATION, 2) == 1
            m.board.write(0x80500200, 2, 0)
    assert before == (m.board.afe.backing, m.afe_pending_audio_start.snapshot())
