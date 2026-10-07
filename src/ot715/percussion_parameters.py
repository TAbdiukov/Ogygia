"""Compact OT715 manufacturer preview parameters; no established ROM identity.

These original all-pole and modal parameter blocks come from the hash-guarded
Alcatel ExportSEQ.dll. The image's matching note map, engine dispatch, preset19
block and noise basis corroborate their device family. Presets10/11/13/15/16 were not
located in the handset ROM, so using them in the compact generator remains a
model approximation. Do not attach these words as SequenceInstrument ROM data.
No waveform or field-capture derivative is stored here.
"""
from __future__ import annotations

SOURCE_ID = 'alcatel-ot715-pc-suite-exportseq-2002'
SOURCE_SHA256 = '73eb9c16b914cbed85e2cbe62adc5c9bb7670ca5529ac3915c50b3929e27d7a4'
SOURCE_CLASSIFICATION = 'manufacturer_converter_observation'

_PRESET_10 = (
    0x4ff2, 0xfff7, 0x9cb2, 0x0042, 0x0089, 0x0d4f, 0x79e6, 0x5a9a, 0x2224,
    0x14db, 0x19f6, 0x4fca, 0x3538, 0x4e37, 0x3548, 0x5041, 0x47df, 0x313c,
    0x49a4, 0x5b1f, 0x163c, 0x37e7, 0x3e11, 0x38c4, 0x1aa7, 0x2ef2, 0x229c,
    0x2b43, 0x0a92, 0x2b71, 0x0c45, 0x1440, 0x08dd, 0x2217, 0xfee7, 0x172a,
    0xfb1f, 0x0f19, 0x08fa, 0x046a, 0x043f, 0x1578, 0xf108, 0x1209, 0xff96,
    0x0f56, 0xfb58, 0x09c8, 0xfd3c, 0x0749, 0x0ba5, 0xfb05, 0xff74, 0xfe51,
    0x0607, 0xffde, 0xfdc3, 0x01cc, 0x4788, 0x18f7, 0x112f, 0x3624, 0x23fc,
    0x4ad4, 0x3f7e, 0x35f9, 0x2fe3, 0x101f, 0x29c4, 0x41d9, 0xefbc, 0x0a4e,
    0x2ce9, 0x1da5, 0xf16c, 0x096b, 0xf22b, 0x0647, 0xfabd, 0x11e1, 0xfea4,
    0xf4f6, 0xd900, 0x0313, 0xef8b, 0xf545, 0xf07c, 0xffe4, 0xeb9c, 0xf2cd,
    0xef3d, 0xf515, 0xe507, 0xf531, 0xed54, 0xff07, 0xef63, 0xebd0, 0xe777,
    0xea31, 0xf140, 0xf876, 0xf190, 0xef97, 0xf5c7, 0xef8b, 0xee29, 0x0455,
)

_PRESET_11 = (
    0x46b2, 0xfff7, 0x8cb2, 0x0250, 0x0088, 0x0d4f, 0x7fff, 0x4b93, 0x1674,
    0x09b2, 0x23bf, 0x31a8, 0x1673, 0x3090, 0x10d9, 0x3e2b, 0x48a9, 0x3501,
    0x0e43, 0x3755, 0x1d38, 0x3b68, 0x0f82, 0x1e43, 0x0463, 0x18bf, 0x1ed5,
    0x28e6, 0xfcc2, 0x2fe8, 0x19a4, 0x0f37, 0xf3ee, 0x04ed, 0xfcef, 0x16dd,
    0x0ad8, 0xff17, 0x0cde, 0x1a28, 0xffda, 0xeeb6, 0x092b, 0x045a, 0x0264,
    0x04a8, 0xf59c, 0xfd1c, 0x0e64, 0xfa5f, 0xfaed, 0x00c3, 0x0457, 0xf82e,
    0x00e2, 0xfc4b, 0x04c7, 0xfec5, 0x3a5b, 0x27f0, 0x382a, 0x4389, 0x47fa,
    0x47fe, 0x1da9, 0x3def, 0x5f6a, 0x30f8, 0x194f, 0x1dea, 0x0efa, 0x1ff0,
    0x0563, 0xf0f5, 0xc738, 0xc320, 0xd834, 0xdbbd, 0xbb78, 0xe854, 0xd443,
    0xd990, 0xca9a, 0xb94b, 0xc376, 0xecb5, 0xdc61, 0xde01, 0xf3c6, 0xee35,
    0x009c, 0xe99d, 0x0068, 0x0d33, 0xfc9f, 0xf79c, 0xf90e, 0xfba4, 0xfa39,
    0x0618, 0xf361, 0x08a1, 0xffd1, 0xf764, 0x02a2, 0x02c7, 0xf918, 0xfda8,
)

_PRESET_13 = (
    0x05ef, 0x0001, 0x0381, 0x391d, 0x1a10, 0x06f8, 0x06b5, 0x0303, 0x01be,
    0x04d1, 0x0bd5, 0x153e, 0x1229, 0x1181, 0x0a7a, 0x7fc5, 0x7fc5, 0x7fc0,
    0x7fbf, 0x7fb6, 0x7fb5, 0x7fb5, 0x7fb2, 0x7fa7, 0x7f9b, 0x7f99, 0xc921,
    0x1108, 0x0510, 0x0101, 0x0104, 0x2900,
)

_PRESET_15 = (
    0x05ef, 0x0001, 0x0381, 0x531f, 0x1b10, 0x0966, 0x043e, 0x03e4, 0x0d13,
    0x0d0e, 0x0d42, 0x0aa1, 0x0c2e, 0x0aa8, 0x089f, 0x0882, 0x7fdd, 0x7fde,
    0x7fde, 0x7fdd, 0x7fdd, 0x7fdc, 0x7fcc, 0x7fc2, 0x7fbe, 0x7fbd, 0x7fbc,
    0x7f9a, 0x890b, 0x010d, 0x373a, 0x0101, 0x0101, 0x010a,
)

_PRESET_16 = (
    0x05ef, 0x0001, 0x0401, 0x5a10, 0x1510, 0x041b, 0x03e4, 0x08a5, 0x088b,
    0x0882, 0x7fcf, 0x7fcc, 0x7fc4, 0x7f97, 0x7f7d, 0x7f77, 0x8304, 0x0501,
    0x0406,
)

_PRESETS = {10: _PRESET_10, 11: _PRESET_11, 13: _PRESET_13,
            15: _PRESET_15, 16: _PRESET_16}
_ADDRESSES = {10: 0x1001df70, 11: 0x1001de98, 13: 0x1001dd80,
              15: 0x1001de10, 16: 0x1001de54}
_BLOCK_SHA256 = {
    16: 'b3e03019e48099e86f0ad64d2e10e3557e6902173e29271fc999d5b536ac9422',
    15: '182b5c3dcff3dc84f17a1b6a719dfe8e080364402d943baf3093f27a1ece37f9',
    13: 'cb1b9758a91899a2779c9a4a1fbd31216e93ea7f4e4a5d705d474ee2f1ec046e',
    10: '1e33739fe09bdaf122288a82bfe899dfb3bba584013f4da25ed79fb238408c00',
    11: '2cf4f2d316d73bdca2a5776d62ebe389b4d91cbdd545b1f6f444e934c74bdec1',
}


def manufacturer_parameters(preset_id: int) -> tuple[int, ...] | None:
    """Return original preview words only; an unknown preset stays unsupported."""
    if type(preset_id) is not int:
        raise ValueError('OT715 manufacturer preset identity must be an integer')
    return _PRESETS.get(preset_id)


def source_metadata(preset_id: int) -> dict | None:
    """Keep original observation separate from approximate handset application."""
    parameters = manufacturer_parameters(preset_id)
    if parameters is None:
        return None
    return dict(source_id=SOURCE_ID, source_sha256=SOURCE_SHA256,
                classification=SOURCE_CLASSIFICATION,
                converter_address=_ADDRESSES[preset_id],
                parameter_sha256=_BLOCK_SHA256[preset_id], parameter_bytes=len(parameters)*2,
                firmware_parameter_address=None, firmware_parameter_match=False,
                renderer_classification='model_fit',
                scope=('original converter all-pole parameters; handset application approximate'
                       if preset_id in (10, 11) else
                       'original converter modal parameters; handset application approximate'))


def modal_parameters(parameters: tuple[int, ...]) -> tuple[tuple[float, int, int], ...]:
    """Decode the original single-anchor engine2 modal parameter layout.

    The original initializer uses integer harmonic nibbles, Q10 ratios and Q15
    losses. Packed amplitude bytes alternate b and -1-b; a subsequent signed
    sixteen-bit left shift can wrap before velocity multiplication. The compact
    renderer chooses its own overall gain and approximates oscillator arithmetic.
    """
    if (not isinstance(parameters, tuple) or len(parameters) < 5
            or any(type(v) is not int or not 0 <= v <= 65535 for v in parameters)
            or parameters[2] & 127 != 1):
        raise ValueError('OT715 modal parameters require one original bounded anchor')
    p = parameters
    harmonic_count, ratio_count = p[4] >> 12, (p[4] >> 8) & 15
    count = harmonic_count + ratio_count
    shift = p[2] >> 7
    packed_words = (max(0, harmonic_count - 2) + 3) // 4
    ratio_start = 5 + packed_words
    loss_start = ratio_start + ratio_count
    amplitude_start = loss_start + count
    if (not 0 < count <= 32 or not 0 <= shift <= 8
            or len(p) != amplitude_start + (count + 1) // 2):
        raise ValueError('OT715 modal parameter extent or shift differs')
    harmonics = [(p[4] >> 4) & 15, p[4] & 15]
    for word in p[5:ratio_start]:
        harmonics.extend((word >> bit) & 15 for bit in (12, 8, 4, 0))
    ratios = tuple(float(v) for v in harmonics[:harmonic_count]) + tuple(
        v / 1024 for v in p[ratio_start:loss_start])
    losses = p[loss_start:amplitude_start]
    packed = tuple(byte for word in p[amplitude_start:] for byte in (word >> 8, word & 255))
    amplitudes = []
    for index, byte in enumerate(packed[:count]):
        signed_byte = byte if index % 2 == 0 else -1 - byte
        shifted = (signed_byte << shift) & 65535
        amplitudes.append(shifted if shifted < 32768 else shifted - 65536)
    if (any(not 0 < ratio <= 16 for ratio in ratios)
            or any(not 0 < loss < 32768 for loss in losses)):
        raise ValueError('OT715 modal ratios or losses exceed supported bounds')
    return tuple(zip(ratios, amplitudes, losses))
