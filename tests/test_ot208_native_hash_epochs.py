"""Accepted-write routing contract and real before-stop→Hash callback replay."""
from copy import deepcopy
import json
import os
import zipfile
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine,OT208Board
from ot208.profile import OT208Profile
from ot208_board_helpers import board_machine
from phoneemu.errors import Trap
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import compare


def synthetic_board():
    """Explicit transport-order double: no CPU, firmware, status or input data."""
    order=[];cursor={'value':100};observers=[]
    class Observer:
        sequence_pending=False
        def __init__(self,name):self.name=name;self.cursor=100;observers.append(self)
        def preflight_native_request(self,*args,**kw):return False
        def write_override(self,*args,**kw):return False
        def observe_native_request(self,*args,**kw):self.cursor=cursor['value'];order.append(self.name);return False
    class Board(OT208Board):
        def __getattr__(self,name):return None
    class Sherif:
        def write_override(self,a,n,v,*,pc):
            assert (a,n,v,pc)==(0x5800041C,2,1,0x08188108)
            cursor['value']+=1;order.append('authoritative');return True
    class Manager:
        def observe_sherif_write(self,*args,**kw):
            # This is the real dependency: a current request validates every
            # retained start at the same already-accepted write ordinal.
            if any(owner.cursor!=cursor['value'] for owner in observers):raise Trap('stale predecessor cursor')
            order.append('manager')
    registers = {15: 0x08188108, 13: 0x27FA4}
    m = board_machine(OT208Profile(), registers=lambda n: registers.get(n, 0))
    m.audio_runtime_epochs = Manager()
    m.native_audio_programming_cycle = Observer('program')
    m.virtual_initial_playback_ack = Observer('ack')
    m.virtual_keytone_start = Observer('start1')
    m.virtual_second_keytone_start = Observer('start2')
    m.virtual_keytone_cycle = Observer('start3')
    b=Board.__new__(Board);b.machine=m;b.sherif=Sherif();b.access=lambda *args:None
    return b,order,observers


def test_accepted_sherif_store_publishes_fixed_cursors_before_current_epoch_validation():
    board,order,observers=synthetic_board()
    board.write(0x5800041C,2,1)
    assert order==['authoritative','program','ack','start1','start2','start3','manager']
    assert all(owner.cursor==101 for owner in observers)


def test_current_epoch_validation_cannot_silently_accept_a_missing_predecessor_cursor():
    board,order,observers=synthetic_board()
    observers[-1].observe_native_request=lambda *args,**kw:False
    with pytest.raises(Trap,match='stale predecessor'):board.write(0x5800041C,2,1)
    assert 'manager' not in order


@pytest.fixture(scope='module')
def evidence():
    fw,before,after=(os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE','OT208_FIFTH_STOP_STATE','OT208_NATIVE_HASH_STATE'))
    if not all((fw,before,after)):pytest.skip('external unlocked image and genuine before-stop5/after-Hash states required')
    p=Path(after);manifest=json.loads(p.with_name('execution-source-manifest.json').read_text())
    assert manifest['source_changes']==[] and manifest['guest_patches'] is False and manifest['history_reconstruction'] is False
    return fw,Path(before),p


def load(fw,p):
    d=json.loads(p.with_name('diagnostic.json').read_text())
    return load_state(OT208Machine(fw,OT208Profile(**d['settings'])),p)


def test_clean_hash_capture_matches_prior_changed_uninvolved_source_without_rewriting_provenance(evidence):
    _,_,clean=evidence
    path=os.environ.get('OT208_NATIVE_HASH_PRIOR_STATE')
    if not path:pytest.skip('original Hash capture with recorded concurrent SIM source change required')
    prior=Path(path)
    old=json.loads(prior.with_name('execution-source-manifest.json').read_text())
    assert old['source_changes']==['src/ot208/sim_dma.py']
    with zipfile.ZipFile(prior) as left,zipfile.ZipFile(clean) as right:
        assert set(left.namelist())==set(right.namelist())
        lm,rm=json.loads(left.read('manifest.json')),json.loads(right.read('manifest.json'))
        lm.pop('created_utc');rm.pop('created_utc')
        assert lm==rm
        assert all(left.read(name)==right.read(name) for name in left.namelist() if name!='manifest.json')
    assert json.loads(prior.with_name('diagnostic.json').read_text())==json.loads(clean.with_name('diagnostic.json').read_text())


def test_actual_before_stop5_replays_to_native_hash_with_new_finite_budget_and_old_histories(evidence,tmp_path):
    fw,before,after=evidence;m=load(fw,before);baseline=m.audio_runtime_epochs.active
    old_inputs=deepcopy(baseline.stop._inputs);old_reply=deepcopy(baseline.tone._reply)
    old_fixed=[deepcopy(owner._inputs) for owner in
        (m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service)]
    old_edges=m.keypad.edge_count;start=m.instruction_clock()
    def native_hash_return(uc,pc,size,user):
        events=m.native_key_events
        if events and events[-1]['code']==19 and events[-1]['kind']==0 and events[-1]['instruction']>start:
            m.pending=('stop','regression_native_hash_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,native_hash_return,begin=0x0801F1B8,end=0x0801F1B8)
    try:
        for _ in range(30):
            m.run(1,quantum=10000)
            if m.pending is not None:break
        else:pytest.fail('unchanged native Hash handler did not return within captured finite slice')
    finally:m.uc.hook_del(hook)
    assert m.pending==('stop','regression_native_hash_return')
    assert m.cpu.reg(15)==0x0801F1B8 and m.instruction_clock()==202366549
    assert m.native_key_events[-1]['code']==19 and m.native_key_events[-1]['kind']==0
    assert m.keypad.edge_count==old_edges and not m.keypad.pressed
    assert len(m.audio_runtime_epochs.epochs)==2
    row=m.audio_runtime_epochs.active
    assert row.serial==5 and row.stop._event==row.stop._completed==7 and len(row.stop._inputs)==7
    assert row.stop._native_state2 is True and row.off._completed and row.shutdown._low2_done
    assert row.program._phase=='complete' and row.program.cycle_serial==6
    assert row.tone.snapshot()['issued_test_inputs']==2 and row.tone._reply is not None
    assert baseline.stop._inputs==old_inputs and baseline.tone._reply==old_reply
    assert [owner._inputs for owner in (m.virtual_wt_stop_service,m.virtual_second_wt_stop_service,m.virtual_third_wt_stop_service)]==old_fixed
    gold=load(fw,after)
    assert row.stop._inputs==gold.audio_runtime_epochs.active.stop._inputs
    assert row.tone._request==gold.audio_runtime_epochs.active.tone._request
    assert row.tone._reply==gold.audio_runtime_epochs.active.tone._reply
    assert m.analog_audio_power_request.snapshot()==gold.analog_audio_power_request.snapshot()
    target=tmp_path/'actual-hash-runtime.ppst';save_state(m,target)
    restored=load_state(OT208Machine(fw,m.profile),target)
    result=compare(m,restored)
    assert result['equal'],result['differences']
