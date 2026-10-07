"""Completed native histories survive the original terminal RAM preservation.

The isolated setup declares captured RF/stream ownership. The original terminal
copier and board power store execute; this is not a physical-key boot claim.
"""
import pytest

from ot715 import melody_wake, state
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot715_factory_resources import firmware  # noqa: F401
from test_ot715_shutdown import preserve_shutdown_ram
from test_ot715_radio_start import calibration_start_request
from test_ot715_melody_wake import (
    wake_request, score_eof, acknowledge, audio_action, publish,
)
from test_ot715_melody_stream import queue_cleanup
from test_ot715_c_sound_state import accepted_cue, acknowledge_cue, stop_and_release
from test_ot715_key_sound_stream import publish as publish_key


@pytest.fixture
def history_phone(firmware, tmp_path):
    m=OT715Machine(firmware,native_hooks='python',output_dir=tmp_path/'phone',
                  profile=OT715Profile(auto_power_on=False))
    m._remap_low_ram()
    m.write(0,m.firmware.data[0x507188:0x567188])
    yield m,m.dsp_mailbox.guard
    state.dispose(m)


def complete_file(m,g):
    model,r,box=wake_request(m,g)
    score_eof(m,g,box,model)
    acknowledge(m,box,model)
    retained=model.wake_origin,model.wake_epoch
    audio_action(m,8,6,3);m.write(0x03098738,b'\0')
    publish(m,g,box,model.STOP,model.CONTROL_SOURCES);box.advance(2)
    publish(m,g,box,model.CLEANUP,queue_cleanup(m,model));box.advance(2)
    audio_action(m,0,6,0,released=True);m.write(0x0309870C,bytes(8))
    publish(m,g,box,model.RELEASE,model.RELEASE_SOURCES);box.advance(2)
    assert model.phase=='idle' and model.wake_origin is None
    return model,r,retained


def complete_key(m,g):
    r,box=calibration_start_request(m,g)
    model=accepted_cue(m,g)
    acknowledge_cue(m,model)
    stop_and_release(m,g,model)
    slot=0x0307ECDE
    c=model.cleanup
    c.requests=c.enqueued=c.generation=1;c.queued=[slot]
    m.write(0x0307EBF8,bytes.fromhex('00830000'))
    publish_key(m,g,model.CLEANUP,tuple(slot+2*i for i in range(5)))
    box.advance(2)
    assert model.phase=='idle'
    return model,r


def terminal(m,g):
    model=g.shutdown
    model.owner=(0x03070900,0x0307090C,70,model.RING)
    model.sent=model.reserved=model.completed=1
    model.wait_counter,model.wait_deadline=100,104
    model.exit_kind,model.exit_counter='native_counter4',104
    m.write(model.REASON,b'\x46\0')
    preserve_shutdown_ram(m)
    m.cpu.set_reg(13,0x03070E00)
    m.w32(m.cpu.reg(13)+12,0x03C25243)
    m.cpu.set_reg(4,0x060028C0);m.cpu.set_reg(5,0x06000800)
    m.cpu.set_reg(0,1);m.cpu.branch(model.POWER+1)
    m.pending=None;m._run_cpu(2)
    assert model.powered_off and m.pending==('stop','powered_off')
    assert m.read(0x6022,2)!=m.firmware.data[0x50D1AA:0x50D1AC]
    return model


@pytest.mark.parametrize('history',['radio','file','key'])
def test_completed_native_history_restores_inert_after_original_terminal_copy(history_phone,tmp_path,history,monkeypatch):
    m,g=history_phone
    if history=='file': complete_file(m,g)
    elif history=='key': complete_key(m,g)
    else: calibration_start_request(m,g)
    terminal(m,g)
    g.radio_transport.validate_state()
    g.key_sound_stream.validate_audio_state()
    g.melody_stream.validate_state()
    archive=tmp_path/'retired-history.ppst'
    save_state(m,archive)
    from phoneemu.audio.host import HostAudio
    presentation=[]
    with monkeypatch.context() as sink:
        sink.setattr(HostAudio,'firmware_pcm_clip',
                     lambda *args,**kw:presentation.append(kw.get('channel')) or False)
        restored=load_state(m,archive)
    try:
        h=restored.dsp_mailbox.guard
        assert h.shutdown.powered_off and h.radio_transport.completed==5
        assert presentation==[] and restored.host_audio.closed
        before=(restored.cpu.snapshot(),restored.time,restored.quanta,
                restored.read(0x03000000,0x200000),restored.dsp_mailbox.snapshot())
        assert restored.run(10)=='powered_off'
        assert before==(restored.cpu.snapshot(),restored.time,restored.quanta,
                        restored.read(0x03000000,0x200000),restored.dsp_mailbox.snapshot())
        assert restored.host_audio.closed
    finally: state.dispose(restored)


def test_retained_complete_file_origin_keeps_fresh_plan_and_terminal_proof(history_phone):
    m,g=history_phone
    model,r,retained=complete_file(m,g)
    # A retained completed origin is legal even though current completion
    # normally retires it immediately; no live transaction owns this history.
    model.wake_origin,model.wake_epoch=retained
    terminal(m,g)
    model.validate_state()
    assert melody_wake.plan(model,model.descriptor).transport_data==model.payload
    model.phase='controlled'
    with pytest.raises(Trap,match='unfinished file'): model.validate_state()


@pytest.mark.parametrize('mutation',['early','forged-owner','unfinished-rf','pending-rf','rom','untouched-copy'])
def test_terminal_retirement_rejects_unfinished_or_unproved_history(history_phone,mutation):
    m,g=history_phone
    r,box=calibration_start_request(m,g)
    terminal(m,g)
    if mutation=='early': g.shutdown.powered_off=False
    elif mutation=='forged-owner': g.shutdown.owner=None
    elif mutation=='unfinished-rf': r.completed=4
    elif mutation=='pending-rf': r.pending=r.history[-1]
    else:
        address=0x03CB9044 if mutation=='rom' else 0x13080
        m.write(address,b'\0\0')
    before=(m.cpu.snapshot(),m.read(0x03000000,0x200000),box.snapshot())
    with pytest.raises((Trap,ValueError)): r.validate_state()
    assert before==(m.cpu.snapshot(),m.read(0x03000000,0x200000),box.snapshot())


def test_terminal_key_retirement_rejects_live_unfinished_cue(history_phone):
    m,g=history_phone
    calibration_start_request(m,g)
    model=accepted_cue(m,g,send_data=False)
    terminal(m,g)
    with pytest.raises(ValueError,match='original code differs'):
        model.validate_audio_state()
