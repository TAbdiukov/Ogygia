"""Distinct genuine Feeling_Off source, deferred rendering and native commit."""
from copy import deepcopy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208 import native_audio_bridge as audio
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state,save_state
from tests.ot208_state_comparison import fingerprint,compare
from tests.test_ot208_native_audio_bridge import Sink


@pytest.fixture(scope='module')
def evidence():
    firmware,request,selected=(os.environ.get(k) for k in (
        'OT208_UNLOCKED_FIRMWARE','OT208_SHUTDOWN_AUDIO_REQUEST_STATE','OT208_SHUTDOWN_AUDIO_SELECTED_STATE'))
    if not all((firmware,request,selected)):
        pytest.skip('external image and genuine selected-idle/actual Feeling_Off request states required')
    path=Path(request)
    proof=json.loads(path.with_name('proof.json').read_text())
    assert proof['runtime_source_changes']==[]
    profile=OT208Profile(**json.loads(path.with_name('diagnostic.json').read_text())['settings'])
    return firmware,path,Path(selected),profile


@pytest.fixture(scope='module')
def actual(evidence):
    return load_state(OT208Machine(evidence[0],evidence[3]),evidence[1])


@pytest.fixture
def source(actual):
    """Isolated host-context projection; it grants no guest input or request."""
    m=actual
    f=SimpleNamespace(image=bytearray(m.firmware.data),low=bytearray(m.diagnostic_memory_read(0,0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000,0xA000)),
        owner=deepcopy(m.virtual_shutdown_audio_start.snapshot()),sink=Sink())
    f.regs=list(f.owner['native_request_pre']['registers']);f.regs[15]=audio.START_COMMIT
    f.clock=f.owner['native_request_commit']['device_tick']
    def read(address,size):
        for base,data in ((0,f.low),(0x40000000,f.sram),(0x08000000,f.image)):
            if base<=address<address+size<=base+len(data):return bytes(data[address-base:address-base+size])
        pytest.fail('audio source inspected MMIO or out-of-bounds memory')
    f.bridge=audio.NativeAudioBridge(f.image,memory_read=read,registers=lambda n:f.regs[n],
        device_clock=lambda:f.clock,output=f.sink)
    return f


def test_genuine_shutdown_descriptor_renders_its_39_notes_without_stale_wood_parameters(source):
    f=source;before=bytes(f.low),bytes(f.sram),deepcopy(f.owner)
    clip,proof=f.bridge.render_archived_request(f.owner)
    assert (proof['address'],proof['size'],proof['resource_id'])==(0x0828AC8E,0x355,0x99)
    assert proof['resource_name']=='Feeling_Off_mid' and 'native_flags' not in proof
    assert clip.snapshot()['note_count']==39 and clip.snapshot()['rendered_frames']==90205
    assert clip.snapshot()['pcm_sha256']=='4f4e9f72db4618d9ca262da9df3b12db5c67200cf3f5f3b9909f231abba3125b'
    assert clip.snapshot()['source_samples'] is False and f.sink.calls==[]
    assert (bytes(f.low),bytes(f.sram),f.owner)==before
    # Explicit isolated negative authority fixture: this stale old request is
    # not this resource's source. The phone and genuine archive remain intact.
    f.low[0x127D8:0x127F0]=bytes([0xFF])*24
    again,_=f.bridge.render_archived_request(f.owner)
    assert again.pcm==clip.pcm


@pytest.mark.parametrize('kind',['phase','resource','request-source','pre','commit','accepted',
    'frame','parser','channel','catalog-base','catalog-row','payload','code'])
def test_changed_or_missing_shutdown_source_never_reaches_the_host(source,kind):
    f=source
    if kind=='phase':f.owner['phase']='wrong'
    elif kind=='resource':f.owner['resource_id']=0x98
    elif kind=='request-source':
        f.owner['request']['source']='wrong';f.owner['accepted_native_store']['source']='wrong'
    elif kind=='pre':f.owner['native_request_pre']=None
    elif kind=='commit':f.owner['native_request_commit']=None
    elif kind=='accepted':f.owner['accepted_native_store']=None
    elif kind=='frame':f.low[0x27FA4+0x6C]^=1
    elif kind=='parser':f.low[0x1C9EC]^=1
    elif kind=='channel':f.low[0x1C54C+0x234]=1
    elif kind=='catalog-base':f.low[0xFE10]^=4
    elif kind=='catalog-row':f.image[0x292AB0]^=1
    elif kind=='payload':f.image[0x28AC8E+20]^=1
    else:f.image[0x1B6158]^=1
    with pytest.raises(ValueError):f.bridge.observe_start(f.owner)
    f.bridge.service()
    assert not [row for row in f.sink.calls if row[0]=='pcm']


def test_real_request_commit_queues_only_its_native_asset_then_services_outside_cpu(evidence,monkeypatch):
    m=load_state(OT208Machine(evidence[0],evidence[3]),evidence[2])
    bridge=audio.NativeAudioBridge(m.firmware.data,memory_read=m.diagnostic_memory_read,
        registers=m.cpu.reg,device_clock=m.device_clock,output=Sink())
    bridge._output.errors=[]
    row=dict(bridge=bridge,output=bridge._output,errors=[],notices=[],reported=0,backend_reported=0)
    audio._HOST[m]=row
    inside_cpu=[False]
    run_cpu=m.cpu.run
    def observed_cpu(*args,**kwargs):
        inside_cpu[0]=True
        try:return run_cpu(*args,**kwargs)
        finally:inside_cpu[0]=False
    monkeypatch.setattr(m.cpu,'run',observed_cpu)
    def stop(uc,pc,width,user):
        if bridge.snapshot()['pending_host_actions']==1:
            assert bridge._output.calls==[]
            m.pending=('stop','observed_real_shutdown_audio_commit');uc.emu_stop()
    hook=m.uc.hook_add(UC_HOOK_CODE,stop,begin=audio.START_COMMIT+2,end=audio.START_COMMIT+2)
    original_render=audio.render_payload
    def render(*args,**kwargs):
        assert not inside_cpu[0], 'host rendering ran inside a guest callback'
        return original_render(*args,**kwargs)
    try:
        with monkeypatch.context() as patch:
            patch.setattr(audio,'render_payload',render)
            assert m.run(1,quantum=1000)=='observed_real_shutdown_audio_commit'
        assert row['errors']==[]
        assert m.virtual_shutdown_audio_start.snapshot()['issued_start_replies']==0
        before=fingerprint(m)
        bridge.service()
        assert fingerprint(m)==before
        pcm=[r for r in bridge._output.calls if r[0]=='pcm']
        assert len(pcm)==1 and len(pcm[0][1])==180410
        assert bridge.snapshot()['history'][0]['resource_id']==0x99
        with pytest.raises(ValueError):bridge.observe_start(m.virtual_shutdown_audio_start.snapshot())
    finally:
        m.uc.hook_del(hook)
        audio._HOST.pop(m,None)


def test_shared_window_plays_only_the_fresh_shutdown_request_and_load_does_not_replay(evidence,tmp_path,monkeypatch):
    from ot208.shared_window import OT208SharedWindow
    monkeypatch.setenv('SDL_VIDEODRIVER','dummy')
    monkeypatch.setenv('SDL_AUDIODRIVER','dummy')
    m=load_state(OT208Machine(evidence[0],evidence[3]),evidence[2])
    ui=OT208SharedWindow(m,scale=1,host_settings={'audio':{'playback':True,'output_directory':str(tmp_path)}})
    try:
        assert m.run(1,quantum=16)=='budget_exhausted'
        host=audio.host_snapshot(m)
        starts=[row for row in host['bridge']['history'] if row['event']=='start']
        assert len(starts)==1 and starts[0]['resource_id']==0x99
        assert starts[0]['rendered']['note_count']==39 and starts[0]['host_submitted'] is True
        assert host['output']['frames_written']==90205 and host['output']['counts']['played']==1
        assert not host['errors'] and m.virtual_shutdown_audio_start.snapshot()['issued_start_replies']==0
        before=fingerprint(m)
        ui.present();assert ui.pump()
        assert compare(before,fingerprint(m))['equal']
        target=tmp_path/'native-shutdown-request-with-host-audio.ppst';save_state(m,target)
        restored=load_state(OT208Machine(evidence[0],evidence[3]),target)
        before=fingerprint(restored)
        ui.rebind(restored)
        assert audio.host_snapshot(restored)['bridge']['history']==[]
        assert audio.host_snapshot(restored)['output']['frames_written']==0
        assert compare(before,fingerprint(restored))['equal']
    finally:ui.close()
