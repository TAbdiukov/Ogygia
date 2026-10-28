"""Controlled original camera processor transport.

These are declared post-upload fragments, not native camera application
acceptance. Full physical initialize/capture/exit/reopen is a separate runner.
"""
from copy import deepcopy

import pytest
from ot756 import camera
from ot756.external_link import DATA, INDEX
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_external_link import (link_machine,command_boundary,start,until,
    advance_epoch,half,RETURN,PACKET)
from test_ot756_external_link_mode_completion import request,consume_reply,consume_mode

PAYLOAD=0x53000


@pytest.fixture
def camera_machine(link_machine):
    m=command_boundary(link_machine,0x66)
    start(m,0x03B25000);until(m,0x03B2502C)
    request(m,0x62,[1]);advance_epoch(m)
    start(m,0x03B24CE6);until(m,0x03B24D16)
    consume_reply(m);advance_epoch(m);consume_mode(m,1)
    start(m,0x03BBA09A);until(m,RETURN)
    descriptor=m.cpu.reg(0)
    m.w32(0x0315F6B8,descriptor)
    start(m,0x03BBA0D2,((0,1),));until(m,RETURN)
    assert m.board.external_link.camera.mode==1
    return m


def consume_camera_reply(m,code,entry,stop):
    advance_epoch(m)
    assert m.board.external_link.reply['code']==code
    start(m,0x03B24CE6);until(m,0x03B24D16)
    start(m,entry);until(m,stop)
    assert m.board.external_link.reply is None


def preview_metadata(m, *, size=24576, output=0):
    link=m.board.external_link
    advance_epoch(m)
    assert link.event['code']==0x23
    start(m,0x03B24CE6);until(m,0x03B24D16)
    # Original callback prefix consumes metadata, ACKs the event and resets its
    # own native sequence scalar. Stop before its application callback choice.
    start(m,0x03B27484);until(m,0x03B274D0)
    assert m.u32(0x0315F7BC)==size and m.read(0x0315F7C0,1)==bytes((output,))
    assert m.u32(0x0315F758)==0
    # Response packet0 is a declared downstream consumer input, not an
    # invented callback return. The original wire-response wrapper executes.
    half(m,PACKET,0x23)
    half(m,PACKET+4,0);half(m,PACKET+0x40,1)
    start(m,0x03BBA418,((0,PACKET),));until(m,RETURN)
    assert link.response_code is None and link.camera.frame_ready


def drain_native(m):
    chip=m.board.external_link.camera
    output=bytearray()
    while chip.frame_offset<chip.frame_size:
        count=min(256,(chip.frame_size-chip.frame_offset)//2)
        # This complete original reader polls the native descriptor, executes
        # real Thumb/ARM stream loads/stores, ACKsFFFF and notifies0505 itself.
        start(m,0x03B2728E,((0,PAYLOAD),(1,count)))
        until(m,RETURN,budget=100,quantum=100)
        assert m.cpu.reg(0)==0
        output.extend(m.read(PAYLOAD,2*count))
    return bytes(output)


def test_real_preview_stream_and_capture_jpeg_without_direct_ram_or_lcd_writes(camera_machine):
    m=camera_machine;link=m.board.external_link
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x21,[2,0x1200,0x4000]);consume_camera_reply(m,0x21,0x03B269D0,0x03B269FC)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    lcd=deepcopy(m.board.lcd.summary())
    preview_metadata(m)
    assert drain_native(m)==bytes(24576)
    assert m.board.lcd.summary()==lcd
    request(m,0x25,[]);consume_camera_reply(m,0x25,0x03B270D4,0x03B27102)
    advance_epoch(m);assert link.event['code']==0x26
    start(m,0x03B24CE6);until(m,0x03B24D16)
    # The actual capture callback finishes the protocol and prepares its real
    # event-group signal; stop before the uninitialized fixture group is used.
    start(m,0x03B27524);until(m,0x03B6AFDC)
    assert link.event is None and link.response_code is None
    assert drain_native(m)==camera.BLACK_JPEGS[1]
    assert m.board.lcd.summary()==lcd
    request(m,0x29,[]);consume_camera_reply(m,0x29,0x03B26818,0x03B26844)
    request(m,0x62,[2]);advance_epoch(m)
    start(m,0x03B24CE6);until(m,0x03B24D16)
    consume_reply(m);advance_epoch(m);consume_mode(m,2)
    request(m,0x62,[1]);advance_epoch(m)
    start(m,0x03B24CE6);until(m,0x03B24D16)
    consume_reply(m);advance_epoch(m);consume_mode(m,1)
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    preview_metadata(m);assert drain_native(m)==bytes(24576)
    assert (link.camera.opens,link.camera.previews,link.camera.captures,link.camera.closes)==(2,2,1,1)
    link.validate_state()


def test_original_sensor_reply_accepts_and_copies_zero_byte(camera_machine):
    m=camera_machine
    m.write(0x0315F7DA,b'\xA5')  # Declared previous native register sample.
    request(m,0x28,[1,0x1200])
    consume_camera_reply(m,0x28,0x03B27636,0x03B27662)
    until(m,0x03B6AFDC)
    assert m.u32(0x0315F7A4)==0 and m.read(0x0315F7DA,1)==b'\0'
    m.board.external_link.validate_state()


def test_native_video_format_switch_stream_and_return_to_rgb_without_command22(camera_machine):
    m=camera_machine;link=m.board.external_link
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    preview_metadata(m);assert drain_native(m)==bytes(24576)
    lcd=deepcopy(m.board.lcd.summary())
    request(m,0x20,[1,1,2,0])
    assert [(p['kind'],p['code']) for p in link.pending]==[('reply',0x20),('event',0x23)]
    assert link.event is None and not link.camera.frame_ready
    consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    preview_metadata(m,size=18432,output=2)
    assert drain_native(m)==bytes(12288)+bytes((128,))*6144
    before=deepcopy(link.summary());link.observe_epoch();assert link.summary()==before
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    preview_metadata(m);assert drain_native(m)==bytes(24576)
    assert (link.camera.previews,link.camera.generation,link.camera.captures)==(3,3,0)
    assert m.board.lcd.summary()==lcd
    link.validate_state()


@pytest.mark.parametrize('resolution', (2,3,4,5,6))
def test_video_format_only_accepts_original_recording_geometry(camera_machine,resolution):
    chip=camera_machine.board.external_link.camera;before=deepcopy(chip.summary())
    with pytest.raises(Trap,match='resolution/format'):chip.request(0x20,[resolution,1,2,0])
    assert chip.summary()==before


def test_video_switch_reserves_reply_and_frame_before_camera_effects(camera_machine):
    m=camera_machine;link=m.board.external_link
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    preview_metadata(m);drain_native(m)
    for _ in range(7):request(m,0x66,[])
    request(m,0x20,[1,1,2,0],stop=0x03BBA3D4)
    before=deepcopy(link.summary())
    with pytest.raises(Trap,match='whole command batch'):link.write(DATA,2,0x20)
    assert link.summary()==before


@pytest.mark.parametrize('resolution,size',((1,24576),(3,32768)))
def test_preview_cadence_uses_later_epoch_and_stops_with_original_command27(camera_machine,resolution,size):
    m=camera_machine;link=m.board.external_link;chip=link.camera
    request(m,0x20,[resolution,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    preview_metadata(m,size=size);drain_native(m)
    assert chip.next_frame_ticks==m.board.timers.elapsed_ticks+camera.PREVIEW_PERIOD_TICKS
    advance_epoch(m,camera.PREVIEW_PERIOD_TICKS-1)
    assert not link.pending and link.event is None and chip.previews==1
    advance_epoch(m)
    assert len(link.pending)==1 and link.event is None and chip.previews==2
    assert not chip.frame_ready and chip.next_frame_ticks is None
    before=deepcopy(link.summary());link.observe_epoch();assert link.summary()==before
    start(m,RETURN);m.cpu.run(1)
    preview_metadata(m,size=size);assert drain_native(m)==bytes(size)
    assert chip.next_frame_ticks is not None
    request(m,0x27,[]);consume_camera_reply(m,0x27,0x03B26ED2,0x03B26EFE)
    advance_epoch(m,camera.PREVIEW_PERIOD_TICKS*2)
    assert chip.next_frame_ticks is None and not link.pending and link.event is None
    assert chip.previews==2 and chip.phase=='configured'
    link.validate_state()


def test_original_preview_stop_then_camera_close_consumers(camera_machine):
    m=camera_machine;link=m.board.external_link
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    preview_metadata(m);drain_native(m)
    request(m,0x24,[0,3]);consume_camera_reply(m,0x24,0x03B26FE8,0x03B27016)
    request(m,0x27,[]);consume_camera_reply(m,0x27,0x03B26ED2,0x03B26EFE)
    assert link.camera.phase=='configured'
    request(m,0x29,[]);consume_camera_reply(m,0x29,0x03B26818,0x03B26844)
    assert link.camera.phase=='closed' and link.camera.closes==1
    link.validate_state()


def test_original_rejected_preview_cancels_both_windows_then_retries_later(camera_machine):
    m=camera_machine;link=m.board.external_link
    request(m,0x20,[1,1,0,0]);consume_camera_reply(m,0x20,0x03B2691C,0x03B26948)
    request(m,0x22,[]);consume_camera_reply(m,0x22,0x03B26D00,0x03B26D2C)
    advance_epoch(m);assert link.event['code']==0x23
    start(m,0x03B24CE6);until(m,0x03B24D16)
    m.write(0x0315F7E0,b'\1')  # Declared original consumer's inhibit input.
    start(m,0x03B27484);until(m,RETURN)
    assert link.event is None and link.response_code is None
    assert link.camera.retries==1 and link.camera.cancel_mask is None
    assert not link.camera.frame_ready and len(link.pending)==1
    before=deepcopy(link.summary());link.observe_epoch();assert link.summary()==before
    m.write(0x0315F7E0,b'\0')
    preview_metadata(m)
    assert drain_native(m)==bytes(24576)
    assert link.camera.previews==1 and link.camera.retries==1
    link.validate_state()


@pytest.mark.parametrize('changed',('no-event','width','sequence','unread','format','code'))
def test_camera_negative_wire_shapes_reject_before_effects(camera_machine,changed):
    m=camera_machine;chip=m.board.external_link.camera
    before=deepcopy(chip.summary())
    if changed=='no-event':action=lambda:chip.begin_read(0x1000,1)
    elif changed=='width':action=lambda:chip.read_stream(True)
    elif changed=='sequence':action=lambda:chip.acknowledge(0x1FFF,0xFFFF)
    elif changed=='unread':action=lambda:chip.notify(m.board.timers.elapsed_ticks)
    elif changed=='format':action=lambda:chip.request(0x20,[1,1,3,0])
    else:action=lambda:chip.request(0x23,[])
    with pytest.raises(Trap):action()
    assert chip.summary()==before
