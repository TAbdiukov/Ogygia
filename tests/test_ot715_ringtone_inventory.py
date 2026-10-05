"""Stored ringtone evidence, decoder boundaries and the original SEQ parser."""
import hashlib
import importlib.util
import os
from pathlib import Path
import struct

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'inspect_ot715_ringtones.py'
spec = importlib.util.spec_from_file_location('ot715_ringtone_inventory', SCRIPT)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def words(*values):
    return struct.pack(f'<{len(values)}H', *values)


def resource(payload, *, section_type=1, scalar=5208):
    header = bytearray(24)
    header[:5] = b'.SEQ\1'
    header[18:21] = scalar.to_bytes(3, 'little')
    header[22] = 1
    section = bytearray(8)
    section[0] = 0x9E
    section[2] = section_type
    section[3:6] = ((len(payload) + 8) // 2).to_bytes(3, 'little')
    return bytes(header + section) + payload


@pytest.fixture(scope='module')
def original():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == tool.SUPPORTED_SHA256
    return raw


def test_structural_inventory_retains_unknown_channel_instrument_without_defaults():
    data = words(0x003B, (50 << 9) | 4, (92 << 9) | 2, (36 << 6) | 55,
                 (72 << 5) | 0x16, 0x01FE)
    result = tool.inspect_sequence(resource(data))
    section = result['sections'][0]
    assert not section['playback_decode']['supported']
    assert 'instrument' in section['playback_decode']['reason']
    assert section['structure']['notes'] == [dict(word_index=2, channel=0, pitch=92,
        program=None, volume=50, velocity=55, start_tick=0, duration_operand=36,
        relative_time_base=1, duration_ticks=36)]
    assert section['structure']['notes_with_unknown_channel_state'] == 1
    assert section['structure']['nominal_duration_ticks'] == 72


def test_native_scanner_extra_word_does_not_terminate_inside_opcode17_parameter():
    structure = tool.inspect_commands(words(0x17, 0x01FE, (3 << 5) | 0x16, 0x01FE))
    assert structure['ended'] and structure['consumed_words'] == 4
    assert structure['wait_ticks'] == 3
    assert structure['unsupported_opcodes'] == [0x17]
    assert structure['commands'][0]['parameter'] == 0x01FE


@pytest.mark.parametrize('data,reason', [
    (b'.SEQ', 'header'),
    (resource(words(0x01FE))[:30], 'header'),
    (resource(words(0x01FE))[:-1], 'length'),
    (resource(words(0x01FE), scalar=0), 'positive'),
    (resource(words(2)), 'Truncated'),
])
def test_malformed_resources_never_extend_beyond_catalogue(data, reason):
    with pytest.raises(ValueError, match=reason):
        tool.inspect_sequence(data)


def test_non_musical_section_is_not_assigned_sequence_semantics():
    section = tool.inspect_sequence(resource(words(0xFFFF), section_type=2))['sections'][0]
    assert section['type'] == 2 and 'structure' not in section


def test_absolute_catalogue_requires_supported_firmware_hash():
    with pytest.raises(ValueError, match='SHA256'):
        tool.inventory(b'not a firmware image')


def test_vox_frame_boundaries_do_not_split_incidental_marker_inside_opaque_payload():
    frames = []
    for index in range(12):
        body = b'\x90\x09' + bytes(12)  # Synthetic opaque bytes, not encoded audio.
        flag = 0x4200 if index == 11 else 0x0200
        frames.append(b'\x90\x09' + body + flag.to_bytes(2, 'little'))
    result = tool.inspect_vox(b'.VOX' + b''.join(frames))
    assert result['frame_count'] == 12 and result['opaque_bytes_per_frame'] == 14
    assert result['flags_counts'] == {0x0200: 11, 0x4200: 1}
    assert result['sample_rate'] is None and result['duration_us'] is None
    assert result['codec'].startswith('UNKNOWN')


@pytest.mark.parametrize('data,reason', [
    (b'.VOX', 'frames'),
    (b'.VOX' + b'\x90\x09' + bytes(14) + b'\x00\x02\0', 'frames'),
    (b'.VOX' + b'\x91\x09' + bytes(14) + b'\x00\x02', '0990'),
    (b'.VOX' + b'\x90\x09' + bytes(14) + b'\x00\x42', 'flags'),
])
def test_unknown_vox_framing_or_flags_remain_explicit(data, reason):
    with pytest.raises(ValueError, match=reason):
        tool.inspect_vox(data)


def test_external_catalogue_follows_offsets_and_distinguishes_all_three_formats(original):
    result = tool.inventory(original)
    assert result['resource_count'] == 46 and result['bank_count'] == 48
    assert result['format_counts'] == dict(SEQ=24, IAL=10, VOX=12)
    assert len(result['leading_reference_lists'][0]['references']) == 10
    assert len(result['leading_reference_lists'][1]['references']) == 6
    assert [r['resource_id'] for r in result['resources']] == list(range(0xA302, 0xA330))
    assert result['resources'][0]['catalogue_filename'] == 'Chimeshigh.SEQ.'
    assert result['resources'][-1]['bytes'] == 1264
    assert result['resources'][-1]['bank_padding_bytes'] == 2
    sections = [r['sequence']['sections'][0] for r in result['resources'] if r['format'] == 'SEQ']
    assert sum(section['playback_decode']['supported'] for section in sections) == 16
    assert all(section['structure']['ended'] for section in sections)
    assert all(not section['structure']['unsupported_opcodes'] for section in sections)
    assert all(not section['structure']['trailing_words'] for section in sections)
    assert {command['argument'] for section in sections
            for command in section['structure']['commands'] if command['opcode'] == 0x1B} == {1, 2, 5, 23, 320}
    assert all(note['duration_ticks'] == note['duration_operand'] * note['relative_time_base']
               for section in sections for note in section['structure']['notes'])
    assert sum(r['data_decode']['supported'] for r in result['resources'] if r['format'] == 'IAL') == 10
    vox = [r['vox'] for r in result['resources'] if r['format'] == 'VOX']
    assert [v['frame_count'] for v in vox] == [222, 161, 63, 378, 173, 42, 245, 415, 186, 64, 310, 70]
    assert all(v['sample_rate'] is None for v in vox)


def test_original_program8_only_tracks_are_explicit_and_have_no_header_loop_descriptors(original):
    resources = tool.inventory(original)['resources']
    eligible = []
    for row in resources:
        if row['format'] != 'SEQ':
            continue
        section = row['sequence']['sections'][0]
        if (section['playback_decode']['supported'] and
                {note['program'] for note in section['structure']['notes']} == {8}):
            eligible.append(row['filename'])
            assert row['sequence']['header_loop_descriptors_hex'] == '00' * 8
    assert eligible == ['Notify.SEQ', 'Drum.SEQ', 'Circus.SEQ']


@pytest.mark.parametrize('field,reason', [
    ('offset', 'overlap'), ('count', 'counts disagree'), ('size', 'extent'),
    ('id', 'duplicate'), ('filename', 'basename'), ('padding', 'padding'),
])
def test_invalid_catalogue_links_fail_without_signature_scanning(original, field, reason):
    data = bytearray(original)
    if field == 'offset':
        data[0xFB650:0xFB654] = data[0xFB64C:0xFB650]
    elif field == 'count':
        data[0x13DE4C] -= 1
    elif field == 'size':
        data[0x13DE50:0x13DE54] = (0x100000).to_bytes(4, 'little')
    elif field == 'id':
        data[0x13DE90:0x13DE92] = data[0x13DE58:0x13DE5A]
    elif field == 'filename':
        data[0x13DE5A:0x13DE61] = b'../bad.'
    else:
        data[0x107C32] = 1
    with pytest.raises(ValueError, match=reason):
        tool.inventory(bytes(data), verify_image=False)


def test_external_two_long_sequences_separate_complete_decode_from_unknown_state(original):
    result = tool.inventory(original)
    by_name = {r['filename']: r for r in result['resources']}
    circus = by_name['Circus.SEQ']['sequence']
    section = circus['sections'][0]
    assert circus['raw_tick_scalar'] == 2604 and section['payload_bytes'] == 708
    assert section['playback_decode'] == dict(supported=True, nominal_multiplier=1,
        duration_us=9124416, polyphony=8, note_count=139)
    assert {(i['channel'], i['program']) for i in section['structure']['instruments']} == {
        (0, 8), (1, 8), (2, 8)}
    assert [(n['channel'], n['pitch'], n['start_tick'], n['duration_ticks'])
            for n in section['structure']['notes'][:3]] == [
                (0, 60, 0, 94), (0, 72, 0, 94), (1, 48, 0, 94)]
    zouk = by_name['Zouk.SEQ']['sequence']
    section = zouk['sections'][0]
    assert zouk['raw_tick_scalar'] == 2604 and section['payload_bytes'] == 998
    assert not section['playback_decode']['supported']
    structure = section['structure']
    assert len(structure['notes']) == 209 and structure['nominal_duration_ticks'] == 5628
    assert structure['notes_with_unknown_channel_state'] == 97
    assert {(i['channel'], i['program']) for i in structure['instruments']} == {(1, 32), (2, 8)}
    assert {n['channel'] for n in structure['notes'] if n['program'] is None} == {9}


@pytest.mark.parametrize('address,length,scalar', [
    (0x03AFB880, 100, 5208), (0x03AFC032, 708, 2604), (0x03AFC7DE, 998, 2604),
])
@pytest.mark.parametrize('multiplier', [1, 2])
def test_original_native_parser_selects_same_payload_and_applies_runtime_multiplier(
        original, address, length, scalar, multiplier):
    """Execute original header parser and copied memcpy; no patched instructions.

    Source-kind zero is an actual parser branch for RAM/memory-backed resources.
    This isolates format handling; native source-kind-one filesystem/menu route
    is validated separately by runtime traces, not claimed by this component.
    """
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn.arm_const import (UC_CPU_ARM_TI925T, UC_ARM_REG_SP, UC_ARM_REG_LR,
                                   UC_ARM_REG_R0, UC_ARM_REG_PC)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_TI925T)
    cpu.mem_map(0, 0x60000)
    cpu.mem_write(0, original[0x507188:0x567188])  # Native copied helper code.
    cpu.mem_map(0x03000000, 0x200000)
    cpu.mem_map(0x00100000, 0x2000)
    cpu.mem_map(0x03A00000, 0x250000)
    cpu.mem_write(0x03A00000, original[:0x250000])
    cpu.mem_write(0x0307EBDC, struct.pack('<I', address))  # Original source pointer.
    cpu.mem_write(0x0307EBE1, b'\1')  # Native format ID1: SEQ; source-kind0 stays zero.
    cpu.mem_write(0x0307EBE6, bytes((multiplier,)))
    cpu.reg_write(UC_ARM_REG_SP, 0x00101000)
    cpu.reg_write(UC_ARM_REG_LR, 0x00100001)
    pcs = []
    cpu.hook_add(UC_HOOK_CODE, lambda uc, pc, *_: pcs.append(pc))
    cpu.emu_start(0x03C03F71, 0x00100000, count=10000)
    assert cpu.reg_read(UC_ARM_REG_PC) == 0x00100000
    assert cpu.reg_read(UC_ARM_REG_R0) == 0
    assert 0x03C04096 in pcs and 0x03C0415C in pcs
    assert int.from_bytes(cpu.mem_read(0x0307EBBC, 4), 'little') == address + 32
    assert int.from_bytes(cpu.mem_read(0x0307EBC8, 4), 'little') == length
    assert int.from_bytes(cpu.mem_read(0x0307EBD0, 4), 'little') == scalar * multiplier
    assert bytes(cpu.mem_read(address + 32, length)) == tool._read(original, address + 32, length)


def test_cli_metadata_does_not_mutate_firmware_or_overwrite_resource_capture(original, tmp_path):
    firmware = tmp_path / 'external.dat'
    firmware.write_bytes(original)
    output = tmp_path / 'metadata.json'
    extracted = tmp_path / 'private-resources'
    assert tool.main([str(firmware), '--output', str(output), '--extract-dir', str(extracted)]) == 0
    assert len(list(extracted.iterdir())) == 46
    assert hashlib.sha256(firmware.read_bytes()).hexdigest() == tool.SUPPORTED_SHA256
    with pytest.raises(FileExistsError):
        tool.main([str(firmware), '--output', str(output), '--extract-dir', str(extracted)])
    with pytest.raises(SystemExit):
        tool.main([str(firmware), '--output', str(firmware)])
    assert hashlib.sha256(firmware.read_bytes()).hexdigest() == tool.SUPPORTED_SHA256
