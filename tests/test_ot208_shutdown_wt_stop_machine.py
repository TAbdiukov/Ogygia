"""Genuine resource99 stop producer through installed routing and archives."""
from copy import deepcopy
from dataclasses import replace
import json,os
from pathlib import Path
import pytest
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite
from unicorn import UC_HOOK_CODE


@pytest.fixture(scope='module')
def source():
    fw,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SHUTDOWN_AUDIO_STOP_STATE')
    if not fw or not path:pytest.skip('external image and genuine resource99 pre-table state required')
    p=Path(path);profile=OT208Profile(**json.loads(p.with_name('diagnostic.json').read_text())['settings'])
    return fw,p,profile


def phone(source,enabled=False):
    m=load_state(OT208Machine(source[0],source[2]),source[1])
    if enabled:
        m.profile=replace(m.profile,shutdown_wt_stop_policy='virtual-feeling-off-stop')
        m.virtual_shutdown_wt_stop.enabled=True
    return m


def test_intrinsic_policy_is_strict_and_new_inputs_require_the_selected_shutdown_start():
    assert OT208Profile().shutdown_wt_stop_policy=='strict'
    for value in(True,'zero','virtual-feeling-off-stop'):
        with pytest.raises(ValueError):OT208Profile(shutdown_wt_stop_policy=value)


def test_selected_new_configuration_cannot_silently_import_an_old_strict_archive(source):
    selected=replace(source[2],shutdown_wt_stop_policy='virtual-feeling-off-stop')
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],selected),source[1])


@pytest.fixture(scope='module')
def committed(source,tmp_path_factory):
    m=phone(source,True)
    # Complete normal deadline dispatch after the native three-instruction
    # producer, rather than archiving an armed pending-code transition.
    assert m.run(1,quantum=9)=='budget_exhausted'
    assert m.virtual_shutdown_wt_stop.snapshot()['recorded_native_stop_requests']==1
    target=tmp_path_factory.mktemp('resource99-stop')/'committed.ppst';save_state(m,target)
    return m,target


def test_exact_old_v36_load_adds_only_unissued_independent_stop_and_cpu_clear(source):
    m=phone(source)
    assert not m.virtual_shutdown_wt_stop.enabled
    assert m.virtual_shutdown_wt_stop.snapshot()['recorded_native_stop_requests']==0
    assert m.opaque_shutdown_audio_off_cycle.snapshot()['issued']is False
    assert m.opaque_shutdown_audio_off_cycle._stop.__self__ is m.virtual_shutdown_wt_stop
    assert m.run(1,quantum=3)=='budget_exhausted'
    s=m.virtual_shutdown_wt_stop.snapshot()
    assert s['recorded_native_stop_requests']==1 and s['issued_notifications']==0
    assert m.virtual_shutdown_wt_stop.next_deadline()is None


def test_prospective_selection_and_native_producer_deadline_roundtrip(source,committed):
    m,path=committed
    assert m.profile.shutdown_wt_stop_policy=='virtual-feeling-off-stop'
    restored=load_state(OT208Machine(source[0],m.profile),path)
    proof=compare(m,restored);assert proof['equal'],proof['differences']
    stop=restored.virtual_shutdown_wt_stop
    assert stop.snapshot()['request']['frame_sp']==0x27FF4
    assert restored.virtual_shutdown_audio_start._stop_snapshot.__self__ is stop
    assert restored.shutdown_audio_programming._successor_stop.__self__ is stop
    assert restored.virtual_commanded_off._successor_stop.__self__ is stop
    assert restored.opaque_shutdown_audio_off_cycle._stop.__self__ is stop
    assert stop.snapshot()['issued_notifications']==1


@pytest.mark.parametrize('field',['root','clear-root','_source_start_request_hash','_source_programming_request_hash','_request'])
def test_current_archive_requires_all_new_histories_and_sealed_source_fields(source,committed,tmp_path,field):
    m,path=committed
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if field=='root':root.pop('virtual_shutdown_wt_stop')
        elif field=='clear-root':root.pop('opaque_shutdown_audio_off_cycle')
        else:nodes[root['virtual_shutdown_wt_stop']['ref']]['attrs'].pop(field)
    target=tmp_path/(field+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],m.profile),target)


def test_partial_native_producer_is_not_a_complete_archive_boundary(source,tmp_path):
    m=phone(source,True)
    assert m.run(1,quantum=2)=='budget_exhausted'and m.cpu.reg(15)==0x080E90D0
    assert m.virtual_shutdown_wt_stop.sequence_pending
    with pytest.raises(ValueError):save_state(m,tmp_path/'partial.ppst')


def test_unproved_control3_cannot_bypass_retired_owner_or_authority(source):
    m=phone(source,True);before=deepcopy(m.board.sherif.snapshot())
    with pytest.raises(Trap):m.board.write(0x5800041C,2,3)
    assert m.board.sherif.snapshot()==before
    assert m.virtual_shutdown_wt_stop.snapshot()['issued_notifications']==0


@pytest.fixture(scope='module')
def finished(source,tmp_path_factory):
    m=phone(source,True)
    history=m.shutdown_audio_histories()
    old=dict(stops=[(s['request'],s['virtual_inputs'])for s in history['stops']],
        starts=[(s['request'],s['start_reply'])for s in history['starts']],
        feeling_start=m.virtual_shutdown_audio_start.snapshot()['request'],
        ff=deepcopy(m.analog_shutdown_audio_ff.snapshot()))
    def stop(cpu,pc,n,user):
        if m.pending is None:m.pending=('stop','actual_next_analog_read');cpu.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080D8EE8,end=0x080D8EE8)
    try:assert m.run(100,quantum=50000)=='actual_next_analog_read'
    finally:m.uc.hook_del(hook)
    assert m.cpu.reg(15)==0x080D8EE8
    target=tmp_path_factory.mktemp('resource99-stop-finished')/'native-state2.ppst';save_state(m,target)
    return m,target,old


def test_actual_installed_seven_events_native_state2_and_unknown_preserving_clear(source,finished):
    m,path,old=finished;s=m.virtual_shutdown_wt_stop.snapshot();off=m.opaque_shutdown_audio_off_cycle.snapshot()
    assert s['issued_notifications']==s['completed_native_tick_events']==s['event_stage']==7
    assert [row['control']for row in s['virtual_inputs']]==[2]*6+[0]
    assert s['native_state2_observed']and s['native_shutdown_enqueue']['cursor_after']==26
    assert s['native_shutdown_dequeue']['cursor']==26
    assert m.diagnostic_memory_read(0x12748,2)==b'\x02\0'
    assert off['completed']and off['board_store_validated']and off['global_store_observed']
    assert(off['known_mask'],off['unknown_mask'],off['representative'])==(3,0xFFFC,0)
    assert m.board.sherif.counts['audio_ctrl2_cycle_clears']==10
    assert m.board.sherif.word_known_mask(0x5800037E)==3
    assert m.board.sherif.known_words[0x5800041C]==3
    assert m.native_shutdown_lifecycle.snapshot()['calls']==[]
    history=m.shutdown_audio_histories()
    assert [(s['request'],s['virtual_inputs'])for s in history['stops']]==old['stops']
    assert [(s['request'],s['start_reply'])for s in history['starts']]==old['starts']
    assert m.virtual_shutdown_audio_start.snapshot()['request']==old['feeling_start']
    assert m.analog_shutdown_audio_ff.snapshot()==old['ff']
    assert m.virtual_shutdown_audio_start.snapshot()['issued_test_inputs']==2
    assert m.analog_audio_power_request.snapshot()['partial_control_word']==dict(
        representative=31,known_mask=31,unknown_mask=0xFFE0)


def test_complete_native_stop_archive_restores_every_history_and_successor_binding(source,finished):
    m,path,_=finished;r=load_state(OT208Machine(source[0],m.profile),path)
    proof=compare(m,r);assert proof['equal'],proof['differences']
    assert r.virtual_shutdown_wt_stop.retirement_receipt()==m.virtual_shutdown_wt_stop.retirement_receipt()
    assert r.opaque_shutdown_audio_off_cycle._stop.__self__ is r.virtual_shutdown_wt_stop
    assert len(r.audio_runtime_epochs.epochs)==9
    # A later, independent V38 proof may own this exact native read. The old
    # authority still must never provide a whole physical register value.
    with pytest.raises(Trap):r.analog_audio_power_request.read_override(0x80500208,2,pc=r.cpu.reg(15))
    with pytest.raises(Trap):r.board.read(0x5800037E,2)


@pytest.mark.parametrize('bad',['start-seal','program-seal','clear-request','clear-counter','clear-representative'])
def test_completed_archive_cannot_rebase_source_seals_or_drop_native_clear_provenance(source,finished,tmp_path,bad):
    m,path,_=finished
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        if bad in('start-seal','program-seal'):
            field='_source_start_request_hash'if bad=='start-seal'else'_source_programming_request_hash'
            nodes[root['virtual_shutdown_wt_stop']['ref']]['attrs'][field]='0'*64
        elif bad=='clear-request':
            nodes[root['opaque_shutdown_audio_off_cycle']['ref']]['attrs']['_request_hash']='0'*64
        else:
            sherif=nodes[nodes[root['board']['ref']]['attrs']['sherif']['ref']]['attrs']
            if bad=='clear-counter':
                counts=nodes[sherif['counts']['ref']]['items']
                for pair in counts:
                    if pair[0]=='audio_ctrl2_cycle_clears':pair[1]=9
            else:
                for pair in nodes[sherif['_words']['ref']]['items']:
                    if pair[0]==0x5800037E:pair[1]=1
    target=tmp_path/(bad+'.ppst');rewrite(path,target,change)
    with pytest.raises(ValueError):load_state(OT208Machine(source[0],m.profile),target)
