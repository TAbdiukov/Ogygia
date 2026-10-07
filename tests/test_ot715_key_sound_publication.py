"""Original2A09 body packing with an explicit send-status/retirement fixture."""
import json

import pytest

from ot715 import key_sound_prestart as prestart
from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_key_sound_stream import start_request,action
from test_ot715_radio_start import calibration_start_request


def native_publication(m,g,*,returned=True,previous=None,request=None,witness=True):
    if previous is None:
        m._remap_low_ram()
        m.write(0,m.firmware.data[0x507188:0x567188])
        r,box=calibration_start_request(m,g)
    else:
        r,box=previous  # Retain the completed real endpoint predecessor.
    stream=g.key_sound_stream
    request=(1 if previous is None else (stream.request_id+1)&255) if request is None else request
    start_request(m,g,request_id=request)
    key=m.factory_fallback.key_sound_resources
    key.last_selector=1
    key.last_source=CUE_PACKED_PARAMETERS
    m.write(stream.SOURCE,CUE_PACKED_PARAMETERS)
    node=0x0300BC3C
    m.write(node,bytes(28))
    m.write(node+6,bytes.fromhex('1c0014002800092a0000'))
    m.write(0x0307EBE4,b'\xff\xff')
    m.write(0x0307EBA7,bytes((request,)))
    stack=0x0306EEF0
    m.w32(stack+4,0x03C054E1)
    m.write(stack+40,b'\x22\x19\0\0\x83\x99\0\0')
    m.w32(0x25D4,0x19A0)
    m.cpu.set_reg(0,node)
    m.cpu.set_reg(4,0x0307EB84)
    m.cpu.set_reg(13,stack)
    # Execute original body packing after an explicitly supplied allocation.
    def reached(uc,address,size,data):
        m.pending=('stop','original key publication body')
        uc.emu_stop()
    hook=m._code_hook(reached,0x03C034EE)
    try:
        m.cpu.branch(0x03C034C1)
        assert m.run(1,quantum=1000)=='original key publication body'
    finally: m.uc.hook_del(hook)
    assert stream.prestart_publication['phase']=='candidate' if witness else stream.prestart_publication is None
    m.write(node+5,b'\x80')  # Explicit declared queue owner, not a native send claim.
    if returned:
        m.cpu.branch(0x03C034F3)
        m.cpu.set_reg(0,0)  # Fixture send status; this does not enqueue a message.
        prestart.publication(stream,0x03C034F2)
    return stream,r,box


def native_separate_file_cancel(m,g,stream):
    token=stream.prestart_publication
    node,stack=0x0300A2F0,token['stack']+8
    # Supplied allocator/header and later send status are fixture services.
    # Execute the original selector1 branch and verify its actual2A08/16-byte
    # allocation before its state7 write and native send selection.
    m.w32(stack+32,0x1905)
    m.w32(stack+36,0x9983)
    m.w32(0x25D4,0x19A0)
    m.write(0x0307EBE1,b'\x01')
    for register,value in ((0,1),(4,0x0300BC28),(5,0x0307EB84),(6,0x0307EBE8),
                           (7,0x1905),(13,stack+8),(14,0x03C04243)):
        m.cpu.set_reg(register,value)
    def allocating(uc,address,size,data):
        m.pending=('stop','original2A08 allocation')
        uc.emu_stop()
    allocator=m._code_hook(allocating,0x03CD9140)
    try:
        m.cpu.branch(0x03C03493)
        assert m.run(1,quantum=1000)=='original2A08 allocation'
        assert (m.cpu.reg(0),m.cpu.reg(1))==(16,0x2A08)
    finally: m.uc.hook_del(allocator)
    m.write(node,bytes.fromhex('000000000080100014002800082a0000'))
    m.cpu.set_reg(0,node)  # Declared allocation service result.
    def reached(uc,address,size,data):
        m.pending=('stop','original separate2A08 send')
        uc.emu_stop()
    hook=m._code_hook(reached,0x03C034EE)
    try:
        m.cpu.branch(0x03C034AF)
        assert m.run(1,quantum=1000)=='original separate2A08 send'
    finally: m.uc.hook_del(hook)
    assert m.read(0x0307EB9B,1)==b'\x07'
    assert int.from_bytes(m.read(node+12,2),'little')==0x2A08
    m.cpu.branch(0x03C034F3)
    m.cpu.set_reg(0,0)  # Explicit send-status fixture; no message is fabricated.


def test_original1905_2a08_send_return_does_not_own_the_earlier_2a09_publication(guarded):
    m,g=guarded
    stream,r,box=native_publication(m,g)
    native_separate_file_cancel(m,g,stream)
    token=stream.prestart_publication.copy()
    before=m.cpu.snapshot(),m.read(0x03000000,0x200000)
    prestart.publication(stream,0x03C034F2)
    assert stream.prestart_publication==token and token['phase']=='published'
    assert (m.cpu.snapshot(),m.read(0x03000000,0x200000))==before
    assert stream.starts==stream.data_frames==stream.replies==stream.prestart_cancellations==0
    # Only the actual subsequent2A09 receiver can consume its retained proof.
    receiver_after_retirement(m,g,stream,r,box)
    assert prestart.setup_armed(stream,0x03CD85E4)
    assert stream.prestart_publication['phase']=='consumed'


@pytest.mark.parametrize('mutation',['status','caller','task','event','service','state','register','code'])
def test_separate_cancel_return_cannot_disguise_failed_or_unrelated_setup_return(guarded,mutation):
    m,g=guarded
    stream,r,box=native_publication(m,g)
    native_separate_file_cancel(m,g,stream)
    token=stream.prestart_publication.copy()
    original=m.read(prestart.FILE_CANCEL_RANGE[0],2)
    if mutation=='status': m.cpu.set_reg(0,1)
    elif mutation=='caller': m.w32(m.cpu.reg(13)+4,0x03C04245)
    elif mutation=='task': m.w32(0x25D4,0x1B20)
    elif mutation=='event': m.w32(m.cpu.reg(13)+32,0x1907)
    elif mutation=='service': m.w32(m.cpu.reg(13)+36,0x9984)
    elif mutation=='state': m.write(0x0307EB9B,b'\x08')
    elif mutation=='register': m.cpu.set_reg(7,0x1907)
    else: m.write(prestart.FILE_CANCEL_RANGE[0],b'\0\0')
    try:
        with pytest.raises(Trap): prestart.publication(stream,0x03C034F2)
    finally: m.write(prestart.FILE_CANCEL_RANGE[0],original)
    assert stream.prestart_publication==token and stream.starts==stream.replies==0


def receiver_after_retirement(m,g,stream,r,box):
    token=stream.prestart_publication
    m.w32(0x03093D6C,token['node'])
    m.write(0x0307EBE1,b'\1')  # Later native1905 shared descriptor, not changed by witness.
    m.write(0x03098714,b'\1\1')
    m.write(0x03098738,b'\0')
    m.write(0x03094FA4,bytes(2))
    m.write(0x0307EB6C,b'\0')
    m.write(0x03093DA4,bytes(2))
    box.radio_reset_completions=g.radio_reset_consumed=1
    m.write(0x030986B4,b''.join(h.to_bytes(2,'little') for h in r.owners))
    for h in r.owners: m.write(0x0308432C+16*h,bytes(16))
    stack=0x030715FC
    m.w32(stack+4,0x03CD8687)
    m.w32(stack+12,prestart.CALLER)
    m.w32(0x25D4,0x1B20)
    m.cpu.branch(0x03CD85E5)
    m.cpu.set_reg(13,stack)
    m.cpu.set_reg(4,m.u32(0x03093DAC))
    m.cpu.set_reg(5,0x03093D6C)


def test_original_published_key_message_survives_later_format_and_native_radio_retirement(guarded):
    m,g=guarded
    stream,r,box=native_publication(m,g)
    receiver_after_retirement(m,g,stream,r,box)
    before=m.cpu.snapshot(),m.read(0x03000000,0x200000)
    assert prestart.setup_armed(stream,0x03CD85E4)
    assert stream.prestart_publication['phase']=='consumed'
    assert stream.prestart_setup['generation']==stream.prestart_publication['generation']==1
    assert stream.starts==stream.data_frames==stream.replies==stream.acknowledgements==0
    assert (m.cpu.snapshot(),m.read(0x03000000,0x200000))==before
    assert json.loads(json.dumps(stream.snapshot()))['prestart_publication']['source']==CUE_PACKED_PARAMETERS.hex()
    # The native receiver can free its message. Saved proof retains only the
    # accepted typed body/source token, never authority over reused heap RAM.
    m.write(stream.prestart_publication['node'],bytes(28))
    prestart.validate_publication(stream)


@pytest.mark.parametrize('mutation',['node','body','generation','caller','phase','rf-history','reset','owner','clock','format'])
def test_prestart_publication_cannot_authorize_other_message_or_retirement_context(guarded,mutation):
    m,g=guarded
    stream,r,box=native_publication(m,g)
    receiver_after_retirement(m,g,stream,r,box)
    token=stream.prestart_publication
    if mutation=='node': m.w32(0x03093D6C,token['node']+4)
    elif mutation=='body': m.write(token['node']+24,b'\1')
    elif mutation=='generation': token['generation']=True
    elif mutation=='caller': m.w32(m.cpu.reg(13)+12,prestart.CALLER+2)
    elif mutation=='phase': token['phase']='consumed'
    elif mutation=='rf-history': r.history=r.history[:2]+(r.history[1],)+r.history[3:]
    elif mutation=='reset': box.radio_reset_completions=0
    elif mutation=='owner': m.write(0x0308432C+16*r.owners[0],b'\1')
    elif mutation=='clock': m.write(0x03094FA4,b'\1\0')
    else: m.write(0x0307EBE1,b'\2')
    with pytest.raises(Trap): prestart.setup_armed(stream,0x03CD85E4)
    assert stream.prestart_setup is None and stream.starts==0


@pytest.mark.parametrize('mutation',['status','code','packet'])
def test_native_setup_publication_requires_success_and_original_message_producer(guarded,mutation):
    m,g=guarded
    stream,r,box=native_publication(m,g)
    token=stream.prestart_publication
    token['phase']='candidate'
    m.cpu.branch(0x03C034F3)
    m.cpu.set_reg(13,token['stack'])
    m.cpu.set_reg(0,1 if mutation=='status' else 0)
    if mutation=='code':
        address=0x03C034DA
        original=m.read(address,2)
        m.write(address,b'\0\0')
    elif mutation=='packet': m.write(token['node']+24,b'\1')
    try:
        with pytest.raises(Trap): prestart.publication(stream,0x03C034F2)
    finally:
        if mutation=='code': m.write(address,original)
    assert token['phase']=='candidate' and stream.starts==0


@pytest.mark.parametrize('mutation',['published-free','consumed-orphan','candidate-pc','candidate-stack'])
def test_saved_publication_phase_cannot_invent_native_queue_or_consumption(guarded,mutation):
    m,g=guarded
    stream,r,box=native_publication(m,g)
    token=stream.prestart_publication
    if mutation=='published-free': m.write(token['node']+5,b'\0')
    elif mutation=='consumed-orphan': token['phase']='consumed'
    elif mutation=='candidate-pc':
        token['phase']='candidate'
        m.cpu.branch(0x03C034F5)
    else:
        token['phase']='candidate'
        m.cpu.set_reg(13,token['stack']+4)
    with pytest.raises(Trap): prestart.validate_publication(stream)


def preempted_receiver(m,g,stream,r,box):
    receiver_after_retirement(m,g,stream,r,box)
    # The menu observation retains a radio reference and the current format.
    m.write(0x03094FA4,b'\0\1')
    m.write(0x0307EB6C,b'\1')
    m.write(0x0307EBE1,b'\3')
    token=stream.prestart_publication
    stack=token['stack']
    m.w32(0x19A0+0x14,stack-0x80)  # Native TCB savedSP offset20 decimal.
    for offset,value in zip((-0x60,-0x5C,-0x54,-0x44,-0x34,-0x20,-0xC,-4,4),
        (0x03C3C957,0x03C43159,0x03C430E1,0x03C4241B,0xA981,
         token['node'],0x03CD91BD,0x03C034F3,0x03C054E1)):
        m.w32(stack+offset,value)


def test_original_queued_receiver_can_consume_preempted_sender_before_its_return(guarded):
    m,g=guarded
    stream,r,box=native_publication(m,g,returned=False)
    preempted_receiver(m,g,stream,r,box)
    before=m.cpu.snapshot(),m.read(0x03000000,0x200000)
    prestart.validate_publication(stream)
    assert prestart.setup_armed(stream,0x03CD85E4)
    assert stream.prestart_publication['phase']=='consumed'
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x200000))
    assert stream.starts==stream.data_frames==stream.replies==0
    # Sender return still owns status, even after its message was consumed/freed.
    token=stream.prestart_publication
    m.write(token['node'],bytes(28))
    m.cpu.branch(0x03C034F3)
    m.cpu.set_reg(13,token['stack'])
    m.cpu.set_reg(0,0)
    prestart.publication(stream,0x03C034F2)
    assert token['phase']=='consumed'
    m.cpu.set_reg(0,1)
    with pytest.raises(Trap,match='successful unchanged native send'):
        prestart.publication(stream,0x03C034F2)


@pytest.mark.parametrize('mutation',['queued','sender-stack','sender-node','sender-return',
    'context-return','receiver-node','receiver-task','receiver-caller','code'])
def test_candidate_receiver_cannot_borrow_an_uncommitted_or_unrelated_send(guarded,mutation):
    m,g=guarded
    stream,r,box=native_publication(m,g,returned=False)
    preempted_receiver(m,g,stream,r,box)
    token=stream.prestart_publication
    original=m.read(0x03C43150,2)
    if mutation=='queued': m.write(token['node']+5,b'\0')
    elif mutation=='sender-stack': m.w32(0x19A0+0x14,token['stack']-0x7C)
    elif mutation=='sender-node': m.w32(token['stack']-0x20,token['node']+4)
    elif mutation=='sender-return': m.w32(token['stack']-4,0x03C034F5)
    elif mutation=='context-return': m.w32(token['stack']-0x44,0x03C4241D)
    elif mutation=='receiver-node': m.w32(0x03093D6C,token['node']+4)
    elif mutation=='receiver-task': m.w32(0x25D4,0x19A0)
    elif mutation=='receiver-caller': m.w32(m.cpu.reg(13)+12,prestart.CALLER+2)
    else: m.write(0x03C43150,b'\0\0')
    try:
        with pytest.raises(Trap): prestart.setup_armed(stream,0x03CD85E4)
    finally:
        if mutation=='code': m.write(0x03C43150,original)
    assert stream.prestart_setup is None and token['phase']=='candidate'


def reserved_publication_start(m,g,*,active=False):
    stream,r,box=native_publication(m,g,returned=False)
    preempted_receiver(m,g,stream,r,box)
    assert prestart.setup_armed(stream,0x03CD85E4)
    token=stream.prestart_publication
    m.cpu.branch(0x03C034F3)
    m.cpu.set_reg(13,token['stack'])
    m.cpu.set_reg(0,0)
    prestart.publication(stream,0x03C034F2)
    m.write(token['node'],bytes(28))  # Native producer message is no longer live.
    action(m,2,6,3)
    packet=(0x0437,1,0x1CBA,0,0x04F5,5000,0x100,255)
    for i,(source,word) in enumerate(zip(stream.START_SOURCES,packet)):
        m.cpu.branch(0x03C39137)
        m.cpu.set_reg(1,source+2)
        box.write(box.WINDOW+4*i,2,word)
    m.cpu.branch(0x6023)
    box.write(box.HEADER,2,len(packet)<<8|box.sequence)
    if active:
        m.cpu.branch(0x63C3)
        box.write(box.CONTROL,2,0x102)
    return stream,r,box,packet


@pytest.mark.parametrize('phase',['staged','active','delivered'])
def test_consumed_native_publication_owns_first_start_until_delayed_receive(guarded,phase):
    m,g=guarded
    stream,r,box,packet=reserved_publication_start(m,g,active=phase!='staged')
    assert stream.prestart_setup is None and stream.starts==0
    if phase=='delivered': stream.receive(packet)
    stream.validate_audio_state()
    prestart.validate_publication(stream)
    if phase=='staged':
        m.cpu.branch(0x63C3)
        box.write(box.CONTROL,2,0x102)
    if phase!='delivered':
        box.advance(1)
        assert stream.starts==0
        box.advance(1)
        assert stream.starts==1 and stream.phase=='started'
        assert stream.prestart_publication is None
    assert stream.data_frames==stream.replies==stream.acknowledgements==0
    assert stream.audio_epoch is None and box.reply is None


@pytest.mark.parametrize('mutation',['packet','source','source-bool','generation','request',
    'staged','mailbox','due','delay','joint-delay','fifo','audio-bytes','phase'])
def test_reserved_first_start_cannot_invent_unowned_publication_continuation(guarded,mutation):
    m,g=guarded
    stream,r,box,packet=reserved_publication_start(m,g,active=True)
    if mutation=='packet': stream.inflight=packet[:6]+(0x200,255)
    elif mutation=='source': g.transmitted_words[0]=(stream.START_SOURCES[0]+2,packet[0])
    elif mutation=='source-bool': g.transmitted_words[1]=(stream.START_SOURCES[1],True)
    elif mutation=='generation': stream.row_generation=2
    elif mutation=='request': stream.request_id=2
    elif mutation=='staged': box.staged[7]=0
    elif mutation=='mailbox': box.active=None
    elif mutation=='due': box.due=box.ticks+1000
    elif mutation=='delay': box.reply_ticks=True
    elif mutation=='joint-delay': box.reply_ticks=1000; box.due=box.ticks+1000
    elif mutation=='fifo': stream.fifo=b''
    elif mutation=='audio-bytes': stream.audio_data=stream.source
    else: stream.phase='started'
    with pytest.raises((Trap,ValueError)): prestart.validate_publication(stream)
    assert stream.starts==stream.data_frames==0


@pytest.mark.parametrize('active',[False,True])
def test_reserved_first_native_publication_start_survives_archive_after_source_reuse(guarded,tmp_path,active):
    from phoneemu.savestates import save_state,load_state
    from ot715.state import dispose
    m,g=guarded
    stream,r,box,packet=reserved_publication_start(m,g,active=active)
    # No live reread of freed publication or already-transmitted RF source.
    for pointer in r.copies: m.write(pointer,b'xx')
    m.w32(0x03094808,0)
    archive=tmp_path/'queued-c-start.ppst'
    save_state(m,archive)
    clone=load_state(m,archive)
    try:
        restored=clone.dsp_mailbox.guard.key_sound_stream
        restored.validate_audio_state()
        assert restored.prestart_publication==stream.prestart_publication
        assert restored.starts==0 and restored.inflight==packet
        if not active:
            clone.cpu.branch(0x63C3)
            clone.dsp_mailbox.write(clone.dsp_mailbox.CONTROL,2,0x102)
        clone.dsp_mailbox.advance(2)
        assert restored.starts==1 and restored.phase=='started'
        assert restored.prestart_publication is None
        assert restored.data_frames==0 and restored.audio_epoch is None
        assert clone.dsp_mailbox.reply is None
    finally: dispose(clone)
