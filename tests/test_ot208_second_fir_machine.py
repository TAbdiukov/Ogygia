"""Second native output-only copy through real Board with captured parents."""
import copy
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC, LOOP_EXIT_PC
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_dsp_second_upsample_fir_copy import second_fir_evidence, second_fir_fixture
from tests.test_ot208_virtual_wt_stop_native import restore_captured_wt_state


def captured_second_machine(create_machine, f):
    m = create_machine()
    m.memory.unmap(0); m.map_region(0, 0x100000, 'actual second FIR RAM')
    if not any(region.base == 0x40000000 for region in m.memory.descriptors):
        m.map_region(0x40000000, 0xA000, 'actual second FIR SRAM')
    m.write(0, bytes(f.low)); m.write(0x40000000, bytes(f.sram))
    root = Path(os.environ['OT208_SECOND_UPSAMPLE_FIR_CHECKPOINT'])
    import json
    m.board.afe.backing.update({int(k, 16): v for k, v in
        json.loads((root / 'board-config-authored.json').read_text()).items()})
    m.dsp_upsample_fir_copy._writes = copy.deepcopy(f.first['captured_writes'])
    m.analog_audio_power_request._request = copy.deepcopy(f.analog['captured_request'])
    m.analog_audio_power_request._partial_low2_clear = copy.deepcopy(f.analog['captured_partial_low2_clear'])
    if 'captured_second_queued_zero' in f.analog:
        m.analog_audio_power_request._second_queued_zero = copy.deepcopy(f.analog['captured_second_queued_zero'])
    low2 = m.opaque_analog_audio_power_low2_clear
    for attr, key in (('_issued', 'issued'), ('_completed', 'completed'),
                      ('_board_store', 'board_store_validated'), ('_global_store', 'global_store_observed')):
        setattr(low2, attr, f.low2[key])
    afe = m.afe_pending_audio_start
    for attr, key in (('_start', 'captured_start'), ('_config_read', 'captured_configuration_read'),
                      ('_config_write', 'captured_configuration_reassert')):
        setattr(afe, attr, copy.deepcopy(f.afe[key]))
    restore_captured_wt_state(m.virtual_wt_stop_service, root)
    assert m.dsp_upsample_fir_copy.snapshot() == f.first
    assert m.analog_audio_power_request.snapshot() == f.analog and low2.snapshot() == f.low2
    assert afe.snapshot() == f.afe and m.virtual_wt_stop_service.snapshot() == f.wt
    m.uc.reg_write(UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for register, value in enumerate(f.regs): m.cpu.set_reg(register, value)
    m.cpu.branch(STORE_PC | 1)
    return m


def test_constructor_keeps_separate_second_owner_without_resetting_first(create_machine):
    m = create_machine()
    owner = m.dsp_second_upsample_fir_copy
    assert owner._first == m.dsp_upsample_fir_copy.snapshot
    assert owner._low2 == m.opaque_analog_audio_power_low2_clear.snapshot
    assert owner._analog == m.analog_audio_power_request.snapshot
    assert owner.snapshot()['captured_halfwords'] == m.dsp_upsample_fir_copy.snapshot()['captured_halfwords'] == 0
    assert not owner.write_override(DESTINATION, 2, 0, pc=STORE_PC, sp=0)


def test_actual_second_loop_preserves_first_history_and_supplies_no_result(create_machine, second_fir_fixture):
    f = second_fir_fixture
    m = captured_second_machine(create_machine, f)
    before = m.dsp_upsample_fir_copy.snapshot(), m.analog_audio_power_request.snapshot(), m.virtual_wt_stop_service.snapshot(), m.interrupts.snapshot()
    memory = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    def stop(uc, pc, size, user):
        m.pending = ('stop', 'second_native_fir_loop_complete'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=LOOP_EXIT_PC, end=LOOP_EXIT_PC)
    try:
        assert CoreMachine.run(m, 1, quantum=200) == 'second_native_fir_loop_complete'
    finally:
        m.uc.hook_del(hook)
    state = m.dsp_second_upsample_fir_copy.snapshot()
    assert state['captured_halfwords'] == 16 and state['mcu_copy_stores_complete']
    assert state['captured_writes'] == before[0]['captured_writes']
    assert len(m.board.accesses) == 16 and all(row['direction'] == 'write' and row['width'] == 2 for row in m.board.accesses)
    assert before == (m.dsp_upsample_fir_copy.snapshot(), m.analog_audio_power_request.snapshot(), m.virtual_wt_stop_service.snapshot(), m.interrupts.snapshot())
    assert memory == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    with pytest.raises(Trap): m.board.read(DESTINATION, 2)
    with pytest.raises(Trap): m.board.write(DESTINATION, 2, 0x88)
    assert m.dsp_second_upsample_fir_copy.snapshot() == state


def test_wrong_second_width_cannot_mutate_either_copy(create_machine, second_fir_fixture):
    m = captured_second_machine(create_machine, second_fir_fixture)
    before = m.dsp_upsample_fir_copy.snapshot(), m.dsp_second_upsample_fir_copy.snapshot()
    with pytest.raises(Trap): m.board.write(DESTINATION, 4, 0x88)
    assert before == (m.dsp_upsample_fir_copy.snapshot(), m.dsp_second_upsample_fir_copy.snapshot())
