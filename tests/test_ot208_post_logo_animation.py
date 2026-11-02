"""Compare an external native transfer with an independent GIF decoder.

No firmware pixels, reference C, or runtime capture are bundled in this test.
The checkpoint is read only; this does not execute or supply guest inputs.
"""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

from PIL import Image, ImageSequence
import pytest

from ot208.display import LCDFrameCapture
from ot208.variant import UNLOCKED_IMAGE_SHA256, load_unlocked


CHECKPOINT_SHA256 = '501e24476744e71d48a1eeea0e4f96c5c0b9e8e02e9f22a312e196d02dfa6706'
FRAME_SHA256 = 'f4fd860846ed9a2a665cd61e13477c834ba1c11d5fb45f6e423cb9a369413a06'
RESOURCE_ADDRESS = 0x082A53B4


def _rgb565(rgb):
    """Quantize independently decoded RGB888 into the native little-endian format."""
    result = bytearray()
    for red, green, blue in zip(rgb[0::3], rgb[1::3], rgb[2::3]):
        value = (red >> 3) << 11 | (green >> 2) << 5 | (blue >> 3)
        result.extend(value.to_bytes(2, 'little'))
    return bytes(result)


@pytest.fixture(scope='module')
def evidence():
    firmware_path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    checkpoint_path = os.environ.get('OT208_POST_LOGO_CHECKPOINT')
    if not firmware_path or not checkpoint_path:
        pytest.skip('external OT208_UNLOCKED_FIRMWARE and OT208_POST_LOGO_CHECKPOINT are required')
    root = Path(checkpoint_path)
    diagnostic_bytes = (root / 'diagnostic.json').read_bytes()
    assert sha256(diagnostic_bytes).hexdigest() == CHECKPOINT_SHA256
    diagnostic = json.loads(diagnostic_bytes)
    assert diagnostic['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    firmware = load_unlocked(firmware_path)[0].data
    assert sha256(firmware).hexdigest() == UNLOCKED_IMAGE_SHA256
    ram = (root / 'low-ram.bin').read_bytes()
    assert len(ram) == 0x100000
    resource = struct.unpack_from('<I', ram, 0x4A588)[0]
    assert resource == RESOURCE_ADDRESS
    offset = resource - 0x08000000
    header = firmware[offset:offset + 8]
    assert len(header) == 8 and header[0] == 3
    encoded_size = int.from_bytes(header[2:5], 'little')
    assert encoded_size == 15623
    encoded = firmware[offset + 8:offset + 8 + encoded_size]
    assert len(encoded) == encoded_size and encoded.startswith(b'GIF89a')
    with Image.open(BytesIO(encoded)) as animation:
        assert animation.format == 'GIF' and animation.size == (128, 128)
        assert animation.n_frames == 5
        durations = [frame.info.get('duration') for frame in ImageSequence.Iterator(animation)]
        animation.seek(0)
        expected_raw = _rgb565(animation.convert('RGB').tobytes())
    return SimpleNamespace(root=root, diagnostic=diagnostic, firmware=firmware,
                           ram=ram, header=header, durations=durations,
                           expected_raw=expected_raw)


def test_external_animation_frame_zero_equals_all_native_framebuffer_pixels(evidence):
    width = evidence.header[5] | (evidence.header[6] & 15) << 8
    height = evidence.header[6] >> 4 | evidence.header[7] << 4
    assert (width, height) == (128, 128)
    assert evidence.durations == [200, 200, 200, 200, 1000]
    assert len(evidence.expected_raw) == 16384 * 2
    assert sha256(evidence.expected_raw).hexdigest() == FRAME_SHA256
    # These comparisons cover every pixel, rather than a screenshot resemblance.
    assert evidence.ram[0x59CE0:0x59CE0 + 32768] == evidence.expected_raw
    assert (evidence.root / 'last-frame.rgb565').read_bytes() == evidence.expected_raw


def test_actual_lcd_descriptors_project_the_asset_without_scaling_or_cropping(evidence):
    diagnostic = evidence.diagnostic
    registers = {int(address): value for address, value in diagnostic['lcd']['registers'].items()}
    reads = []

    def read(address, size):
        reads.append((address, size))
        assert address == 0x59CE0 and size == 32768
        return evidence.ram[address:address + size]

    display = diagnostic['display']
    capture = LCDFrameCapture(read, width=display['width'], height=display['height'],
                              bias=display['coordinate_bias'])
    frame = capture.transfer(registers, diagnostic['lcd']['command_state'], pc=0x081A2AD2)
    assert frame.raw == evidence.expected_raw
    assert reads == [(0x59CE0, 32768)]
    expected_roi = dict(x=0, y=0, width=128, height=128)
    assert frame.metadata['source_stride'] == 256
    for name in ('source_roi', 'destination_roi', 'panel_window'):
        assert frame.metadata[name] == expected_roi
    for name in ('layer', 'control', 'source_address', 'source_size', 'source_width',
                 'source_height', 'source_stride', 'source_roi', 'destination_roi',
                 'panel_window', 'native_sha256', 'canvas_sha256', 'rgb_sha256', 'pc'):
        assert frame.metadata[name] == display['last_frame'][name]
    with Image.open(evidence.root / 'frame-000002.png') as exported:
        assert exported.size == (128, 128)
        assert exported.convert('RGB').tobytes() == frame.rgb


def test_capture_is_native_idle_image_refresh_before_any_host_key(evidence):
    diagnostic, ram = evidence.diagnostic, evidence.ram
    assert diagnostic['result'] == 'new_native_frame' and diagnostic['error'] is None
    assert diagnostic['instruction_admissions'] == 179683229
    assert diagnostic['registers']['registers'][15] == 0x081A2AD4
    assert diagnostic['display']['frame_count'] == 2
    assert diagnostic['lcd']['completed_transfers'] == 2
    assert diagnostic['native_key_event_count'] == 0
    assert struct.unpack_from('<H', ram, 0x29428)[0] == 0x3449
    assert ram[0x733A4] == 1
    assert [struct.unpack_from('<I', ram, address)[0] for address in (0x66EC, 0x66F0)] == [128, 128]
    # Actual saved returns link the dispatcher to idle drawing and its refresh.
    for address, return_pc in ((0x29438, 0x08031F7F), (0x29418, 0x08068699),
                               (0x29410, 0x0803B523), (0x293E8, 0x080561F3),
                               (0x293AC, 0x081D01A5)):
        assert struct.unpack_from('<I', ram, address)[0] == return_pc
    assert struct.unpack_from('<I', ram, 0x4A4D8)[0] == 0x080561B1


def test_actual_post_reply_transfer_advances_to_encoded_animation_frame_one():
    firmware_path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_POST_REPLY_FRAME_CHECKPOINT')
    if not firmware_path or not capture:
        pytest.skip('external unlocked firmware and post-reply frame checkpoint are required')
    root = Path(capture)
    diagnostic_bytes = (root / 'diagnostic.json').read_bytes()
    assert sha256(diagnostic_bytes).hexdigest() == 'ca916a8b46a97d0839cf3bc08fee6c417e8557f0a3e26b2780dd81b612d0e84a'
    diagnostic = json.loads(diagnostic_bytes)
    assert diagnostic['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    firmware = load_unlocked(firmware_path)[0].data
    offset = RESOURCE_ADDRESS - 0x08000000
    encoded_size = int.from_bytes(firmware[offset + 2:offset + 5], 'little')
    with Image.open(BytesIO(firmware[offset + 8:offset + 8 + encoded_size])) as animation:
        animation.seek(1)
        expected_raw = _rgb565(animation.convert('RGB').tobytes())
    assert sha256(expected_raw).hexdigest() == '6924f232084d4f83c6939d921680abcf514b381316f1dbf4d93cc51879d8341c'
    assert (root / 'last-frame.rgb565').read_bytes() == expected_raw
    ram = (root / 'low-ram.bin').read_bytes()
    assert ram[0x59CE0:0x59CE0 + 32768] == expected_raw
    assert diagnostic['display']['frame_count'] == diagnostic['lcd']['completed_transfers'] == 4
    assert diagnostic['registers']['registers'][15] == 0x081A2AD4
    assert diagnostic['native_key_event_count'] == 0
    assert diagnostic['virtual_initial_playback_ack']['issued_test_inputs'] == 1
    assert diagnostic['virtual_initial_playback_ack']['request']['source'] == 'observed-native-store'
    assert diagnostic['virtual_initial_playback_ack']['invalidating_native_write'] is None
    registers = {int(address): value for address, value in diagnostic['lcd']['registers'].items()}
    display = diagnostic['display']
    projection = LCDFrameCapture(lambda address, size: ram[address:address + size],
        width=display['width'], height=display['height'], bias=display['coordinate_bias'])
    frame = projection.transfer(registers, diagnostic['lcd']['command_state'], pc=0x081A2AD2)
    assert frame.raw == expected_raw
    with Image.open(root / 'frame-000004.png') as exported:
        assert exported.convert('RGB').tobytes() == frame.rgb


def test_actual_native_captures_visit_every_encoded_animation_frame():
    firmware_path, run = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANIMATION_RUN')
    if not firmware_path or not run:
        pytest.skip('external unlocked firmware and native animation run are required')
    root = Path(run)
    firmware = load_unlocked(firmware_path)[0].data
    offset = RESOURCE_ADDRESS - 0x08000000
    size = int.from_bytes(firmware[offset + 2:offset + 5], 'little')
    with Image.open(BytesIO(firmware[offset + 8:offset + 8 + size])) as animation:
        expected = []
        for index in range(animation.n_frames):
            animation.seek(index)
            expected.append(_rgb565(animation.convert('RGB').tobytes()))
    assert len(expected) == 5 and len(set(expected)) == 5
    for native_index, encoded_index in ((2, 0), (3, 0), (4, 1), (5, 2), (6, 3), (7, 4)):
        with Image.open(root / f'frame-{native_index:06d}.png') as native:
            assert native.size == (128, 128)
            assert _rgb565(native.convert('RGB').tobytes()) == expected[encoded_index]
    checkpoint = root / 'native-animation-last-encoded-frame-checkpoint'
    diagnostic = json.loads((checkpoint / 'diagnostic.json').read_text())
    assert diagnostic['display']['frame_count'] == 7 and diagnostic['native_key_event_count'] == 0
    assert diagnostic['virtual_initial_playback_ack']['issued_test_inputs'] == 1
    assert (checkpoint / 'last-frame.rgb565').read_bytes() == expected[4]
