"""Exact calibration-before-audio START history; isolated state, not reset proof."""
import pytest

from ot715.dsp_boot_stream import RADIO_AFTER_WAKE
from phoneemu.errors import Trap
from test_ot715_radio_activation import calibration_request
from test_ot715_dsp_guard import guarded,boot_stream_request  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


def calibration_start_request(m,g):
    r,box = calibration_request(m,g)
    # The original paired producers execute in radio_configuration tests.
    # This fixture declares their retained completed tokens to isolate START.
    r.configuration_buffer=(1,0x03019000,r.CONFIGURATION_BUFFER_SIZE)
    r.configuration=(1,r.owners,0x0004188C,r.CONFIGURATION_FRAME,0)
    r.configuration_paired=True
    r.configuration_reservations=1
    r.reserved=r.completed=5
    r.history+=(1,r._entries(r.CONFIGURATION_PACKET),r.CONFIGURATION_PACKET,1,r.owners),
    boot_stream_request(m,g)
    box.activation_batch=RADIO_AFTER_WAKE
    m.offline_dsp_sleep.config_omissions=m.offline_dsp_sleep.template_omissions=0
    return r,box


def stage_start(m,g,box):
    for i,(source,word) in enumerate(zip(g.BOOT_STREAM_SOURCES,g.BOOT_STREAM_BATCH)):
        m.cpu.branch(0x03C39137)
        m.cpu.set_reg(1,source+2)
        box.write(box.WINDOW+4*i,2,word)
    m.cpu.branch(0x6023)
    box.write(box.HEADER,2,len(g.BOOT_STREAM_BATCH)<<8|box.sequence)


def test_native_start_after_five_exact_rf_transfers_retains_existing_transport_without_rx(guarded):
    m,g=guarded
    r,box=calibration_start_request(m,g)
    assert r.calibration_start()
    stage_start(m,g,box)
    r.validate_state()
    m.cpu.branch(0x63C3)
    box.write(box.CONTROL,2,0x102)
    # RF sources were already freed before the actual v11 START; these pins
    # remain proof of transmitted bytes rather than authority over freed RAM.
    m.write(r.copies[0],b'xx')
    m.w32(0x03094808,0)
    m.w32(0x030939B4,0)
    m.write(0x03098714,b'\1\3')
    r.validate_state()
    before=m.cpu.snapshot(),m.read(0x03000000,0x100000)
    box.advance(2)
    assert box.boot_stream_batch==g.BOOT_STREAM_BATCH and box.boot_stream_completions==1
    assert (box.replies,box.acknowledgements)==(0,0)
    assert (m.cpu.snapshot(),m.read(0x03000000,0x100000))==before
    r.validate_state()


@pytest.mark.parametrize('mutation',['missing-config','duplicate-block','wrong-copy','wrong-config-source',
    'generation','paired','buffer','omissions','audio-owner','stream-source','clock','action'])
def test_calibration_start_rejects_wrong_history_and_preserves_common_native_checks(guarded,mutation):
    m,g=guarded
    r,box=calibration_start_request(m,g)
    rows=list(r.history)
    if mutation=='missing-config': r.configuration_reservations=0
    elif mutation=='duplicate-block': rows[2]=rows[1]
    elif mutation=='wrong-copy':
        row=rows[0]
        rows[0]=(1,r._entries(r.PACKET,r.copies[1]),row[2],row[3],row[4])
    elif mutation=='wrong-config-source':
        row=rows[4]
        rows[4]=(1,((r.CONFIGURATION_SOURCE+2,2),row[1][1]),row[2],row[3],row[4])
    elif mutation=='generation': r.block_generation=2
    elif mutation=='paired': r.configuration_paired=False
    elif mutation=='buffer': r.configuration_buffer=(1,0x03019000,1236)
    elif mutation=='omissions': m.offline_dsp_sleep.config_omissions=1
    elif mutation=='audio-owner': g.sound_endpoint.started=True
    elif mutation=='stream-source':
        g.transmitted_words[0]=(g.BOOT_STREAM_SOURCES[0]+2,g.BOOT_STREAM_BATCH[0])
    elif mutation=='clock': m.write(0x03094FA4,b'\0\1')
    else: m.write(0x03093DA8,b'\7')
    r.history=tuple(rows)
    with pytest.raises(Trap): g(g.BOOT_STREAM_BATCH)
    assert box.boot_stream_completions==0 and not g.boot_stream_consumed


@pytest.mark.parametrize('mutation',['history','bool-word','code'])
def test_saved_pending_calibration_start_cannot_replace_retained_history_or_original_producer(guarded,mutation):
    m,g=guarded
    r,box=calibration_start_request(m,g)
    stage_start(m,g,box)
    if mutation=='code':
        address=0x03CD8D24
        original=m.read(address,2)
        m.write(address,b'\0\0')
        g.boot_stream_code=[(p,m.read(p,len(raw))) for p,raw in g.boot_stream_code]
    else:
        rows=list(r.history)
        if mutation=='history': rows[2]=rows[1]
        else:
            row=rows[4]
            rows[4]=(row[0],row[1],(0x0231,False),row[3],row[4])
        r.history=tuple(rows)
    try:
        with pytest.raises((Trap,ValueError)): r.validate_state()
        with pytest.raises(Trap): g(g.BOOT_STREAM_BATCH)
    finally:
        if mutation=='code': m.write(address,original)


def test_reset_derived_pending_start_archive_keeps_original_calibration_history(firmware,tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    from ot715.state import dispose
    from phoneemu.savestates import save_state,load_state
    m=OT715Machine(firmware,native_hooks='auto',output_dir=tmp_path/'native',
                  profile=OT715Profile(sim_inserted=True))
    restored=None
    def staged(uc,address,size,data):
        if m.dsp_mailbox.packet==m.dsp_mailbox.BOOT_STREAM_BATCH:
            m.pending=('stop','native calibration START reserved')
            uc.emu_stop()
    hook=m._code_hook(staged,0x63C2)
    try:
        assert m.run(5000,quantum=1000)=='native calibration START reserved'
        r=m.dsp_mailbox.guard.radio_transport
        assert r.completed==5 and len(r.history)==5
        assert m.dsp_mailbox.activation_batch==RADIO_AFTER_WAKE
        path=tmp_path/'native-calibration-start.ppst'
        save_state(m,path)
        restored=load_state(m,path)
        box=restored.dsp_mailbox
        assert box.packet==box.BOOT_STREAM_BATCH and box.active is None
        rr=box.guard.radio_transport
        rows=rr.history
        rr.history=rows[:2]+(rows[1],)+rows[3:]
        bad=tmp_path/'changed-calibration-history.ppst'
        save_state(restored,bad)
        before=m.cpu.snapshot(),m.read(0x03000000,0x200000),m.dsp_mailbox.snapshot()
        with pytest.raises((Trap,ValueError)):
            load_state(m,bad)
        assert before==(m.cpu.snapshot(),m.read(0x03000000,0x200000),m.dsp_mailbox.snapshot())
        rr.history=rows
        restored.cpu.branch(0x63C3)
        box.write(box.CONTROL,2,0x102)
        before=restored.cpu.snapshot(),restored.read(0x03000000,0x200000)
        box.advance(box.reply_ticks)
        assert box.boot_stream_completions==1 and box.boot_stream_batch==box.BOOT_STREAM_BATCH
        assert (box.replies,box.acknowledgements)==(m.dsp_mailbox.replies,m.dsp_mailbox.acknowledgements)
        assert before==(restored.cpu.snapshot(),restored.read(0x03000000,0x200000))
    finally:
        m.uc.hook_del(hook)
        if restored is not None: dispose(restored)
        dispose(m)
