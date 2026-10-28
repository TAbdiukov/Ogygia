"""Original fixed-zero camera shadow helper; native application coverage is separate."""
from copy import deepcopy
import pytest
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_camera import camera_machine, preview_metadata, drain_native, consume_camera_reply
from test_ot756_external_link import link_machine, start, until, RETURN
from test_ot756_external_link_mode_completion import request
from test_ot756_rom_library import architectural_state

ENTRY, STORE, AFTER = 0x03B26FB2, 0x03B26FD2, 0x03B26FD4
MASK, SHADOW = 0x0315F6E0, 0x0315F6B8

def shadow_boundary(m,value=0):
    """Run the original setter up to its indexed DATA store."""
    m.w32(MASK,6)  # Declared existing generic-user and Camera native claims.
    pointer=m.u32(SHADOW)
    assert any(r.base<=pointer and pointer+8<=r.base+r.size and 'w'in r.permissions
               for r in m.memory.descriptors)
    start(m,ENTRY,((0,value),))
    until(m,STORE,budget=10,quantum=50)
    assert m.board.external_link.index==0x3F03
    assert m.read(pointer+6,2)==bytes((value&255,0))
    return m

def protected(m):
    link=m.board.external_link
    return (architectural_state(m),deepcopy(link.summary()),deepcopy(link.configuration),
        deepcopy(link.history),deepcopy(m.board.interrupts.snapshot()),m.board.timers.elapsed_ticks,
        m.board.timers.epochs,deepcopy(m.board.lcd.summary()),m.read(m.u32(SHADOW),8))

def rejected_store(m,pc=STORE):
    """Observe the real MMIO trap; a rejected instruction never reaches AFTER."""
    m.cpu.run(100)
    assert m.pending is not None and m.pending[0]=='trap'
    assert m.cpu.reg(15)==pc
    return m.pending[1]

def test_actual_zero_store_changes_only_native_pc_and_keeps_layout_read(camera_machine):
    m=shadow_boundary(camera_machine);link=m.board.external_link
    before=protected(m)
    until(m,AFTER,budget=10,quantum=10)
    expected=deepcopy(before[0]);expected['pc']+=2
    after=protected(m)
    assert after[0]==expected and after[1:]==before[1:]
    #3F03 remains the virtual upload-buffer extent on reads, not new storage.
    start(m,0x03BBA0C4,((0,0x3F03),));until(m,RETURN)
    assert m.cpu.reg(0)==256 and 0x3F03 not in link.configuration
    link.validate_state()

def test_full_original_zero_helper_returns_through_native_logger(camera_machine):
    m=camera_machine
    m.w32(MASK,6)
    before=(deepcopy(m.board.external_link.summary()),deepcopy(m.board.interrupts.snapshot()),
            m.board.timers.elapsed_ticks,m.board.timers.epochs,deepcopy(m.board.lcd.summary()))
    start(m,ENTRY,((0,0),));until(m,RETURN,budget=100,quantum=100)
    assert m.cpu.reg(0)==0
    before[0]['index']=0x3F03  # The original helper selects the data register.
    assert (m.board.external_link.summary(),m.board.interrupts.snapshot(),m.board.timers.elapsed_ticks,
            m.board.timers.epochs,m.board.lcd.summary())==before

@pytest.mark.parametrize('phase',('configured','preview-drained','captured-drained'))
def test_native_zero_store_preserves_legal_idle_frame_lifetime(camera_machine,phase):
    m=camera_machine;link=m.board.external_link
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    if phase!='configured':
        request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
        preview_metadata(m);drain_native(m)
    if phase=='captured-drained':
        request(m,0x25,[]);consume_camera_reply(m,0x25,0x03B270D4,0x03B27102)
        from test_ot756_external_link import advance_epoch
        advance_epoch(m)
        start(m,0x03B24CE6);until(m,0x03B24D16)
        start(m,0x03B27524);until(m,0x03B6AFDC)
        drain_native(m)
        assert link.camera.phase=='captured'and link.camera.frame_offset==link.camera.frame_size
    shadow_boundary(m);before=protected(m);until(m,AFTER,budget=10,quantum=10)
    expected=deepcopy(before[0]);expected['pc']+=2
    assert protected(m)==(expected,*before[1:])


@pytest.mark.parametrize('stage',('initial-preview','format-switch'))
def test_native_zero_store_preserves_one_owned_pending_preview(camera_machine,stage):
    m=camera_machine;link=m.board.external_link
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    if stage=='format-switch':
        preview_metadata(m);drain_native(m)
        request(m,0x20,[1,1,2,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
        preview_metadata(m,size=18432,output=2);drain_native(m)
        request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    assert len(link.pending)==1 and link.pending[0]['code']==0x23
    assert not link.camera.frame_ready and link.camera.frame_offset==0
    shadow_boundary(m);before=protected(m);until(m,AFTER,budget=10,quantum=10)
    expected=deepcopy(before[0]);expected['pc']+=2
    assert protected(m)==(expected,*before[1:])
    preview_metadata(m);assert drain_native(m)==bytes(24576)
    link.validate_state()


def test_pending_preview_zero_store_rejects_an_extra_completion(camera_machine):
    m=camera_machine;link=m.board.external_link
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    request(m,0x66,[])
    assert len(link.pending)==2
    shadow_boundary(m);before=deepcopy(link.summary())
    assert 'camera shadow3F03'in rejected_store(m)
    assert link.summary()==before

@pytest.mark.parametrize('value',(1,255,256,65535))
def test_nonzero_native_shadow_values_remain_unsupported(camera_machine,value):
    m=shadow_boundary(camera_machine,value);before=deepcopy(m.board.external_link.summary())
    if value&255:
        assert 'camera shadow3F03'in rejected_store(m)
        assert m.board.external_link.summary()==before
    else:
        # Original truncation makes256 an actual supported zero wire store.
        until(m,AFTER,budget=10,quantum=10)
        assert m.board.external_link.summary()==before

@pytest.mark.parametrize('kind',('mode2','mode3','modeNone','closed','pending-reply','arguments','metadata',
                                 'reset-low','response','frame-unread','frame-read','frame-ACK'))
def test_zero_shadow_refuses_other_modes_and_unfinished_protocol(camera_machine,kind):
    m=camera_machine;link=m.board.external_link
    if kind.startswith('frame-'):
        request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
        request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
        preview_metadata(m)
        if kind=='frame-read':link.camera.begin_read(0x1000,1)
        if kind=='frame-ACK':
            link.camera.begin_read(0x1000,256)
            for _ in range(128):link.camera.read_stream(4)
            link.camera.acknowledge(0xFFF,0xFFFF)
    elif kind=='pending-reply':request(m,0x21,[1,0x1200])
    elif kind=='mode2':link.camera.select_mode(2)
    elif kind=='mode3':link.camera.select_mode(3)
    elif kind=='modeNone':link.camera.reset_native()
    elif kind=='closed':link.camera.request(0x29,[])
    elif kind=='arguments':link.arguments=[1]
    elif kind=='metadata':link.metadata=0
    elif kind=='reset-low':link.reset_low=True
    elif kind=='response':link.response_code=0x63
    shadow_boundary(m);before=deepcopy(link.summary())
    rejected_store(m)
    assert link.summary()==before

def test_zero_store_at_other_valid_original_site_still_rejects(camera_machine):
    m=shadow_boundary(camera_machine)
    # Same data port/source0, but the old generic helper is not this setter.
    pc=0x03BBA3A4
    instruction=int.from_bytes(m.read(pc,2),'little')
    source=instruction&7; base=(instruction>>3)&7; offset=2*((instruction>>6)&31)
    assert source!=base
    start(m,pc,((base,0x02180000-offset),(source,0)))
    assert 'camera shadow3F03'in rejected_store(m,pc)
