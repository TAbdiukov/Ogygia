"""Firmware-free camera policy checks; application acceptance is separate."""
from copy import deepcopy
import io

from PIL import Image
import pytest
from phoneemu.errors import Trap

from ot756 import camera


def ready(resolution=1):
    value = camera.VirtualCamera(None)
    value.select_mode(1)
    value.request(0x20, [resolution, 1, 0, 0])
    return value


def preview(resolution=1):
    value = ready(resolution)
    reply, event = value.request(0x22, [])
    assert reply == [0] and camera.event_words(*event)
    assert value.owns_event(*event)
    assert value.buffer_value(0xFFF) == 0xFFFF
    value.response_word(0x23, 0)
    value.finish_event(0x23)
    return value


def drain(value, *, width=4, ticks=0):
    result = bytearray()
    while value.frame_offset < value.frame_size:
        assert value.buffer_value(0xFFF) == value.sequence
        assert value.buffer_value(0x1FFF) == 0xFFFF
        count = min(256, (value.frame_size-value.frame_offset)//2)
        # The original B2728E calls BBA336 in <=128-word slices.
        for offset in range(0, count, 128):
            take = min(128, count-offset)
            value.begin_read(0x1000+offset, take)
            for _ in range(2*take//width):
                result.extend(value.read_stream(width).to_bytes(width, 'little'))
            if 2*take % width:
                result.extend(value.read_stream(2).to_bytes(2, 'little'))
        value.acknowledge(0xFFF, 0xFFFF)
        assert value.buffer_value(0xFFF) == 0xFFFF
        value.notify(ticks)
        value.validate_state()
    assert value.buffer_value(0xFFF) == 0xFFFF
    return bytes(result)


@pytest.mark.parametrize('resolution', camera.DIMENSIONS)
def test_constant_zero_preview_and_valid_black_jpeg_reuse(resolution):
    value = preview(resolution)
    width, height = camera.DIMENSIONS[resolution]
    assert drain(value) == bytes(width*height*2)
    reply, event = value.request(0x25, [])
    assert reply == [0] and camera.event_words(*event) and value.owns_event(*event)
    value.finish_event(0x26)
    encoded = camera.BLACK_JPEGS[resolution]
    assert drain(value) == encoded
    image = Image.open(io.BytesIO(encoded)).convert('RGB')
    assert image.size == (width, height)
    assert image.getextrema() == ((0, 0), (0, 0), (0, 0))
    assert len(encoded) <= 270
    assert camera.BLACK_JPEGS[resolution] is encoded


def test_capture_close_reopen_reuses_immutable_catalog_and_new_generation():
    value = preview()
    initial = camera.BLACK_JPEGS[1]
    drain(value)
    value.request(0x25, [])
    value.finish_event(0x26)
    drain(value)
    value.request(0x29, [])
    value.select_mode(2)
    value.select_mode(1)
    value.request(0x20, [1, 1, 0, 0])
    value.request(0x22, [])
    value.response_word(0x23, 0)
    value.finish_event(0x23)
    assert drain(value) == bytes(24576)
    assert value.opens == 2 and value.closes == 1 and value.generation == 3
    assert camera.BLACK_JPEGS[1] is initial
    value.validate_state()


@pytest.mark.parametrize('changed', ('mode', 'resolution', 'format', 'flags', 'effect', 'count', 'bool'))
def test_rejected_requests_are_atomic(changed):
    value = ready()
    code, args = 0x20, [1, 1, 0, 0]
    if changed == 'mode':
        value.select_mode(2)
    elif changed == 'resolution':
        args[0] = 7
    elif changed == 'format':
        args[2] = 3
    elif changed == 'flags':
        args[1] = 2
    elif changed == 'effect':
        args[3] = 6
    elif changed == 'count':
        code, args = 0x21, [2, 1]
    else:
        args[0] = True
    before = deepcopy(value.summary())
    with pytest.raises(Trap):
        value.request(code, args)
    assert value.summary() == before


@pytest.mark.parametrize('operation', ('read-before-event', 'skip-chunk', 'early-ack', 'notify-without-ack', 'overread'))
def test_handshake_cannot_skip_original_stream_work(operation):
    value = ready() if operation == 'read-before-event' else preview()
    if operation == 'read-before-event':
        value.request(0x22, [])
        action = lambda: value.begin_read(0x1000, 1)
    elif operation == 'skip-chunk':
        action = lambda: value.begin_read(0x1080, 128)
    elif operation == 'early-ack':
        action = lambda: value.acknowledge(0xFFF, 0xFFFF)
    elif operation == 'notify-without-ack':
        action = lambda: value.notify(0)
    else:
        value.begin_read(0x1000, 1)
        action = lambda: value.read_stream(4)
    before = deepcopy(value.summary())
    with pytest.raises(Trap):
        action()
    assert value.summary() == before


@pytest.mark.parametrize('field,bad', (
    ('frame_size', 24578), ('frame_offset', 2), ('sequence', 1),
    ('chunk_read_bytes', 514), ('pending_ack', 1), ('response_words', [0]),
    ('read_cursor', 0), ('configuration', (7, 1, 0, 0)),
))
def test_archive_scalars_reject_impossible_camera_progress(field, bad):
    value = preview()
    setattr(value, field, bad)
    with pytest.raises(ValueError):
        value.validate_state()


def test_repeated_summary_and_buffer_polls_do_not_generate_frames_or_lcd_work():
    value = preview()
    drain(value)
    before = deepcopy(value.summary())
    for _ in range(20):
        assert value.buffer_value(0xFFF) == 0xFFFF
        value.validate_state()
    assert value.summary() == before


def test_preview_cadence_waits_for_full_native_ack_and_reuses_one_frame():
    value=preview(3)
    assert value.next_frame_ticks is None
    assert drain(value)==bytes(32768)
    assert value.next_frame_ticks==camera.PREVIEW_PERIOD_TICKS
    before=deepcopy(value.summary())
    with pytest.raises(Trap):value.advance_preview(camera.PREVIEW_PERIOD_TICKS-1)
    assert value.summary()==before
    event=value.advance_preview(camera.PREVIEW_PERIOD_TICKS)
    assert event==(0x23,[0,16384,0,0]) and value.owns_event(*event)
    assert value.next_frame_ticks is None and not value.frame_ready
    before=deepcopy(value.summary())
    with pytest.raises(Trap):value.advance_preview(100000)
    assert value.summary()==before
    value.response_word(0x23,0);value.finish_event(0x23)
    assert drain(value,ticks=3280)==bytes(32768)
    assert value.next_frame_ticks==6560 and value.previews==2
    value.request(0x27,[])
    assert value.next_frame_ticks is None and not value.preview_due(100000)


@pytest.mark.parametrize('width',(2,4))
def test_yuv420_uses_neutral_chroma_without_a_frame_allocation(width):
    value=preview();drain(value)
    reply,event=value.request(0x20,[1,1,2,0])
    assert reply==[0] and event==(0x23,[0,9216,2,0])
    value.response_word(0x23,0);value.finish_event(0x23)
    assert drain(value,width=width)==bytes(12288)+bytes((128,))*6144
    assert not any(isinstance(v,(bytes,bytearray))for v in vars(value).values())


def test_preview_rejection_requires_both_native_cancel_acks_before_retry():
    value=ready();value.request(0x22,[])
    value.response_word(0x23,1);value.finish_event(0x23)
    assert value.cancel_mask==0 and not value.frame_ready
    assert value.cancel_buffer(0xFFF,65535)is None
    before=deepcopy(value.summary())
    with pytest.raises(Trap):value.cancel_buffer(0xFFF,65535)
    assert value.summary()==before
    retry=value.cancel_buffer(0x1FFF,65535)
    assert retry==(0x23,[0,12288,0,0]) and value.owns_event(*retry)
    assert value.retries==1 and value.generation==2
    value.response_word(0x23,0);value.finish_event(0x23)
    assert drain(value)==bytes(24576)
    value.validate_state()
