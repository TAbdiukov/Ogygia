"""Opt-in host edge smoothing preserves sample extent, gain and saved phase."""
from array import array
import struct
import sys

import pytest

from phoneemu.audio.codecs import fade_pcm_edges


def samples(pcm):
    values = array('h')
    values.frombytes(pcm)
    if sys.byteorder != 'little':
        values.byteswap()
    return values


@pytest.mark.parametrize('rate', [8000, 22050, 48000, 96000])
def test_edges_reach_silence_without_changing_held_audio_or_duration(rate):
    values = [12000 if n % 5 else -17000 for n in range(rate // 5)]
    original = struct.pack('<' + 'h' * len(values), *values)
    result = samples(fade_pcm_edges(original, rate))
    assert len(result) == len(values)
    assert result[0] == result[-1] == 0
    assert list(result[rate // 100:-rate // 100]) == values[rate // 100:-rate // 100]
    assert all(abs(after) <= abs(before) for before, after in zip(values, result))
    assert any(result)


@pytest.mark.parametrize('count', [0, 1, 2, 3, 7, 24, 47])
def test_empty_and_overlapping_short_edges_remain_bounded(count):
    original = struct.pack('<' + 'h' * count, *([32767] * count))
    result = samples(fade_pcm_edges(bytearray(original), 8000))
    assert len(result) == count and all(0 <= value <= 32767 for value in result)
    if count:
        assert result[0] == result[-1] == 0
    if count > 2:
        assert result[count // 2] > 0
        assert list(result) == list(reversed(result))


@pytest.mark.parametrize('offset', [0, 1, 7, 65, 66, 300, 934, 990, 999, 1000])
def test_saved_suffix_uses_original_edges_without_restarting_attack(offset):
    original = struct.pack('<1000h', *range(-500, 500))
    full = fade_pcm_edges(original, 22050)
    tail = fade_pcm_edges(original[2 * offset:], 22050,
                          start_frame=offset, total_frames=1000)
    assert tail == full[2 * offset:]


def test_middle_chunk_is_unmodified_and_opposite_polarity_clips_join_at_zero():
    original = struct.pack('<1000h', *([32767] * 1000))
    assert fade_pcm_edges(original[200:800], 22050, start_frame=100, total_frames=1000) == original[200:800]
    positive = samples(fade_pcm_edges(original, 22050))
    negative = samples(fade_pcm_edges(struct.pack('<1000h', *([-32768] * 1000)), 22050))
    assert positive[-1] == negative[0] == 0


@pytest.mark.parametrize('pcm,rate,options', [
    (b'\0', 22050, {}), ('not PCM', 22050, {}),
    (b'\0\0', True, {}), (b'\0\0', 7999, {}), (b'\0\0', 96001, {}),
    (b'\0\0', 22050, {'start_frame': -1}),
    (b'\0\0', 22050, {'start_frame': True}),
    (b'\0\0', 22050, {'total_frames': 0}),
    (b'\0\0', 22050, {'total_frames': True}),
    (b'\0\0', 8000, {'total_frames': 480001}),
    (b'\0\0', 22050, {'start_frame': 5, 'total_frames': 5}),
])
def test_invalid_width_rate_or_original_extent_is_explicit(pcm, rate, options):
    with pytest.raises(ValueError):
        fade_pcm_edges(pcm, rate, **options)
