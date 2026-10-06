"""Native tone intervals retain their pitch/phase while host cutoffs are smooth."""
from fractions import Fraction
import math
import struct
from types import SimpleNamespace

import pytest

from ot715.tone import IALTone, register_frequency, render_register_tone
from phoneemu.audio.host import SHORT_TRANSITION_MS


VALUE = 0x8000 | 14773  # Original 440-Hz divider encoding, not a host frequency.


@pytest.mark.parametrize('rate', [8000, 22050, 48000, 96000])
def test_register_tone_reaches_zero_and_preserves_steady_wave_and_pitch(rate):
    count = rate // 5
    values = struct.unpack('<' + 'h' * count, render_register_tone(VALUE, count, rate))
    assert values[0] == values[-1] == 0
    frequency = register_frequency(VALUE)
    harmonics = tuple(n for n in range(1, 16, 2) if n * frequency < rate / 2)
    scale = 0.8 / sum(1 / (n * n) for n in harmonics)
    for index in range(rate // 100, count - rate // 100, 31):
        phase = 2 * math.pi * frequency * index / rate
        expected = round(32767 * scale * sum(
            (-1) ** ((n - 1) // 2) * math.sin(n * phase) / (n * n) for n in harmonics))
        assert values[index] == expected
    crossings = sum(a <= 0 < b for a, b in zip(values, values[1:]))
    assert crossings == pytest.approx(frequency * count / rate, abs=1)


@pytest.mark.parametrize('offset', [1, 17, 66, 1000, 4350, 4409])
def test_register_phase_and_edge_envelope_survive_saved_partial_note(offset):
    full = render_register_tone(VALUE, 4410, 22050)
    tail = render_register_tone(VALUE, 4410 - offset, 22050,
                                start_frame=offset, total_frames=4410)
    assert tail == full[2 * offset:]


@pytest.mark.parametrize('rate', [8000, 22050, 48000])
@pytest.mark.parametrize('elapsed', [1, 7, 13, 79])
def test_native_frame_domain_restoration_rounds_absolute_endpoints_once(rate, elapsed):
    class Sink:
        sample_rate = rate
        clips = []

        def firmware_pcm_clip(self, pcm, input_rate, **kwargs):
            assert input_rate == rate
            assert kwargs == dict(channel='ot715-ial-tone', transition_ms=SHORT_TRANSITION_MS)
            self.clips.append(pcm)

    output = Sink()
    tone = object.__new__(IALTone)
    tone.machine = SimpleNamespace(host_audio=output)
    ticks = 432
    tone._emit(VALUE, ticks)
    tone._emit(VALUE, ticks - elapsed, elapsed_ticks=elapsed)
    offset = round(Fraction(elapsed * rate * 3, 5200))
    assert output.clips[1] == output.clips[0][2 * offset:]
    assert len(output.clips[0]) // 2 == round(Fraction(ticks * rate * 3, 5200))
    assert tone.output_error is None


def test_note_rest_and_final_disable_have_no_sample_jump_or_extra_duration():
    note = render_register_tone(VALUE, 6106, 22050)
    rest = render_register_tone(VALUE & 0x7FFF, 814, 22050)
    assert len(note) == 6106 * 2 and len(rest) == 814 * 2
    assert not any(rest) and note[-2:] == rest[:2] == b'\0\0'


@pytest.mark.parametrize('value', [0, VALUE, 0x8CE6, 0x9597])
def test_host_transitions_apply_to_all_register_notes_and_rests(value):
    calls = []
    output = SimpleNamespace(sample_rate=22050,
        firmware_pcm_clip=lambda pcm, rate, **options: calls.append((pcm, rate, options)))
    tone = object.__new__(IALTone)
    tone.machine = SimpleNamespace(host_audio=output)
    tone._emit(value, 80)
    assert tone.output_error is None and len(calls) == 1
    pcm, rate, options = calls[0]
    assert options == dict(channel='ot715-ial-tone', transition_ms=SHORT_TRANSITION_MS)
    assert pcm[:2] == pcm[-2:] == bytes(2)
    assert len(pcm) == 2 * round(Fraction(80 * rate * 3, 5200))
