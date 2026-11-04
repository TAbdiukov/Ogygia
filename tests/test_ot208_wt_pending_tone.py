"""Actual NoSIM queued-ToneOn baseline; synthetic metadata negatives labelled."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile,ZIP_DEFLATED

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208 import wt_pending_tone as tone
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def source():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_PENDING_TONE_RUN')
    if not image or not root:pytest.skip('external unlocked image and genuine SOS pre-stop archive required')
    root=Path(root);path=root/'pre-stop.ppst';proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['error'] is None and proof['new_contacts'] is False
    assert sha256(path.read_bytes()).hexdigest()=='c12cdedc6a6b06998f44033162b47f85567d54355d52a0fcf7a2e12ef67704d9'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return image,profile,path


def run_to(m,pc,name,limit=1000):
    from unicorn import UC_HOOK_CODE
    def stop(uc,address,width,user):
        if m.pending is None:m.pending=('stop',name);uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=pc,end=pc)
    try:return m.run(1,quantum=limit)
    finally:m.uc.hook_del(hook)


@pytest.fixture(scope='module')
def admitted(source):
    image,profile,path=source;m=savestates.load_state(OT208Machine(image,profile),path)
    assert run_to(m,0x080E90CE,'before_actual_stop')=='before_actual_stop'
    owner=m.audio_runtime_epochs.active.stop
    assert owner._pre is not None and owner._request is None and not owner._saw_store
    assert owner.cycle_serial==12
    return m


def test_actual_pending_tone_is_sealed_separately_from_fresh_wt_request(admitted):
    owner=admitted.audio_runtime_epochs.active.stop;proof=tone.proof(owner)
    assert proof['admission']['producer']==24 and proof['admission']['consumer_before']==23
    assert proof['admission']['callback']==0x08184E05 and proof['admission']['configuration_word']==0x93C
    assert all(proof[k]is None for k in ('consumer_store','consumer_commit','state_store','state_commit'))
    tone.validate(owner)
    assert owner.snapshot()['issued_notifications']==0 and owner.snapshot()['request'] is None
    assert admitted.keypad.pressed==set()


@pytest.fixture
def synthetic(admitted):
    """Detached native metadata, deliberately changed only in unit negatives."""
    old=admitted.audio_runtime_epochs.active.stop;program=deepcopy(old._programming())
    return SimpleNamespace(_pre=deepcopy(old._pre),_request=None,_am_before=old._am_before,
        _am_cursor=old._am_cursor,_image=old._image,_programming=lambda:program)


@pytest.mark.parametrize('change',['missing','admission','code','program','producer','consumer','callback',
    'config','flags','am','partial','bool','reordered'])
def test_synthetic_incomplete_or_changed_pending_tone_history_rejects(synthetic,change):
    owner=synthetic;p=tone.proof(owner)
    if change=='missing':owner._pre.pop('pending_tone_on')
    elif change=='admission':p['admission']['evidence_sha256']='0'*64
    elif change=='code':p['admission']['native_code_sha256'][0]='0'*64
    elif change=='program':p['admission']['programming_parent_sha256']='0'*64
    elif change=='producer':p['admission']['producer']+=1
    elif change=='consumer':p['admission']['consumer_before']-=1
    elif change=='callback':p['admission']['callback']+=2
    elif change=='config':p['admission']['configuration_word']=0x900
    elif change=='flags':p['admission']['flags_before_hex']='00'*8
    elif change=='am':p['admission']['am_before_hex']='00'*80
    elif change=='partial':p.pop('state_commit')
    elif change=='bool':p['admission']['argument']=False
    else:p['state_commit']={}
    with pytest.raises(Trap):tone.validate(owner)


def test_actual_fresh_stop_commit_retains_old_budgets_and_separate_tone_baseline(source):
    image,profile,path=source;m=savestates.load_state(OT208Machine(image,profile),path)
    old=[row.stop.snapshot()for row in m.audio_runtime_epochs.epochs]
    assert run_to(m,0x080E90D0,'after_actual_stop')=='after_actual_stop'
    owner=m.audio_runtime_epochs.active.stop;state=owner.snapshot()
    assert state['recorded_native_stop_requests']==1 and owner._saw_store is True
    assert state['request']['cycle_serial']==12
    assert state['request']['pending_tone_on_admission_sha256']==tone._digest(tone.proof(owner)['admission'])
    after=[row.stop.snapshot()for row in m.audio_runtime_epochs.epochs[:-1]]
    for expected,actual in zip(old,after):
        # Every old observer sees this real new byte store as retirement;
        # its original request and spent notification/read records stay intact.
        expected.pop('invalidating_stop_write');actual.pop('invalidating_stop_write')
    assert after==old
    assert m.native_key_event_count==20 and not m.keypad.pressed


@pytest.fixture(scope='module')
def before_voice():
    image,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_SOS_PENDING_TONE_VOICE_RUN')
    if not image or not root:pytest.skip('external actual pending-ToneOn seven-event pre-voice archive required')
    root=Path(root);path=root/'pre-voice.ppst';proof=json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes']==[] and proof['new_contacts'] is False
    assert sha256(path.read_bytes()).hexdigest()=='8a7574c7e22b5318897f4f91af57ad5be9c2cce78bf3161f52e308065fe80108'
    profile=OT208Profile(**json.loads((root/'diagnostic.json').read_text())['settings'])
    return root,savestates.load_state(OT208Machine(image,profile),path)


def test_actual_seven_wt_events_and_tone_dequeue_survive_normal_wholegraph(before_voice,tmp_path):
    from tests.ot208_state_comparison import compare
    from ot208.virtual_wt_stop_service import READ_SEQUENCE
    root,m=before_voice;owner=m.audio_runtime_epochs.active.stop;state=owner.snapshot()
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206907332,470189149,0x080D91A2)
    assert state['issued_notifications']==state['completed_native_tick_events']==state['event_stage']==7
    assert [row['control']for row in state['virtual_inputs']]==[2]*6+[0]
    assert state['native_state2_observed'] is False and state['captured_pending_vbi839'] is None
    p=state['pending_native_tone_on']
    assert p['consumer_store']['value']==p['consumer_commit']['value']==24
    assert p['state_store'] is p['state_commit'] is None
    assert m.diagnostic_memory_read(tone.AM,2)==b'\x10\0'
    assert m.board.config[0x80400000]==0 and m.board.config[0x80400024]==0x93C
    rows=[json.loads(line)for line in (root/'trace.jsonl').read_text().splitlines()]
    reads=[(row['address'],row['pc'],row['width'],row['value'])for row in rows
        if row.get('category')=='mmio'and row.get('direction')=='read'
        and (row.get('address'),row.get('pc'))in[(a,pc)for a,pc,v in READ_SEQUENCE]]
    assert reads==[(a,pc,2,((2 if event<6 else 0)if v is None else v))
        for event in range(7)for a,pc,v in READ_SEQUENCE]
    path=tmp_path/'pending-tone-pre-voice.ppst';savestates.save_state(m,path)
    clone=savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),path)
    assert compare(m,clone)['equal']
    assert m.native_key_event_count==20 and not m.keypad.pressed


@pytest.mark.parametrize('change',['missing','consumer','join'])
def test_saved_pending_tone_cannot_drop_or_rewrite_its_actual_receipts(before_voice,tmp_path,monkeypatch,change):
    m=before_voice[1];owner=m.audio_runtime_epochs.active.stop;pre=deepcopy(owner._pre)
    if change=='missing':pre.pop('pending_tone_on')
    elif change=='consumer':pre['pending_tone_on']['consumer_commit']=None
    else:pre['pending_tone_on']['admission']['programming_parent_sha256']='0'*64
    before=m.instruction_clock(),m.device_clock(),owner.snapshot()
    with monkeypatch.context()as patch:
        patch.setattr(owner,'_pre',pre)
        with pytest.raises((Trap,ValueError)):savestates.save_state(m,tmp_path/(change+'.ppst'))
    assert (m.instruction_clock(),m.device_clock(),owner.snapshot())==before


def test_normal_loader_rejects_archive_with_dropped_pending_tone_proof(before_voice,tmp_path):
    root,m=before_voice;before=m.instruction_clock(),m.device_clock(),m.audio_runtime_epochs.active.stop.snapshot()
    target=tmp_path/'missing-tone-history.ppst'
    with ZipFile(root/'pre-voice.ppst')as source,ZipFile(target,'w',compression=ZIP_DEFLATED)as out:
        for info in source.infolist():
            data=source.read(info.filename)
            if info.filename=='manifest.json':
                manifest=json.loads(data);nodes=manifest['graph']['nodes']
                stop=next(node for node in nodes if node.get('cls')=='ot208.virtual_wt_stop_cycle.VirtualWTStopCycle'
                    and node['attrs'].get('cycle_serial')==12)
                pre=nodes[stop['attrs']['_pre']['ref']]
                assert any(item[0]=='pending_tone_on'for item in pre['items'])
                pre['items']=[item for item in pre['items']if item[0]!='pending_tone_on']
                data=json.dumps(manifest,separators=(',',':')).encode()
            out.writestr(info.filename,data)
    with pytest.raises(ValueError):
        savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),target)
    assert (m.instruction_clock(),m.device_clock(),m.audio_runtime_epochs.active.stop.snapshot())==before


def test_installed_current_policy_replays_seven_events_to_actual_voice_output_boundary(source,before_voice,tmp_path):
    from unicorn import UC_HOOK_CODE
    image,profile,path=source;m=savestates.load_state(OT208Machine(image,profile),path)
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','pre_native_voice_request');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x080D91A2,end=0x080D91A2)
    try:
        for _ in range(50):
            result=m.run(1,quantum=1000)
            if result!='budget_exhausted':break
        assert result=='pre_native_voice_request'
    finally:m.uc.hook_del(hook)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(206907332,470189149,0x080D91A2)
    assert m.audio_runtime_epochs.active.stop.snapshot()==before_voice[1].audio_runtime_epochs.active.stop.snapshot()
    assert m.diagnostic_memory_read(0,0x100000)==before_voice[1].diagnostic_memory_read(0,0x100000)
    assert m.diagnostic_memory_read(0x40000000,0xA000)==before_voice[1].diagnostic_memory_read(0x40000000,0xA000)
    assert m.keypad.snapshot()==before_voice[1].keypad.snapshot()
    savestates.save_state(m,tmp_path/'actual-replayed-pre-voice.ppst')
