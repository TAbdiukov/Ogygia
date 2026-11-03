"""Real legacy/current states plus explicitly malformed graph fixtures."""
import json
import os
from pathlib import Path
import zipfile

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.audio_runtime_epochs import ALIASES
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare,fingerprint
from unicorn import UC_HOOK_CODE


def rewrite(source,target,change):
    with zipfile.ZipFile(source) as archive:items={name:archive.read(name) for name in archive.namelist()}
    manifest=json.loads(items['manifest.json']);change(manifest)
    items['manifest.json']=json.dumps(manifest,separators=(',',':')).encode()
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        for name,value in items.items():archive.writestr(name,value)


@pytest.fixture(scope='module')
def actual(tmp_path_factory):
    firmware,path=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_AUDIO_EPOCH_TONE4_STATE')
    if not firmware or not path:pytest.skip('external unlocked image and genuine completed tone4 state required')
    source=Path(path);d=json.loads(source.with_name('diagnostic.json').read_text());profile=OT208Profile(**d['settings'])
    m=load_state(OT208Machine(firmware,profile),source)
    assert m.cpu.reg(15)==0x0801F1B8 and m.instruction_clock()==201725707
    assert len(m.audio_runtime_epochs.epochs)==1 and m.audio_runtime_epochs.active.tone._reply is not None
    target=tmp_path_factory.mktemp('audio-epochs')/'current.ppst';save_state(m,target)
    return dict(firmware=firmware,source=source,profile=profile,machine=m,current=target)


def test_real_v24_tone4_loads_only_wrapper_around_genuine_saved_resources(actual):
    m=actual['machine'];row=m.audio_runtime_epochs.active
    assert row.serial==4 and row.stop._event==row.stop._completed==7
    assert row.tone.snapshot()['issued_test_inputs']==2
    assert all(getattr(m,alias) is getattr(row,name) for name,alias in ALIASES.items())
    assert m.audio_runtime_epochs._machine is m
    assert row.off._stop.__self__ is row.stop and row.power._keytone.__self__ is row.tone


def test_real_completed_tone4_current_graph_roundtrips_with_exact_aliases_and_histories(actual):
    m=actual['machine'];restored=load_state(OT208Machine(actual['firmware'],actual['profile']),actual['current'])
    result=compare(m,restored)
    assert result['equal'],result['differences']
    assert all(getattr(restored,alias) is getattr(restored.audio_runtime_epochs.active,name) for name,alias in ALIASES.items())
    assert restored.audio_runtime_epochs.trace_snapshot()['active_serial']==4


@pytest.mark.parametrize('kind',['missing-manager','missing-epochs','empty','oversized','duplicate-row',
    'bool-serial','actor-serial','wrong-alias','reused-actor','missing-input-history','missing-timer-history','request-frame'])
def test_malformed_manager_graph_rejects_without_changing_existing_phone(actual,tmp_path,kind):
    def change(manifest):
        nodes=manifest['graph']['nodes'];root=nodes[manifest['graph']['root']['ref']]['attrs']
        manager=nodes[root['audio_runtime_epochs']['ref']]['attrs'];rows=nodes[manager['epochs']['ref']]['items']
        row=nodes[rows[0]['ref']]['attrs']
        if kind=='missing-manager':root.pop('audio_runtime_epochs')
        elif kind=='missing-epochs':manager.pop('epochs')
        elif kind=='empty':rows.clear()
        elif kind=='oversized':rows[:]=rows*129
        elif kind=='duplicate-row':rows.append(dict(rows[0]))
        elif kind=='bool-serial':row['serial']=True
        elif kind=='actor-serial':nodes[row['stop']['ref']]['attrs']['cycle_serial']=5
        elif kind=='wrong-alias':root['virtual_wt_stop_cycle']=root['virtual_third_wt_stop_service']
        elif kind=='reused-actor':row['off']=row['stop']
        elif kind=='missing-input-history':nodes[row['stop']['ref']]['attrs'].pop('_inputs')
        elif kind=='missing-timer-history':nodes[row['tone']['ref']]['attrs'].pop('_sleep_call')
        elif kind=='request-frame':
            actor=nodes[row['stop']['ref']]['attrs'];request=nodes[actor['_request']['ref']]
            key=next(pair for pair in request['items'] if pair[0]=='frame_sp')
            key[1]=0x27FEC
    path=tmp_path/(kind+'.ppst');rewrite(actual['current'],path,change)
    before=fingerprint(actual['machine'])
    with pytest.raises(ValueError):load_state(actual['machine'],path)
    result=compare(before,actual['machine'])
    assert result['equal'],result['differences']


def test_synthetic_future_scaffolds_cannot_be_saved_as_real_request_history(actual,tmp_path):
    """Deliberately invalid prospective row, not a real native second epoch."""
    m=OT208Machine(actual['firmware'],actual['profile'])
    m.audio_runtime_epochs.scaffold_for_restore(2);m.audio_runtime_epochs.adopt_aliases()
    path=tmp_path/'unobserved-future.ppst';save_state(m,path)
    with pytest.raises(ValueError,match='incomplete earlier native lifecycle|later row lacks its real prospective pre-store'):
        load_state(OT208Machine(actual['firmware'],actual['profile']),path)


def test_real_fifth_pre_store_allocates_second_row_then_roundtrips_without_any_new_input(actual,tmp_path):
    path=os.environ.get('OT208_FIFTH_STOP_STATE')
    if not path:pytest.skip('genuine fifth native pre-stop archive required')
    p=Path(path);d=json.loads(p.with_name('diagnostic.json').read_text());profile=OT208Profile(**d['settings'])
    m=load_state(OT208Machine(actual['firmware'],profile),p)
    previous=m.audio_runtime_epochs.active
    old_inputs=previous.stop.snapshot()['virtual_inputs']
    old_reply=previous.tone.snapshot()['start_reply']
    def stop_at_pre_store(uc,pc,size,user):
        m.pending=('stop','test_native_fifth_request_pre_store');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop_at_pre_store,begin=0x080E90CE,end=0x080E90CE)
    try:m.run(1,quantum=16)
    finally:m.uc.hook_del(hook)
    assert m.pending==('stop','test_native_fifth_request_pre_store')
    assert len(m.audio_runtime_epochs.epochs)==2
    active=m.audio_runtime_epochs.active
    assert active.serial==5 and active.stop._pre is not None
    assert active.stop.snapshot()['recorded_native_stop_requests']==0
    assert active.stop.snapshot()['issued_notifications']==0
    assert active.stop._am_before[24:32]==bytes.fromhex('f5970d0800000000')
    assert previous.stop.snapshot()['virtual_inputs']==old_inputs
    assert previous.tone.snapshot()['start_reply']==old_reply
    target=tmp_path/'real-two-epoch-request.ppst';save_state(m,target)
    restored=load_state(OT208Machine(actual['firmware'],profile),target)
    result=compare(m,restored)
    assert result['equal'],result['differences']
    assert len(restored.audio_runtime_epochs.epochs)==2
    assert restored.virtual_wt_stop_cycle is restored.audio_runtime_epochs.epochs[1].stop
    assert restored.audio_runtime_epochs.epochs[0].stop._inputs==old_inputs
