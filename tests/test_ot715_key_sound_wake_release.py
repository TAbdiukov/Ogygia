"""Native wake/state8 producers for a cancelled, never-started C request.

These fixtures declare the captured queued publication and timer service. They
execute original cancellation/wake/release code, without claiming physical C
playback or a reset-derived request. Fresh v13 supplies that separate evidence.
"""
import pytest

from phoneemu.errors import Trap
from ot715 import key_sound_prestart as prestart
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_publication import native_publication,receiver_after_retirement
from test_ot715_dsp_stream_guard import execute_original
from test_ot715_key_sound_stream import source_words


def wake_release_request(m,g,*,previous=None):
    stream,r,box=native_publication(m,g,previous=previous)
    receiver_after_retirement(m,g,stream,r,box)
    assert prestart.setup_armed(stream,0x03CD85E4)
    m.w32(0x03093D74,0x03CD8689)
    m.write(0x03098734,bytes(6))
    m.write(0x03098735,b'\1')
    m.write(0x03098739,b'\1')
    m.write(0x03093DA4,b'\1\0')
    m.write(0x03093E0C,bytes(32))
    m.write(0x03093E0B,b'\0')

    def service(uc,address,size,data):
        m.cpu.return_call(100 if address==0x03C3B190 else 0)

    def reached(uc,address,size,data):
        m.pending=('stop','isolated native cancellation returned')
        uc.emu_stop()

    hooks=[m._code_hook(service,a) for a in
           (0x03CC0F1C,0x03CDB0FC,0x03C3B190,0x03CDB0DC,0x03CDBA1C)]
    hooks.append(m._code_hook(reached,0x03CB515A))
    try:
        m.cpu.set_reg(13,stream.prestart_setup['stack']+16)
        m.cpu.set_reg(5,0x03093D6C)
        m.cpu.set_reg(14,prestart.CALLER)
        m.cpu.branch(0x03CB5155)
        assert m.run(1,quantum=1000)=='isolated native cancellation returned'
    finally:
        for h in hooks: m.uc.hook_del(h)
    assert stream.prestart_cancel['armed'] and stream.prestart_cancel['returned']

    m.write(0x03093E00,b'\1')
    m.write(0x0309813C,bytes(0x68))
    m.write(0x030981A0,b'\1')  # Native flush reserves slot0 for an ensuing wake.
    m.write(0x03093E78,b'\0')
    m.write(0x03093E7C,bytes(32))
    execute_original(m,0x146E2,0x1471A)
    m.write(0x03094F9A,b'\0\1')
    m.write(0x03093996,b'\0')
    # Execute the actual native013A queue/stores. Isolate its external frame
    # clock-enable service; the full native v13 trace proves that transaction.
    hook=m._code_hook(lambda uc,address,size,data:m.cpu.return_call(0),0x16C72)
    try: execute_original(m,0x14122)
    finally: m.uc.hook_del(hook)
    m.write(0x03093DA4,b'\0')
    calls=[]
    def notify(uc,address,size,data):
        calls.append((address,m.cpu.reg(0)))
        m.cpu.return_call(0)
    hooks=[m._code_hook(notify,a) for a in (0x03CDBA1C,0x03CDBA4C)]
    try: execute_original(m,0x03CD8CD8,0x14676)
    finally:
        for h in hooks: m.uc.hook_del(h)
    assert calls==[(0x03CDBA1C,1)]  # Original1918, not a DSP response.
    assert m.read(0x0309813C,2)==b'\2\5'
    assert (m.u32(0x03098140),m.read(0x03098144,1))==(0x03097922,b'\1')
    assert (m.u32(0x03098148),m.read(0x0309814C,1))==(0x03093FA4,b'\4')
    assert m.read(0x03093FA4,8)==bytes.fromhex('37040100ba1c0100')
    assert m.read(0x03094FA4,2)==bytes(2) and m.read(0x0307EB6C,1)==b'\0'
    source_words(m,g,stream.WAKE_RELEASE,stream.WAKE_RELEASE_SOURCES)
    return stream,r,box


def stage_compound(m,g,stream,box,*,publish=False):
    for i,(source,word) in enumerate(zip(stream.WAKE_RELEASE_SOURCES,stream.WAKE_RELEASE)):
        m.cpu.branch(0x03C39137)
        m.cpu.set_reg(1,source+2)
        box.write(box.WINDOW+4*i,2,word)
    m.cpu.branch(0x6023)
    box.write(box.HEADER,2,5<<8|box.sequence)
    if publish:
        m.cpu.branch(0x63C3)
        box.write(box.CONTROL,2,0x102)


def test_native_cancelled_c_wake_release_is_two_commands_with_no_start_audio_or_rx(guarded):
    m,g=guarded
    stream,r,box=wake_release_request(m,g)
    before=m.cpu.snapshot(),m.read(0x03000000,0x200000)
    assert g(stream.WAKE_RELEASE)
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x200000))
    startup=(box.boot_stream_completions,box.stream_release_completions,box.replies,box.acknowledgements)
    stage_compound(m,g,stream,box,publish=True)
    assert stream.inflight==stream.WAKE_RELEASE and stream.prestart_cancellations==1
    box.advance(1)
    assert stream.prestart_releases==0 and box.reply is None
    box.advance(1)
    assert stream.prestart_releases==1 and stream.inflight is None
    assert stream.starts==stream.data_frames==stream.replies==stream.acknowledgements==0
    assert stream.audio_epoch is None and not stream.audio_pending
    assert startup==(box.boot_stream_completions,box.stream_release_completions,box.replies,box.acknowledgements)
    assert box.reply is None and box.active is None
    assert not stream.handles(stream.WAKE_RELEASE)


@pytest.mark.parametrize('mutation',['publication','cancel','returned','history','reset','refcount',
    'audio-clock','state','action','awake','wake-flag','group','template','source','code','bool-reset'])
def test_compound_release_rejects_unowned_or_changed_wake_and_cancel(guarded,mutation):
    m,g=guarded
    stream,r,box=wake_release_request(m,g)
    original=m.read(0x141EA,2)
    if mutation=='publication': stream.prestart_publication=None
    elif mutation=='cancel': stream.prestart_cancel['armed']=False
    elif mutation=='returned': stream.prestart_cancel['returned']=False
    elif mutation=='history': r.history=r.history[:2]+(r.history[1],)+r.history[3:]
    elif mutation=='reset': box.radio_reset_completions=0
    elif mutation=='bool-reset': box.radio_reset_completions=True
    elif mutation=='source': g.transmitted_words[0]=(0x03097924,0x013A)
    elif mutation=='code': m.write(0x141EA,b'\0\0')
    else:
        address,value={'refcount':(0x0307EB6C,b'\1'), 'audio-clock':(0x03094FA4,b'\1'),
            'state':(0x03098715,b'\10'),'action':(0x03093DA8,b'\7'),
            'awake':(0x03094F9A,b'\0'),'wake-flag':(0x03094F9E,b'\1'),
            'group':(0x03093996,b'\1'),'template':(0x03097922,b'\x3b\1')}[mutation]
        m.write(address,value)
    try:
        with pytest.raises(Trap): g.staged(stream.WAKE_RELEASE)
    finally:
        if mutation=='code': m.write(0x141EA,original)
    assert stream.inflight is None and not stream.prestart_cancellations


@pytest.mark.parametrize('phase',['staged','active','delivered'])
def test_retained_compound_archive_validator_accepts_exact_owned_transport(guarded,phase):
    m,g=guarded
    stream,r,box=wake_release_request(m,g)
    stage_compound(m,g,stream,box,publish=phase!='staged')
    if phase=='delivered':
        # This isolates the delivered-before-guard-completion ownership phase.
        stream.receive(stream.WAKE_RELEASE)
    stream.validate_audio_state()
    assert stream.starts==stream.data_frames==0
    assert stream.audio_epoch is None and box.reply is None


@pytest.mark.parametrize('mutation',['cancel-generation-bool','cancel-request-bool','armed-int',
    'returned-int','reserved-int','cancel-count-bool','source-address','source-word-bool',
    'packet-word-bool','control','history','joint-delay'])
def test_saved_compound_cannot_substitute_equal_valued_or_unowned_tokens(guarded,mutation):
    m,g=guarded
    stream,r,box=wake_release_request(m,g)
    stage_compound(m,g,stream,box,publish=True)
    candidate=stream.prestart_cancel
    if mutation=='cancel-generation-bool': candidate['generation']=True
    elif mutation=='cancel-request-bool': candidate['request']=True
    elif mutation=='armed-int': candidate['armed']=1
    elif mutation=='returned-int': candidate['returned']=1
    elif mutation=='reserved-int': candidate['reserved']=1
    elif mutation=='cancel-count-bool': stream.prestart_cancellations=True
    elif mutation=='source-address': g.transmitted_words[0]=(0x03097924,0x013A)
    elif mutation=='source-word-bool': g.transmitted_words[2]=(stream.WAKE_RELEASE_SOURCES[2],True)
    elif mutation=='packet-word-bool': box.active=(0x013A,0x0437,True,0x1CBA,1)
    elif mutation=='control': box.control=0x101
    elif mutation=='joint-delay': box.reply_ticks=1000; box.due=box.ticks+1000
    else: r.history=r.history[:2]+(r.history[1],)+r.history[3:]
    with pytest.raises((ValueError,Trap)): stream.validate_audio_state()
    assert stream.starts==stream.data_frames==0
