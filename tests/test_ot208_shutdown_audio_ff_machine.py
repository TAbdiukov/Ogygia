"""Actual Feeling_Off queued FF through normal Board and complete V36 states."""
from copy import deepcopy
import json,os
from pathlib import Path
import pytest
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite


@pytest.fixture(scope='module')
def source():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_AUDIO_FF_STATE')
    if not fw or not path:pytest.skip('external image and genuine Feeling_Off pre-FF state required')
    path=Path(path);p=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    return fw,path,p


@pytest.fixture(scope='module')
def issued(source,tmp_path_factory):
    m=load_state(OT208Machine(source[0],source[2]),source[1])
    assert m.analog_shutdown_audio_ff.snapshot()['captured_request']is None
    before=deepcopy((m.virtual_shutdown_audio_start.snapshot(),m.analog_shutdown_queued_zero.snapshot(),
        m.virtual_commanded_off.snapshot(),m.shutdown_audio_programming.snapshot(),m.audio_runtime_epochs.snapshot()))
    low=m.diagnostic_memory_read(0,0x100000);sram=m.diagnostic_memory_read(0x40000000,0xA000)
    assert m.run(1,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==0x080D8EAC
    assert m.diagnostic_memory_read(0,0x100000)==low and m.diagnostic_memory_read(0x40000000,0xA000)==sram
    assert (m.virtual_shutdown_audio_start.snapshot(),m.analog_shutdown_queued_zero.snapshot(),
        m.virtual_commanded_off.snapshot(),m.shutdown_audio_programming.snapshot(),m.audio_runtime_epochs.snapshot())==before
    analog=m.analog_audio_power_request.snapshot();ff=m.analog_shutdown_audio_ff.snapshot()
    assert ff['mcu_shutdown_audio_ff_requests']==1 and ff['captured_request']==analog['captured_shutdown_audio_ff']
    assert analog['authored_configuration_word']==255 and analog['partial_control_word']==dict(representative=31,known_mask=31,unknown_mask=0xFFE0)
    assert m.virtual_shutdown_audio_start.snapshot()['issued_start_replies']==0
    m.analog_shutdown_queued_zero.validate_state();m.virtual_commanded_off.validate_state();m.shutdown_audio_programming.validate_state()
    m.virtual_shutdown_audio_start.validate_state();m.analog_shutdown_audio_ff.validate_state()
    target=tmp_path_factory.mktemp('feeling-off-ff')/'native-ff.ppst';save_state(m,target)
    return m,target


def test_actual_native_strh_preserves_old_histories_partial_masks_and_all_guest_bytes(source,issued):
    m,path=issued;r=load_state(OT208Machine(source[0],source[2]),path)
    proof=compare(m,r);assert proof['equal'],proof['differences']
    assert r.virtual_shutdown_audio_start._power_snapshot.__self__ is r.analog_shutdown_audio_ff
    assert r.analog_shutdown_audio_ff._record.__self__ is r.analog_audio_power_request
    for owner in(r.analog_shutdown_queued_zero,r.virtual_commanded_off,r.shutdown_audio_programming):
        assert owner._successor_power.__self__ is r.analog_shutdown_audio_ff
    with pytest.raises(Trap):r.board.read(0x80500208,2)
    assert r.virtual_shutdown_audio_start.snapshot()['issued_test_inputs']==1


def test_wrong_native_width_is_diagnostic_before_authority_mutation(source):
    m=load_state(OT208Machine(source[0],source[2]),source[1])
    before=deepcopy(m.analog_audio_power_request.snapshot())
    with pytest.raises(Trap):m.board.write(0x80500208,4,255)
    assert m.analog_audio_power_request.snapshot()==before
    assert m.analog_shutdown_audio_ff.snapshot()['captured_request']is None


@pytest.mark.parametrize('bad',['zero-successor','off-successor','program-successor','start-successor'])
def test_old_receipts_cannot_accept_a_generic_later_ff_without_bound_producer(source,issued,bad):
    m=load_state(OT208Machine(source[0],source[2]),issued[1])
    owner=dict([('zero-successor',m.analog_shutdown_queued_zero),('off-successor',m.virtual_commanded_off),
        ('program-successor',m.shutdown_audio_programming),('start-successor',m.virtual_shutdown_audio_start)])[bad]
    if bad=='start-successor':owner._power_snapshot=None
    else:owner._successor_power=None
    with pytest.raises((Trap,ValueError)):owner.validate_state()


@pytest.mark.parametrize('field',['root','_request','_sources','authority'])
def test_current_archive_requires_new_owner_and_full_native_ff_authority(source,issued,tmp_path,field):
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if field=='root':root.pop('analog_shutdown_audio_ff')
        elif field=='authority':nodes[root['analog_audio_power_request']['ref']]['attrs'].pop('_shutdown_audio_ff')
        else:nodes[root['analog_shutdown_audio_ff']['ref']]['attrs'].pop(field)
    target=tmp_path/(field+'.ppst');rewrite(issued[1],target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],source[2]),target)


def test_exact_v35_selected_job2_archive_retains_nine_words_and_all_prior_histories(tmp_path):
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_JOB2_SELECTED_STATE')
    if not fw or not path:pytest.skip('genuine selected V35 first-nine archive required')
    path=Path(path);p=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    assert p.receive_job2_policy=='virtual-underflow-job2'
    m=load_state(OT208Machine(fw,p),path)
    before=deepcopy((m.dsp_runtime_request_epoch.snapshot(),m.dsp_runtime_request.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.native_receive_job_cancellation.snapshot()))
    assert before[0]['issued_test_words']==9 and before[0]['request_count']==4
    assert m.analog_shutdown_audio_ff is None
    target=tmp_path/'v35-job2-retained-in-v36.ppst';save_state(m,target)
    r=load_state(OT208Machine(fw,p),target)
    proof=compare(m,r);assert proof['equal'],proof['differences']
    assert(r.dsp_runtime_request_epoch.snapshot(),r.dsp_runtime_request.snapshot(),
        r.virtual_receive_job_underflow.snapshot(),r.native_receive_job_cancellation.snapshot())==before


def test_actual_native_sleep_return_and_first_poll_consume_only_the_separate_feeling_off_reply(tmp_path):
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_AUDIO_RETURN_STATE')
    if not fw or not path:pytest.skip('genuine native Feeling_Off Sleep2-return archive required')
    path=Path(path);p=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,p),path)
    state=m.virtual_shutdown_audio_start.snapshot()
    assert(m.instruction_clock(),m.cpu.reg(15))==(210626820,0x0818813A)
    assert state['native_sleep_return']['kernel_clock']-state['native_sleep_call']['kernel_clock']==2
    assert state['issued_test_inputs']==1 and state['start_reply']is None
    old=deepcopy((m.analog_shutdown_queued_zero.snapshot(),m.virtual_commanded_off.snapshot(),
        m.shutdown_audio_programming.snapshot(),m.analog_shutdown_audio_ff.snapshot(),
        [row.stop.snapshot()['virtual_inputs']for row in m.audio_runtime_epochs.epochs]))
    assert m.run(9,quantum=1)=='budget_exhausted'and m.cpu.reg(15)==0x08188142
    state=m.virtual_shutdown_audio_start.snapshot()
    assert state['issued_test_inputs']==2 and state['start_reply']['iteration']==1
    assert state['start_reply']['request_write_ordinal']==77357
    assert m.board.sherif.known_words[0x5800041C]==1
    assert(m.analog_shutdown_queued_zero.snapshot(),m.virtual_commanded_off.snapshot(),
        m.shutdown_audio_programming.snapshot(),m.analog_shutdown_audio_ff.snapshot(),
        [row.stop.snapshot()['virtual_inputs']for row in m.audio_runtime_epochs.epochs])==old
    target=tmp_path/'actual-native-feeling-off-started.ppst';save_state(m,target)
    restored=load_state(OT208Machine(fw,p),target)
    proof=compare(m,restored);assert proof['equal'],proof['differences']

def test_real_med_return_reuses_temporary_packet_without_erasing_admitted_asset_history(tmp_path):
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_AUDIO_STOP_STATE')
    if not fw or not path:pytest.skip('genuine post-Feeling_Off native-stop pre-boundary required')
    path=Path(path);p=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    m=load_state(OT208Machine(fw,p),path)
    assert(m.instruction_clock(),m.cpu.reg(15))==(216853369,0x080E90C4)
    assert m.read(0x10E68,12).hex()=='01010a000000d3000100b800'
    program=m.shutdown_audio_programming.snapshot()
    assert program['shutdown_asset']['resource_id']==0x99
    assert program['shutdown_asset']['asset_address']==0x0828AC8E
    assert program['captured_native_request']['shutdown_asset']==program['shutdown_asset']
    assert program['phase']=='complete'and m.virtual_shutdown_audio_start.snapshot()['issued_test_inputs']==2
    assert m.audio_runtime_epochs.active.tone.snapshot()['issued_test_inputs']==0
    assert m.analog_shutdown_audio_ff.snapshot()['mcu_shutdown_audio_ff_requests']==1
    target=tmp_path/'actual-retired-med-packet.ppst';save_state(m,target)
    restored=load_state(OT208Machine(fw,p),target)
    result=compare(m,restored);assert result['equal'],result['differences']

def test_actual_strict_new_resource99_stop_exhausts_native_wait_without_extra_virtual_inputs():
    folder=os.environ.get('OT208_SHUTDOWN_AUDIO_STRICT_RUN')
    if not folder:pytest.skip('actual strict resource99 stop diagnostic run required')
    folder=Path(folder);proof=json.loads((folder/'proof.json').read_text());d=json.loads((folder/'diagnostic.json').read_text())
    assert proof['runtime_source_changes']==[]and proof['contacts']==[]
    assert proof['result']=='exception'and '2019' in proof['error']
    assert(proof['instructions'],proof['device'],proof['pc'])==(217974228,604910834,0x081D3EAC)
    assert(folder/'low-ram.bin').read_bytes()[0x12748:0x1274A]==b'\x03\x01'
    assert d['virtual_shutdown_audio_start']['issued_test_inputs']==2
    assert d['analog_shutdown_audio_ff']['mcu_shutdown_audio_ff_requests']==1
    assert d['virtual_commanded_off']['issued_test_inputs']==1
    assert d['native_shutdown_lifecycle']['calls']==[]
    assert not(folder/'pre-boundary.ppst').exists()
