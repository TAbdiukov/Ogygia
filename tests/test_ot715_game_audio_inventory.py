"""Game references, actual VOX extents and strict offline evidence boundaries."""
import hashlib
import importlib.util
import os
from pathlib import Path
import struct
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'inspect_ot715_game_audio.py'
spec = importlib.util.spec_from_file_location('ot715_game_audio_inventory', SCRIPT)
tool = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(SCRIPT.parent))
try:
    spec.loader.exec_module(tool)
finally:
    sys.path.pop(0)


@pytest.fixture(scope='module')
def original():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == tool.SUPPORTED_SHA256
    return raw


@pytest.mark.parametrize('displacement', [-0x400000, -0x1234, 0, 0x1234, 0x3FFFFE])
def test_armv4t_bl_sign_extension_preserves_actual_target(displacement):
    raw = struct.pack('<HH', 0xF000 | ((displacement >> 12) & 0x7FF),
                      0xF800 | ((displacement >> 1) & 0x7FF))
    assert tool.thumb_bl_target(raw, tool.IMAGE_BASE) == tool.IMAGE_BASE + 4 + displacement


def test_unknown_image_and_non_bl_reference_are_explicit_errors():
    with pytest.raises(ValueError, match='SHA256'):
        tool.inventory(b'not a firmware image')
    with pytest.raises(ValueError, match='ARMv4T BL'):
        tool.thumb_bl_target(bytes(4), tool.IMAGE_BASE)
    with pytest.raises(ValueError, match='outside image'):
        tool.read(bytes(4), tool.IMAGE_BASE + 2, 4)


def test_external_games_inventory_is_complete_and_not_the_seq_ringtone_catalogue(original):
    result = tool.inventory(original)
    assert result['game_bank']['linked_record'] == 0x03B3AE08
    assert result['game_bank']['address'] == 0x03B3AE0C
    assert result['catalogue_address'] == 0x03B3F9B8
    assert result['resource_count'] == 18 and result['format_counts'] == {'VOX': 18}
    assert result['total_frames'] == 678 and result['computed_slot_calls'] == []
    assert [row['resource_id'] for row in result['resources']] == list(range(0xA600, 0xA612))
    assert [row['vox']['frame_count'] for row in result['resources']] == [
        4, 94, 31, 48, 53, 14, 35, 26, 48, 79, 52, 9, 9, 39, 57, 52, 13, 15]
    assert all(row['bytes'] == 4 + 18 * row['vox']['frame_count'] for row in result['resources'])
    assert all(row['sequence'] is None and row['instruments'] is None for row in result['resources'])
    assert all(row['vox']['sample_rate'] is None and row['vox']['duration_us'] is None
               and row['vox']['codec'].startswith('UNKNOWN') for row in result['resources'])
    assert all(not row['current_emulator']['decoded_audio'] and not row['current_emulator']['renderer']
               for row in result['resources'])


def test_original_loader_slot_order_and_two_game_callers_link_to_actual_payloads(original):
    result = tool.inventory(original)
    by_name = {row['filename']: row for row in result['resources']}
    shot = by_name['shoot_1.vox']
    assert shot['loader']['slot'] == 7 and shot['resource_id'] == 0xA60E
    assert shot['encoded_source_id'] == 0x90A6A60E
    assert (shot['address'], shot['raw_offset'], shot['bytes']) == (0x03B3D47A, 0x13D47A, 1030)
    assert shot['loader']['loader_call'] == 0x03EEDE26
    assert any(row['pc'] == 0x03EE52A2 and row['code_domain'] == 'Killer Expo implementation'
               for row in shot['callers'])
    turn = by_name['turn_1.vox']
    assert turn['loader']['slot'] == 1 and turn['resource_id'] == 0xA611
    assert turn['callers'][0]['pc'] == 0x03EEEC3C
    assert turn['callers'][0]['code_domain'] == 'Run Run Run implementation'
    assert sum(len(row['callers']) for row in result['resources']) == 68
    assert {row['loader']['slot'] for row in result['resources'] if not row['callers']} == {12, 13, 15, 16, 17}


@pytest.mark.parametrize('damage,reason', [
    ('bank-count', 'count'), ('bank-offset', 'overlap'), ('sentinel', 'sentinel'),
    ('catalogue-count', 'counts disagree'), ('resource-id', 'resource ID'),
    ('size', 'payload length'), ('loader', 'loader reference'),
    ('filename', 'loader reference'), ('slot', 'sound slots'), ('frame', '0990'),
    ('flags', 'flags'),
])
def test_changed_references_or_framing_never_become_playable_metadata(original, damage, reason):
    data = bytearray(original)
    if damage == 'bank-count':
        struct.pack_into('<H', data, 0x13AE10, 0)
    elif damage == 'bank-offset':
        data[0x13AE14:0x13AE16] = data[0x13AE12:0x13AE14]
    elif damage == 'sentinel':
        data[0x13AE36] -= 2
    elif damage == 'catalogue-count':
        data[0x13F9B4] -= 1
    elif damage == 'resource-id':
        data[0x13F9C0] += 1
    elif damage == 'size':
        data[0x13F9B8] += 1
    elif damage == 'loader':
        data[0x4EDDFB] = 0
    elif damage == 'filename':
        data[0x13F9C2] = ord('X')
    elif damage == 'slot':
        data[0x4E52A0] = 255
    elif damage == 'frame':
        data[0x13AE3C] = 0x91
    elif damage == 'flags':
        data[0x13AE4D] = 0x42
    with pytest.raises(ValueError, match=reason):
        tool.inventory(bytes(data), verify_image=False)


def test_private_extraction_preserves_resource_identity_and_never_overwrites(original, tmp_path):
    firmware = tmp_path / 'external.dat'
    firmware.write_bytes(original)
    output, extracted = tmp_path / 'metadata.json', tmp_path / 'private'
    args = [str(firmware), '--output', str(output), '--extract-dir', str(extracted)]
    assert tool.main(args) == 0
    files = list(extracted.glob('*.vox'))
    assert len(files) == 18
    shot = extracted / 'shoot_1.vox'
    assert shot.read_bytes() == original[0x13D47A:0x13D47A + 1030]
    before = shot.read_bytes()
    with pytest.raises(FileExistsError):
        tool.main(args)
    assert shot.read_bytes() == before and firmware.read_bytes() == original
