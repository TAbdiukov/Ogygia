"""Normal complete-machine receipts for the original-order fourth program."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.programming_cycle_request import validate_retained
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_programming_cycle import _digest


@pytest.fixture(scope='module')
def source():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_PROGRAMMING_INITIAL_RUN')
    if not firmware or not root:
        pytest.skip('external unlocked image and genuine original-order fourth-FIR archive required')
    root=Path(root)
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return firmware,profile,root/'before_fourth_fir.ppst'


def fresh(source):
    firmware,profile,path=source
    m=load_state(OT208Machine(firmware,profile),path)
    assert m.instruction_clock()==210799210 and m.cpu.reg(15)==0x080D97C4
    assert m.keypad.snapshot()['pressed']==[] and m.diagnostic_memory_read(0x42E38,2)==b'\x05\x06'
    return m


def retained(m):
    return deepcopy(tuple(getattr(m,name).snapshot() for name in (
        'virtual_initial_playback_ack','virtual_wt_stop_service','virtual_keytone_start',
        'virtual_second_wt_stop_service','virtual_second_keytone_start','virtual_third_wt_stop_service',
        'analog_shutdown_output_cycle','analog_audio_power_request','virtual_sim_card','sim_dma','keypad')))


def test_native108_instructions_publish16_fir_and_med4_only_then_full_graph_roundtrip(source,tmp_path):
    m=fresh(source);before=retained(m)
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=108)=='budget_exhausted'
    owner=m.native_audio_programming_cycle;state=owner.snapshot()
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210799318,388120160,0x080D97D2)
    assert state['phase']=='await-enqueue' and state['fir']['captured_halfwords']==16
    assert state['med']['completed'] and len(state['med']['captured_accesses'])==4
    assert state['captured_am_enqueue'] is None and state['captured_notification'] is None
    validate_retained(owner)
    assert retained(m)==before and m.diagnostic_memory_read(0,0x100000)==low
    assert m.diagnostic_memory_read(0x40000000,0xA000)==sram
    target=tmp_path/'med4.ppst';save_state(m,target)
    restored=load_state(OT208Machine(source[0],source[1]),target)
    assert compare(m,restored)['equal']
    assert restored.native_audio_programming_cycle._operation._program is restored.native_audio_programming_cycle
    assert restored.native_audio_programming_cycle.backing is restored.board.afe.backing


def test_one_actual_store_partial_archive_continues_identically_without_bootstrap(source,tmp_path):
    m=fresh(source)
    assert m.run(1,quantum=1)=='budget_exhausted'
    owner=m.native_audio_programming_cycle
    assert len(owner._fir._writes)==1 and owner._request['initial_followup_request'] is not None
    target=tmp_path/'fir1.ppst';save_state(m,target)
    restored=load_state(OT208Machine(source[0],source[1]),target)
    assert compare(m,restored)['equal']
    assert m.run(1,quantum=107)==restored.run(1,quantum=107)=='budget_exhausted'
    assert compare(m,restored)['equal']


@pytest.mark.parametrize('bad',['missing-proof','none-proof','typed-proof','fir-history','producer-hash'])
def test_current_owned_request_history_cannot_be_dropped_or_reinterpreted(source,tmp_path,bad):
    m=fresh(source);assert m.run(1,quantum=1)=='budget_exhausted'
    owner=m.native_audio_programming_cycle
    if bad=='missing-proof':del owner._request['initial_followup_request']
    elif bad=='none-proof':owner._request['initial_followup_request']=None
    elif bad=='typed-proof':
        p=owner._request['initial_followup_request'];p['entry_registers'][5]=True
        p['evidence_sha256']=_digest({k:v for k,v in p.items()if k!='evidence_sha256'})
    elif bad=='fir-history':owner._fir._writes.clear()
    elif bad=='producer-hash':owner._request['source_analog_history_sha256']='0'*64
    with pytest.raises(ValueError):save_state(m,tmp_path/'invalid.ppst')


@pytest.fixture(scope='module')
def complete_source():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_PROGRAMMING_INITIAL_COMPLETE_RUN')
    if not firmware or not root:
        pytest.skip('external image and genuine completed fourth-programming pre-tone archive required')
    root=Path(root)
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return firmware,profile,root/'before_third_tone.ppst'


def complete(complete_source):
    m=load_state(OT208Machine(complete_source[0],complete_source[1]),complete_source[2])
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(210803294,388271099,0x081880E6)
    assert m.native_audio_programming_cycle.snapshot()['completed'] is True
    assert m.virtual_keytone_cycle.snapshot()['issued_test_inputs']==0
    return m


def test_completed_native838_normal_archive_retains_all_histories_without_running_cpu(complete_source,tmp_path,monkeypatch):
    monkeypatch.setattr(OT208Machine,'run',lambda *a,**k:pytest.fail('archive validation ran firmware'))
    m=complete(complete_source);validate_retained(m.native_audio_programming_cycle)
    before=retained(m)
    target=tmp_path/'complete.ppst';save_state(m,target)
    restored=load_state(OT208Machine(complete_source[0],complete_source[1]),target)
    assert compare(m,restored)['equal'] and retained(restored)==before


@pytest.mark.parametrize('bad',['fir15','med3','operation-uncompleted'])
def test_later_outputs_require_complete_earlier_native_stages(complete_source,tmp_path,bad):
    m=complete(complete_source);owner=m.native_audio_programming_cycle
    if bad=='fir15':owner._fir._writes.pop()
    elif bad=='med3':owner._med_records.pop()
    else:owner._operation._completed=False
    with pytest.raises(ValueError):save_state(m,tmp_path/'missing-native-stage.ppst')
