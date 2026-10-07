"""Shared native request bytes after completed Games, without physical-input claims.

The external image supplies the original counter and setup producers. Fixtures
declare the already captured native cancellation and exercise real endpoint
DATA/cleanup; the fresh mixed-game replay supplies whole-phone evidence.
"""
import struct

import pytest

from ot715 import melody_wake
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_melody_wake import wake_request,publish,audio_action,acknowledge
from test_ot715_melody_stream import data_request,queue_cleanup,cancel_context


def dynamic_request(m,g,*,cancelled=5):
    model,radio,box=wake_request(m,g)
    key=g.key_sound_stream
    # The native release token's request is independent of its row generation.
    # This is isolated setup, not a substitute for a physical C capture.
    key.prestart_released['request']=cancelled
    m.write(0x0307EBA7,bytes((cancelled,)))
    m.cpu.set_reg(5,0x0307EB84)
    execute_original(m,0x03C0459E,0x03C045AC)
    request=m.read(0x0307EBA7,1)[0]
    assert request==(cancelled+1)&255
    m.write(0x03098733,bytes((request,)))
    # Execute the original four parameter-word producer. Retain the existing
    # native wake/setup source slots and exact three-command reservation.
    m.write(0x0309813C,bytes(0x68))
    m.write(0x030981A0,b'\1')
    m.write(0x03093E00,b'\1')
    hook=m._code_hook(lambda uc,address,size,data:m.cpu.return_call(0),0x16C72)
    try:execute_original(m,0x14122)
    finally:m.uc.hook_del(hook)
    m.cpu.set_reg(0,0);execute_original(m,0x14298)
    execute_original(m,0x03CD8B3E,0x14676)
    packet=melody_wake.start_packet(request)
    assert m.read(0x030979EE,8)==struct.pack('<4H',*packet[5:])
    assert m.read(0x0309813C,2)==b'\3\x09'
    assert [(m.u32(0x03098140+8*i),m.read(0x03098144+8*i,1)[0]) for i in range(3)]==[
        (0x03097922,1),(0x03093FA4,4),(0x030979EE,4)]
    m.cpu.branch(0x6023)
    return model,radio,box,packet


def control(m,g,box,model,packet):
    publish(m,g,box,packet,melody_wake.SOURCES);box.advance(2)
    audio_action(m,3,7,m.read(0x03CDD80F,1)[0]);m.write(0x03098738,b'\1')
    publish(m,g,box,model.CONTROL,model.CONTROL_SOURCES);box.advance(2)


@pytest.mark.parametrize('cancelled',[1,5,254,255])
def test_original_counter_and_three_command_producer_pin_successor_request(guarded,cancelled):
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g,cancelled=cancelled)
    publish(m,g,box,packet,melody_wake.SOURCES)
    assert box.control==0x103 and box.active==packet and box.reply is None
    assert model.request_id==(cancelled+1)&255 and model.starts==0
    model.validate_state();box.advance(2);model.validate_state()
    assert model.starts==1 and model.phase=='started'
    assert model.wake_origin[1][1]==cancelled
    assert g.sound_endpoint.request_id==0 and box.boot_stream_completions==1


@pytest.mark.parametrize('damage',['request','counter','driver','source','strobe','generation',
                                 'release-count','started-key','pending-vox','unfinished-vox','code'])
def test_later_id_does_not_relax_native_source_origin_or_clock_ownership(guarded,damage):
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g)
    addresses=melody_wake.SOURCES
    original=m.read(0x03C045AA,2)
    if damage=='request':packet=melody_wake.start_packet(7)
    elif damage=='counter':m.write(0x0307EBA7,b'\7')
    elif damage=='driver':m.write(0x03098733,b'\7')
    elif damage=='source':addresses=(addresses[0]+2,*addresses[1:])
    elif damage=='generation':g.key_sound_stream.prestart_released['generation']=2
    elif damage=='release-count':g.key_sound_stream.prestart_released['release_count']=2
    elif damage=='started-key':g.key_sound_stream.starts=1
    elif damage=='pending-vox':g.vox_stream.pending_descriptor=bytes.fromhex('08a6a69001020001ffff0100')
    elif damage=='unfinished-vox':g.vox_stream.starts=1
    elif damage=='code':m.write(0x03C045AA,b'\0\0')
    before=(m.cpu.snapshot(),m.read(0x03000000,0x200000),m.host_audio.frames_written)
    try:
        with pytest.raises(Trap):
            if damage=='strobe':
                publish(m,g,box,packet,addresses,active=False)
                m.cpu.branch(0x63C3);box.write(box.CONTROL,2,0x101)
            else:publish(m,g,box,packet,addresses)
    finally:m.write(0x03C045AA,original)
    assert model.starts==0 and m.host_audio.frames_written==before[2]


@pytest.mark.parametrize('phase',['staged','active','delivered'])
def test_request6_pending_archive_keeps_original_packet_after_native_source_reuse(guarded,tmp_path,phase,monkeypatch):
    from phoneemu.savestates import save_state,load_state
    from ot715.state import dispose
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g)
    publish(m,g,box,packet,melody_wake.SOURCES,active=phase!='staged')
    if phase=='delivered':
        completed=model.completed
        monkeypatch.setattr(model,'completed',lambda p:model.validate_state() or completed(p))
        box.advance(2)
    m.write(0x03015620,bytes(100))
    m.write(0x030979EE,bytes(8));m.write(0x03098733,b'\x22')
    model.validate_state()
    saved=tmp_path/'request6.ppst';save_state(m,saved)
    clone=load_state(m,saved)
    try:
        endpoint=clone.dsp_mailbox.guard.melody_stream
        endpoint.validate_state()
        if phase=='staged':
            clone.cpu.branch(0x63C3);clone.dsp_mailbox.write(box.CONTROL,2,0x103)
        if phase!='delivered':clone.dsp_mailbox.advance(2)
        assert endpoint.starts==1 and endpoint.request_id==6
        assert clone.dsp_mailbox.reply is None
    finally:dispose(clone)


@pytest.mark.parametrize('damage',['packet-request','token-request','request-bool','delay','source',
                                 'missing-origin','missing-idle-origin'])
def test_saved_dynamic_start_binds_retained_request_and_three_sources(guarded,damage):
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g)
    publish(m,g,box,packet,melody_wake.SOURCES)
    if damage=='packet-request':
        replacement=melody_wake.start_packet(7)
        model.inflight=box.active=replacement
        box.staged=dict(enumerate(replacement))
        g.transmitted_words=dict(enumerate(zip(melody_wake.SOURCES,replacement)))
    elif damage=='token-request':g.key_sound_stream.prestart_released['request']=7
    elif damage=='request-bool':g.key_sound_stream.prestart_released['request']=True
    elif damage=='delay':box.reply_ticks=200;box.due=box.ticks+200
    elif damage=='source':g.transmitted_words[0]=(0x03097924,packet[0])
    else:
        box.advance(2);model.wake_origin=None
        if damage=='missing-idle-origin':model.phase='idle'
    before=(m.cpu.snapshot(),m.read(0x03000000,0x200000),m.host_audio.frames_written)
    with pytest.raises(Trap):model.validate_state()
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x200000),m.host_audio.frames_written)


def test_request6_natural_b7_ack_stop_release_and_cleanup_keep_native_id(guarded,monkeypatch):
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g)
    # Timing and transport are tested; renderer coverage remains unchanged.
    monkeypatch.setattr(model,'_render',lambda **kw:None)
    control(m,g,box,model,packet)
    for _ in range(8):
        publish(m,g,box,data_request(m,model),model.DATA_SOURCES);box.advance(2)
        model.validate_state()
    assert box.sound_reply==(0x02B7,6) and model.scheduled==1
    acknowledge(m,box,model);model.validate_state()
    assert model.acknowledgements==1 and model.request_id==6
    audio_action(m,8,6,3);m.write(0x03098738,b'\0')
    publish(m,g,box,model.STOP,model.CONTROL_SOURCES);box.advance(2)
    publish(m,g,box,model.CLEANUP,queue_cleanup(m,model));box.advance(2)
    audio_action(m,0,6,0,released=True);m.write(0x0309870C,bytes(8))
    publish(m,g,box,model.RELEASE,model.RELEASE_SOURCES);box.advance(2)
    assert model.phase=='idle' and model.wake_origin is None
    assert model.starts==model.controls==model.stops==model.releases==model.cleanup.completions==1
    assert model.cancelled==0 and box.boot_stream_completions==1


def test_request6_original_cancellation_retires_without_a_b7(guarded,monkeypatch):
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g)
    monkeypatch.setattr(model,'_render',lambda **kw:None)
    control(m,g,box,model,packet)
    publish(m,g,box,data_request(m,model),model.DATA_SOURCES);box.advance(2)
    cancel_context(m)
    model.cancel_started(m.uc,0x03CD86AA,2,None)
    assert model.cancel_candidate==(1,6)
    audio_action(m,8,6,3);m.write(0x03098738,b'\0')
    publish(m,g,box,model.STOP,model.CONTROL_SOURCES)
    model.validate_state();box.advance(2);model.validate_state()
    assert model.cancelled==1 and box.reply is None and box.sound_due is None


@pytest.mark.parametrize('published',[False,True])
def test_request6_eof_archive_retains_exact_native_b7_and_playback_deadline(guarded,tmp_path,published,monkeypatch):
    from phoneemu.savestates import save_state,load_state
    from ot715.state import dispose
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g)
    monkeypatch.setattr(model,'_render',lambda **kw:None)
    control(m,g,box,model,packet)
    for _ in range(8):
        publish(m,g,box,data_request(m,model),model.DATA_SOURCES);box.advance(2)
    if published:box.advance(model.playback_ticks)
    expected=(model.payload,model.wake_epoch,model.playback_ticks,box.sound_due,box.reply,box.sound_reply)
    model.validate_state()
    native_reply=box.reply if published else box.sound_reply
    if published:box.reply=(0x02B7,2)
    else:box.sound_reply=(0x02B7,2)
    with pytest.raises(Trap):model.validate_state()
    if published:box.reply=native_reply
    else:box.sound_reply=native_reply
    saved=tmp_path/'request6-eof.ppst';save_state(m,saved)
    clone=load_state(m,saved)
    try:
        endpoint=clone.dsp_mailbox.guard.melody_stream
        mailbox=clone.dsp_mailbox
        endpoint.validate_state()
        assert endpoint.request_id==6
        assert expected==(endpoint.payload,endpoint.wake_epoch,endpoint.playback_ticks,
                          mailbox.sound_due,mailbox.reply,mailbox.sound_reply)
        assert (mailbox.reply if published else mailbox.sound_reply)==(0x02B7,6)
    finally:dispose(clone)


def test_completed_original_vox_data_cleanup_can_precede_dynamic_file_wake(guarded):
    from test_ot715_vox_stream import start,transaction,data,native_action
    from test_ot715_sound_cleanup import prepare_cleanup,SLOT
    from test_ot715_key_sound_cleanup import native_enqueue
    from test_ot715_key_sound_stream import publish as vox_publish
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g)
    vox=g.vox_stream
    for address,original in m.factory_fallback._activation_clock_guards:
        if address<0x03A00000:m.write(address,original)
    # Four complete native-protocol generations, independent of the global ID.
    # No endpoint counter is used to construct the later file's request byte.
    for request in range(1,5):
        descriptor=m.read(0x0307EBDC,12)
        start_packet=start(m,vox,source=0x90A6A608)
        m.write(0x03098733,bytes((request,)))
        transaction(vox,start_packet,vox.START_SOURCES)
        native_action(m,3,7,m.read(0x03CDD80F,1)[0]);m.write(0x03098738,b'\1')
        transaction(vox,vox.CONTROL,vox.CONTROL_SOURCES)
        while not vox.eof:transaction(vox,data(m,vox),vox.DATA_SOURCES)
        native_action(m,8,6,3);m.write(0x03098738,b'\0')
        transaction(vox,vox.STOP,vox.CONTROL_SOURCES)
        m._remap_low_ram();m.write(0,m.firmware.data[0x507188:0x567188])
        prepare_cleanup(m,g,release_completed=True);m.write(0x0307EB98,b'\x0c')
        native_enqueue(m,request)
        m.write(0x0307EBF8,bytes.fromhex('00830000'))
        vox_publish(m,g,vox.CLEANUP,tuple(SLOT+2*i for i in range(5)));box.advance(2)
        native_action(m,0,6,0,released=True);m.write(0x0309870C,bytes(8))
        vox_publish(m,g,vox.RELEASE,vox.RELEASE_SOURCES);box.advance(2)
        m.write(0x0307EBDC,descriptor)
    assert vox.phase=='idle' and vox.starts==vox.cleanup.completions==4
    vox.validate_state()
    # Restore the declared file producer/empty-ring source, which the prior
    # stream legitimately reused. Its retained C5 token still owns file6.
    from test_ot715_melody_stream import ALLOCATION
    m.w32(0x0307EBD0,5208);m.write(0x0309872C,struct.pack('<IHBB',5208,0xFFFF,0,6))
    m.write(0x0307EBE1,b'\1');m.write(0x0307EBA7,b'\6')
    audio_action(m,2,6,3);m.write(0x0309872B,b'\0')
    control_pointer,ring,buffer=ALLOCATION
    m.w32(0x03098718,control_pointer);m.w32(control_pointer+12,ring)
    m.write(ring,struct.pack('<4HI',504,0,0,0,buffer))
    m.write(0x0307EBAC,struct.pack('<IHHIHH',0x03015620,100,0,0x03016690,0,0))
    m.write(0x03015620,melody_wake.plan(model,model.pending_descriptor).section_data)
    m.write(0x03094F9A,b'\1');m.write(0x03094F9E,b'\0');m.write(0x03093DA4,b'\1\0')
    m.cpu.branch(0x6023)
    original=vox.payload
    vox.payload=bytes((original[0]^1,))+original[1:]
    with pytest.raises(Trap,match='preceding VOX'):melody_wake.validate_start(model,packet)
    assert model.inflight is None
    vox.payload=original
    publish(m,g,box,packet,melody_wake.SOURCES);box.advance(2)
    assert model.request_id==6 and model.starts==1
    model.validate_state()


def test_request6_cancelled_archive_replays_only_remaining_cleanup(guarded,tmp_path,monkeypatch):
    from phoneemu.savestates import save_state,load_state
    from ot715.state import dispose
    m,g=guarded
    model,radio,box,packet=dynamic_request(m,g)
    monkeypatch.setattr(model,'_render',lambda **kw:None)
    control(m,g,box,model,packet)
    publish(m,g,box,data_request(m,model),model.DATA_SOURCES);box.advance(2)
    cancel_context(m);model.cancel_started(m.uc,0x03CD86AA,2,None)
    audio_action(m,8,6,3);m.write(0x03098738,b'\0')
    publish(m,g,box,model.STOP,model.CONTROL_SOURCES);box.advance(2)
    model.validate_state()
    archive=tmp_path/'request6-cancelled.ppst';save_state(m,archive)
    clone=load_state(m,archive)
    try:
        h=clone.dsp_mailbox.guard;s=h.melody_stream;b=clone.dsp_mailbox
        assert s.cancelled==1 and s.cancel_candidate==(1,6) and s.phase=='stopped'
        assert b.sound_due is b.reply is None and clone.host_audio.frames_written==0
        publish(clone,h,b,s.CLEANUP,queue_cleanup(clone,s));b.advance(2)
        audio_action(clone,0,6,0,released=True);clone.write(0x0309870C,bytes(8))
        publish(clone,h,b,s.RELEASE,s.RELEASE_SOURCES);b.advance(2)
        assert s.phase=='idle' and s.wake_origin is None and s.replies==s.acknowledgements==0
    finally:dispose(clone)
