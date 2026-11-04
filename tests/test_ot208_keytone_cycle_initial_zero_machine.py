"""Normal Machine acceptance of the third-tone original-order CPU zero."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def source():
    firmware,value=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_KEYTONE_INITIAL_ZERO_RUN')
    if not firmware or not value:
        pytest.skip('external image and actual original-order cycle3 pre-zero state required')
    root=Path(value);profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return firmware,profile,root/'before_queued_zero.ppst'


def fresh(source):
    m=load_state(OT208Machine(source[0],source[1]),source[2])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210804844,388429068,0x080D8EAA)
    assert m.keytone_power_output_cycle.zero_snapshot()['mcu_zero_requests']==0
    return m


def test_actual_one_strh_preserves_memory_request_budgets_and_complete_state(source,tmp_path):
    m=fresh(source)
    before=deepcopy((m.virtual_keytone_cycle.snapshot(),m.native_audio_programming_cycle.snapshot(),
        m.virtual_third_wt_stop_service.snapshot(),m.virtual_sim_card.snapshot(),m.sim_dma.snapshot(),m.keypad.snapshot()))
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=1)=='budget_exhausted'
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210804845,388429069,0x080D8EAC)
    power=m.keytone_power_output_cycle;z=power.zero_snapshot()['captured_request']
    assert z['proof']['keytone_request_write_ordinal']==58763 and z['proof']['kernel_clock']==2034
    assert power.ff_snapshot()['mcu_ff_requests']==0 and m.virtual_keytone_cycle._sleep_return is None
    assert m.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs']==[z]
    assert m.board.afe.backing[0x80500208]==0
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert (m.virtual_keytone_cycle.snapshot(),m.native_audio_programming_cycle.snapshot(),
        m.virtual_third_wt_stop_service.snapshot(),m.virtual_sim_card.snapshot(),m.sim_dma.snapshot(),m.keypad.snapshot())==before
    p=tmp_path/'zero.ppst';save_state(m,p)
    restored=load_state(OT208Machine(source[0],source[1]),p)
    assert compare(m,restored)['equal']
    assert restored.virtual_keytone_cycle._queued_zero.__self__ is restored.keytone_power_output_cycle


@pytest.mark.parametrize('bad',['authority','request-hash','source'])
def test_current_zero_archive_cannot_drop_actual_source_or_authority(source,tmp_path,bad):
    m=fresh(source);assert m.run(1,quantum=1)=='budget_exhausted'
    if bad=='authority':m.analog_audio_power_request._keytone_cycle_outputs=None
    elif bad=='request-hash':m.keytone_power_output_cycle._request_hash='0'*64
    else:m.keytone_power_output_cycle._source_analog=None
    # The existing power-history crossjoin is a loader validation, unlike the
    # newly added programming producer's save-time guard. Keep that contract.
    p=tmp_path/'incomplete.ppst';save_state(m,p)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],source[1]),p)
