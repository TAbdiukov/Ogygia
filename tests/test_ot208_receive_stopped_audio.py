"""Actual first stopped callback; synthetic negatives never grant input credit."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.receive_job_epoch_deferred import _View
from ot208.receive_stopped_audio import capture_stopped, validate_stopped
from phoneemu import savestates
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def actual():
    firmware, root = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_STOPPED_WT_RF_RUN')
    if not firmware or not root:
        pytest.skip('external image and genuine stopped-player pre-read archive required')
    root = Path(root); archive = root / 'pre-stopped-receive.ppst'
    assert sha256(archive.read_bytes()).hexdigest() == 'a32839bead61e3049ee933bc13b9cbd436b7ca5a915be515dfe2f7bfdbaf415e'
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['source_changes'] == [] and proof['error'] is None
    m = savestates.load_state(OT208Machine(firmware, OT208Profile(**proof['profile'])), archive)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (85640621, 147148660, 0x0818365E)
    assert m.dsp_runtime_request_epoch._input_words == 3369
    return m


@pytest.fixture
def fixture(actual):
    e = actual.dsp_runtime_request_epoch
    f = SimpleNamespace(low=bytearray(actual.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(actual.diagnostic_memory_read(0x40000000, 0xA000)),
        image=actual.firmware.data, regs=[actual.cpu.reg(n) for n in range(16)],
        source=deepcopy(actual.receive_audio_stop_snapshot()), tick=actual.device_clock(),
        marker=deepcopy(e._input_marker()))
    def read(address, size):
        for start, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address-start:address-start+size])
        pytest.fail('proof attempted an MMIO read or escaped its ordinary input')
    f.owner = SimpleNamespace(job_serial=2, _image=f.image, _read=read,
        _regs=lambda n: f.regs[n], _clock=lambda: f.tick, _input_marker=lambda: f.marker,
        _audio_stop=lambda: f.source, _input_words=e._input_words, _input_serial=e._input_serial,
        _input_stage=e._input_stage, _input_triplet=deepcopy(e._input_triplet),
        _input_latest=deepcopy(e._input_latest), _requests=e._requests, _commits=e._commits,
        _original_receive=e._original_receive)
    f.view = _View(f.owner); f.owner._ordinary = f.view._ordinary
    return f


def test_actual_stopped_proof_is_pure_and_retains_all_pending_and_active_ancestry(fixture):
    f = fixture; before = bytes(f.low), bytes(f.sram), deepcopy(f.source), f.owner._input_words
    proof = capture_stopped(f.view, f.source); validate_stopped(f.view, proof)
    assert proof['logical_serial'] == 1124 and proof['marker_omitted'] is True
    old = proof['transition']['pending_triplet']
    assert old['pending_audio_off_proof']['logical_serial'] == 1123
    assert old['pending_audio_off_proof']['deferred_origin']['logical_serial'] == 1120
    assert old['coexisting_active_audio_state'] is True and old['audio_transition']
    assert proof['transition']['source']['service']['native_state2_observed'] is True
    assert (bytes(f.low), bytes(f.sram), f.source, f.owner._input_words) == before
    proof['transition']['source']['pre']['registers'][4] = 0
    assert f.source['pre']['registers'][4] == 0x12700


@pytest.mark.parametrize('kind', ['job', 'serial', 'stage', 'words', 'sp', 'flags', 'am-state',
    'producer', 'consumer', 'packet', 'off-packet', 'rearm', 'off-flag', 'registry', 'player', 'stop',
    'callbacks', 'asset', 'state2', '839', 'invalid', 'control', 'budget', 'old-origin', 'old-latest',
    'old-active', 'marker', 'copy-code', 'native-code'])
def test_unproved_stopped_or_omitted_context_rejects_without_spending_credit(fixture, kind):
    f = fixture
    addresses = dict(flags=0xBB544, **{'am-state':0x45BAC, 'producer':0x45BB4, 'consumer':0x45BB8,
        'packet':0x45BBC, 'off-packet':0x45BC4, 'rearm':0xBB4C0, 'off-flag':0x45B78,
        'registry':0x6B624, 'player':0x12700, 'stop':0x12701, 'callbacks':0x12718, 'asset':0x1C9EC})
    if kind in addresses:f.low[addresses[kind]] ^= 1
    elif kind=='job':f.owner.job_serial=3
    elif kind=='serial':f.owner._input_serial-=1
    elif kind=='stage':f.owner._input_stage=True
    elif kind=='words':f.owner._input_words-=1
    elif kind=='sp':f.regs[13]-=4
    elif kind=='state2':f.source['service']['native_state2_observed']=False
    elif kind=='839':f.source['service']['captured_pending_vbi839']=None
    elif kind=='invalid':f.source['service']['invalidating_stop_write']={'pc':0x080E8F50}
    elif kind=='control':f.source['authored_control']=[1,0xFFFF]
    elif kind=='budget':f.source['service']['issued_notifications']=6
    elif kind=='old-origin':f.owner._input_triplet.pop('pending_audio_off_proof')
    elif kind=='old-latest':f.owner._input_latest['job_logical_serial']-=1
    elif kind=='old-active':f.owner._input_triplet['active_audio_proof']['afe_sha256']='0'*64
    elif kind=='marker':f.marker['issued_test_inputs']-=1
    elif kind=='copy-code':f.sram[0x321A]^=1
    elif kind=='native-code':
        image=bytearray(f.image);image[0xD97F4]^=1
        old=f.owner._read
        f.owner._read=lambda a,n:bytes(image[a-0x08000000:a-0x08000000+n]) if 0x08000000<=a<0x08400000 else old(a,n)
    else:raise AssertionError(kind)
    before=bytes(f.low),bytes(f.sram),deepcopy(f.source),f.owner._input_words,f.tick
    with pytest.raises(Trap):capture_stopped(f.view,f.source)
    assert (bytes(f.low),bytes(f.sram),f.source,f.owner._input_words,f.tick)==before


@pytest.mark.parametrize('kind',['missing','source','hash','prefix','clock','serial','code','old-receipt','bool',
    'marker-count','marker-request','marker-replaced','marker-barrier'])
def test_saved_stopped_receipt_cannot_replace_history(fixture,kind):
    f=fixture;proof=capture_stopped(f.view,f.source)
    if kind=='missing':proof.pop('transition')
    elif kind=='source':proof['transition']['source']['service']['virtual_inputs'].pop()
    elif kind=='hash':proof['transition_sha256']='0'*64
    elif kind=='prefix':proof['transition']['source_prefix_sha256']='0'*64
    elif kind=='clock':proof['captured_device_tick']=f.tick+1
    elif kind=='serial':proof['logical_serial']=1128
    elif kind=='code':proof['transition']['native_code_sha256'][0]='0'*64
    elif kind=='old-receipt':proof['transition']['pending_triplet'].pop('pending_audio_off_proof')
    elif kind=='bool':proof['marker_omitted']=1
    elif kind.startswith('marker-'):
        key={'marker-count':'marker_count','marker-request':'request_serial',
            'marker-replaced':'superseded','marker-barrier':'accepted_barrier'}[kind]
        if kind=='marker-barrier':proof['transition']['first_marker_observation'][key]=0
        else:proof['transition']['first_marker_observation'][key]+=1
    if kind not in ('missing','hash'):
        from ot208.native_receive_job_cancellation import digest
        proof['transition_sha256']=digest(proof['transition'])
    with pytest.raises(Trap):validate_stopped(f.view,proof)


def test_installed_native_three_reads_publish_stopped_result_and_restore_whole_state(actual,tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    m=savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],actual.profile),
        Path(os.environ['OT208_STOPPED_WT_RF_RUN'])/'pre-stopped-receive.ppst')
    e=m.dsp_runtime_request_epoch
    before=deepcopy((e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot(),
        m.virtual_initial_playback_ack.snapshot()))
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','stopped_receive_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
    try:assert m.run(1,quantum=20000)=='stopped_receive_return'
    finally:m.uc.hook_del(hook)
    assert (e._input_words,e._input_serial,e._input_stage)==(3372,1125,0)
    assert (e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot(),
        m.virtual_initial_playback_ack.snapshot())==before
    assert e._input_latest['coexisting_native_stopped_audio'] is True
    assert e._input_triplet['coexisting_active_audio_state'] is False
    assert e._input_triplet['audio_marker_omitted'] is True
    assert e._input_triplet['stopped_audio_proof']==e._input_last_job['stopped_audio_proof']
    assert int.from_bytes(m.diagnostic_memory_read(0x458AC,4),'little')==164+1124
    assert m.native_key_event_count==0 and m.keypad.snapshot()['pressed']==[]
    output=tmp_path/'stopped-native-three.ppst';savestates.save_state(m,output)
    clone=savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),output)
    assert compare(m,clone)['equal']
    assert clone.dsp_runtime_request_epoch._audio_stop.__self__ is clone


@pytest.fixture(scope='module')
def actual_main():
    firmware,root=os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get('OT208_STOPPED_WT_RF_MAIN_RUN')
    if not firmware or not root:pytest.skip('genuine first stopped main pre-read archive required')
    root=Path(root);archive=root/'pre-stopped-main.ppst'
    assert sha256(archive.read_bytes()).hexdigest()=='7c70b9de49eb416f2aa123e8fdc63668d5cc291d4f1b595e7ba798330bfc1434'
    proof=json.loads((root/'proof.json').read_text())
    assert proof['source_changes']==[] and proof['old_histories_unchanged'] is True and proof['error'] is None
    m=savestates.load_state(OT208Machine(firmware,OT208Profile(**proof['profile'])),archive)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==(85640899,147148938,0x081835CE)
    return m


def test_actual_next_main_keeps_one_stopped_epoch_and_immutable_transition(actual_main):
    m=actual_main;e=m.dsp_runtime_request_epoch
    proof=capture_stopped(_View(e),m.receive_audio_stop_snapshot())
    assert proof['logical_serial']==1125 and proof['marker_omitted'] is True
    assert proof['transition']==e._input_triplet['stopped_audio_proof']['transition']
    assert proof['normal_after_omission'] is None


def test_installed_main_nine_reads_keep_first_stopped_origin_and_all_old_budgets(actual_main,tmp_path):
    from unicorn import UC_HOOK_CODE
    from tests.ot208_state_comparison import compare
    m=savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],actual_main.profile),
        Path(os.environ['OT208_STOPPED_WT_RF_MAIN_RUN'])/'pre-stopped-main.ppst')
    e=m.dsp_runtime_request_epoch
    before=deepcopy((e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot()))
    origin=deepcopy(e._input_triplet['stopped_audio_proof']['transition'])
    def stop(uc,pc,width,user):
        if m.pending is None:m.pending=('stop','stopped_main_return');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=0x400018D0,end=0x400018D0)
    try:assert m.run(1,quantum=20000)=='stopped_main_return'
    finally:m.uc.hook_del(hook)
    assert (e._input_words,e._input_serial,e._input_stage)==(3381,1128,0)
    assert (e._requests,e._pre_stores,e._commits,m.virtual_wt_stop_service.snapshot(),
        m.virtual_receive_job_underflow.snapshot(),m.dsp_runtime_request.snapshot(),m.keypad.snapshot())==before
    assert e._input_triplet['stopped_audio_proof']['logical_serial']==1127
    assert e._input_triplet['stopped_audio_proof']['transition']==origin
    assert int.from_bytes(m.diagnostic_memory_read(0x458AC,4),'little')==164+1127
    path=tmp_path/'native-stopped-main-nine.ppst';savestates.save_state(m,path)
    clone=savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'],m.profile),path)
    assert compare(m,clone)['equal']
