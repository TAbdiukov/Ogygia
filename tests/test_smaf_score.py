"""Synthetic HPS fixtures: no firmware captures, patches, or melodies."""
from array import array
from binascii import crc_hqx
import math
import sys

import pytest

from w5200.smaf_score import decode_smaf_score, render_smaf_score


def chunk(tag, content):
    return tag + len(content).to_bytes(4, 'big') + content


def container(*tracks, contents=bytes(5)):
    payload = chunk(b'CNTI', contents) + b''.join(tracks)
    data = b'MMMD' + (len(payload) + 2).to_bytes(4, 'big') + payload
    return data + (crc_hqx(data, 0xffff) ^ 0xffff).to_bytes(2, 'big')


def number(value):
    if value < 128:
        return bytes((value,))
    value -= 128
    return bytes((128 | (value >> 7), value & 127))


def control(operation, value, channel=0, delay=0):
    return number(delay) + bytes((0, (channel << 6) | 0x30 | operation, value))


def initial(channel=0, volume=127, octave=0, program=2):
    return b''.join(control(operation, value, channel) for operation, value in
                    ((1, 0), (0, program), (7, volume), (2, octave)))


def note(pitch_code=0x29, gate=50, delay=0, channel=0):
    return number(delay) + bytes(((channel << 6) | pitch_code,)) + number(gate)


def nop(delay=0):
    return number(delay) + bytes((255, 0))


def track(sequence, track_id=1, timebase=0x10, extra=b'', header=None):
    body = bytes((0, 0, timebase, timebase, 170, 170)) if header is None else header
    return chunk(b'MTR' + bytes((track_id,)), body + extra + chunk(b'Mtsq', sequence))


def score(sequence=None, **options):
    if sequence is None:
        sequence = initial() + note() + nop(50) + bytes(4)
    return decode_smaf_score(container(track(sequence, **options)))


def samples(pcm):
    values = array('h')
    values.frombytes(pcm)
    if sys.byteorder != 'little':
        values.byteswap()
    return values


def magnitude(values, frequency, rate):
    real = sum(value * math.cos(math.tau * frequency * index / rate) for index, value in enumerate(values))
    imag = sum(value * math.sin(math.tau * frequency * index / rate) for index, value in enumerate(values))
    return math.hypot(real, imag) / len(values)


def test_pitch_gate_and_program_metadata_and_signal():
    decoded = score()
    assert decoded.duration_ms == 500
    assert decoded.polyphony == 1
    item = decoded.notes[0]
    assert (item.pitch, item.start_ms, item.gate_ms, item.velocity, item.program) == (69, 0, 500, 127, 2)
    assert decoded.metadata()['tracks'][0]['time_base_gate'] == 0x10
    assert 'not emulated' in decoded.metadata()['rendering']
    signal = samples(render_smaf_score(decoded, 22050, 0.25))
    assert len(signal) == 11025
    assert signal[0] == signal[-1] == 0
    assert magnitude(signal, 440, 22050) > 2900
    assert magnitude(signal, 440, 22050) > 50 * magnitude(signal, 550, 22050)


@pytest.mark.parametrize(('code', 'milliseconds'), [(0, 1), (1, 2), (2, 4), (3, 5),
                                                   (0x10, 10), (0x11, 20), (0x12, 40), (0x13, 50)])
def test_native_timebases(code, milliseconds):
    decoded = score(initial() + note(gate=3, delay=2) + nop(5) + bytes(4), timebase=code)
    assert (decoded.notes[0].start_ms, decoded.notes[0].gate_ms, decoded.duration_ms) == (
        2 * milliseconds, 3 * milliseconds, 7 * milliseconds)


@pytest.mark.parametrize('value', [127, 128, 255, 256, 16511])
def test_hps_variable_numbers_have_128_bias(value):
    decoded = score(initial() + note(gate=value, delay=value) + bytes(4), timebase=0)
    assert decoded.notes[0].start_ms == value
    assert decoded.notes[0].gate_ms == value
    assert decoded.duration_ms == value * 2


def test_octave_shift_is_signed_magnitude_and_notes_keep_their_pitch():
    decoded = score(initial(octave=129) + note(0x3c, gate=10)
                    + control(2, 1, delay=10) + note(0x01, gate=10) + bytes(4))
    assert [item.pitch for item in decoded.notes] == [72, 49]
    signal = samples(render_smaf_score(decoded, 22050))
    assert magnitude(signal[:2205], 523.25113, 22050) > 11000
    assert magnitude(signal[2205:], 138.591315, 22050) > 11000


def test_delta_rest_gate_and_trailing_silence_are_preserved():
    decoded = score(initial() + note(gate=10, delay=5) + note(0x2b, gate=10, delay=20)
                    + nop(20) + bytes(4))
    signal = samples(render_smaf_score(decoded, 8000))
    assert len(signal) == 3600
    assert not any(signal[:400])
    assert any(signal[400:1200])
    assert not any(signal[1200:2000])
    assert any(signal[2000:2800])
    assert not any(signal[2800:])


def test_two_tracks_form_a_chord_and_share_headroom():
    decoded = decode_smaf_score(container(
        track(initial() + note(gate=50) + nop(50) + bytes(4), 1),
        track(initial() + note(0x31, gate=50) + nop(50) + bytes(4), 2)))
    assert decoded.polyphony == 2
    signal = samples(render_smaf_score(decoded, 24000))
    assert max(abs(value) for value in signal) < 32767
    assert magnitude(signal, 440, 24000) > 6000
    assert magnitude(signal, 554.36526, 24000) > 6000
    assert magnitude(signal, 700, 24000) < 100


def test_sixteen_simultaneous_notes_do_not_clip():
    tracks = []
    for track_id in range(1, 5):
        sequence = b''.join(initial(channel) for channel in range(4))
        sequence += b''.join(note(gate=10, channel=channel) for channel in range(4))
        tracks.append(track(sequence + nop(10) + bytes(4), track_id))
    decoded = decode_smaf_score(container(*tracks))
    assert decoded.polyphony == 16
    signal = samples(render_smaf_score(decoded, 8000))
    assert 20000 < max(signal) < 32767


def test_volume_master_mute_and_expression_are_linear():
    full = samples(render_smaf_score(score(), 8000))
    half = samples(render_smaf_score(score(), 8000, 0.5))
    assert max(abs(a / 2 - b) for a, b in zip(full, half)) <= 0.75
    quiet = score(initial(volume=64) + control(11, 63) + note() + nop(50) + bytes(4))
    signal = samples(render_smaf_score(quiet, 8000))
    gain = 64 * 63 / (127 * 127)
    assert max(abs(a * gain - b) for a, b in zip(full, signal)) < 1
    assert not any(render_smaf_score(score(), 8000, 0))
    assert not any(render_smaf_score(score(initial(volume=0) + note() + bytes(4)), 8000))


def test_volume_controls_change_a_held_note_at_their_event_time():
    decoded = score(initial() + note(gate=50) + control(7, 0, delay=25)
                    + nop(25) + bytes(4))
    signal = samples(render_smaf_score(decoded, 8000))
    assert any(signal[:2000])
    assert not any(signal[2000:])


def test_same_tick_control_after_note_changes_held_note():
    decoded = score(initial() + note() + control(7, 0) + nop(50) + bytes(4))
    assert not any(render_smaf_score(decoded, 8000))


def test_yamaha_voice_form_is_reported_as_approximate_without_copying_patch():
    # Independently constructed inert patch fields; not the supplied instrument.
    voice = bytes((255, 240, 18, 67, 3, 0, 0, 3)) + bytes(12) + bytes((247,))
    decoded = score(extra=chunk(b'Mtsu', voice))
    assert decoded.tracks[0].setup_programs == (3,)
    assert 'approximate' in decoded.metadata()['rendering']


def test_seek_markers_validate_prelude_and_complete_phrase():
    prelude = initial()
    melody = note(gate=10) + nop(10)
    stop = len(prelude + melody)
    markers = b'st:' + len(prelude).to_bytes(4, 'big') + b',sp:' + stop.to_bytes(4, 'big') + b','
    decoded = score(prelude + melody + nop() + bytes(4), extra=chunk(b'MspI', markers))
    assert decoded.tracks[0].start_offset == len(prelude)
    assert decoded.duration_ms == 100


@pytest.mark.parametrize('bad', [
    b'', b'MMMD', bytes(65536),
    container(track(initial() + note() + bytes(4)))[:-1],
], ids=['empty', 'header', 'oversized', 'truncated'])
def test_incomplete_or_oversized_containers_rejected(bad):
    with pytest.raises(ValueError):
        decode_smaf_score(bad)


def test_checksum_and_length_are_verified():
    valid = bytearray(container(track(initial() + note() + bytes(4))))
    valid[-1] ^= 1
    with pytest.raises(ValueError, match='checksum'):
        decode_smaf_score(valid)
    valid[7] ^= 1
    with pytest.raises(ValueError, match='length'):
        decode_smaf_score(valid)


@pytest.mark.parametrize('extension', [
    control(4, 64), control(3, 0), control(10, 64), control(1, 1),
    bytes((0, 0, 0x11)), bytes((0, 255, 240, 1, 247)), bytes((0, 255, 47)),
])
def test_unimplemented_controls_and_sequence_extensions_rejected(extension):
    with pytest.raises(ValueError):
        score(initial() + extension + note() + bytes(4))


@pytest.mark.parametrize('sequence', [
    initial() + bytes((128,)), initial() + bytes((128, 128)), initial() + bytes((0, 0x29, 128)),
    initial() + bytes((0, 0x29, 0)), initial() + note(0x2d), initial() + note(0x20),
    initial() + note() + bytes(3), initial() + note() + bytes(5),
    note() + bytes(4), initial(octave=127) + note() + bytes(4),
])
def test_truncated_invalid_or_uninitialized_events_rejected(sequence):
    with pytest.raises(ValueError):
        score(sequence)


@pytest.mark.parametrize('header', [
    bytes((1, 0, 16, 16, 170, 170)), bytes((0, 1, 16, 16, 170, 170)),
    bytes((0, 0, 4, 4, 170, 170)), bytes((0, 0, 16, 17, 170, 170)),
    bytes((0, 0, 16, 16, 0, 0)),
])
def test_unsupported_track_headers_rejected(header):
    with pytest.raises(ValueError):
        score(header=header)


@pytest.mark.parametrize('extra', [
    chunk(b'Mtsq', bytes(4)), chunk(b'Mwat', b''), chunk(b'Mtsu', bytes((255, 240, 18))),
    chunk(b'Mtsu', bytes((255, 240, 18, 67, 4, 0, 0, 0)) + bytes(12) + bytes((247,))),
    chunk(b'MspI', b'st:' + (1).to_bytes(4, 'big') + b',sp:' + bytes(4) + b','),
    b'bad', b'Mtsu' + (1000).to_bytes(4, 'big'),
])
def test_malformed_unknown_and_duplicate_subchunks_rejected(extra):
    with pytest.raises(ValueError):
        score(extra=extra)


def test_duplicate_mixed_and_out_of_range_tracks_rejected():
    part = track(initial() + note() + bytes(4))
    for tracks in [(part, part), (part, chunk(b'ATR' + bytes(1), b'')),
                   (track(initial() + note() + bytes(4), 5),)]:
        with pytest.raises(ValueError):
            decode_smaf_score(container(*tracks))


def test_duration_event_note_and_polyphony_limits():
    sequences = [
        initial() + note(gate=1, delay=16511) + bytes(4),
        initial() + note() + nop() * 510 + bytes(4),
        initial() + b''.join(note(gate=1, delay=1) for _ in range(257)) + bytes(4),
        initial() + note(gate=100) * 17 + bytes(4),
    ]
    for sequence in sequences:
        with pytest.raises(ValueError):
            score(sequence)


def test_exact_sixty_second_boundary_is_valid():
    decoded = score(initial() + note(gate=6000) + bytes(4))
    assert decoded.duration_ms == 60000


@pytest.mark.parametrize(('rate', 'volume'), [(7999, 1), (96001, 1), (22050.0, 1),
                                            (8000, -1), (8000, 1.1), (8000, float('nan'))])
def test_render_arguments_are_bounded(rate, volume):
    with pytest.raises(ValueError):
        render_smaf_score(score(), rate, volume)


def test_fundamental_above_nyquist_is_rejected():
    decoded = score(initial(octave=3) + note(0x3c) + bytes(4))
    with pytest.raises(ValueError, match='Nyquist'):
        render_smaf_score(decoded, 8000)
