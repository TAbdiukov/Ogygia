"""Observed post-C file wake, isolated native producers and retained ownership.

The setup declares completed startup/RF history and original empty-ring state;
fresh physical Home capture supplies the separate whole-phone evidence.
"""
import struct

import pytest

from ot715 import melody_wake
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_key_sound_stream import action
from test_ot715_key_sound_wake_release import wake_release_request,stage_compound
from test_ot715_melody_stream import (
    ALLOCATION, active, cancel_context, data_request, queue_cleanup, request, stop_release, transaction,
)


def wake_request(m,g,*,native=False):
    key,r,box=wake_release_request(m,g)
    stage_compound(m,g,key,box,publish=True)
    box.advance(2)
    model=g.melody_stream
    g.sound_endpoint.started=True
    g.sound_endpoint.request_id=0
    g.sound_endpoint.packets=8
    g.sound_endpoint.completions=1
    g.sound_endpoint.payload=g.sound_endpoint.expected
    box.boot_stream_completions=1
    box.stream_data_completions=8
    box.stream_control_completions=1
    box.stream_stop_completions=box.stream_release_completions=1
    # The original1918 consumer advances the shared request byte, rather than
    # deriving it from an endpoint's local START count.
    m.write(0x0307EBA7,bytes((key.prestart_released['request'],)))
    m.cpu.set_reg(5,0x0307EB84)
    execute_original(m,0x03C0459E,0x03C045AC)
    assert m.read(0x0307EBA7,1)==b'\2'
    start=request(m,model,request_id=2,source=0x90A3A307)
    assert start==melody_wake.START
    result=melody_wake.plan(model,model.pending_descriptor)
    m.write(0x0307EBAC,struct.pack('<IHHIHH',0x03015620,100,0,0x03016690,0,0))
    m.write(0x03015620,result.section_data)
    m.write(0x03094FA4,b'\1\0')
    m.write(0x0307EB6C,b'\1')
    m.write(0x03093965,b'\0')
    m.write(0x03093996,b'\0')
    m.write(0x03094F9A,b'\1')
    m.write(0x03094F9E,b'\0')
    m.write(0x03093DA4,b'\1\0')
    m.write(0x03093FA4,struct.pack('<4H',*start[:4]))
    m.write(0x030979EE,struct.pack('<4H',*start[4:]))
    if native:
        # Original wake/header and both setup producers execute. The external
        # frame-clock service is explicit fixture setup, never runtime policy.
        m.write(0x0309813C,bytes(0x68))
        m.write(0x030981A0,b'\1')
        m.write(0x03093E00,b'\1')
        hook=m._code_hook(lambda uc,address,size,data:m.cpu.return_call(0),0x16C72)
        try: execute_original(m,0x14122)
        finally: m.uc.hook_del(hook)
        m.cpu.set_reg(0,0)
        execute_original(m,0x14298)
        execute_original(m,0x03CD8B3E,0x14676)
        assert m.read(0x0309813C,2)==b'\3\x09'
        assert [(m.u32(0x03098140+8*i),m.read(0x03098144+8*i,1)[0]) for i in range(3)]==[
            (0x03097922,1),(0x03093FA4,4),(0x030979EE,4)]
        assert m.read(0x030979EE,8)==struct.pack('<4H',*start[4:])
    m.cpu.branch(0x6023)
    return model,r,box


def publish(m,g,box,packet,addresses,*,active=True):
    for i,(source,word) in enumerate(zip(addresses,packet)):
        m.cpu.branch(0x03C39137)
        m.cpu.set_reg(1,source+2)
        box.write(box.WINDOW+4*i,2,word)
    m.cpu.branch(0x6023)
    box.write(box.HEADER,2,len(packet)<<8|box.sequence)
    if active:
        m.cpu.branch(0x63C3)
        strobe=0x103 if melody_wake.is_start(packet) else 0x102 if packet==g.melody_stream.CLEANUP else 0x101
        box.write(box.CONTROL,2,strobe)


def audio_action(m,state,action_id,delay,*,released=False):
    action(m,state,action_id,delay,released=released)
    m.write(0x03094FA4,bytes((int(not released),0)))
    m.write(0x0307EB6C,bytes((int(not released),)))


def controlled(m,g,box,model):
    publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES)
    box.advance(2)
    audio_action(m,3,7,m.read(0x03CDD80F,1)[0])
    m.write(0x03098738,b'\1')
    publish(m,g,box,model.CONTROL,model.CONTROL_SOURCES)
    box.advance(2)


def score_eof(m,g,box,model):
    controlled(m,g,box,model)
    for _ in range(8):
        publish(m,g,box,data_request(m,model),model.DATA_SOURCES);box.advance(2)


def acknowledge(m,box,model):
    box.advance(model.playback_ticks)
    m.cpu.branch(0x03C39145)
    for i in range(2):box.read(box.WINDOW+4*i,2)
    m.cpu.branch(0x5F27);box.read(box.HEADER,2)
    m.cpu.branch(0x6293);box.write(box.CONTROL,2,box.control&0xFDFF)


def retire_preview(machine, guard, *, discard_first=False):
    machine.dsp_mailbox.guard = guard
    guard.sound_endpoint.started = True
    guard.sound_endpoint.acknowledgements = 1
    stream = guard.melody_stream
    if discard_first:
        from test_ot715_file_sound_precontrol import cleanup_copy, observed, publish as publish_precontrol
        box = machine.dsp_mailbox
        box.sound_cleanup_completions = 1
        packet = request(machine, stream, repeats=2)
        publish_precontrol(machine, guard, stream, packet, stream.START_SOURCES)
        box.advance(2)
        observed(machine, stream)
        publish_precontrol(machine, guard, stream, stream.CLEANUP, cleanup_copy(machine, stream))
        box.advance(2)
        assert stream.discarded_before_control == 1
    active(machine, stream, repeats=2, request_id=18 if discard_first else 17)
    transaction(stream, data_request(machine, stream), stream.DATA_SOURCES)
    cancel_context(machine)
    stream.cancel_started(machine.uc, 0x03CD86AA, 2, None)
    stop_release(machine, stream)
    transaction(stream, stream.CLEANUP, queue_cleanup(machine, stream))
    assert stream.phase == 'idle' and stream.cancelled == 1
    assert stream.starts == stream.cleanup.completions == 1 + int(discard_first)


@pytest.mark.parametrize('discard_first', [False, True], ids=['preview', 'prior-state2-cancellation'])
def test_shutdown_wake_after_retired_preview_keeps_its_own_transport_and_saved_deadline(
        guarded, tmp_path, discard_first):
    from ot715.state import dispose
    from phoneemu.savestates import load_state, save_state

    m, g = guarded
    retire_preview(m, g, discard_first=discard_first)
    model, _, box = wake_request(m, g)
    score_eof(m, g, box, model)
    assert model.starts == 2 + int(discard_first) and model.controls == 2
    assert model.data_frames == 9 and model.cancelled == 1
    assert model.payload == model.plan().transport_data
    assert box.sound_due == model.wake_epoch + model.playback_ticks
    model.validate_state()

    origin = model.wake_origin
    model.wake_origin = origin[:3]
    with pytest.raises(Trap, match='retired SEQ cancellation count|preceding SEQ history'):
        model.validate_state()
    model.wake_origin = origin
    path = tmp_path / 'shutdown-after-preview.ppst'
    save_state(m, path)
    restored = load_state(m, path)
    try:
        box = restored.dsp_mailbox
        stream = box.guard.melody_stream
        assert stream.wake_origin == origin and stream.data_frames == 9
        acknowledge(restored, box, stream)
        audio_action(restored, 8, 6, 3)
        restored.write(0x03098738, b'\0')
        publish(restored, box.guard, box, stream.STOP, stream.CONTROL_SOURCES)
        box.advance(2)
        audio_action(restored, 0, 6, 0, released=True)
        restored.write(0x0309870C, bytes(8))
        publish(restored, box.guard, box, stream.RELEASE, stream.RELEASE_SOURCES)
        box.advance(2)
        publish(restored, box.guard, box, stream.CLEANUP, queue_cleanup(restored, stream))
        box.advance(2)
        assert stream.phase == 'idle' and stream.wake_origin is None
        assert stream.stops == stream.releases == 2
        assert stream.cleanup.completions == 2 + int(discard_first)
        assert stream.acknowledgements == stream.cancelled == 1
    finally:
        dispose(restored)


def test_original_wake_and_file_producers_reserve_three_commands_without_restarting_startup(guarded):
    m,g=guarded
    model,r,box=wake_request(m,g,native=True)
    old=(box.boot_stream_completions,box.stream_data_completions,g.sound_endpoint.request_id,
         g.sound_endpoint.acknowledgements,box.replies,box.acknowledgements)
    publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES)
    before=m.cpu.snapshot(),m.read(0x03000000,0x200000)
    assert model.inflight==melody_wake.WAKE_START and box.control==0x103
    model.validate_state()
    box.advance(1)
    assert model.starts==0 and model.phase=='idle'
    box.advance(1)
    assert model.starts==1 and model.request_id==2 and model.phase=='started'
    assert model.payload==b'' and box.reply is None
    assert old==(box.boot_stream_completions,box.stream_data_completions,g.sound_endpoint.request_id,
                g.sound_endpoint.acknowledgements,box.replies,box.acknowledgements)
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x200000))


@pytest.mark.parametrize('mutation',['cancel','release','reset','history','radio-owner','radio-clock',
    'awake','wake-source','descriptor','staging-data','staging-length','source','scalar','request','code'])
def test_post_cancel_file_wake_requires_its_original_origin_source_and_audio_clock(guarded,mutation):
    m,g=guarded
    model,r,box=wake_request(m,g)
    packet=list(melody_wake.WAKE_START)
    addresses=list(melody_wake.SOURCES)
    original=m.read(0x141EA,2)
    if mutation=='cancel': g.key_sound_stream.prestart_released['returned']=False
    elif mutation=='release': g.key_sound_stream.prestart_releases=0
    elif mutation=='reset': box.radio_reset_completions=0
    elif mutation=='history': r.history=r.history[:2]+(r.history[1],)+r.history[3:]
    elif mutation=='radio-owner': m.write(0x0308432C+16*r.owners[0],b'\1')
    elif mutation=='radio-clock': m.write(0x03094FA4,b'\1\1')
    elif mutation=='awake': m.write(0x03094F9A,b'\0')
    elif mutation=='wake-source': m.write(0x03097922,b'\x3b\1')
    elif mutation=='descriptor': model.pending_descriptor=model.pending_descriptor[:7]+b'\2'+model.pending_descriptor[8:]
    elif mutation=='staging-data': m.write(0x03015620,b'\0\0')
    elif mutation=='staging-length': m.write(0x0307EBB0,b'\x62\0')
    elif mutation=='source': addresses[0]+=2
    elif mutation=='scalar': packet[6]+=1
    elif mutation=='request': packet[7]=0x300
    else: m.write(0x141EA,b'\0\0')
    try:
        with pytest.raises(Trap): publish(m,g,box,tuple(packet),tuple(addresses))
    finally: m.write(0x141EA,original)
    assert model.inflight is None and model.starts==0


@pytest.mark.parametrize('phase',['staged','active'])
def test_saved_wake_start_retains_whole_packet_after_rf_and_file_staging_reuse(guarded,tmp_path,phase):
    from phoneemu.savestates import save_state,load_state
    from ot715.state import dispose
    m,g=guarded
    model,r,box=wake_request(m,g)
    publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES,active=phase=='active')
    m.write(0x03015620,bytes(100))
    for pointer in r.copies: m.write(pointer,b'\xa5\xa5')
    model.validate_state()
    saved=tmp_path/'post-cancel-file.ppst'
    save_state(m,saved)
    restored=load_state(m,saved)
    try:
        restored_model=restored.dsp_mailbox.guard.melody_stream
        restored_model.validate_state()
        if phase=='staged':
            restored.cpu.branch(0x63C3)
            restored.dsp_mailbox.write(restored.dsp_mailbox.CONTROL,2,0x103)
        restored.dsp_mailbox.advance(2)
        assert restored_model.starts==1 and restored_model.request_id==2
        assert restored_model.phase=='started' and restored_model.payload==b''
        assert restored.dsp_mailbox.reply is None
    finally: dispose(restored)


@pytest.mark.parametrize('mutation',['origin-bool','cancel-bool','delay','source','packet-bool',
    'control','resource','playback','payload','epoch','phase'])
def test_saved_new_wake_origin_cannot_replace_resource_transport_or_timing(guarded,mutation):
    m,g=guarded
    model,r,box=wake_request(m,g)
    publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES)
    if mutation=='origin-bool': model.wake_origin=(True,*model.wake_origin[1:])
    elif mutation=='cancel-bool':
        o=model.wake_origin;model.wake_origin=(o[0],(True,*o[1][1:]),o[2])
    elif mutation=='delay': box.reply_ticks=200;box.due=box.ticks+200
    elif mutation=='source': g.transmitted_words[0]=(0x03097924,0x013A)
    elif mutation=='packet-bool': box.active=box.active[:2]+(True,)+box.active[3:]
    elif mutation=='control': box.control=0x102
    elif mutation=='resource': model.descriptor=model.descriptor[:7]+b'\2'+model.descriptor[8:]
    elif mutation=='playback': model.playback_ticks+=1
    elif mutation=='payload': model.payload=b'\0'*14
    elif mutation=='epoch': model.wake_epoch=box.ticks
    else: model.phase='unowned'
    with pytest.raises(Trap): model.validate_state()


def test_new_wake_uses_original_data_and_sequence_deadline_with_one_audio_reference(guarded,monkeypatch):
    m,g=guarded
    model,r,box=wake_request(m,g)
    renders=[]
    monkeypatch.setattr(model,'_render',lambda **kw:renders.append(kw))
    publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES)
    box.advance(2)
    # Saved decoder/resource caches cannot alter this origin's source or score.
    expected=model.plan()
    model._plans[model.descriptor]=object()
    model._resources=object()
    assert model.plan().section_data==expected.section_data
    interval=m.read(0x03CDD80F,1)[0]
    audio_action(m,3,7,interval)
    m.write(0x03098738,b'\1')
    publish(m,g,box,model.CONTROL,model.CONTROL_SOURCES)
    box.advance(2)
    for _ in range(8):
        packet=data_request(m,model)
        publish(m,g,box,packet,model.DATA_SOURCES)
        box.advance(2)
    assert model.payload==expected.transport_data and model.data_frames==8
    assert model.wake_epoch==box.ticks and box.sound_due==model.wake_epoch+model.playback_ticks
    assert box.reply is None and renders==[{}]
    model.validate_state()
    box.sound_due+=1
    with pytest.raises(Trap,match='deadline'): model.validate_state()
    box.sound_due-=1
    box.advance(model.playback_ticks)
    assert box.reply==(0x02B7,2)
    m.cpu.branch(0x03C39145)
    for i in range(2): box.read(box.WINDOW+4*i,2)
    m.cpu.branch(0x5F27)
    box.read(box.HEADER,2)
    m.cpu.branch(0x6293)
    box.write(box.CONTROL,2,box.control & 0xFDFF)
    audio_action(m,8,6,3)
    m.write(0x03098738,b'\0')
    publish(m,g,box,model.STOP,model.CONTROL_SOURCES)
    box.advance(2)
    audio_action(m,0,6,0,released=True)
    m.write(0x0309870C,bytes(8))
    publish(m,g,box,model.RELEASE,model.RELEASE_SOURCES)
    box.advance(2)
    assert model.stops==model.releases==model.acknowledgements==1
    assert m.read(0x03094FA4,2)==bytes(2) and m.read(0x0307EB6C,1)==b'\0'
    assert g.sound_endpoint.request_id==0 and g.sound_endpoint.acknowledgements==1


@pytest.mark.parametrize('mutation',['joint-data','packet-bool','source','delay','phase','origin'])
def test_pending_data_cannot_replace_original_bytes_or_owned_lifecycle(guarded,mutation):
    m,g=guarded
    model,r,box=wake_request(m,g)
    controlled(m,g,box,model)
    packet=data_request(m,model)
    publish(m,g,box,packet,model.DATA_SOURCES)
    if mutation=='joint-data':
        changed=packet[:3]+(packet[3]^1,)+packet[4:]
        model.inflight=box.active=changed
        box.staged=dict(enumerate(changed))
        g.transmitted_words=dict(enumerate(zip(model.DATA_SOURCES,changed)))
    elif mutation=='packet-bool':
        changed=packet[:3]+(False,)+packet[4:]
        model.inflight=box.active=changed
        box.staged=dict(enumerate(changed))
        g.transmitted_words=dict(enumerate(zip(model.DATA_SOURCES,changed)))
    elif mutation=='source': g.transmitted_words[3]=(model.DATA_SOURCES[3]+2,packet[3])
    elif mutation=='delay': box.reply_ticks=200;box.due=box.ticks+200
    elif mutation=='phase': model.phase='acknowledged'
    else: model.wake_origin=None
    with pytest.raises(Trap): model.validate_state()
    assert model.payload==b'' and model.data_frames==0


@pytest.mark.parametrize('boundary',['started','controlled','eof'])
def test_completed_wake_cannot_drop_origin_or_borrow_acknowledged_phase(guarded,monkeypatch,boundary):
    m,g=guarded
    model,r,box=wake_request(m,g)
    monkeypatch.setattr(model,'_render',lambda **kw:None)
    publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES)
    box.advance(2)
    if boundary!='started':
        audio_action(m,3,7,m.read(0x03CDD80F,1)[0])
        m.write(0x03098738,b'\1')
        publish(m,g,box,model.CONTROL,model.CONTROL_SOURCES);box.advance(2)
    if boundary=='eof':
        for _ in range(8):
            publish(m,g,box,data_request(m,model),model.DATA_SOURCES);box.advance(2)
    model.validate_state()
    phase=model.phase;model.phase='acknowledged'
    with pytest.raises(Trap): model.validate_state()
    model.phase=phase;model.wake_origin=None
    with pytest.raises(Trap): model.validate_state()


def test_owned_renderer_uses_fresh_firmware_tuning_and_admits_separate_pending_file(guarded,monkeypatch):
    from ot715 import approximate_synthesis
    from test_ot715_melody_stream import descriptor,CIRCUS
    m,g=guarded
    model,r,box=wake_request(m,g)
    publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES);box.advance(2)
    expected=melody_wake.pitch_table(model)
    g.sound_endpoint.pitch_table=tuple(2*v for v in expected)
    tuning=[]
    monkeypatch.setattr(approximate_synthesis,'render_approximate_sequence',
        lambda score,rate,**kw:tuning.append(kw['pitch_table']) or bytes(20))
    monkeypatch.setattr(m.host_audio,'firmware_pcm_clip',lambda *a,**kw:False)
    model._render()
    assert tuning==[expected]
    current=model.plan().section_data
    assert model.admits(descriptor(source=CIRCUS))
    assert model.plan(descriptor(source=CIRCUS)).source==CIRCUS
    assert model.plan().section_data==current
    model.validate_state()


def test_missing_origin_cannot_hide_unfinished_start_behind_idle_phase(guarded):
    m,g=guarded
    model,r,box=wake_request(m,g)
    publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES);box.advance(2)
    model.wake_origin=None;model.phase='idle'
    with pytest.raises(Trap): model.validate_state()


@pytest.mark.parametrize('phase',['staged','active'])
def test_pending_data_archive_retains_original_body_after_native_source_reuse(guarded,tmp_path,phase):
    from phoneemu.savestates import save_state,load_state
    from ot715.state import dispose
    m,g=guarded
    model,r,box=wake_request(m,g)
    controlled(m,g,box,model)
    packet=data_request(m,model)
    publish(m,g,box,packet,model.DATA_SOURCES,active=phase=='active')
    m.write(ALLOCATION[2],bytes(504))
    saved=tmp_path/'pending-file-data.ppst'
    save_state(m,saved);restored=load_state(m,saved)
    try:
        clone=restored.dsp_mailbox.guard.melody_stream
        clone.validate_state()
        if phase=='staged':
            restored.cpu.branch(0x63C3)
            restored.dsp_mailbox.write(box.CONTROL,2,0x101)
        restored.dsp_mailbox.advance(2)
        assert clone.payload==model.plan().transport_data[:14] and clone.data_frames==1
    finally: dispose(restored)


@pytest.mark.parametrize('family',['control','data','eof','stop','release','cleanup'])
@pytest.mark.parametrize('phase',['staged','active','delivered'])
def test_all_owned_transport_families_bind_phase_sources_and_delivery(guarded,monkeypatch,family,phase):
    m,g=guarded
    model,r,box=wake_request(m,g)
    monkeypatch.setattr(model,'_render',lambda **kw:None)
    if family=='control':
        publish(m,g,box,melody_wake.WAKE_START,melody_wake.SOURCES);box.advance(2)
        audio_action(m,3,7,m.read(0x03CDD80F,1)[0]);m.write(0x03098738,b'\1')
        packet,addresses=model.CONTROL,model.CONTROL_SOURCES
    elif family in ('data','eof'):
        controlled(m,g,box,model)
        if family=='eof':
            for _ in range(7):
                publish(m,g,box,data_request(m,model),model.DATA_SOURCES);box.advance(2)
        packet,addresses=data_request(m,model),model.DATA_SOURCES
    else:
        score_eof(m,g,box,model);acknowledge(m,box,model)
        audio_action(m,8,6,3);m.write(0x03098738,b'\0')
        packet,addresses=model.STOP,model.CONTROL_SOURCES
        if family!='stop':
            publish(m,g,box,packet,addresses);box.advance(2)
            if family=='release':
                audio_action(m,0,6,0,released=True);m.write(0x0309870C,bytes(8))
                packet,addresses=model.RELEASE,model.RELEASE_SOURCES
            else:
                addresses=queue_cleanup(m,model);packet=model.CLEANUP
    publish(m,g,box,packet,addresses,active=phase!='staged')
    if phase=='delivered':
        original=model.completed
        def observe(completed):
            model.validate_state()
            original(completed)
        monkeypatch.setattr(model,'completed',observe)
        box.advance(2)
        model.validate_state()
    else:
        model.validate_state()
        g.transmitted_words[0]=(addresses[0]+2,packet[0])
        with pytest.raises(Trap):model.validate_state()


def test_native_callback_cancellation_owns_stop_and_cleanup_without_b7(guarded,monkeypatch):
    m,g=guarded
    model,r,box=wake_request(m,g)
    monkeypatch.setattr(model,'_render',lambda **kw:None)
    controlled(m,g,box,model)
    publish(m,g,box,data_request(m,model),model.DATA_SOURCES);box.advance(2)
    cancel_context(m)
    model.cancel_started(m.uc,0x03CD86AA,2,None)
    audio_action(m,8,6,3);m.write(0x03098738,b'\0')
    publish(m,g,box,model.STOP,model.CONTROL_SOURCES)
    model.validate_state();box.advance(2);model.validate_state()
    assert model.cancelled==1 and model.scheduled==0 and box.reply is None
    publish(m,g,box,model.CLEANUP,queue_cleanup(m,model))
    model.validate_state();box.advance(2);model.validate_state()
    audio_action(m,0,6,0,released=True);m.write(0x0309870C,bytes(8))
    publish(m,g,box,model.RELEASE,model.RELEASE_SOURCES);box.advance(2)
    assert model.phase=='idle' and model.wake_origin is None and model.acknowledgements==0
