"""Offline DSP evidence boundaries, reference data and original-image metadata."""
import importlib.util
import os
from pathlib import Path
import struct

import pytest


spec = importlib.util.spec_from_file_location('ot715_dsp_dependencies_tool',
    Path(__file__).resolve().parents[1] / 'scripts/inspect_ot715_dsp_dependencies.py')
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def test_reference_initializer_nested_signed_and_comment_fields():
    arrays = tool.reference_arrays('ShortwordRom named[2][2] = {{-7, 0x20}, /*99*/ {2,+4}};')
    assert arrays == [dict(name='named', width=2, values=[-7, 32, 2, 4])]


def test_literal_octal_and_hex_are_read_as_c_data_without_evaluation():
    arrays = tool.reference_arrays('ShortwordRom named[3] = {017, -010, +0xF};')
    assert arrays[0]['values'] == [15, -8, 15]


@pytest.mark.parametrize('text', [
    'ShortwordRom named[1] = {1<<4};',
    'ShortwordRom named[1] = {1+2};',
    'ShortwordRom named[1] = {1-2};',
    'ShortwordRom named[1] = {08};',
    'ShortwordRom named[1] = {other};',
    'ShortwordRom named[1] = {32768};',
    'ShortwordRom named[1] = {1',
    'void function(void) {}',
])
def test_reference_expressions_and_invalid_data_are_rejected(text):
    with pytest.raises(ValueError):
        tool.reference_arrays(text)


def test_reference_search_checks_multiple_windows_endian_and_extended_words():
    values = list(range(-16, 16))
    raw = b'noise' + struct.pack('>16h', *values[:16]) + b'x' + struct.pack('<16i', *values[16:])
    report = tool.reference_table_search(raw, [dict(name='candidate', width=2, values=values)])
    matches = report['tables'][0]['matches']
    assert any(m['raw_offset'] == 5 and m['transform'] == 'big' and m['reference_value_index'] == 0 for m in matches)
    assert any(m['raw_offset'] == 38 and m['transform'] == 'sign_extended_le32' and m['reference_value_index'] == 16 for m in matches)
    assert report['matching_tables'] == 1
    assert report['searched_anchors'] == 8


def test_constant_reference_runs_do_not_claim_codec_evidence():
    report = tool.reference_table_search(bytes(1024), [dict(name='zeros', width=2, values=[0] * 64)])
    assert report['searched_anchors'] == report['matching_tables'] == 0


def test_layout_comparison_reports_patterns_without_identifying_isa():
    report = tool.direct_layout_probe(struct.pack('<4H', 0x4580, 0x458F, 0x4540, 0xFF00))
    assert report['aligned_le16_oak_ret_mask_matches'] == 2
    assert report['identified_isa'] is None
    assert report['confidence'].startswith('WORKING HYPOTHESIS')
    le32 = next(row for row in report['layouts'] if row['width'] == 4 and row['alignment'] == 0)
    assert le32['words'] == le32['nonzero_high_byte_words'] == 2


def test_symbolic_reference_initializers_remain_explicit_unknowns_in_report():
    arrays = tool.reference_arrays('ShortwordRom sizes[1] = {1 << OTHER};', allow_symbolic=True)
    report = tool.reference_table_search(bytes(1024), arrays)
    assert report['searched_anchors'] == report['matching_tables'] == 0
    assert report['tables'][0]['values'] is None
    assert 'never evaluated' in report['tables'][0]['unresolved']


def test_patch_pointer_count_preserves_opaque_commands_and_terminal():
    raw = bytearray(128)
    struct.pack_into('<III', raw, 0, 0x1020, 0x1040, 0)
    struct.pack_into('<4H', raw, 0x20, 0x0437, 1, 0x1234, 9)
    struct.pack_into('<3H', raw, 0x40, 0x032A, 0xFFFF, 2)
    report = tool.optional_patch_packets(bytes(raw), table=0x1000, image_base=0x1000)
    assert report['pointer_count'] == 2
    assert report['halfwords'] == 7
    assert report['opcode_counts'] == {0x2A: 1, 0x37: 1}
    assert report['packets'][0]['inner_count_matches_payload']
    assert 'inner_count' not in report['packets'][1]


def test_u32_block_shape_remains_opaque_and_not_generalized_to_every_2a_packet():
    raw = bytearray(128)
    struct.pack_into('<III', raw, 0, 0x1020, 0x1040, 0)
    struct.pack_into('<7H', raw, 0x20, 0x072A, 1, 0, 0, 0xC010, 0, 0xFFC0)
    struct.pack_into('<5H', raw, 0x40, 0x052A, 0x8002, 1, 0x41, 0x68FE)
    rows = tool.optional_patch_packets(bytes(raw), table=0x1000, image_base=0x1000)['packets']
    assert rows[0]['matches_counted_u32_block_shape'] is True
    assert rows[1]['matches_counted_u32_block_shape'] is False
    assert all('Opaque' in row['interpretation'] for row in rows)


@pytest.mark.parametrize('header', [0x0037, 0x8037])
def test_patch_invalid_original_high_byte_count_is_rejected(header):
    raw = bytearray(128)
    struct.pack_into('<I', raw, 0, 0x1020)
    struct.pack_into('<H', raw, 0x20, header)
    with pytest.raises(ValueError, match='count bound'):
        tool.optional_patch_packets(bytes(raw), table=0x1000, image_base=0x1000)


def test_original_dependency_inventory_has_distinct_resource_and_patch_banks():
    path = os.environ.get('OT715_FIRMWARE')
    if not path:
        pytest.skip('Set OT715_FIRMWARE to the external original image')
    raw = Path(path).read_bytes()
    report = tool.inspect(raw)
    assert report['registered_resource_region']['start'] == 0x03FEA000
    assert report['registered_resource_region']['end'] == 0x03FF8FB8
    bank = report['optional_patch_bank']
    assert bank['pointer_count'] == 69
    assert bank['halfwords'] == 2044
    assert bank['opcode_counts'] == {0x2A: 41, 0x37: 28}
    assert all(row.get('inner_count_matches_payload', True) for row in bank['packets'])
    assert bank['labels']['ascii'] == 'BG566031'
    assert bank['labels']['secondary_ascii'] == 'g566e_31'
    assert sum(row.get('matches_counted_u32_block_shape', False) for row in bank['packets']) == 3
    assert report['direct_layout_probe']['identified_isa'] is None
    assert report['numeric_pitch_table']['equal_tempered_q16_khz']
    assert report['native']['framed_mailbox_producer']['start'] == 0x03CD8A86


def test_wrong_image_cannot_claim_original_addresses():
    with pytest.raises(ValueError, match='SHA256'):
        tool.inspect(bytes(1024))
