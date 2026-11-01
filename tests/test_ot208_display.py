"""Independent native-buffer capture and retained-GRAM transfer checks."""
from hashlib import sha256
import struct

import pytest

from ot208.display import LCDFrameCapture
from ot208.lcd import BASE, COMMAND_PORT, DATA_PORT
from phoneemu.errors import Trap


def pixels(values):
    return struct.pack('<' + 'H' * len(values), *values)


def window(width=2, height=2, x=0, y=0):
    history = []
    for command, data in [(0x2A, [x >> 8, x & 255, (x + width - 1) >> 8, (x + width - 1) & 255]),
                          (0x2B, [y >> 8, y & 255, (y + height - 1) >> 8, (y + height - 1) & 255]),
                          (0x2C, [])]:
        history.append((COMMAND_PORT, 1, command))
        history.extend((DATA_PORT, 1, value) for value in data)
    return dict(current_command=0x2C, data=[], port_writes=history)


def registers(*, width=2, height=2, x=0, y=0, layer_x=0, layer_y=0,
              roi_width=2, roi_height=2, bias=128, layer=0):
    start = BASE + 0x70 + layer * 16
    return {BASE + 0x50: (1 << (31 - layer)) | 0x10,
            BASE + 0x54: ((bias + y) << 16) | (bias + x),
            BASE + 0x60: roi_height << 16 | roi_width,
            start: 0, start + 4: (bias + layer_y) << 16 | (bias + layer_x),
            start + 8: 0x1000, start + 12: height << 16 | width}


def test_first_native_frame_decodes_pixels_and_records_source_provenance():
    raw = pixels([0xF800, 0x07E0, 0x001F, 0xFFFF])
    reads, frames = [], []

    def read(address, size):
        reads.append((address, size))
        return raw

    capture = LCDFrameCapture(read, width=2, height=2, on_frame=frames.append)
    frame = capture.transfer(registers(), window(), pc=0x081A300E)
    assert frame.raw == raw
    assert frame.rgb == bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 255])
    assert frame.width == frame.height == 2
    assert frame.metadata['native_sha256'] == sha256(raw).hexdigest()
    assert frame.metadata['canvas_sha256'] == sha256(raw).hexdigest()
    assert frame.metadata['source_address'] == 0x1000
    assert frame.metadata['source_size'] == 8
    assert frame.metadata['pc'] == 0x081A300E
    assert reads == [(0x1000, 8)] and frames == [frame]
    assert capture.frame_count == 1 and capture.last_frame is frame
    snapshot = capture.snapshot()
    assert 'raw' not in snapshot['last_frame'] and 'rgb' not in snapshot['last_frame']
    snapshot['last_frame']['source_roi']['x'] = 99
    assert capture.snapshot()['last_frame']['source_roi']['x'] == 0


def test_partial_refresh_changes_only_its_rectangle_and_keeps_existing_native_pixels():
    current = pixels([1, 2, 3, 4])
    capture = LCDFrameCapture(lambda *_: current, width=2, height=2)
    capture.transfer(registers(), window())
    current = pixels([10, 20, 30, 40])
    frame = capture.transfer(registers(x=1, y=1, roi_width=1, roi_height=1),
                             window(1, 1, 1, 1))
    assert frame.raw == pixels([1, 2, 3, 40])
    assert frame.metadata['source_roi'] == dict(x=1, y=1, width=1, height=1)
    assert frame.metadata['native_sha256'] == sha256(current).hexdigest()
    assert frame.metadata['canvas_sha256'] != frame.metadata['native_sha256']
    assert capture.frame_count == 2


def test_relative_layer_offset_crops_source_and_bias_is_explicit():
    raw = pixels(list(range(16)))
    capture = LCDFrameCapture(lambda *_: raw, width=2, height=2, bias=12)
    frame = capture.transfer(registers(width=4, height=4, layer_x=-1, layer_y=-1, bias=12),
                             window())
    assert frame.raw == pixels([5, 6, 9, 10])
    assert frame.metadata['source_stride'] == 8
    assert frame.metadata['source_roi'] == dict(x=1, y=1, width=2, height=2)
    assert frame.metadata['coordinate_bias'] == 12


@pytest.mark.parametrize('layer', range(4))
def test_each_single_selected_layer_uses_its_own_word_descriptors(layer):
    capture = LCDFrameCapture(lambda *_: pixels([1, 2, 3, 4]), width=2, height=2)
    assert capture.transfer(registers(layer=layer), window()).metadata['layer'] == layer


@pytest.mark.parametrize('mutate,reason', [
    (lambda r: r.update({BASE + 0x50: 0x10}), 'exactly one'),
    (lambda r: r.update({BASE + 0x50: 0xC0000010}), 'exactly one'),
    (lambda r: r.update({BASE + 0x70: 0x800}), 'unsupported layer control'),
    (lambda r: r.update({BASE + 0x7C: 0}), 'zero source'),
    (lambda r: r.update({BASE + 0x60: 0}), 'zero source'),
    (lambda r: r.update({BASE + 0x74: 0x00810081}), 'outside the native source'),
    (lambda r: r.update({BASE + 0x54: 0x007F0080}), 'outside the native source'),
    (lambda r: r.update({BASE + 0x78: 0x1001}), 'halfword aligned'),
    (lambda r: r.update({BASE + 0x78: 0xFFFFFFFC}), 'address space'),
    (lambda r: r.update({BASE + 0x7C: 0xFFFFFFFF}), 'read bound'),
    (lambda r: r.pop(BASE + 0x78), 'missing/invalid'),
    (lambda r: r.update({BASE + 0x70: False}), 'missing/invalid'),
])
def test_unsupported_or_invalid_transfer_traps_before_guest_read(mutate, reason):
    reads = []
    capture = LCDFrameCapture(lambda *args: reads.append(args), width=2, height=2)
    regs = registers()
    mutate(regs)
    with pytest.raises(Trap, match=reason):
        capture.transfer(regs, window())
    assert reads == [] and capture.last_frame is None and capture.frame_count == 0


def test_first_partial_never_invents_uninitialized_gram_and_failed_refresh_is_atomic():
    capture = LCDFrameCapture(lambda *_: pixels([1, 2, 3, 4]), width=2, height=2)
    with pytest.raises(Trap, match='complete display'):
        capture.transfer(registers(roi_width=1), window(1, 2))
    assert capture.snapshot()['initialized'] is False
    capture.transfer(registers(), window())
    before = capture.snapshot()
    capture.memory_read = lambda *_: b'bad'
    with pytest.raises(Trap, match='exactly 8'):
        capture.transfer(registers(), window())
    assert capture.snapshot() == before


@pytest.mark.parametrize('data', [None, 'abcdefgh', b'', b'1234567', b'123456789'])
def test_short_long_or_nonbyte_source_read_is_rejected(data):
    capture = LCDFrameCapture(lambda *_: data, width=2, height=2)
    with pytest.raises(Trap, match='exactly 8'):
        capture.transfer(registers(), window())


def test_unmapped_source_error_is_diagnostic():
    def unmapped(*_):
        raise RuntimeError('unmapped source')
    capture = LCDFrameCapture(unmapped, width=2, height=2)
    with pytest.raises(Trap, match='cannot read native source.*unmapped source'):
        capture.transfer(registers(), window())


@pytest.mark.parametrize('state', [
    {}, dict(current_command=0x29), dict(current_command=0x2C, data=[1]),
    dict(current_command=0x2C, port_writes=[]),
    dict(current_command=0x2C, port_writes=[(COMMAND_PORT, 2, 0x2C)]),
    window(1, 2),
])
def test_command_window_disagreement_is_not_accepted_as_a_frame(state):
    capture = LCDFrameCapture(lambda *_: pixels([1, 2, 3, 4]), width=2, height=2)
    with pytest.raises(Trap, match='OT208 LCD capture'):
        capture.transfer(registers(), state)
    assert capture.frame_count == 0


def test_panel_window_offset_is_recorded_separately_from_logical_projection():
    capture = LCDFrameCapture(lambda *_: pixels([1, 2, 3, 4]), width=2, height=2)
    frame = capture.transfer(registers(), window(2, 2, x=0, y=32))
    assert frame.metadata['panel_window'] == dict(x=0, y=32, width=2, height=2)
    assert frame.metadata['destination_roi']['y'] == 0


@pytest.mark.parametrize('options', [
    {'width': 0}, {'height': True}, {'bias': -1}, {'bias': True},
    {'on_frame': 1}, {'max_source_bytes': 0}, {'max_source_bytes': 1},
])
def test_invalid_projection_or_read_limit_configuration_is_rejected(options):
    with pytest.raises(ValueError):
        LCDFrameCapture(lambda *_: b'', **options)
