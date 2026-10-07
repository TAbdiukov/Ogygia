"""Inferred MSEQ melodic reset selection without replacing native commands.

The field recording is a development input, never a dependency of these tests.
Synthetic SEQ commands exercise the same decoder and renderer used by the
image-bound native stream planner. External cases verify real resource bytes.
"""
from array import array
from dataclasses import replace
from hashlib import sha256
import math
import os
from pathlib import Path
import struct

import pytest

from ot715.approximate_synthesis import render_approximate_sequence
from ot715.melody_resources import EXPECTED_SHA256, MelodyResources, _approximate_score
from ot715.sequence import decode_sequence
from ot715.synthesis import render_sequence


def words(*values):
    return struct.pack(f'<{len(values)}H', *values)


def note(channel, pitch, gate=40, velocity=55):
    return (pitch << 9) | (channel << 5) | 2, (gate << 6) | velocity


def volume(channel, value=50):
    return (value << 9) | (channel << 5) | 4


def instrument(channel, program):
    return (program << 9) | (channel << 5) | 3


def test_melodic_reset_is_piano_and_percussion_requires_separate_rom_resolution():
    body = words(volume(0), volume(1), volume(9), *note(0, 92), *note(1, 59),
                 *note(9, 81), 0x01FE)
    score, assumptions = _approximate_score(body, 1000)
    assert [(n.channel, n.program, n.pitch) for n in score.notes] == [
        (0, 0, 92), (1, 0, 59), (9, 0, 81)]
    assert any('Channel 0' in text and 'MSEQ' in text and 'program 0' in text
               for text in assumptions)
    assert any('Channel 9' in text and 'ROM percussion' in text and 'context 0' in text
               for text in assumptions)
    assert score.notes[-1].instrument is None  # Raw decoder has no firmware table.
    assert [(control.opcode, control.argument) for control in score.controls] == [
        (4, 50 << 4), (4, (50 << 4) | 1), (4, (50 << 4) | 9)]
    # Decoder defaults never grant the strict decoder permission to assume them.
    with pytest.raises(ValueError, match='instrument'):
        decode_sequence(body, tick_microseconds=1000)


def test_program_change_overrides_only_later_notes_and_each_channel_keeps_its_state():
    body = words(volume(0), volume(2), *note(0, 60), *note(2, 64),
                 (20 << 5) | 0x16, instrument(0, 8), *note(0, 60), *note(2, 64),
                 (20 << 5) | 0x16, instrument(0, 32), *note(0, 48), 0x01FE)
    score, assumptions = _approximate_score(body, 1000)
    assert [(n.channel, n.program, n.start_tick, n.duration_ticks)
            for n in score.notes] == [
        (0, 0, 0, 40), (2, 0, 0, 40), (0, 8, 20, 40), (2, 0, 20, 40),
        (0, 32, 40, 40)]
    assert score.polyphony == 4 and score.duration_us == 80000
    assert len(assumptions) == 2
    assert [c.argument >> 4 for c in score.controls if c.opcode == 3] == [8, 32]


def test_actual_note_commands_keep_pitch_velocity_volume_gate_and_overlap_after_resolution():
    body = words(volume(0, 30), *note(0, 92, 120, 40),
                 (60 << 5) | 0x16, *note(0, 93, 120, 20), 0x01FE)
    score, _ = _approximate_score(body, 1000)
    pcm = render_approximate_sequence(score, 22050)
    samples = array('h')
    samples.frombytes(pcm)
    window = samples[100:1000]

    def magnitude(frequency):
        return abs(sum(value * complex(math.cos(math.tau * frequency * i / 22050),
                                       math.sin(math.tau * frequency * i / 22050))
                       for i, value in enumerate(window))) / len(window)

    frequency = 440 * 2 ** ((92 - 69) / 12)
    # Piano may legitimately retain a fourth harmonic. Its fundamental must
    # dominate that line; the previous modal fallback had virtually no energy
    # at the requested fundamental and placed its first mode at four times it.
    assert magnitude(frequency) > 5 * magnitude(4 * frequency)
    assert score.polyphony == 2 and len(pcm) == 2 * round(.18 * 22050)
    assert [(n.pitch, n.velocity, n.volume, n.duration_ticks, n.start_tick)
            for n in score.notes] == [(92, 40, 30, 120, 0), (93, 20, 30, 120, 60)]


@pytest.fixture(scope='module')
def catalogue():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert sha256(raw).hexdigest() == EXPECTED_SHA256
    return MelodyResources(raw)


def plan(catalogue, filename):
    resource = next(r for r in catalogue.resources if r.filename == filename)
    descriptor = resource.source.to_bytes(4, 'little') + bytes((1, 1, 0, 2, 255, 255, 1, 0))
    return catalogue.plan(descriptor, approximate=True)


@pytest.mark.parametrize('filename,channels', [
    ('Jazz.SEQ', {0}), ('Latinos.SEQ', {1}), ('Reggae.SEQ', {1, 8, 13}),
])
def test_external_implicit_melodic_channels_resolve_once_without_altering_firmware(
        catalogue, filename, channels):
    decoded = plan(catalogue, filename)
    assert decoded.source_body == decoded.section_data[:-2] + decoded.section_data
    assert {n.channel for n in decoded.score.notes if n.program == 0 and n.instrument is None} == channels
    assert all(n.program == 0 and n.instrument.kind == 'rom_percussion'
               for n in decoded.score.notes if n.channel == 9)
    assert all(n.program == 0 for n in decoded.score.notes if n.channel in channels)
    assert not any(c.opcode == 3 for c in decoded.score.controls)


def test_external_drum_explicit_instrument_and_audio_remain_byte_identical(catalogue):
    decoded = plan(catalogue, 'Drum.SEQ')
    assert decoded.programs == (8,) and not decoded.approximations
    # Two repetitions exceed the short renderer's five-second contract. Each
    # original pass must nevertheless retain its established generated samples.
    single = replace(decoded.score, notes=decoded.score.notes[:16],
                     duration_ticks=decoded.score.duration_ticks // 2)
    assert render_approximate_sequence(single) == render_sequence(single)
    assert sha256(render_sequence(single)).hexdigest() == (
        'f631ad290194774dd1b8bd938473a63a767ea5428083e5d4203713c48e13c4f9')
