"""Native tone intervals retain their pitch/phase while host cutoffs are smooth."""
from fractions import Fraction
import struct
from types import SimpleNamespace

import pytest

from ot715.tone import IALTone, register_cycle, register_frequency, render_register_tone
from phoneemu.audio.host import SHORT_TRANSITION_MS


VALUE = 0x8000 | 14773  # Original 440-Hz divider encoding, not a host frequency.


@pytest.mark.parametrize('rate', [8000, 22050, 48000, 96000])
def test_register_tone_reaches_zero_and_preserves_steady_wave_and_pitch(rate):
    count = rate // 5
    values = struct.unpack('<' + 'h' * count, render_register_tone(VALUE, count, rate))
    assert values[0] == values[-1] == 0
    frequency = register_frequency(VALUE)
    assert max(abs(value) for value in values) <= round(32767 * 0.8)
    # The live interpolated cycle and finite route must describe the same
    # oscillator, including phase, without making a recorded-waveform fixture.
    cycle = struct.unpack('<2048h', register_cycle(VALUE, rate))
    for index in range(rate // 100, count - rate // 100, 31):
        position = (frequency * index / rate % 1) * len(cycle)
        left = int(position)
        expected = cycle[left] + (cycle[(left + 1) % len(cycle)] - cycle[left]) * (position - left)
        assert values[index] == pytest.approx(expected, abs=8)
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


@pytest.mark.parametrize('after_due', [0, 1, 800])
def test_enabled_native_note_restores_held_output_even_past_predicted_deadline(after_due):
    calls=[]
    output = SimpleNamespace(sample_rate=22050,firmware_oscillator=lambda *a,**k:calls.append((a,k)))
    tone=object.__new__(IALTone)
    tone.machine=SimpleNamespace(host_audio=output,time=432+after_due)
    tone.active,tone.note_origin,tone.note_due,tone.last_control=True,0,432,VALUE
    validations=[]
    tone.validate=lambda:validations.append(True)
    before=(tone.active,tone.note_origin,tone.note_due,tone.last_control)
    tone.resume_audio()
    assert validations == [True] and len(calls)==1
    args,options=calls[0]
    assert args==(b'',22050)
    assert options['frequency']==register_frequency(VALUE)
    assert options['start_frame']==round(Fraction((432+after_due)*22050*3,5200))
    assert options['channel']=='ot715-ial-tone' and options['transition_ms']==SHORT_TRANSITION_MS
    assert (tone.active,tone.note_origin,tone.note_due,tone.last_control)==before
    assert tone.output_error is None


def test_disabled_native_rest_does_not_restore_an_expired_oscillator():
    output=SimpleNamespace(sample_rate=22050,
        firmware_oscillator=lambda *a,**k:pytest.fail('Disabled register resumed sound'))
    tone=object.__new__(IALTone)
    tone.machine=SimpleNamespace(host_audio=output,time=500)
    tone.active,tone.note_origin,tone.note_due,tone.last_control=True,0,432,VALUE&0x7FFF
    tone.validate=lambda:None
    tone.resume_audio()


def test_headless_native_note_keeps_original_finite_pcm_route():
    clips=[]
    output=SimpleNamespace(sample_rate=22050,config={'playback':False},
        firmware_oscillator=lambda *a,**k:pytest.fail('Headless note requested held host output'),
        firmware_pcm_clip=lambda pcm,rate,**k:clips.append(pcm))
    tone=object.__new__(IALTone)
    tone.machine=SimpleNamespace(host_audio=output)
    tone._emit(VALUE,432)
    assert clips==[render_register_tone(VALUE,round(Fraction(432*22050*3,5200)),22050)]
    assert tone.output_error is None
