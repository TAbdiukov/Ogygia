"""Manufacturer coefficients remain distinct from original handset ROM data."""
from hashlib import sha256
import struct

import pytest

from ot715.percussion_parameters import manufacturer_parameters, source_metadata, modal_parameters


@pytest.mark.parametrize('preset,block_hash,initial,input_shift', [
    (10, '1e33739fe09bdaf122288a82bfe899dfb3bba584013f4da25ed79fb238408c00', 1008, -2),
    (11, '2cf4f2d316d73bdca2a5776d62ebe389b4d91cbdd545b1f6f444e934c74bdec1', 416, -1),
])
def test_original_blocks_keep_identity_and_two_distinct_stages(preset, block_hash, initial, input_shift):
    p = manufacturer_parameters(preset)
    assert len(p) == 108
    assert sha256(struct.pack('<108H', *p)).hexdigest() == block_hash
    assert p[0] & (1 << 14)  # Original two-coefficient-bank dispatch.
    assert (p[2] >> 6) & 63 == p[2] & 63 == 50
    assert (p[0] & 63) * 16 == 800
    assert (p[0] >> 2) & 0xff0 == initial
    first_scale, second_scale = p[1] & 15, p[2] >> 12
    feedback_shift = (7 - first_scale if first_scale < second_scale
                      else 7 + second_scale - 2 * first_scale)
    assert feedback_shift == 0
    assert 7 - max(first_scale, second_scale) == input_shift
    assert p[8:58] != p[58:108]
    metadata = source_metadata(preset)
    assert metadata['parameter_sha256'] == block_hash
    assert metadata['classification'] == 'manufacturer_converter_observation'
    assert metadata['renderer_classification'] == 'model_fit'
    assert metadata['firmware_parameter_address'] is None
    assert metadata['firmware_parameter_match'] is False


@pytest.mark.parametrize('preset', [-1, 0, 12, 17, 19, 128])
def test_other_presets_do_not_silently_receive_converter_coefficients(preset):
    assert manufacturer_parameters(preset) is None
    assert source_metadata(preset) is None


@pytest.mark.parametrize('preset,harmonics,ratios,size,block_hash', [
    (13, 1, 10, 32, 'cb1b9758a91899a2779c9a4a1fbd31216e93ea7f4e4a5d705d474ee2f1ec046e'),
    (15, 1, 11, 34, '182b5c3dcff3dc84f17a1b6a719dfe8e080364402d943baf3093f27a1ece37f9'),
    (16, 1, 5, 19, 'b3e03019e48099e86f0ad64d2e10e3557e6902173e29271fc999d5b536ac9422'),
])
def test_original_modal_blocks_use_variable_mode_counts(preset, harmonics, ratios, size, block_hash):
    p = manufacturer_parameters(preset)
    assert len(p) == size
    assert sha256(struct.pack(f'<{size}H', *p)).hexdigest() == block_hash
    assert p[4] >> 12 == harmonics and (p[4] >> 8) & 15 == ratios
    assert size == 5 + ratios + harmonics + ratios + (harmonics + ratios + 1) // 2
    metadata = source_metadata(preset)
    assert metadata['parameter_bytes'] == size * 2
    assert metadata['firmware_parameter_match'] is False


@pytest.mark.parametrize('preset,expected', [
    (13, (25326, -4284, 2142, -1134, 630, -2142, 126, -252, 126, -630, 5166)),
    (15, (17262, -1512, 126, -1764, 6930, -7434, 126, -252, 126, -252, 126, -1386)),
    (16, (-31500, -1260, 1260, -504, 1008, -1764)),
])
def test_modal_shift_and_signed_wrap_match_original_initializer(preset, expected):
    modes = modal_parameters(manufacturer_parameters(preset))
    # Original engine2: L_mult(signed shifted amplitude, plain velocity63)>>7.
    assert tuple((amplitude * 2 * 63) >> 7 for _, amplitude, _ in modes) == expected
    assert modes[0][0] == 1.
    if preset == 16:
        assert modes[0][1] == -32000  # 131<<8 wraps before multiplication.


def test_invalid_modal_parameters_do_not_read_past_or_guess_an_anchor():
    valid = manufacturer_parameters(16)
    invalid = [(), list(valid), valid[:-1], valid + (0,),
               valid[:2] + (valid[2] + 1,) + valid[3:],
               valid[:4] + (0,) + valid[5:],
               valid[:10] + (32768,) + valid[11:],
               valid[:5] + (True,) + valid[6:]]
    for parameters in invalid:
        with pytest.raises(ValueError, match='OT715 modal'):
            modal_parameters(parameters)


@pytest.mark.parametrize('preset', [True, 10., None, '10'])
def test_parameter_identity_is_not_coerced(preset):
    with pytest.raises(ValueError, match='integer'):
        manufacturer_parameters(preset)
