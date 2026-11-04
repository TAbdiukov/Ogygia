"""Large complete cold-Star state; firmware, capture and storage stay external."""
from hashlib import sha256
import json
import os
from pathlib import Path
import zipfile

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state, MAX_ARCHIVE_BYTES
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_COLD_STAR_ARCHIVE_RUN')
    if not firmware or not value:
        pytest.skip('external image and complete native cold-Star archive required')
    root = Path(value)
    proof = json.loads((root/'proof.json').read_text())
    report = json.loads((root.parent/'report.json').read_text())
    assert report == dict(exit_code=0, source_changes=[])
    assert proof['result'] == 'native_cold_star_visible'
    assert proof['roundtrip'] is proof['continued_256'] is True
    assert proof['guest_patches'] is proof['new_contacts'] is proof['history_reconstruction'] is False
    archive = root/'native-cold-star.ppst'
    assert sha256(archive.read_bytes()).hexdigest() == proof['archive_sha256'] == 'e1a61967e52d629c5c4724d42280ef5433f6f233841b48b50b6c6cda1d2e2aef'
    profile = OT208Profile(**json.loads((root/'profile.json').read_text()))
    return firmware, root, archive, profile, proof


def test_complete_actual_cold_star_archive_exceeds_old_cap_within_unchanged_byte_bounds(evidence):
    _, _, archive, _, proof = evidence
    assert 200000 < proof['graph_nodes'] == 354133 <= 500000
    with zipfile.ZipFile(archive) as stream:
        entries = stream.infolist()
        assert len(entries) == proof['zip']['members'] <= 100000
        assert sum(entry.file_size for entry in entries) == proof['zip']['total_uncompressed'] <= MAX_ARCHIVE_BYTES
        assert stream.getinfo('manifest.json').file_size == proof['zip']['manifest_uncompressed']


def test_actual_cold_star_large_state_restores_native_editor_and_complete_graph(evidence, tmp_path):
    firmware, root, archive, profile, proof = evidence
    machine = load_state(OT208Machine(firmware, profile), archive)
    visible = proof['visible']
    assert (machine.instruction_clock(), machine.device_clock(), machine.cpu.reg(15)) == (
        visible['cpu'], visible['device'], visible['pc'])
    assert machine.display.frame_count == visible['frame'] == 13
    assert machine.display.last_frame.raw == (root/'lcd.rgb565').read_bytes()
    assert sha256(machine.display.last_frame.raw).hexdigest() == 'a6fe4f331f1d1ee08517b15d1c5529a7a9d7912c909703de30a32f47b18f722a'
    assert machine.read(0x735C, 4) == b'*\0\0\0'
    assert machine.read(0x712C6, 4) == b'\xED\x36\xED\x36'
    # Independent same-clock RAM witnesses from the original visible run,
    # whose final save failed at the older host node limit.
    assert sha256(machine.diagnostic_memory_read(0, 0x100000)).hexdigest() == 'a08b1045e5052b362413f9c7dad99320375b48892bd2559daae1ca4aba73b98b'
    assert sha256(machine.diagnostic_memory_read(0x40000000, 0xA000)).hexdigest() == '33f596cb540e650630833b2ffa855163acc3af3d33188da25db78ac6877f115e'
    assert [(row['code'], row['kind'], row['handler']) for row in machine.native_key_events] == [
        (18, 1, 0x08027EC1), (18, 0, 0x08065C6D)]
    assert not machine.keypad.pressed
    tone = machine.virtual_keytone_start.snapshot()
    assert (tone['issued_idle_inputs'], tone['issued_start_replies'], tone['issued_test_inputs']) == (1, 1, 2)
    assert machine.virtual_wt_stop_service.snapshot()['issued_notifications'] == 7
    output = tmp_path/'complete-cold-star.ppst'
    saved = save_state(machine, output)
    assert len(saved['graph']['nodes']) == proof['graph_nodes']
    clone = load_state(OT208Machine(firmware, profile), output)
    assert compare(machine, clone)['equal']
    for phone in (machine, clone):
        assert phone.run(1, quantum=256) == 'budget_exhausted'
    assert compare(machine, clone)['equal']
