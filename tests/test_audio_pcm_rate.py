"""Rate-local PCM conversion retains exact signed samples and host sink behavior."""
import struct
import wave

import pytest

from phoneemu.audio import HostAudio
from w5200.audio import HostAudio as W5200Audio


def original_interpolation(values, input_rate, output_rate, gain):
    """Independent reference for the previously used linear resampling ABI."""
    result = []
    for index in range(max(1, round(len(values) * output_rate / input_rate))):
        position = index * input_rate / output_rate
        left = min(int(position), len(values) - 1)
        right = min(left + 1, len(values) - 1)
        fraction = position - left
        result.append(round((values[left] * (1 - fraction) + values[right] * fraction) * gain))
    return struct.pack('<' + 'h' * len(result), *result)


@pytest.mark.parametrize('rate', [8000, 22050, 96000])
@pytest.mark.parametrize('volume,level', [(1, 1), (0.5, 1), (0.25, 0.5), (0.7, 0.3), (1, 1/3)])
def test_equal_rate_gain_is_byte_exact_for_complete_signed16_range(tmp_path, monkeypatch, rate, volume, level):
    values = list(range(-32768, 32768))
    data = struct.pack('<65536h', *values)
    sink = HostAudio(dict(playback=False, sample_rate=rate, volume=volume),
                     lambda *args, **kwargs: None, tmp_path)
    emissions = []
    monkeypatch.setattr(sink, '_emit', lambda pcm, **fields: emissions.append((pcm, fields)) or True)
    try:
        assert sink.firmware_pcm_clip(data, rate, channel='native', level=level, transition_ms=24)
        assert emissions == [(original_interpolation(values, rate, rate, volume*level),
                               dict(source='firmware_pcm', channel='native', input_sample_rate=rate,
                                    level=level, transition_ms=24))]
    finally:
        sink.close()


@pytest.mark.parametrize('input_rate,output_rate', [(8000, 22050), (22050, 8000), (44100, 22050), (96000, 48000)])
def test_different_rate_interpolation_is_unchanged(tmp_path, monkeypatch, input_rate, output_rate):
    values = [-32768, -31001, -3, -1, 0, 1, 3, 31001, 32767] * 13
    data = struct.pack('<' + 'h' * len(values), *values)
    sink = HostAudio(dict(playback=False, sample_rate=output_rate, volume=0.7),
                     lambda *args, **kwargs: None, tmp_path)
    emissions = []
    monkeypatch.setattr(sink, '_emit', lambda pcm, **fields: emissions.append(pcm) or True)
    try:
        assert sink.firmware_pcm(data, input_rate, level=0.3)
        assert emissions == [original_interpolation(values, input_rate, output_rate, 0.7*0.3)]
    finally:
        sink.close()


@pytest.mark.parametrize('sink_type', [HostAudio, W5200Audio])
def test_equal_rate_little_endian_ties_history_and_capture(tmp_path, sink_type):
    sink = sink_type(dict(playback=False, volume=0.5, keyclick_fallback=False),
                     lambda *args, **kwargs: None, tmp_path)
    # Extreme signs and positive/negative half-integer ties detect changes in
    # signedness, endian interpretation or bankers' rounding.
    data = struct.pack('<8h', -32768, -3, -1, 0, 1, 3, 32767, 0x1234)
    expected = struct.pack('<8h', -16384, -2, 0, 0, 0, 2, 16384, 0x091A)
    try:
        assert sink.firmware_pcm(data, 22050, channel='native-gain')
        assert sink.frames_written == 8 and sink.counts == {'firmware_pcm': 1}
        assert sink.recent[-1]['source'] == 'firmware_pcm'
        assert sink.recent[-1]['channel'] == 'native-gain'
        assert sink.recent[-1]['frames'] == 8
        assert sink.recent[-1]['input_sample_rate'] == 22050
    finally:
        sink.close()
    with wave.open(str(sink.wav_path), 'rb') as capture:
        assert (capture.getframerate(), capture.getsampwidth(), capture.getnchannels()) == (22050, 2, 1)
        assert capture.readframes(8) == expected


@pytest.mark.parametrize('level', [-0.01, 1.01, float('nan'), float('inf')])
def test_equal_rate_validates_gain_before_emitting(tmp_path, monkeypatch, level):
    sink = HostAudio(dict(playback=False), lambda *args, **kwargs: None, tmp_path)
    monkeypatch.setattr(sink, '_emit', lambda *args, **kwargs: pytest.fail('Invalid gain emitted PCM'))
    try:
        with pytest.raises(ValueError, match='level'):
            sink.firmware_pcm(b'\xff\x7f', 22050, level=level)
        assert not sink.counts and sink.frames_written == 0
    finally:
        sink.close()
