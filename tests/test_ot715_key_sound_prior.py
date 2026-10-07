"""Second native C setup retains its completed first-cue DATA ownership.

The native body, cancellation/wake/state8 and mailbox execute as in the
existing functional fixtures. Allocator/send/timer services remain declared
fixture boundaries; the separate reset-derived IR capture proves inputs.
"""
import json

import pytest

from ot715 import key_sound_prestart as prestart, melody_wake
from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
from ot715.state import dispose
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_publication import native_publication, receiver_after_retirement
from test_ot715_key_sound_stream import action
from test_ot715_key_sound_stream import start_request, publish, exhausted, ALLOCATION
from test_ot715_key_sound_stream import controlled
from test_ot715_radio_start import calibration_start_request
from test_ot715_c_sound_state import acknowledge_cue, stop_and_release
from test_ot715_key_sound_wake_release import wake_release_request, stage_compound
from test_ot715_retired_history import complete_key


def completed_key(m,g):
    stream,r=complete_key(m,g)
    m.dsp_mailbox.advance(1000)  # Actual IR capture's prior presentation tail has elapsed.
    return stream,r


def prior_publication(m,g):
    stream,r=completed_key(m,g)
    stream.validate_audio_state()
    return native_publication(m,g,previous=(r,m.dsp_mailbox))


def next_natural_key(m,g,request):
    import struct
    stream=g.key_sound_stream
    box=m.dsp_mailbox
    packet=start_request(m,g,request_id=request)
    m.write(stream.SOURCE,CUE_PACKED_PARAMETERS)
    key=m.factory_fallback.key_sound_resources
    key.last_selector,key.last_source=1,CUE_PACKED_PARAMETERS
    publish(m,g,packet,stream.START_SOURCES);box.advance(2)
    action(m,3,7,4);m.write(0x03098738,b'\1')
    publish(m,g,stream.CONTROL,stream.CONTROL_SOURCES);box.advance(2)
    exhausted(m,stream);m.write(ALLOCATION[2],CUE_PACKED_PARAMETERS+bytes(6))
    packet=(0x093C,*struct.unpack('<7H',CUE_PACKED_PARAMETERS+bytes(6)),0x0400)
    publish(m,g,packet,stream.DATA_SOURCES);box.advance(2)
    acknowledge_cue(m,stream);stop_and_release(m,g,stream)
    c=stream.cleanup
    c.requests+=1;c.enqueued+=1;c.generation=stream.starts
    c.queued=[0x0307ECDE]
    m.write(0x0307EBF8,bytes.fromhex('00830000'))
    publish(m,g,stream.CLEANUP,tuple(0x0307ECDE+2*i for i in range(5)));box.advance(1000)
    stream.validate_audio_state()
    return stream


def test_balanced_repeated_natural_cues_derive_next_packed_row(guarded):
    m,g=guarded
    stream,r=completed_key(m,g)
    next_natural_key(m,g,2)
    stream,r,box=native_publication(m,g,previous=(r,m.dsp_mailbox))
    assert stream.prestart_publication['prior']['starts']==2
    assert stream.prestart_publication['generation']==3
    receiver_after_retirement(m,g,stream,r,box)
    assert prestart.setup_armed(stream,0x03CD85E4)
    assert stream.prestart_setup['generation']==3 and stream.starts==2


def test_existing_silent_natural_key_path_does_not_gain_or_require_a_cue_prior_witness(guarded):
    m,g=guarded
    r,box=calibration_start_request(m,g)
    stream=controlled(m,g)
    exhausted(m,stream)
    publish(m,g,stream.DATA,stream.DATA_SOURCES);box.advance(2)
    assert box.reply==(0x02B7,stream.request_id) and box.sound_due is None
    m.cpu.branch(0x03C39145)
    for i in range(2): box.read(box.WINDOW+4*i,2)
    m.cpu.branch(0x6293);box.write(box.CONTROL,2,1)
    stop_and_release(m,g,stream)
    c=stream.cleanup
    c.requests=c.enqueued=c.generation=1;c.queued=[0x0307ECDE]
    m.write(0x0307EBF8,bytes.fromhex('00830000'))
    publish(m,g,stream.CLEANUP,tuple(0x0307ECDE+2*i for i in range(5)));box.advance(2)
    assert stream.phase=='idle' and stream.audio_epoch is None
    stream,r,box=native_publication(m,g,previous=(r,box),witness=False)
    assert stream.prestart_publication is None
    m.w32(0x03093D6C,0x0300BC3C)
    m.write(0x03098714,b'\1\1');m.write(0x03098738,b'\0')
    m.write(0x03094FA4,b'\0\1');m.write(0x0307EB6C,b'\1')
    m.write(0x03093DA4,bytes(2))
    stack=0x030715FC
    m.w32(stack+4,0x03CD8687);m.w32(stack+12,prestart.CALLER);m.w32(0x25D4,0x1B20)
    m.cpu.branch(0x03CD85E5);m.cpu.set_reg(13,stack)
    m.cpu.set_reg(4,m.u32(0x03093DAC));m.cpu.set_reg(5,0x03093D6C)
    assert prestart.setup_armed(stream,0x03CD85E4)
    assert 'prior' not in stream.prestart_setup


def test_publication_request_is_owned_by_native_counter_not_prior_key_id(guarded):
    m,g=guarded
    stream,r=completed_key(m,g)
    # Existing endpoints can advance the shared native byte. The original
    # packer still copies that byte into the new2A09; old key ID is historical.
    stream,r,box=native_publication(m,g,previous=(r,m.dsp_mailbox),request=6)
    assert stream.prestart_publication['request']==6
    assert stream.prestart_publication['prior']['request_id']==1
    receiver_after_retirement(m,g,stream,r,box)
    assert prestart.setup_armed(stream,0x03CD85E4)


def test_original_publication_rejects_a_node_id_different_from_its_live_native_counter(guarded):
    m,g=guarded
    stream,r,box=prior_publication(m,g)
    token=stream.prestart_publication
    stream.prestart_publication=None
    m.cpu.branch(0x03C034EF);m.cpu.set_reg(0,token['node']);m.cpu.set_reg(4,0x0307EBA4)
    m.cpu.set_reg(13,token['stack']);m.write(0x0307EBA7,b'\7')
    with pytest.raises(Trap,match='exact native C generation'):
        prestart.publication(stream,0x03C034EE)
    assert stream.prestart_publication is None and stream.starts==1


@pytest.mark.parametrize('presentation',['muted','failed'])
def test_native_next_row_does_not_require_successful_prior_host_presentation(guarded,presentation):
    m,g=guarded
    stream,r=completed_key(m,g)
    stream.rendered=False
    stream.output_error='unavailable sink' if presentation=='failed' else None
    stream,r,box=native_publication(m,g,previous=(r,m.dsp_mailbox))
    receiver_after_retirement(m,g,stream,r,box)
    assert prestart.setup_armed(stream,0x03CD85E4)
    assert stream.rendered is False and 'rendered' not in stream.prestart_publication['prior']


def test_resuming_prior_host_tail_does_not_change_new_native_publication_owner(guarded):
    m,g=guarded
    stream,r=complete_key(m,g)  # Natural gate finished; presentation tail is still owed.
    stream.rendered=False
    stream,r,box=native_publication(m,g,previous=(r,m.dsp_mailbox))
    token=stream.prestart_publication.copy()
    assert stream.audio_pending
    stream.resume_audio()
    assert stream.rendered and stream.prestart_publication==token
    prestart.validate_publication(stream)
    receiver_after_retirement(m,g,stream,r,box)
    assert prestart.setup_armed(stream,0x03CD85E4)


def test_optional_prior_publication_cannot_invent_an_unwitnessed_prestart_history(guarded):
    m,g=guarded
    stream,r,box=prior_publication(m,g)
    receiver_after_retirement(m,g,stream,r,box)
    stream.prestart_cancellations=stream.prestart_releases=1
    with pytest.raises((Trap,ValueError)):
        prestart.setup_armed(stream,0x03CD85E4)


def test_saved_optional_prior_release_cannot_replace_its_first_reservation_counts(guarded):
    m,g=guarded
    stream,r=completed_key(m,g)
    stream,r,box=wake_release_request(m,g,previous=(r,m.dsp_mailbox))
    stage_compound(m,g,stream,box,publish=True)
    stream.prestart_cancellations=stream.prestart_releases=2
    with pytest.raises((Trap,ValueError)):
        stream.validate_audio_state()


@pytest.mark.parametrize('phase',['candidate','published','consumed'])
def test_optional_publication_phase_cannot_invent_a_more_advanced_natural_baseline(guarded,phase):
    m,g=guarded
    stream,r=completed_key(m,g)
    stream,r,box=native_publication(m,g,previous=(r,m.dsp_mailbox),returned=phase!='candidate')
    if phase=='consumed':
        receiver_after_retirement(m,g,stream,r,box)
        assert prestart.setup_armed(stream,0x03CD85E4)
    # This is a coherent-looking later completed graph, but the retained
    # candidate/queued/setup owner never submitted or accepted that START.
    stream.starts=stream.controls=stream.data_frames=stream.replies=2
    stream.acknowledgements=stream.stops=stream.releases=2
    c=stream.cleanup;c.requests=c.enqueued=c.reserved=c.completions=c.generation=2
    stream.audio_owner=(2,stream.request_id)
    stream.excitation_seed=stream._seed(2,stream.request_id)
    before=m.cpu.snapshot(),m.read(0x03000000,0x200000)
    with pytest.raises((Trap,ValueError)):
        prestart.validate_publication(stream)
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x200000))


def test_completed_first_c_data_owns_second_original_setup_after_rf_retirement(guarded):
    m,g=guarded
    stream,r,box=prior_publication(m,g)
    assert stream.prestart_publication['generation']==2
    assert stream.prestart_publication['request']==2
    assert stream.prestart_publication['prior']['terminal']==stream.terminal
    receiver_after_retirement(m,g,stream,r,box)
    before=m.cpu.snapshot(),m.read(0x03000000,0x200000)
    assert prestart.setup_armed(stream,0x03CD85E4)
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x200000))
    assert stream.starts==stream.controls==stream.data_frames==stream.replies==1
    assert stream.prestart_setup['prior']==stream.prestart_publication['prior']
    assert stream.prestart_publication['phase']=='consumed'
    assert json.loads(json.dumps(stream.snapshot()))['prestart_publication']['prior']['audio_owner']==[1,1]
    m.write(stream.prestart_publication['node'],bytes(28))
    stream.validate_audio_state()  # The consumed node may be freed/reused.


@pytest.mark.parametrize('mutation',['data','terminal','epoch','seed','owner','cleanup',
    'cleanup-pending','cancelled','discarded','superseded','source','cursor','prior-request',
    'new-request','bool-generation','drop-prior','prior-seed','prior-terminal',
    'held-reply','published-reply','joint-unfinished-gate','skipped-row'])
def test_second_publication_cannot_invent_or_replace_a_natural_predecessor(guarded,mutation):
    m,g=guarded
    stream,r,box=prior_publication(m,g)
    receiver_after_retirement(m,g,stream,r,box)
    token=stream.prestart_publication
    if mutation=='data': stream.data_frames=0
    elif mutation=='terminal': stream.terminal=(0x093C,)+(0,)*7+(0x0400,)
    elif mutation=='epoch': stream.audio_epoch=None
    elif mutation=='seed': stream.excitation_seed+=1
    elif mutation=='owner': stream.audio_owner=(True,1)
    elif mutation=='cleanup': stream.cleanup.completions=0
    elif mutation=='cleanup-pending': stream.cleanup.queued=[0x0307ECDE]
    elif mutation=='cancelled': stream.cancelled=1
    elif mutation=='discarded': stream.discarded_before_data=1
    elif mutation=='superseded': stream.superseded=1
    elif mutation=='source': stream.source=bytes(8)
    elif mutation=='cursor': stream.audio_transport_cursor=0
    elif mutation=='prior-request': token['prior']['request_id']=2
    elif mutation=='new-request': token['request']=3
    elif mutation=='bool-generation': token['generation']=True
    elif mutation=='drop-prior': del token['prior']
    elif mutation=='prior-seed': token['prior']['excitation_seed']+=1
    elif mutation=='prior-terminal': token['prior']['terminal']=(0x093C,)+(0,)*7+(0x0400,)
    elif mutation=='held-reply':
        box.sound_request=stream.terminal;box.sound_reply=(0x02B7,1);box.sound_due=box.ticks+139
    elif mutation=='published-reply': box.reply_request=stream.terminal;box.reply=(0x02B7,1)
    elif mutation=='skipped-row': token['prior']['row_generation']=2;token['generation']=3
    else: token['prior']['audio_epoch']=stream.audio_epoch=box.ticks
    with pytest.raises((Trap,ValueError)): prestart.setup_armed(stream,0x03CD85E4)
    assert stream.prestart_setup is None and stream.starts==1


@pytest.mark.parametrize('phase',['staged','active','delivered'])
def test_second_cancel_release_preserves_prior_pcm_and_native_completion_counts(guarded,phase):
    m,g=guarded
    stream,r=completed_key(m,g)
    old=(stream.audio_epoch,stream.audio_owner,stream.excitation_seed,stream.terminal,
         m.host_audio.counts['firmware_pcm'])
    stream,r,box=wake_release_request(m,g,previous=(r,m.dsp_mailbox))
    stage_compound(m,g,stream,box,publish=phase!='staged')
    if phase=='delivered': stream.receive(stream.WAKE_RELEASE)
    stream.validate_audio_state()
    assert stream.starts==stream.controls==stream.data_frames==stream.replies==1
    assert old==(stream.audio_epoch,stream.audio_owner,stream.excitation_seed,stream.terminal,
                 m.host_audio.counts['firmware_pcm'])
    if phase=='staged':
        m.cpu.branch(0x63C3);box.write(box.CONTROL,2,0x0102)
    if phase!='delivered': box.advance(2)
    assert stream.prestart_releases==1 and stream.prestart_released['generation']==2
    assert stream.prestart_released['starts']==1
    assert box.reply is None
    if phase!='delivered':
        # The later file follows this exact cancelled request, not the prior
        # audible key's ID or the count of preceding rendered clips.
        proof=melody_wake.release_proof(g.melody_stream)
        assert proof[:3]==(2,2,1)
        assert melody_wake.request_id((r.copy_generations,proof,melody_wake.DESCRIPTOR))==3


@pytest.mark.parametrize('active',[False,True])
def test_second_cancel_release_archive_survives_source_reuse_without_replaying_cue(guarded,tmp_path,active):
    m,g=guarded
    stream,r=completed_key(m,g)
    stream,r,box=wake_release_request(m,g,previous=(r,m.dsp_mailbox))
    stage_compound(m,g,stream,box,publish=active)
    m.write(stream.prestart_publication['node'],bytes(28))
    for pointer in r.copies: m.write(pointer,b'xx')
    archive=tmp_path/'second-c-release.ppst'
    save_state(m,archive)
    clone=load_state(m,archive)
    try:
        restored=clone.dsp_mailbox.guard.key_sound_stream
        restored.validate_audio_state()
        assert restored.prestart_publication['prior']==stream.prestart_publication['prior']
        assert clone.host_audio.counts['firmware_pcm']==0
        if not active:
            clone.cpu.branch(0x63C3);clone.dsp_mailbox.write(clone.dsp_mailbox.CONTROL,2,0x102)
        clone.dsp_mailbox.advance(2)
        assert restored.starts==restored.data_frames==restored.cleanup.completions==1
        assert restored.prestart_releases==1 and restored.prestart_publication is None
        assert clone.host_audio.counts['firmware_pcm']==0
    finally: dispose(clone)


@pytest.mark.parametrize('phase',['staged','active','delivered'])
def test_second_original_setup_reserves_a_distinct_start_without_reusing_prior_audio(guarded,phase):
    m,g=guarded
    stream,r,box=prior_publication(m,g)
    receiver_after_retirement(m,g,stream,r,box)
    assert prestart.setup_armed(stream,0x03CD85E4)
    m.write(stream.prestart_publication['node'],bytes(28))
    m.write(0x0307EBE1,b'\3');action(m,2,6,3)
    packet=(0x0437,1,0x1CBA,0,0x04F5,5000,0x0200,255)
    for i,(source,word) in enumerate(zip(stream.START_SOURCES,packet)):
        m.cpu.branch(0x03C39137);m.cpu.set_reg(1,source+2)
        box.write(box.WINDOW+4*i,2,word)
    m.cpu.branch(0x6023);box.write(box.HEADER,2,len(packet)<<8|box.sequence)
    if phase!='staged':
        m.cpu.branch(0x63C3);box.write(box.CONTROL,2,0x0102)
    if phase=='delivered':
        stream.receive(packet)
        stream.validate_audio_state()
        assert stream.starts==2 and stream.controls==stream.cleanup.completions==1
        stream.controls=0
        with pytest.raises(Trap,match='natural START baseline'):
            prestart.validate_publication(stream)
        stream.controls=1
        return
    stream.validate_audio_state()
    assert stream.starts==1 and stream.audio_epoch is None and stream.audio_data==b''
    assert stream.fifo==CUE_PACKED_PARAMETERS
    if phase=='staged':
        m.cpu.branch(0x63C3);box.write(box.CONTROL,2,0x0102)
    box.advance(2)
    assert stream.starts==2 and stream.phase=='started' and stream.audio_epoch is None
    assert stream.prestart_publication is None
