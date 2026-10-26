"""Controlled sound archive schemas, not native playback or boot evidence.

Requests/streams below are declared scalar prerequisites. Loading must preserve
their actual bytes and causal clock, execute no guest work and open no mixer.
Native request/upload execution is covered separately by transport fixtures.
"""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

import pytest

from ot756 import state,sound
from ot756.external_link import BOOT_SEGMENTS,FIRMWARE_WORDS,SOURCE
from ot756.external_port import FIELD,CONTROL
from ot756.machine import OT756Machine,COPY_RANGES
from ot756.profile import OT756Profile
from ot756.sound_formats import decode
from phoneemu.savestates import _json,load_state,save_state
from unicorn.arm_const import UC_ARM_REG_CPSR,UC_ARM_REG_SPSR
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture,write_fixture,object_node
from test_ot756_mailbox_transport_state import protected
from test_ot756_sound_formats import score
from ot756_sound_state_helpers import legacy_sound_projection
from ot756_camera_state_helpers import before_camera_variants


@pytest.fixture
def machine(firmware,tmp_path):
    # Construct with the actual complete policy so its graph insertion order
    # matches a replacement, rather than appending a link to a different Board.
    m=OT756Machine(firmware,OT756Profile(virtual_external_port=True,virtual_full_battery=False),
                   output=tmp_path/'sound',fresh=True,read_only=True)
    m.remap()
    for destination,source,size in COPY_RANGES:
        m.memory.write_code(destination,m.firmware.data[source:source+size])
    m.write(0x50000,score())
    for mode in (0x11,0x12,0x17,0x1B):
        m.uc.reg_write(UC_ARM_REG_CPSR,0x60000020|mode)
        m.cpu.set_reg(13,0x40000+0x100*mode);m.cpu.set_reg(14,0x03001001+0x100*mode)
        m.uc.reg_write(UC_ARM_REG_SPSR,0xA0000013+mode)
    m.uc.reg_write(UC_ARM_REG_CPSR,0x60000033)
    yield m
    state.dispose(m)


def declared(m,phase):
    s=m.board.sound;r=s.channels[0];payload=score()
    if phase in('pristine','dormant-lag'):return s
    link=m.board.external_link
    link.phase='started';link.probes=1;link.boot_segment=len(BOOT_SEGMENTS)
    link.boot_words=sum(x[1] for x in BOOT_SEGMENTS);link.acknowledgements=1
    link.firmware_words=FIRMWARE_WORDS
    m.board.external_port.stage='available';m.board.external_port.probe_count=link.probes
    # Complete declared retired port configuration, including its bounded old
    # owner address. No initializer return or current frame is fabricated.
    m.board.external_port.configuration={FIELD:0x2000,CONTROL:0x80}
    m.board.external_port.owner_sp=0x51000
    r.update(generation=1,phase='open',expected=len(payload),arguments=(1,0,len(payload),0,0))
    s.history=[dict(event='native_open',channel=1,generation=1,ticks=0,epoch=0)]
    if phase=='open':return s
    if phase=='staged':
        r['staged']=payload[:2]
        m.board.external_link.transfer=dict(kind='sound',source=0x50000,count=2,cursor=1,index=0x2BFF)
    elif phase in('unpublished','notified'):
        r['pending']=dict(sequence=0,data=payload[:4],ticks=0,epoch=0,entries=0,notified=phase=='notified')
        if phase=='unpublished':
            m.board.external_link.transfer=dict(kind='sound',source=0x50000,count=2,cursor=2,index=0x2BFF)
    else:
        audio=decode(payload)
        r.update(data=payload,chunks=1,next_sequence=1,format=audio.format,
                 duration_us=audio.duration_us,phase=phase,
                 due=max(1,(audio.duration_us*sound.RATE+999999)//1_000_000) if phase=='playing' else None)
    return s


def attrs(manifest):return object_node(manifest['graph'],'ot756.sound.SoundChip')['attrs']
def channel(manifest,index=0):
    nodes=manifest['graph']['nodes']
    return nodes[nodes[attrs(manifest)['channels']['ref']]['items'][index]['ref']]
def set_channel(manifest,key,value):
    node=channel(manifest)
    for pair in node['items']:
        if pair[0]==key:pair[1]=value;return
    raise AssertionError(key)


@pytest.mark.parametrize('phase',('pristine','open','staged','unpublished','notified','playing','complete','closed'))
def test_sound_phases_replace_resave_without_execution_or_host_output(machine,tmp_path,monkeypatch,phase):
    m=machine;declared(m,phase)
    path=tmp_path/'current.ppst';save_state(m,path);before=protected(m)
    def forbidden(*a,**kw):pytest.fail('load/resave performed guest work or host presentation')
    with monkeypatch.context() as p:
        p.setattr(type(m.cpu),'run',forbidden)
        p.setattr(sound,'host_output',forbidden)
        p.setattr(sound,'render',forbidden)
        p.setattr(sound.SoundChip,'observe_epoch',forbidden)
        clone=load_state(m,path)
        assert clone is not m and protected(clone)==before==protected(m)
        save_state(clone,tmp_path/'resave.ppst')
        assert protected(load_state(clone,tmp_path/'resave.ppst'))==before
        assert sound.host_settings(clone)=={}


@pytest.mark.parametrize('grid',('legacy1024','counter32768'))
def test_complete_before_sound_identity_adopts_only_empty_actual_clock_origin(machine,tmp_path,monkeypatch,grid):
    m=machine;m.profile=replace(m.profile,virtual_frame_timebase=grid)
    # Advance all existing peers coherently, while declaring the new unused
    # sound observer has not yet seen that epoch. No active sound is skipped.
    from test_ot756_external_link import advance_epoch
    with monkeypatch.context() as p:
        p.setattr(sound.SoundChip,'observe_epoch',lambda self:None)
        advance_epoch(m,32)
    manifest,blobs=capture(m,tmp_path/'current.ppst')
    legacy_sound_projection(m,manifest)
    manifest['identity']['configuration_sha256']=sha256(_json(
        state._before_sound_configuration(state.configuration(m)))).hexdigest()
    path=tmp_path/'CONTROLLED-before-sound.ppst';write_fixture(path,manifest,blobs);before=protected(m)
    def forbidden(*a,**kw):pytest.fail('old Sound adoption replayed work or host output')
    with monkeypatch.context() as p:
        p.setattr(type(m.cpu),'run',forbidden);p.setattr(sound,'host_output',forbidden)
        p.setattr(sound.SoundChip,'observe_epoch',forbidden)
        clone=load_state(m,path)
        assert clone.board.sound.pristine()
        assert (clone.board.sound.last_ticks,clone.board.sound.last_epoch)==(32,1)
        assert (clone.board.timers.elapsed_ticks,clone.board.timers.epochs)==(32,1)
        expected=deepcopy(before)
        expected_sound=object_node(expected[2],'ot756.sound.SoundChip')['attrs']
        expected_sound.update(last_ticks=32,last_epoch=1)
        assert protected(clone)==expected
        save_state(clone,tmp_path/'resave.ppst')
        assert load_state(clone,tmp_path/'resave.ppst').board.sound.pristine()
    assert protected(m)==before


@pytest.mark.parametrize('change',('missing','owner','class','channel-alias','history-alias',
    'mutable-bytes','foreign-blob','future-clock','future-buffer-entry','detached-staged',
    'wrong-decoded-format','wrong-decoded-duration','arguments-path','hidden-node','extra-field',
    'open-complete-extent','odd-notified-data'))
def test_sound_corruptions_reject_before_mapping_or_source_mutation(machine,tmp_path,monkeypatch,change):
    m=machine;declared(m,'playing' if change.startswith('wrong-decoded') else 'pristine')
    if change in('future-buffer-entry','odd-notified-data'):declared(m,'notified')
    if change=='open-complete-extent':declared(m,'open')
    manifest,blobs=capture(m,tmp_path/'current.ppst');a=attrs(manifest);nodes=manifest['graph']['nodes']
    if change=='missing':del object_node(manifest['graph'],'ot756.board.Board')['attrs']['sound']
    elif change=='owner':a['machine']=deepcopy(object_node(manifest['graph'],'ot756.board.Board')['attrs']['timers'])
    elif change=='class':object_node(manifest['graph'],'ot756.sound.SoundChip')['cls']='ot756.uart.UartChannels'
    elif change=='channel-alias':
        seq=nodes[a['channels']['ref']]['items'];seq[1]=deepcopy(seq[0])
    elif change=='history-alias':a['history']=deepcopy(a['channels'])
    elif change in('mutable-bytes','foreign-blob'):
        pairs=dict(channel(manifest)['items']);encoded=pairs['data']
        if change=='mutable-bytes':encoded['mutable']=True
        else:
            pairs2=dict(channel(manifest,1)['items']);pairs2['staged'].update(encoded)
    elif change=='future-clock':a['last_ticks']=32;a['last_epoch']=1
    elif change=='future-buffer-entry':
        pending=dict(channel(manifest)['items'])['pending'];pairs=nodes[pending['ref']]['items']
        next(p for p in pairs if p[0]=='entries')[1]=m.instruction_entries+1
    elif change=='detached-staged':
        blob=dict(channel(manifest)['items'])['staged']['blob'];blobs[blob]=b'XX'
        # Direct schema rejection is independent of the container hash layer.
    elif change=='wrong-decoded-format':set_channel(manifest,'format','WAVE PCM')
    elif change=='wrong-decoded-duration':
        set_channel(manifest,'duration_us',1);set_channel(manifest,'due',1)
    elif change=='arguments-path':
        node=nodes[dict(channel(manifest)['items'])['arguments']['ref']]
        node['path']=state._SOUND_PATH+[['attr','hidden']]
    elif change in('open-complete-extent','odd-notified-data'):
        if change=='open-complete-extent':
            blob=dict(channel(manifest)['items'])['data']['blob'];payload=score()
            set_channel(manifest,'chunks',1);set_channel(manifest,'next_sequence',1)
        else:
            pending=dict(channel(manifest)['items'])['pending']
            blob=dict(nodes[pending['ref']]['items'])['data']['blob'];payload=score()[:3]
        blobs[blob]=payload
        manifest['blobs'][blob]=dict(bytes=len(payload),sha256=sha256(payload).hexdigest())
    elif change=='hidden-node':nodes.append(dict(kind='list',path=state._SOUND_PATH+[['attr','hidden']],items=[]))
    else:a['new_unsafe']=1
    before=protected(m)
    with pytest.raises(ValueError):state._sound_saved_schema(m,manifest,blobs,old=False)
    def forbidden(*a,**kw):pytest.fail('invalid Sound graph reached memory adoption')
    p=tmp_path/'invalid.ppst';write_fixture(p,manifest,blobs)
    with monkeypatch.context() as patch:
        patch.setattr(state,'prepare_memory',forbidden)
        with pytest.raises(ValueError):load_state(m,p)
    assert protected(m)==before


@pytest.mark.parametrize('activity',('command40','command44','event46','transfer','layout','buffer','stored-layout'))
def test_before_sound_omission_cannot_hide_native_sound_provenance(machine,tmp_path,activity):
    m=machine;manifest,blobs=capture(m,tmp_path/'current.ppst');legacy_sound_projection(m,manifest)
    nodes=manifest['graph']['nodes'];link=object_node(manifest['graph'],'ot756.external_link.ExternalLink')['attrs']
    if activity.startswith('command'):
        opcode=int(activity[-2:],16)
        history=nodes[link['history']['ref']]
        index=len(nodes);history['items'].append({'ref':index})
        nodes.append(dict(kind='dict',path=history['path']+[['index',0]],items=[['kind','command'],['opcode',opcode]]))
    elif activity=='event46':link['response_code']=0x46
    elif activity=='transfer':
        index=len(nodes);link['transfer']={'ref':index}
        nodes.append(dict(kind='dict',path=[['attr','board'],['attr','external_link'],['attr','transfer']],items=[['kind','sound']]))
    elif activity=='layout':link['index']=0x3F04
    elif activity=='buffer':link['index']=0x2BFF
    else:next(p for p in nodes[link['configuration']['ref']]['items'] if p[0]==0x3F04)[1]=0x2800
    before=protected(m)
    with pytest.raises(ValueError):state._sound_saved_schema(m,manifest,blobs,old=True)
    assert protected(m)==before


def test_sound_host_settings_follow_replacement_and_disposal_never_start_audio(machine,tmp_path,monkeypatch):
    m=machine;sound.configure_host(m,{'enabled':False,'volume':0.25})
    path=tmp_path/'host.ppst';save_state(m,path)
    def forbidden(*a,**kw):pytest.fail('replacement created host audio')
    monkeypatch.setattr(sound,'host_output',forbidden)
    clone=load_state(m,path)
    assert sound.host_settings(clone)==sound.host_settings(m)=={'enabled':False,'volume':0.25}
    closed=[];sound._HOST[clone]['audio']=SimpleNamespace(close=lambda:closed.append(True))
    state.dispose(clone);assert closed==[True] and clone not in sound._HOST
    assert sound.host_settings(m)=={'enabled':False,'volume':0.25}


def test_valid_old_idle_archive_can_replace_an_active_live_sound_session(machine,tmp_path,monkeypatch):
    m=machine;manifest,blobs=capture(m,tmp_path/'idle-current.ppst')
    legacy_sound_projection(m,manifest)
    manifest['identity']['configuration_sha256']=sha256(_json(
        state._before_sound_configuration(state.configuration(m)))).hexdigest()
    path=tmp_path/'CONTROLLED-old-idle.ppst';write_fixture(path,manifest,blobs)
    declared(m,'playing');before=protected(m)
    def forbidden(*a,**kw):pytest.fail('old idle replacement executed or presented audio')
    with monkeypatch.context() as p:
        p.setattr(type(m.cpu),'run',forbidden);p.setattr(sound,'host_output',forbidden)
        clone=load_state(m,path)
    assert clone is not m and clone.board.sound.pristine()
    assert clone.board.sound.last_ticks==clone.board.sound.last_epoch==0
    assert m.board.sound.channels[0]['phase']=='playing' and protected(m)==before


def test_replaced_notified_bytes_wait_for_a_later_native_instruction_and_epoch(machine,tmp_path):
    from test_ot756_timer_bank0 import fragment
    m=machine;declared(m,'notified');path=tmp_path/'pending.ppst';save_state(m,path)
    before=protected(m);clone=load_state(m,path);s=clone.board.sound
    s.observe_epoch()
    assert s.channels[0]['pending']is not None and s.channels[0]['data']==b''
    # A genuine original MOVS/BX leaf retires; no instruction counter is patched.
    fragment(clone,0x03B4633E)
    s.observe_epoch();assert s.channels[0]['pending']is not None
    clone.board.timers.advance(1);s.observe_epoch()
    r=s.channels[0]
    assert r['pending']is None and r['data']==score()[:4] and r['chunks']==r['next_sequence']==1
    assert clone.board.interrupts.causes&(1<<SOURCE)
    s.observe_epoch();assert r['data']==score()[:4] and r['chunks']==1
    assert protected(m)==before


def test_sound_policy_adds_one_complete_tail_without_historical_crossproducts(machine):
    m=machine;current=state.configuration(m);variants=before_camera_variants(m)
    assert current['sound_policy']==sound.POLICY
    assert variants[-1]==state._before_sound_configuration(current)
    assert len(variants)==20 and all('sound_policy'not in c for c in variants)
    m.profile=replace(m.profile,virtual_frame_timebase='counter32768')
    current=state.configuration(m)
    assert before_camera_variants(m)==(state._before_bank2_configuration(current),
                                            state._before_sound_configuration(current))
    m.profile=replace(m.profile,virtual_sound=False)
    assert m.profile.snapshot()['virtual_sound']is False
    assert before_camera_variants(m)==()
