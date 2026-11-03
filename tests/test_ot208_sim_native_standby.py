"""Genuine local TEST SIM Idle/Searching screen; no injected key or network."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import zipfile

from PIL import Image
import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu import savestates
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    root = os.environ.get('OT208_SIM_STANDBY_RUN')
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not root or not firmware:
        pytest.skip('external image and genuine TEST SIM standby run required')
    root = Path(root)
    path = root / 'checkpoint-206862495.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '7dd784132decaeefff9f0135a27566f96e760a73a875872ab3c84f85b1682464'
    diagnostic = json.loads((root / 'checkpoint-206862495-diagnostic.json').read_text())
    proof = json.loads((root / 'proof.json').read_text())
    profile = OT208Profile(**diagnostic['settings'])
    machine = savestates.load_state(OT208Machine(firmware, profile), path)
    return root, path, proof, machine


def test_complete_source_consistent_continuation_uses_only_existing_scope(evidence):
    _, _, proof, _ = evidence
    assert proof['result'] == 'budget_exhausted' and proof['error'] is None
    assert proof['cpu'] == 221223769 and proof['whole_job_words'] == 8208
    assert proof['sim_commands'] == proof['dma_starts'] == 139
    assert proof['frames'] == 123 and proof['native_keys'] == 0
    assert proof['source_changes'] == [] and proof['archive_refusals'] == []
    for name in ('guard_detach', 'guest_patches', 'history_reconstruction',
                 'additional_inputs', 'desktop_automation', 'physical_keyboard'):
        assert proof[name] is False


def test_full_native_state_exceeds_old_graph_limit_without_losing_history(evidence):
    _, path, _, m = evidence
    with zipfile.ZipFile(path) as archive:
        saved = json.loads(archive.read('manifest.json'))
    assert len(saved['graph']['nodes']) == 109060
    assert (m.instruction_clock(), m.device_clock()) == (206862495, 334968224)
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 8208
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 2740
    assert m.virtual_sim_card.snapshot()['t0_commands'] == 139
    assert m.sim_dma.snapshot()['accepted_starts'] == 139
    assert m.virtual_initial_playback_ack.snapshot()['issued_test_inputs'] == 1
    assert m.virtual_wt_stop_service.snapshot()['issued_notifications'] == 0
    assert m.virtual_keytone_start.snapshot()['issued_test_inputs'] == 0


def test_native_idle_identity_and_released_key_setup_are_present(evidence):
    _, _, _, m = evidence
    read = m.diagnostic_memory_read
    u32 = lambda address: int.from_bytes(read(address, 4), 'little')
    assert struct.unpack('<2H', read(0x712C6, 4)) == (11001, 11001)
    assert (u32(0x712D0), u32(0x712D4)) == (0, 0x08020985)
    assert (u32(0xA0300), u32(0xA030C)) == (0x08193E25, 0x0809EE21)
    # Searching Idle installs digit DOWN callbacks; its empty UP slot is normal.
    for code in (*range(10), 18, 19):
        assert u32(0x7132C + 16 * code) == 0x08027E7D
    assert u32(0x71450) == 0
    assert u32(0x7132C + 16 * 17) == 0x0800DECD
    assert u32(0x7132C + 16 * 17 + 8) == 0x08052C11
    assert read(0x42E38, 2) == b'\0\0'
    assert read(0x42DF0, 6) == b'\xff' * 6
    assert m.keypad.snapshot()['pressed'] == [] and m.keypad.edge_count == 2
    assert m.native_key_event_count == 0 and m._pending_contact_irq is False
    assert m.native_irq_line(8) == 7 and not m.interrupts.mask & (1 << 7)
    assert read(0x40005FA4 + 7 * 12, 12) == bytes.fromhex('07000000c5920e08a4302308')


def test_native_frame_is_exact_ram_and_saved_pixels(evidence):
    root, _, _, m = evidence
    frame = m.display.last_frame
    assert frame.metadata['frame'] == 51 and frame.width == frame.height == 128
    assert frame.metadata['source_address'] == 0x59CE0
    assert m.diagnostic_memory_read(0x59CE0, 32768) == frame.raw
    assert sha256(frame.raw).hexdigest() == '8488e7b061dc97c3c4243a7803493d27413b6cbcbef5d5834c1eb8fdd510005c'
    assert sha256(frame.rgb).hexdigest() == 'f2dc9fbc8300b1909775e5087ed2ff87842932c276eae25b4e1c05bf3f38922e'
    assert Image.open(root / 'standby206-inspection/native-standby.png').convert('RGB').tobytes() == frame.rgb


def test_normal_state_roundtrip_and_native_idle_continuation_are_complete(evidence, tmp_path):
    _, _, _, m = evidence
    path = tmp_path / 'test-sim-idle.ppst'
    savestates.save_state(m, path)
    clone = savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], m.profile), path)
    assert compare(m, clone)['equal']
    # No contacts, callback calls or new policies: ordinary native scheduling only.
    for current in (m, clone):
        assert current.run(1, quantum=500) == 'budget_exhausted'
    assert compare(m, clone)['equal']
