"""Sequence fields, independent voices and original external startup data."""
import os
from pathlib import Path
import struct

import pytest

from ot715.sequence import decode_pitch_table, decode_sequence


def section(*words):
    """Synthetic instruction examples, not a committed firmware resource."""
    return struct.pack(f'<{len(words)}H', *words)


def instrument(channel, program):
    return (program << 9) | (channel << 5) | 3


def volume(channel, level):
    return (level << 9) | (channel << 5) | 4


def note(channel, pitch, duration, velocity):
    return ((pitch << 9) | (channel << 5) | 2, (duration << 6) | velocity)


def test_pitch_table_retains_original_fixed_point_quantization():
    values = tuple(round(440 * 2 ** ((index - 9) / 12) * 65536 / 1000)
                   for index in range(12))
    pitches = decode_pitch_table(struct.pack('<12H', *values))
    assert pitches[9] == 440.00244140625
    assert pitches[0] == 261.627197265625
    assert all(pitches[index] < pitches[index + 1] for index in range(11))
    with pytest.raises(ValueError, match='twelve'):
        decode_pitch_table(bytes(22))
    with pytest.raises(ValueError, match='tuning'):
        decode_pitch_table(struct.pack('<12H', *(value + 1 for value in values)))
    with pytest.raises(ValueError, match='tuning'):
        decode_pitch_table(struct.pack('>12H', *values))


def test_playnotes_share_a_time_and_channel_without_losing_polyphony():
    score = decode_sequence(section(instrument(7, 10), volume(7, 83),
                                    *note(7, 61, 23, 50), *note(7, 65, 20, 42),
                                    (24 << 5) | 0x16, 0x01FE), tick_microseconds=5000)
    assert score.duration_us == 120000
    assert score.polyphony == 2
    assert [(n.channel, n.pitch, n.program, n.family, n.variant, n.volume, n.velocity,
             n.start_tick, n.duration_ticks) for n in score.notes] == [
        (7, 61, 10, 1, 2, 83, 50, 0, 23),
        (7, 65, 10, 1, 2, 83, 42, 0, 20),
    ]


def test_channels_keep_instrument_and_volume_independently():
    score = decode_sequence(section(instrument(1, 8), volume(1, 60),
                                    instrument(2, 16), volume(2, 100),
                                    *note(1, 48, 7, 40), *note(2, 52, 8, 41),
                                    (5 << 5) | 0x16, volume(1, 20),
                                    *note(1, 49, 7, 42), 0x01FE), tick_microseconds=4000)
    assert [(n.channel, n.program, n.volume, n.start_tick) for n in score.notes] == [
        (1, 8, 60, 0), (2, 16, 100, 0), (1, 8, 20, 5)]
    assert score.duration_us == 48000  # Last release may outlive the wait cursor.
    assert score.polyphony == 3


def test_releases_at_new_note_boundary_do_not_claim_an_extra_voice():
    score = decode_sequence(section(instrument(0, 8), volume(0, 73),
                                    *note(0, 55, 10, 55), (10 << 5) | 0x16,
                                    *note(0, 55, 10, 55), *note(0, 52, 10, 0),
                                    *note(0, 48, 0, 55), 0x01FE), tick_microseconds=5208)
    assert score.polyphony == 1
    assert score.duration_us == 104160
    assert len(score.notes) == 4


def test_ending_in_note_parameter_is_not_a_command_boundary():
    score = decode_sequence(section(instrument(0, 8), volume(0, 73),
                                    (58 << 9) | 2, 0x01FE,
                                    (12 << 5) | 0x16, 0x01FE), tick_microseconds=5208)
    assert score.notes[0].duration_ticks == 7
    assert score.notes[0].velocity == 62
    assert score.duration_ticks == 12


@pytest.mark.parametrize('data,clock,reason', [
    (b'', 5000, 'halfwords'), (b'\1', 5000, 'halfwords'),
    (section(0x01FE), 0, 'timebase'), (section(0x01FE), True, 'timebase'),
    (section(0x01FE), 0x1000000, 'timebase'),
    (section(instrument(0, 8), volume(0, 73), 2), 5000, 'Truncated'),
    (section(*note(0, 58, 23, 55), 0x01FE), 5000, 'instrument'),
    (section(instrument(0, 8), *note(0, 58, 23, 55), 0x01FE), 5000, 'volume'),
    (section(0x17, 0x01FE), 5000, 'Unsupported'),
    (section(0x02FE), 5000, 'Unsupported'),
    (section(0x01FE, 0), 5000, 'follows'),
    (section(0x003B), 5000, 'lacks'),
    (section(0x16, 0x01FE), 5000, 'zero wait'),
    (section(0x1B, 0x01FE), 5000, 'zero relative'),
    (section((2000 << 5) | 0x16, 0x01FE), 60000, 'duration'),
    (section(instrument(0, 8), volume(0, 73), *note(0, 58, 1000, 55), 0x01FE),
     60001, 'release'),
])
def test_unverified_or_unbounded_sequence_inputs_stop_explicitly(data, clock, reason):
    with pytest.raises(ValueError, match=reason):
        decode_sequence(data, tick_microseconds=clock)


def test_relative_time_base_scales_only_future_note_gates_across_channels():
    score = decode_sequence(section(instrument(0, 8), volume(0, 60),
        instrument(1, 32), volume(1, 60), (2 << 5) | 0x1B,
        *note(0, 60, 3, 50), (4 << 5) | 0x16, (3 << 5) | 0x1B,
        *note(0, 62, 3, 50), *note(1, 48, 2, 50), 0x01FE), tick_microseconds=1000)
    assert [(n.channel, n.start_tick, n.duration_ticks) for n in score.notes] == [
        (0, 0, 6), (0, 4, 9), (1, 4, 6)]
    assert [(c.argument, c.time_tick) for c in score.controls if c.opcode == 0x1B] == [(2, 0), (3, 4)]
    assert score.duration_us == 13000 and score.polyphony == 3


def test_relative_time_base_default_and_full_eleven_bit_positive_value():
    initial = decode_sequence(section(instrument(0, 8), volume(0, 60),
        *note(0, 60, 3, 50), 0x01FE), tick_microseconds=1)
    assert initial.notes[0].duration_ticks == 3
    maximum = decode_sequence(section(instrument(0, 8), volume(0, 60),
        (2047 << 5) | 0x1B, *note(0, 60, 1023, 50), 0x01FE), tick_microseconds=1)
    assert maximum.duration_ticks == 2047 * 1023
    with pytest.raises(ValueError, match='release'):
        decode_sequence(section(instrument(0, 8), volume(0, 60),
            (2047 << 5) | 0x1B, *note(0, 60, 1023, 50), 0x01FE), tick_microseconds=100)


@pytest.mark.parametrize('offset,size,rtb,operand,expected', [
    (0xFB770, 32, 2, 11, 22),  # Original Chimeshigh, absolute wait24.
    (0xFC338, 676, 23, 1, 23),  # Original Escape, absolute wait24.
])
def test_external_original_relative_gates_fill_their_unchanged_absolute_waits(offset, size,
                                                                           rtb, operand, expected):
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert int.from_bytes(raw[offset - 5:offset - 2], 'little') * 2 - 8 == size
    data = raw[offset:offset + size]
    words = struct.unpack(f'<{len(data) // 2}H', data)
    assert words[0] == (rtb << 5) | 0x1B
    index = next(i for i, word in enumerate(words) if word & 31 == 2)
    assert words[index + 1] >> 6 == operand
    assert (24 << 5) | 0x16 in words
    score = decode_sequence(data, tick_microseconds=5208)
    assert score.notes[0].duration_ticks == expected
    assert score.notes[1].start_tick == 24


def test_external_original_startup_score_has_two_simultaneous_notes_and_native_timing():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert raw[0xFB880:0xFB884] == b'.SEQ'
    pitches = decode_pitch_table(raw[0x5EA72A:0x5EA742])
    assert pitches[9] == 440.00244140625
    assert 4 * pitches[10] / 2 == pytest.approx(932.342529, abs=0.000001)
    timebase = int.from_bytes(raw[0xFB892:0xFB895], 'little')
    length = int.from_bytes(raw[0xFB89B:0xFB89E], 'little') * 2 - 8
    score = decode_sequence(raw[0xFB8A0:0xFB8A0 + length], tick_microseconds=timebase)
    assert length == 100 and score.tick_microseconds == 5208
    assert score.duration_ticks == 586 and score.duration_us == 3051888
    assert score.polyphony == 2 and len(score.notes) == 16
    assert sorted(set(n.start_tick for n in score.notes)) == [
        0, 24, 48, 72, 96, 120, 144, 168, 216, 240, 264, 288, 312, 336]
    assert [(n.start_tick, n.pitch) for n in score.notes if n.pitch != 58] == [
        (96, 50), (288, 50), (336, 57)]
    assert all((n.channel, n.program, n.volume, n.velocity) == (0, 8, 73, 55)
               for n in score.notes)
    assert all(n.duration_ticks == 23 for n in score.notes[:-1])
    assert score.notes[-1].duration_ticks == 47


def test_original_native_packer_confirms_channel_pitch_and_two_word_note_fields():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn.arm_const import (UC_ARM_REG_R1, UC_ARM_REG_R4, UC_ARM_REG_R5,
                                   UC_CPU_ARM_TI925T)

    raw = Path(filename).read_bytes()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_TI925T)
    cpu.mem_map(0x03C04000, 0x1000)
    cpu.mem_map(0x03000000, 0x1000)
    cpu.mem_write(0x03C04000, raw[0x204000:0x205000])
    row, output, level = 0x03000000, 0x03000100, 0x03000200
    cpu.mem_write(row, bytes((7, 61, 23, 50, 1, 2, 71)))
    cpu.reg_write(UC_ARM_REG_R1, row)
    cpu.reg_write(UC_ARM_REG_R4, output)
    cpu.reg_write(UC_ARM_REG_R5, level)
    cpu.hook_add(UC_HOOK_CODE, lambda uc, *_: uc.emu_stop(),
                 begin=0x03C04C6A, end=0x03C04C6A)
    cpu.emu_start(0x03C04C2B, 0x03C04C6A, count=64)
    packed = struct.unpack('<4H', bytes(cpu.mem_read(output + 0x18, 8)))
    assert packed == (instrument(7, 10), *note(7, 61, 23, 50), 0x003E)
    assert cpu.mem_read(level + 14, 1) == bytes((71,))
    # Volume is an independent sequence command; the seventh factory byte was
    # stored in a separate ARM-side gain field, not copied into PlayNote.
    score = decode_sequence(section(packed[0], volume(7, 83), packed[1], packed[2],
                                    (24 << 5) | 0x16, 0x01FE), tick_microseconds=5000)
    assert (score.notes[0].pitch, score.notes[0].family, score.notes[0].variant,
            score.notes[0].duration_ticks, score.notes[0].velocity) == (61, 1, 2, 23, 50)
