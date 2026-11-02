"""External native no-SIM standby evidence, without bundling pixels or inputs."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

from PIL import Image
import pytest

from ot208.display import LCDFrameCapture
from ot208.variant import UNLOCKED_IMAGE_SHA256, load_unlocked


@pytest.fixture(scope='module')
def standby():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    run = os.environ.get('OT208_NO_SIM_STANDBY_RUN')
    if not firmware or not run:
        pytest.skip('external unlocked image and normal-profile standby run are required')
    root = Path(run)
    checkpoint = root / 'native-no-sim-screen-before-key-checkpoint'
    encoded = (checkpoint / 'diagnostic.json').read_bytes()
    assert sha256(encoded).hexdigest() == '376cc7cf3a1a6d278632ec89e16d4e8801f40fcbdbbc41cda9bfab2f87bbd06f'
    diagnostic = json.loads(encoded)
    assert diagnostic['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
    image = load_unlocked(firmware)[0].data
    assert sha256(image).hexdigest() == UNLOCKED_IMAGE_SHA256
    low = (checkpoint / 'low-ram.bin').read_bytes()
    sram = (checkpoint / 'sram.bin').read_bytes()
    assert len(low) == 0x100000 and len(sram) == 0xA000
    return root, checkpoint, diagnostic, image, low, sram


def test_normal_profile_reaches_native_no_sim_screen_after_animation(standby):
    _, checkpoint, d, _, low, _ = standby
    assert d['result'] == 'new_native_frame' and d['error'] is None
    assert d['instruction_admissions'] == 194612953
    assert d['registers']['registers'][15] == 0x081A2AD4
    assert d['display']['frame_count'] == d['lcd']['completed_transfers'] == 8
    assert struct.unpack_from('<HH', low, 0x712C6) == (0x36E5, 0x36E5)
    assert low[0x7740] == 5  # Native ENTER_SIM_INSERTION, not SIM-present idle.
    assert struct.unpack_from('<II', low, 0x712D0) == (0x0801C53D, 0x08021995)
    assert struct.unpack_from('<I', low, 0x29370) == (0x0801C5D9,)
    assert low[0x7732:0x773A] == b'\0\0\0\1\0\0\0\0'
    assert d['native_key_event_count'] == 0 and d['keypad']['pressed'] == []
    # Normal launch includes the configured boot-power contact and its release;
    # neither edge is a postboot/physical-host-key acceptance test.
    assert d['keypad']['recent_edges'] == [
        dict(contact=6, pressed=True, sequence=1),
        dict(contact=6, pressed=False, sequence=2)]
    assert d['keypad']['edge_count'] == 2
    manifest = json.loads((checkpoint / 'source-manifest.json').read_text())
    assert manifest['source_commit'] == '88d70472a4e9e394c43af195fadd2363ac572f7d'
    amendment = json.loads((checkpoint / 'scope-amendment.json').read_text())
    assert amendment['observed_keypad'] == d['keypad']
    assert amendment['no_missing_history_reconstructed'] is True


def test_standby_pixels_are_projected_from_native_ram_and_lcd_descriptors(standby):
    _, checkpoint, d, _, low, _ = standby
    raw = (checkpoint / 'last-frame.rgb565').read_bytes()
    assert sha256(raw).hexdigest() == 'b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc'
    assert raw == low[0x59CE0:0x61CE0]
    registers = {int(address): value for address, value in d['lcd']['registers'].items()}
    reads = []
    def read(address, size):
        reads.append((address, size))
        return low[address:address + size]
    capture = LCDFrameCapture(read, width=128, height=128, bias=128)
    frame = capture.transfer(registers, d['lcd']['command_state'], pc=0x081A2AD2)
    assert reads == [(0x59CE0, 32768)] and frame.raw == raw
    assert frame.metadata['canvas_sha256'] == d['display']['last_frame']['canvas_sha256']
    with Image.open(checkpoint / 'frame-000008.png') as exported:
        assert exported.size == (128, 128) and exported.convert('RGB').tobytes() == frame.rgb


def test_native_job_consumption_is_distinct_from_pending_dsp_work(standby):
    _, _, d, _, low, _ = standby
    provider = d['virtual_receive_job_underflow']
    assert provider['issued_test_words'] == 8208 and provider['next_logical_serial'] == 2741
    assert struct.unpack_from('<4I', low, 0x444DC) == (2740, 2740, 2740, 2740)
    assert d['dsp_runtime_request']['request_count'] == 2740
    assert d['dsp_runtime_request']['pending_request_count'] == 2740
    assert d['virtual_initial_playback_ack']['issued_test_inputs'] == 1
    assert d['virtual_initial_playback_ack']['request']['source'] == 'observed-native-store'
    assert d['virtual_initial_playback_ack']['invalidating_native_write'] is None


def test_native_render_tail_installs_softkey_up_handlers_before_ready(standby):
    root, _, _, image, low, sram = standby
    # The actual LCD pause precedes key registration. Execute its unchanged
    # registration fragment in isolation: no callback substitute or MMIO map.
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, arm_const as arm
    assert struct.unpack_from('<I', low, 0xA0300) == (0x08056475,)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size, data in ((0, 0x100000, low), (0x08000000, 0x400000, image),
                                (0x40000000, 0xA000, sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, data)
    cpu.reg_write(arm.UC_ARM_REG_SP, 0x291F0)
    cpu.emu_start(0x0801C5D9, 0x0801C5E8, count=400)
    assert cpu.reg_read(arm.UC_ARM_REG_PC) == 0x0801C5E8
    assert struct.unpack('<I', cpu.mem_read(0xA0300, 4)) == (0x0801C259,)
    assert struct.unpack('<I', cpu.mem_read(0xA030C, 4)) == (0x08051E65,)
    ready = root / 'native-no-sim-key-setup-complete-checkpoint'
    encoded = (ready / 'diagnostic.json').read_bytes()
    assert sha256(encoded).hexdigest() == '45d788e4343d552019ab5c47478e2f1be90e535e30d1395cdcbfddbbf2101559'
    actual = json.loads(encoded)
    assert actual['registers']['registers'][15] == 0x0801C642
    assert actual['instruction_admissions'] == 194613970
    assert actual['display']['frame_count'] == 8 and actual['native_key_event_count'] == 0
    actual_low = (ready / 'low-ram.bin').read_bytes()
    assert struct.unpack_from('<I', actual_low, 0xA0300) == (0x0801C259,)
    assert struct.unpack_from('<I', actual_low, 0xA030C) == (0x08051E65,)
