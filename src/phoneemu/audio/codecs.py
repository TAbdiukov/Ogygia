"""Bounded PCM synthesis and Yamaha ADPCM/SMAF wave codecs.

These pure codecs know no handset, firmware addresses, CPU or MMIO protocol.
"""
from array import array
import io
import math
import sys
import wave

PCM_EDGE_FADE_SECONDS = 0.003  # Host de-clicking, not an emulated device delay.


def fade_pcm_edges(pcm, sample_rate, *, start_frame=0, total_frames=None):
    """Taper signed16 LE clip edges without adding or removing any samples.

    The short raised-cosine window suppresses a digital cut to/from silence.
    Absolute frame positions allow a restored note to retain the exact window
    and oscillator phase of the original clip. Only the edge samples change;
    no normalization, guest deadline, analogue-filter claim or device response
    is implied. Callers explicitly select this host presentation policy.
    """
    if not isinstance(pcm, (bytes, bytearray)) or len(pcm) % 2:
        raise ValueError('PCM edge fading requires complete signed16 LE samples')
    if type(sample_rate) is not int or not 8000 <= sample_rate <= 96000:
        raise ValueError('PCM edge fading requires a bounded sample rate')
    count = len(pcm) // 2
    if type(start_frame) is not int or start_frame < 0:
        raise ValueError('PCM edge fading requires a nonnegative frame offset')
    if total_frames is None:
        total_frames = start_frame + count
    if (type(total_frames) is not int or not 0 <= total_frames <= sample_rate * 60
            or start_frame + count > total_frames):
        raise ValueError('PCM edge fading requires a bounded original clip extent')
    fade = max(1, min(round(sample_rate * PCM_EDGE_FADE_SECONDS), total_frames // 2))
    left = max(0, fade - start_frame)
    right = max(0, start_frame + count - (total_frames - 1 - fade))
    if not count or not left and not right:
        return bytes(pcm)
    values = array('h')
    values.frombytes(pcm)
    if sys.byteorder != 'little':
        values.byteswap()
    # Visit only the short edges, even for long decoded scores. The ranges can
    # overlap for tiny clips; a sample must be windowed only once.
    indices = set(range(min(count, left))) | set(range(max(0, count - right), count))
    for index in indices:
        position = start_frame + index
        edge = min(1.0, position / fade, (total_frames - 1 - position) / fade)
        gain = 0.5 - 0.5 * math.cos(math.pi * edge)
        values[index] = round(values[index] * gain)
    return _pcm_bytes(values)

def _pcm_bytes(samples):
    values = array('h', samples)
    if sys.byteorder != 'little':
        values.byteswap()
    return values.tobytes()


def synthesize_tone(frequencies, duration_ms, sample_rate=22050, volume=0.25):
    """Generate bounded mono signed-16-bit little-endian PCM with a 3ms fade."""
    frequencies = tuple(float(value) for value in frequencies)
    if not isinstance(sample_rate, int) or not 8000 <= sample_rate <= 96000:
        raise ValueError('Audio sample_rate must be an integer from 8000 through 96000')
    if not 1 <= len(frequencies) <= 8 or any(not math.isfinite(f) or not 0 < f < sample_rate / 2 for f in frequencies):
        raise ValueError('Use one through eight finite frequencies below Nyquist')
    if not math.isfinite(duration_ms) or not 0 < duration_ms <= 5000:
        raise ValueError('Tone duration must be positive and at most 5000 milliseconds')
    if not math.isfinite(volume) or not 0 <= volume <= 1:
        raise ValueError('Audio volume must be between zero and one')
    count = max(1, round(sample_rate * duration_ms / 1000))
    fade = max(1, min(round(sample_rate * PCM_EDGE_FADE_SECONDS), count // 2))
    amplitude = 32767 * volume / len(frequencies)
    values = []
    for index in range(count):
        envelope = min(1.0, index / fade, (count - 1 - index) / fade)
        value = sum(math.sin(2 * math.pi * f * index / sample_rate) for f in frequencies)
        values.append(round(value * amplitude * envelope))
    return _pcm_bytes(values)


def _wav_bytes(pcm, sample_rate):
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm)
    return stream.getvalue()


def decode_yamaha_adpcm(data):
    """Decode the mono Yamaha 4-bit predictor format, low nibble first."""
    if len(data) > 240000:
        raise ValueError('ADPCM input exceeds the bounded audio chunk size')
    predictor, step = 0, 127
    scale = (230, 230, 230, 230, 307, 409, 512, 614)
    values = []
    for byte in data:
        for code in (byte & 15, byte >> 4):
            magnitude = code & 7
            difference = step * (2 * magnitude + 1) // 8
            predictor += -difference if code & 8 else difference
            predictor = min(32767, max(-32768, predictor))
            values.append(predictor)
            step = min(24576, max(127, step * scale[magnitude] // 256))
    return _pcm_bytes(values)


def _chunks(data, start, end):
    cursor = start
    while cursor < end:
        if end - cursor < 8:
            raise ValueError('Truncated SMAF chunk header')
        tag = data[cursor:cursor + 4]
        length = int.from_bytes(data[cursor + 4:cursor + 8], 'big')
        following = cursor + 8 + length
        if following > end:
            raise ValueError('SMAF chunk extends beyond its parent')
        yield tag, data[cursor + 8:following]
        cursor = following


def _smaf_variable(data, index):
    if index >= len(data):
        raise ValueError('Truncated SMAF sequence number')
    first = data[index]
    if first < 128:
        return first, index + 1
    if index + 1 >= len(data) or data[index + 1] >= 128:
        raise ValueError('Unsupported SMAF sequence number')
    return 128 + ((first & 127) << 7) + data[index + 1], index + 2


def parse_smaf_wave(data):
    """Read one complete bounded mono ATR/Awa sample and its sequence metadata."""
    if len(data) < 18 or data[:4] != b'MMMD':
        raise ValueError('Expected a complete SMAF MMMD container')
    end = 8 + int.from_bytes(data[4:8], 'big')
    if end != len(data):
        raise ValueError('SMAF declared length differs from supplied asset length')
    # SMAF has a trailing two-byte CRC, preserved by the asset reader.
    tracks = []
    for tag, content in _chunks(data, 8, end - 2):
        if tag[:3] == b'ATR':
            tracks.append(content)
        elif tag not in (b'CNTI', b'OPDA'):
            raise ValueError('Unsupported SMAF top-level chunk ' + repr(tag))
    if len(tracks) != 1:
        raise ValueError('Only one SMAF audio track is supported')
    track = tracks[0]
    if len(track) < 6 or track[:2] != bytes(2) or track[2] & 0xF0 != 0x10 or track[3] != 0:
        raise ValueError('Only mono Yamaha ADPCM SMAF audio tracks are supported')
    rates = (4000, 8000, 11025, 22050, 44100)
    rate_code = track[2] & 15
    if not 1 <= rate_code < len(rates):
        raise ValueError('Unsupported SMAF audio sample rate')
    rate = rates[rate_code]
    waves, sequences = [], []
    for tag, content in _chunks(track, 6, len(track)):
        if tag[:3] == b'Awa':
            waves.append((tag[3], content))
        elif tag == b'Atsq':
            sequences.append(content)
        elif tag != b'AspI':
            raise ValueError('Unsupported SMAF audio subchunk ' + repr(tag))
    if len(waves) != 1 or len(sequences) != 1:
        raise ValueError('Only a single SMAF wave and sequence are supported')
    wave_id, encoded = waves[0]
    sequence = sequences[0]
    delay, position = _smaf_variable(sequence, 0)
    if position >= len(sequence) or sequence[position] != wave_id:
        raise ValueError('SMAF sequence does not select its single wave')
    gate, position = _smaf_variable(sequence, position + 1)
    elapsed, position = _smaf_variable(sequence, position)
    if sequence[position:] != b'\xff\x00\x00\x00\x00\x00':
        raise ValueError('Complex SMAF sequence is unsupported')
    if not encoded or len(encoded) * 2 > rate * 5:
        raise ValueError('SMAF wave must be positive and at most five seconds')
    return encoded, rate, dict(wave_id=wave_id, encoded_bytes=len(encoded),
            sequence_delay=delay, sequence_gate=gate, sequence_elapsed=elapsed,
            time_base_duration=track[4], time_base_gate=track[5],
            rendering='selected wave PCM; event timing and repeats remain unsupported')



def decode_smaf_wave(data):
    """Decode the selected wave. The native timeline and repeats are separate."""
    encoded, rate, metadata = parse_smaf_wave(data)
    return decode_yamaha_adpcm(encoded), rate, metadata
