"""Generated key decoding and original external-image parameter packing.

The isolated packer tests execute the original instructions with diagnostic
input rows. They do not recover or authorize any physical factory calibration.
"""
import struct
import math
from dataclasses import replace

import pytest

from ot715.key_sound_resources import LOAD_PC, RESULT_PC, SOUND_BASE
from ot715.key_sound_synthesis import (
    CUE_PACKED_PARAMETERS, MODEL, decode_generated_key, render_key_sequence,
    rendered_frame_count,
)
from ot715.sequence import decode_pitch_table
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware  # noqa: F401


def original_pack(machine, row):
    """Run only the seven loads/packing/stores in the external original image."""
    pointer, stack = 0x03000100, 0x00100FC0
    machine.write(pointer, row)
    machine.write(stack, bytes(8))
    machine.write(SOUND_BASE + 0x78, b'X' * 8)
    machine.write(SOUND_BASE + 0x1E, b'X')
    for register, value in ((0, pointer), (1, pointer), (4, SOUND_BASE + 0x60),
                            (5, SOUND_BASE + 0x10), (13, stack)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(LOAD_PC | 1)

    def packed(uc, address, size, data):
        machine.pending = ('stop', 'original generated key row packed')
        uc.emu_stop()

    hook = machine._code_hook(packed, RESULT_PC)
    try:
        assert machine.run(1, quantum=1000) == 'original generated key row packed'
    finally:
        machine.uc.hook_del(hook)
    return (struct.unpack('<4H', machine.read(SOUND_BASE + 0x78, 8)),
            machine.read(SOUND_BASE + 0x1E, 1)[0])


@pytest.mark.parametrize('row, words, column', [
    ('003d103f000000', (0x0003, 0x7A02, 0x043F, 0x003E), 0),
    ('0049103f000000', (0x0003, 0x9202, 0x043F, 0x003E), 0),
    ('003d101f000000', (0x0003, 0x7A02, 0x041F, 0x003E), 0),
    ('003d1000000000', (0x0003, 0x7A02, 0x0400, 0x003E), 0),
    ('003d203f000000', (0x0003, 0x7A02, 0x083F, 0x003E), 0),
    ('0f3d103f000000', (0x01E3, 0x7BE2, 0x043F, 0x003E), 0),
    ('003d103f010000', (0x1003, 0x7A02, 0x043F, 0x003E), 0),
    ('003d103f000700', (0x0E03, 0x7A02, 0x043F, 0x003E), 0),
    ('003d103f00000a', (0x0003, 0x7A02, 0x043F, 0x003E), 10),
    ('ffffffffffffff', (0xFFE3, 0xFFE2, 0x3FFF, 0x003E), 255),
])
def test_original_native_packer_preserves_pitch_gate_velocity_and_gain_column(
        abi, row, words, column):
    assert original_pack(abi, bytes.fromhex(row)) == (words, column)
    assert_virtual_nor_views(abi)
    # Diagnostic direct input does not create the guarded getter's one-use
    # provenance or claim that a fitted factory row came from the image.
    guard = abi.factory_fallback.key_sound_resources
    assert guard._call is None and guard.loads == guard.packed == 0


def values(pcm):
    return struct.unpack('<' + 'h' * (len(pcm) // 2), pcm)


def magnitude(signal, frequency, rate=22050):
    return abs(sum(value * complex(math.cos(math.tau * frequency * index / rate),
                                   math.sin(math.tau * frequency * index / rate))
                   for index, value in enumerate(signal))) / len(signal)


def generated(*, pitch=61, gate=16, velocity=63, program=0, channel=0):
    return struct.pack('<4H', (program << 9) | (channel << 5) | 3,
                       (pitch << 9) | (channel << 5) | 2,
                       (gate << 6) | velocity, 0x003E)


def test_generated_key_retains_native_units_and_requires_explicit_reference_gain():
    score = decode_generated_key(CUE_PACKED_PARAMETERS, volume=91)
    note, = score.notes
    assert (note.channel, note.pitch, note.program, note.volume, note.velocity,
            note.start_tick, note.duration_ticks) == (0, 61, 0, 91, 63, 0, 16)
    assert score.tick_microseconds == 5000 and score.duration_us == 80_000
    assert score.polyphony == 1
    # Native gain column is outside these eight bytes; it is not an implicit
    # opcode4 volume or a second velocity parameter.
    assert [control.opcode for control in score.controls] == [3]


@pytest.mark.parametrize('data', [
    b'', CUE_PACKED_PARAMETERS[:-1], CUE_PACKED_PARAMETERS + b'\0\0',
    struct.pack('<4H', 4, 0x7A02, 0x043F, 0x003E),
    struct.pack('<4H', 3, 0x7A03, 0x043F, 0x003E),
    struct.pack('<4H', 3, 0x7A22, 0x043F, 0x003E),
    struct.pack('<4H', 3, 0x7A02, 0x043F, 0x01FE),
    struct.pack('<4H', 3, 0x7A02, 0x403F, 0x003E),
])
def test_generated_decoder_rejects_file_endings_padding_and_other_commands(data):
    with pytest.raises(ValueError):
        decode_generated_key(data)


@pytest.mark.parametrize('options', [
    {'tick_microseconds': True}, {'tick_microseconds': 0},
    {'tick_microseconds': 0x1000000}, {'volume': True}, {'volume': 128},
])
def test_generated_decoder_rejects_untyped_timebase_and_reference_gain(options):
    with pytest.raises(ValueError):
        decode_generated_key(CUE_PACKED_PARAMETERS, **options)


def test_key_fit_is_finite_deterministic_and_has_a_bounded_host_release():
    score = decode_generated_key(CUE_PACKED_PARAMETERS)
    pcm = render_key_sequence(score)
    assert len(pcm) == rendered_frame_count(score) * 2 == 2999 * 2
    assert any(values(pcm)) and pcm == render_key_sequence(score)
    assert pcm != render_key_sequence(score, excitation_seed=0x715D)
    assert values(pcm)[0] != -32768  # No wrapped accumulator at the onset.
    assert abs(values(pcm)[-1]) < 20
    assert score.duration_us == 80_000  # Fitted host tail does not alter DSP gate.


@pytest.mark.parametrize('options', [
    {'velocity': 0}, {'gate': 0},
])
def test_zero_velocity_or_gate_has_no_audible_voice(options):
    score = decode_generated_key(generated(**options))
    assert score.polyphony == 0
    assert not any(values(render_key_sequence(score)))


def test_explicit_zero_reference_gain_is_silent():
    score = decode_generated_key(CUE_PACKED_PARAMETERS, volume=0)
    assert not any(values(render_key_sequence(score)))


def test_note_velocity_and_reference_volume_scale_energy_without_peak_normalization():
    model = replace(MODEL, excitation_level=0)
    full = values(render_key_sequence(decode_generated_key(generated()), model=model))
    softer = values(render_key_sequence(decode_generated_key(generated(velocity=31)), model=model))
    volume = values(render_key_sequence(decode_generated_key(generated(), volume=64), model=model))
    rms = lambda signal: math.sqrt(sum(value * value for value in signal) / len(signal))
    assert rms(softer) / rms(full) == pytest.approx(31 / 63, abs=0.001)
    assert rms(volume) / rms(full) == pytest.approx(64 / 127, abs=0.001)


def test_original_packed_pitch_and_velocity_drive_synthesis(abi):
    table = decode_pitch_table(abi.firmware.data[0x5EA72A:0x5EA742])
    model = replace(MODEL, excitation_level=0)

    def packed_render(row):
        words, column = original_pack(abi, bytes.fromhex(row))
        assert column == 0
        score = decode_generated_key(struct.pack('<4H', *words))
        return values(render_key_sequence(score, pitch_table=table, model=model))

    full = packed_render('003d103f000000')
    softer = packed_render('003d101f000000')
    octave = packed_render('0049103f000000')
    muted = packed_render('003d1000000000')
    rms = lambda signal: math.sqrt(sum(sample * sample for sample in signal) / len(signal))
    assert rms(softer) / rms(full) == pytest.approx(31 / 63, abs=0.001)
    assert not any(muted)
    body = slice(round(.014 * 22050), round(.075 * 22050))
    assert magnitude(full[body], table[1]) > 10 * magnitude(full[body], 2 * table[1])
    assert magnitude(octave[body], 2 * table[1]) > 10 * magnitude(octave[body], table[1])


def test_pitch_octave_uses_original_quantized_tuning_table(firmware):
    table = decode_pitch_table(firmware.read_bytes()[0x5EA72A:0x5EA742])
    model = replace(MODEL, excitation_level=0)
    for pitch in (61, 73):
        score = decode_generated_key(generated(pitch=pitch))
        pcm = render_key_sequence(score, pitch_table=table, model=model)
        samples = values(pcm)[round(.014 * 22050):round(.075 * 22050)]
        expected = table[1] * (1 if pitch == 61 else 2)
        other_octave = expected * (2 if pitch == 61 else .5)
        assert magnitude(samples, expected) > 10 * magnitude(samples, other_octave)
        assert magnitude(samples, expected * 1.7334) > 5 * magnitude(samples, expected * 2)
        assert pcm != render_key_sequence(score, model=model)


def test_gate_moves_release_without_retiming_attack_or_modal_pitch():
    model = replace(MODEL, excitation_level=0)
    short = render_key_sequence(decode_generated_key(generated(gate=16)), model=model)
    long = render_key_sequence(decode_generated_key(generated(gate=32)), model=model)
    # Every sample before the earlier gate has the same original note start,
    # modal phase and attack/decay; the model's release edge follows the gate.
    before_gate = int(0.08 * 22050) * 2
    assert short[:before_gate] == long[:before_gate]
    assert len(long) - len(short) == pytest.approx(0.08 * 22050 * 2, abs=2)
    assert short[before_gate:] != long[before_gate:len(short)]


def test_overlapping_notes_are_independent_and_mix_before_signed_saturation():
    model = replace(MODEL, excitation_level=0)
    first = decode_generated_key(generated())
    second = decode_generated_key(generated(pitch=65))
    chord = replace(first, notes=(first.notes[0], second.notes[0]), polyphony=2)
    a, b = values(render_key_sequence(first, model=model)), values(render_key_sequence(second, model=model))
    mixed = values(render_key_sequence(chord, model=model))
    expected = tuple(max(-32768, min(32767, x + y)) for x, y in zip(a, b))
    assert max(abs(x - y) for x, y in zip(mixed, expected)) <= 1
    loud = replace(MODEL, excitation_level=0, digital_gain=1_000_000)
    saturated = values(render_key_sequence(chord, model=loud))
    assert min(saturated) == -32768 and max(saturated) == 32767


def test_unknown_program_nyquist_and_render_work_remain_explicit_blockers():
    with pytest.raises(ValueError, match='unsupported generated parameters'):
        render_key_sequence(decode_generated_key(generated(program=8)))
    with pytest.raises(ValueError, match='Nyquist'):
        render_key_sequence(decode_generated_key(generated(pitch=127)), 8000)
    score = decode_generated_key(generated(gate=255))
    crowded = replace(score, notes=score.notes * 64, polyphony=64)
    with pytest.raises(ValueError, match='work bound'):
        render_key_sequence(crowded, 96000)
    with pytest.raises(ValueError, match='note bound'):
        render_key_sequence(replace(crowded, notes=crowded.notes + score.notes))
