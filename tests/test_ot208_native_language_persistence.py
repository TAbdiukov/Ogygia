"""An original language-menu operation survives native storage and cold boot."""
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

from PIL import Image
import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


AUTO = 'eeeb4fceeab81f191cf809c2bf3e4ff47d2da48000a170468e5c4c41f4618409'
ENGLISH = '350869aa1fabe7dbc11f7f5088e917bc429648cb93c238dc86161e4c878fef31'
RAW = '0f0ffbc500fd13693e809fcbdee58e9ae30e933e029d32b0140cc384a19ff965'
RGB = '4188858d22623173ca179fa881f74e332329f65b675a63db37d843bec8191c08'


@pytest.fixture(scope='module')
def evidence():
    values = [os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE',
        'OT208_LANGUAGE_STORAGE_RUN', 'OT208_LANGUAGE_COLD_RUN')]
    if not all(values):
        pytest.skip('external image, original language exports and native cold reboot required')
    firmware, stored, cold = values[0], Path(values[1]), Path(values[2])
    export = json.loads((stored / 'proof.json').read_text())
    boot = json.loads((cold / 'proof.json').read_text())
    ready = json.loads((cold / 'no-sim-ready.json').read_text())
    manifest = json.loads((cold / 'execution-source-manifest.json').read_text())
    assert export['result'] == 'exported' and export['error'] is None and export['source_changes'] == []
    assert boot['result'] == 'no_sim_ready' and boot['error'] is None
    assert boot['source_stable_full_reset'] is True and boot['warm_state_input'] is False
    assert boot['accepted_storage_sha256'] == ENGLISH and boot['accepted_storage_unchanged'] is True
    assert all(boot[k] is False for k in ('copied_storage_committed_after_cpu',
        'new_contacts', 'guest_patches', 'history_reconstruction'))
    assert manifest['source_changes_during_copy'] == manifest['source_changes_during_execution'] == []
    assert sha256((cold / 'driver.py').read_bytes()).hexdigest() == 'fd3df86bddd34316a9461b476e180747c8cb3977b01cd21d54b2372a7635c311'
    assert sha256((cold / 'cold-home-ready.ppst').read_bytes()).hexdigest() == '3823dd82413561ed9c92cdd3ccc6e89543a64ee069e8bd3efabf7cca3da543d7'
    return firmware, stored, cold, export, boot, ready


def cold_machine(evidence):
    profile = OT208Profile(**json.loads((evidence[2] / 'selected-profile.json').read_text()))
    return load_state(OT208Machine(evidence[0], profile), evidence[2] / 'cold-home-ready.ppst')


def test_native_language_export_is_changed_data_with_the_same_owned_virtual_blocks(evidence):
    _, directory, cold, export, boot, _ = evidence
    rows = export['rows']
    assert [(r['label'], r['container_sha256']) for r in rows] == [('automatic', AUTO), ('english', ENGLISH)]
    for row in rows:
        assert sha256(Path(row['storage']['path']).read_bytes()).hexdigest() == row['container_sha256']
        assert row['storage']['durable_commits'] == 1 and row['storage']['flush_deferred_for_native_work'] is False
        assert (row['storage']['saved_native_sectors'], row['storage']['saved_virtual_blocks']) == (9, 4)
        assert row['codec_after']['records'] == row['codec_before']['records']
    assert rows[0]['sector_hashes'] != rows[1]['sector_hashes']
    assert boot['initial'] == dict(cpu=0, device=0, remap=0, storage_sha256=ENGLISH,
        sectors=9, registry_blocks=4, full_container_matches_accepted=True,
        array_sha256=boot['initial']['array_sha256'])
    assert sha256((cold / 'native-storage-copy.json').read_bytes()).hexdigest() == ENGLISH
    assert sha256((directory / 'english.ppst').read_bytes()).hexdigest() == '36e27d2522ae689d349c1c91388766b55805ccbbf479f42914f5267ee0a3d339'


def test_one_fixed_source_cold_boot_renders_original_english_home_and_retains_pending_radio(evidence):
    m = cold_machine(evidence); ready = evidence[5]
    assert ready['ready'] is True and ready['rejection'] is None
    assert len(ready['proof']['guards']) == 17 and all(v is True for v in ready['proof']['guards'].values())
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (85254646, 146575302, 0x0801C642)
    assert struct.unpack('<2H', m.read(0x712C6, 4)) == (0x36E5, 0x36E5)
    assert m.display.frame_count == 8 and sha256(m.display.last_frame.raw).hexdigest() == RAW
    assert sha256(m.display.last_frame.rgb).hexdigest() == RGB
    assert (evidence[2] / 'native-frame.raw').read_bytes() == m.display.last_frame.raw
    assert Image.open(evidence[2] / 'native-frame.png').convert('RGB').tobytes() == m.display.last_frame.rgb
    assert m.native_key_event_count == 0 and not m.keypad.pressed and m.keypad.edge_count == 2
    assert m.read(0x42E38, 2) == bytes(2) and m._pending_contact_irq is False
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 164
    owner = m.dsp_runtime_request_epoch.snapshot()
    assert owner['pending_request_count'] == 1116 and owner['issued_test_words'] == 3333
    codec = m.security.nvram_codec.snapshot()
    assert (codec['registry_blocks'], codec['completed_decryptions'], codec['completed_encryptions']) == (4, 2, 2)


def test_english_cold_home_roundtrips_and_continues_256_native_steps(evidence, tmp_path):
    m = cold_machine(evidence)
    target = tmp_path / 'native-english-home.ppst'
    save_state(m, target)
    clone = load_state(OT208Machine(evidence[0], m.profile), target)
    assert compare(m, clone)['equal']
    for _ in range(256):
        assert m.run(1, quantum=1) == clone.run(1, quantum=1) == 'budget_exhausted'
    assert compare(m, clone)['equal']
