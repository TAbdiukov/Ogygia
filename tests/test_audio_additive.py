"""Native arithmetic equivalence, bounds and complete optional fallback."""
import ctypes
from array import array
from dataclasses import replace
import math
import os
from pathlib import Path
import struct

import pytest

from phoneemu.audio import additive as module
from phoneemu.audio.additive import Partial, Voice, render_additive


def test_external_generated_mix_keeps_wide_cancellation_until_final_quantization(native):
    rate, duration = 8000, 100000
    voice = Voice(0, .08, .001, .005, 32000, (Partial(200, 2, .1, sustain=1),))
    initial = array('d')
    for i in range(round(duration * rate / 1_000_000)):
        time = i / rate
        envelope = min(1., time / voice.attack)
        if time > voice.gate:
            envelope *= math.exp(-(time - voice.gate) / voice.release)
        signal = 64000 * envelope * math.sin(math.tau * 200 * time)
        initial.append(30000 - signal)
    assert max(initial) > 32767 and min(initial) < -32768
    result = memoryview(render_additive((voice,), rate, duration, initial_mix=initial)).cast('h')
    assert max(abs(value - 30000) for value in result) <= 1


@pytest.mark.parametrize('initial', [[], array('f', [0.]*800),
                                   array('d', [math.nan]*800),
                                   array('d', [float('inf')]*800),
                                   array('d', [2.**32]*800), array('d', [0.]*799)])
def test_invalid_external_wide_mix_rejected_before_native_work(initial):
    with pytest.raises(ValueError, match='initial mix'):
        render_additive((), 8000, 100000, initial_mix=initial)


@pytest.fixture
def native(monkeypatch):
    filename = os.environ.get('PHONEEMU_AUDIO_TEST_DLL')
    if filename:
        from phoneemu import native_hooks
        monkeypatch.setattr(native_hooks, '_candidate_paths', lambda: iter([Path(filename)]))
    module._library.cache_clear()
    library = module._library()
    if library is None:
        pytest.skip('Build the optional native audio arithmetic helper')
    yield library
    module._library.cache_clear()


def reference(voices, rate, duration):
    count = round(duration*rate/1_000_000)
    mixed = [0.0]*count
    for voice in voices:
        first, last = module._extent(voice, rate, count)
        for i in range(first, last):
            time = i/rate-voice.start
            envelope = min(1.0, time/voice.attack)
            if time > voice.gate:
                envelope *= math.exp(-(time-voice.gate)/voice.release)
            value = sum(p.amplitude * (p.sustain+(1-p.sustain)*math.exp(
                -max(0.0,time-p.hold)/p.decay))*math.sin(math.tau*p.frequency*time)
                for p in voice.partials)
            mixed[i] += voice.gain*value*envelope
    return [max(-32768,min(32767,round(x))) for x in mixed]


@pytest.mark.parametrize('rate',[8000,22050,48000,96000])
@pytest.mark.parametrize('fraction',[0.0,0.5,0.5000000001])
def test_segment_resets_hold_gate_and_fractional_onsets_match_scalar(native,rate,fraction):
    start = (13+fraction)/rate
    voices = (
        Voice(start,.071,.003,.006,12000,
            (Partial(261.7,1,.045),Partial(817.4,.36,.004,.012))),
        Voice(.024,.125,.015,.019,9000,
            (Partial(440,1,.08,sustain=.65),Partial(1320,-.23,.018,sustain=.65))),
    )
    result = list(memoryview(render_additive(voices,rate,240000)).cast('h'))
    expected = reference(voices,rate,240000)
    assert len(result)==len(expected)
    assert max(abs(a-b) for a,b in zip(result,expected))<=1


def test_mixing_saturates_after_voices_and_quantization_ties_are_even(native):
    values = (0.5,1.5,2.5,-.5,-1.5,-2.5,32766.5,32767.5,-32767.5,-32768.5)
    input_data=(ctypes.c_double*len(values))(*values)
    output=(ctypes.c_short*len(values))()
    assert native.phoneemu_audio_quantize(input_data,output,len(values))==0
    assert list(output)==[max(-32768,min(32767,round(x))) for x in values]
    voice=Voice(0,.1,.001,.005,32768,(Partial(250,16,.2),))
    pcm=render_additive((voice,voice),22050,150000)
    values=memoryview(pcm).cast('h')
    assert 32767 in values and -32768 in values


def test_absent_native_helper_returns_none_without_clock_or_output_mutation(monkeypatch):
    monkeypatch.setattr(module,'_library',lambda:None)
    voice=Voice(0,.1,.01,.01,12000,(Partial(440,1,.1),))
    assert render_additive((voice,),22050,200000) is None


@pytest.mark.parametrize('duration', [1, 1000, 170000, 170001])
def test_clip_end_onset_never_submits_an_out_of_bounds_native_segment(monkeypatch, duration):
    class EmptyMix:
        def phoneemu_audio_mix_segment(self, *args):
            raise AssertionError('A voice at the clip end has no samples to mix')

        def phoneemu_audio_quantize(self, samples, output, count):
            assert count == round(duration * 22050 / 1_000_000)
            assert all(value == 0 for value in samples)
            return 0

    monkeypatch.setattr(module, '_library', lambda: EmptyMix())
    voice = Voice(duration / 1_000_000, .1, .01, .01, 12000, (Partial(440, 1, .1),))
    assert render_additive((voice,), 22050, duration) == bytes(2 * round(duration * 22050 / 1_000_000))


@pytest.mark.parametrize('field,value',[
    ('start',-1),('start',math.nan),('gate',0),('attack',0),('release',0),
    ('gain',math.inf),('partials',()),
])
def test_invalid_voices_are_rejected_before_native_execution(monkeypatch,field,value):
    monkeypatch.setattr(module,'_library',lambda:(_ for _ in ()).throw(AssertionError('loaded invalid voice')))
    voice=replace(Voice(0,.1,.01,.01,12000,(Partial(440,1,.1),)),**{field:value})
    with pytest.raises(ValueError): render_additive((voice,),22050,200000)


@pytest.mark.parametrize('field,value',[
    ('frequency',0),('frequency',11025),('amplitude',math.nan),('decay',0),
    ('hold',-1),('sustain',2),
])
def test_invalid_partials_cannot_enter_native_sample_loop(field,value):
    partial=replace(Partial(440,1,.1),**{field:value})
    with pytest.raises(ValueError): render_additive((Voice(0,.1,.01,.01,12000,(partial,)),),22050,200000)


def test_bounded_work_and_score_duration_stop_before_allocation():
    voice=Voice(0,60,.01,1,12000,tuple(Partial(440+i,1,10) for i in range(16)))
    with pytest.raises(ValueError,match='work'): render_additive((voice,),96000,60_000_000)
    with pytest.raises(ValueError,match='duration'): render_additive((voice,),22050,60_000_001)


def test_native_bounds_and_nan_quantizer_reject_without_invented_samples(native):
    samples=(ctypes.c_double*1)(math.nan)
    output=(ctypes.c_short*1)(23)
    assert native.phoneemu_audio_quantize(samples,output,1)==2
    assert output[0]==23
    oscillator=(module._Oscillator*1)()
    assert native.phoneemu_audio_mix_segment(samples,2049,oscillator,1,1,1,0,1,1)==1


def test_all_original_seq_scores_match_python_renderer(native,monkeypatch):
    filename=os.environ.get('OT715_FIRMWARE')
    if not filename: pytest.skip('Set OT715_FIRMWARE to the external supported raw image')
    from ot715.melody_resources import MelodyResources
    from ot715.approximate_synthesis import render_approximate_sequence
    from ot715.sequence import decode_pitch_table
    raw=Path(filename).read_bytes(); resources=MelodyResources(raw)
    pitch=decode_pitch_table(raw[0x5EA72A:0x5EA742])
    for resource in resources.resources:
        if resource.data[:4]!=b'.SEQ': continue
        descriptor=resource.source.to_bytes(4,'little')+bytes.fromhex('01010002ffff0100')
        score=resources.plan(descriptor,approximate=True).score
        with monkeypatch.context() as context:
            context.setattr(module,'_library',lambda:None)
            original=render_approximate_sequence(score,pitch_table=pitch)
        actual=render_approximate_sequence(score,pitch_table=pitch)
        assert len(actual)==len(original)
        a,b=memoryview(actual).cast('h'),memoryview(original).cast('h')
        assert max(abs(x-y) for x,y in zip(a,b))<=1,resource.filename
