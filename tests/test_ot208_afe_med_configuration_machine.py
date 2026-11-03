"""Real Board routes one captured MED configuration cycle before retirement."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from ot208.afe_med_configuration_cycle import CONFIGURATION, STEPS, RETURN_PC
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_afe_med_configuration_cycle import med_config_evidence, med_config_fixture
from tests.test_ot208_second_fir_machine import captured_second_machine


def captured_config_machine(create_machine, f):
    root = Path(os.environ['OT208_SECOND_MED_AFE_CHECKPOINT'])
    parents = SimpleNamespace(low=f.low, sram=f.sram, diagnostic=f.diagnostic, regs=f.regs,
        first=copy.deepcopy(f.diagnostic['dsp_upsample_fir_copy']), analog=f.analog, afe=f.afe, wt=f.wt,
        low2=json.loads((root / 'opaque-analog-low2-snapshot.json').read_text()))
    m = captured_second_machine(create_machine, parents)
    second = m.dsp_second_upsample_fir_copy
    second._copy._writes = copy.deepcopy(f.second['captured_writes'])
    second._parents = f.second['first_copy_and_predecessor_history_sha256']
    assert second.snapshot() == f.second
    m.cpu.branch(STEPS[0][1] | 1)
    return m


def test_constructor_binds_actual_shared_configuration_and_completed_copy(create_machine):
    m = create_machine()
    cycle = m.afe_med_configuration_cycle
    assert cycle.backing is m.board.afe.backing
    assert cycle._second == m.dsp_second_upsample_fir_copy.snapshot
    assert cycle._afe == m.afe_pending_audio_start.snapshot
    before = cycle.snapshot()
    assert cycle.read_override(CONFIGURATION, 2, pc=0, sp=0) is None
    assert cycle.snapshot() == before


def test_actual_helper_runs_four_board_accesses_without_operation_status_or_new_input(create_machine, med_config_fixture):
    f = med_config_fixture
    m = captured_config_machine(create_machine, f)
    before = m.afe_pending_audio_start.snapshot(), m.dsp_second_upsample_fir_copy.snapshot(), m.analog_audio_power_request.snapshot(), m.virtual_wt_stop_service.snapshot(), m.interrupts.snapshot()
    memory = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    def stop(uc, pc, size, user):
        m.pending = ('stop', 'captured_med_configuration_cycle_complete'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=RETURN_PC, end=RETURN_PC)
    try:
        assert CoreMachine.run(m, 1, quantum=100) == 'captured_med_configuration_cycle_complete'
    finally:
        m.uc.hook_del(hook)
    assert [(row['direction'], row['pc'], row['value'], row['width']) for row in m.board.accesses] == [
        (direction, pc, value, 2) for direction, pc, value in STEPS]
    state = m.afe_med_configuration_cycle.snapshot()
    assert state['completed'] and state['mcu_configuration_reads'] == state['mcu_configuration_writes'] == 2
    assert m.board.afe.backing[CONFIGURATION] == 0x900 and m.board.afe.backing[0x80400020] == 1
    assert before == (m.afe_pending_audio_start.snapshot(), m.dsp_second_upsample_fir_copy.snapshot(), m.analog_audio_power_request.snapshot(), m.virtual_wt_stop_service.snapshot(), m.interrupts.snapshot())
    assert memory == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    with pytest.raises(Trap): m.board.read(CONFIGURATION, 2)


@pytest.mark.parametrize('wrong', ['width', 'direction'])
def test_wrong_request_leaves_original_history_and_backing_unchanged(create_machine, med_config_fixture, wrong):
    m = captured_config_machine(create_machine, med_config_fixture)
    before = copy.deepcopy(m.board.afe.backing), m.afe_med_configuration_cycle.snapshot(), m.afe_pending_audio_start.snapshot()
    with pytest.raises(Trap):
        if wrong == 'width': m.board.read(CONFIGURATION, 4)
        else: m.board.write(CONFIGURATION, 2, 0x900)
    assert before == (m.board.afe.backing, m.afe_med_configuration_cycle.snapshot(), m.afe_pending_audio_start.snapshot())
