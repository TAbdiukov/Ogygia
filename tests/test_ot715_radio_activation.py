"""Isolated calibration-origin activation proof; native reset is captured separately."""
import pytest

from ot715.dsp_boot_stream import RADIO_AFTER_WAKE, WAKE_RANGES
from ot715.radio_resources import RadioTransportGuard
from phoneemu.errors import Trap
from test_ot715_dsp_guard import guarded, activation_request  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


def calibration_request(m,g):
    activation_request(m,g)
    # Declared completed-generation fixture, not a claim that boot/allocator
    # ran. Original producers and native resets have separate evidence/tests.
    r=g.radio_transport
    for start,end,delta in RadioTransportGuard.RANGES:
        if start < 0x03A00000:
            m.write(start,m.firmware.data[start+delta:end+delta])
    for start,end in WAKE_RANGES:
        if start < 0x03000000:
            m.write(start,m.firmware.data[start+0x507188:end+0x507188])
    r.copies=(0x03010000,0x03010020,0x03010040)
    r.blocks=(0x03011000,0x03011100,0x03011200,0x03011300)
    r.owners=(29,30,31)
    r.copy_generations=r.block_generation=1
    r.parameters=(1,r.owners,r.PARAMETER_INPUTS)
    r.parameter_reservations=1
    r.reserved=r.completed=4
    packets=(r.PACKET,r.BLOCK_PACKETS[0],r.BLOCK_PACKETS[1],r.PARAMETER_PACKET)
    r.history=tuple((1,r._entries(p,r.copies[0]),p,1,r.owners) for p in packets)
    box=m.dsp_mailbox
    box.guard=g
    box.resource_setup=box.RESOURCE_SETUP[1:]
    box.selector=6
    box.audio_setup=(0x8300,0)
    box.sound_parameter=0xE100
    m.write(0x03093996,b'\1')
    m.write(0x03094F9A,b'\1')
    m.write(0x03094F9E,b'\0')
    m.write(0x03094FA4,b'\0\1')
    m.write(0x0307EB6C,b'\1')
    m.write(0x03098714,b'\0\0')
    for i,(source,word) in enumerate(zip(g.ACTIVATION_SOURCES[1:],RADIO_AFTER_WAKE)):
        m.cpu.set_reg(1,source+2)
        g.word_staged(0x06003804+4*i,word)
    m.cpu.branch(0x6023)
    return r,box


def stage_suffix(m,g,box):
    for i,(source,word) in enumerate(zip(g.ACTIVATION_SOURCES[1:],RADIO_AFTER_WAKE)):
        m.cpu.branch(0x03C39137)
        m.cpu.set_reg(1,source+2)
        box.write(box.WINDOW+4*i,2,word)
    m.cpu.branch(0x6023)
    box.write(box.HEADER,2,len(RADIO_AFTER_WAKE)<<8|box.sequence)


def test_calibration_origin_activates_without_inventing_audio_start_or_receive(guarded):
    m,g=guarded
    r,box=calibration_request(m,g)
    assert g.calibration_activation() is True
    before=(box.replies,box.acknowledgements),m.cpu.snapshot(),m.read(0x03000000,0x100000)
    stage_suffix(m,g,box)
    assert g.activation_calibration_generation==1
    r.validate_state()
    m.cpu.branch(0x63C3)
    box.write(box.CONTROL,2,0x102)
    # Native state may advance after reservation without changing its origin.
    m.write(0x03094FA4,b'\1\1')
    m.write(0x0307EB6C,b'\2')
    r.validate_state()
    after_state=m.cpu.snapshot(),m.read(0x03000000,0x100000)
    box.advance(2)
    assert box.activation_batch==RADIO_AFTER_WAKE and box.activation_completions==1
    assert g.activation_calibration_generation is None
    assert not g.sound_endpoint.started and g.sound_endpoint.request_id is None
    assert box.boot_stream_completions==0 and box.boot_stream_batch is None
    assert (box.replies,box.acknowledgements)==before[0]
    assert (m.cpu.snapshot(),m.read(0x03000000,0x100000))==after_state


@pytest.mark.parametrize('mutation',['duplicate-header','duplicate-block','wrong-copy','reorder','generation',
    'missing-fe','bool-source','audio-clock','audio-start','driver','awake','activation-source'])
def test_calibration_origin_rejects_missing_history_or_unrelated_sound_context(guarded,mutation):
    m,g=guarded
    r,box=calibration_request(m,g)
    rows=list(r.history)
    if mutation=='duplicate-header': rows[1]=rows[0]
    elif mutation=='duplicate-block': rows[2]=rows[1]
    elif mutation=='wrong-copy':
        row=rows[0]
        rows[0]=(1,r._entries(r.PACKET,r.copies[1]),r.PACKET,row[3],r.owners)
    elif mutation=='reorder': rows[1],rows[2]=rows[2],rows[1]
    elif mutation=='generation':
        row=rows[1]
        rows[1]=(2,row[1],row[2],row[3],row[4])
    elif mutation=='missing-fe': r.parameter_reservations=0
    elif mutation=='bool-source':
        row=rows[3]
        rows[3]=(1,((r.PARAMETER_SOURCE,True),),row[2],1,r.owners)
    elif mutation=='audio-clock': m.write(0x03094FA4,b'\1\1')
    elif mutation=='audio-start': g.sound_endpoint.started=True
    elif mutation=='driver': m.write(0x03098714,b'\1\2')
    elif mutation=='awake': m.write(0x03094F9A,b'\0')
    else: g.transmitted_words[0]=(g.ACTIVATION_SOURCES[0],RADIO_AFTER_WAKE[0])
    r.history=tuple(rows)
    with pytest.raises(Trap):
        if mutation=='activation-source': g(RADIO_AFTER_WAKE)
        else: stage_suffix(m,g,box)
    assert box.activation_completions==0 and box.boot_stream_completions==0
    assert g.activation_calibration_generation is None


def test_saved_activation_cache_cannot_authorize_changed_original_calibration_branch(guarded):
    m,g=guarded
    r,box=calibration_request(m,g)
    address=0xCCF2
    original=m.read(address,2)
    try:
        m.write(address,b'\0\0')
        g.activation_code=[(p,m.read(p,len(raw))) for p,raw in g.activation_code]
        with pytest.raises(Trap,match='original code changed'):
            stage_suffix(m,g,box)
    finally: m.write(address,original)


def test_saved_calibration_activation_cannot_swap_its_completed_source_history(guarded):
    m,g=guarded
    r,box=calibration_request(m,g)
    stage_suffix(m,g,box)
    rows=list(r.history)
    rows[1]=rows[0]
    r.history=tuple(rows)
    with pytest.raises((Trap,ValueError)): r.validate_state()
