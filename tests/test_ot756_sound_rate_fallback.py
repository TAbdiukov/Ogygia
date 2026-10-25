"""Bounded host synthesis fallback never changes the decoded native score."""
from dataclasses import replace
from hashlib import sha256

import pytest

from ot756.sound_formats import decode,render
from ot756.sound_inspection import inspect_image
from phoneemu.audio import additive
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_sound_formats import score,wav_bytes
from test_ot756_external_link import link_machine  # noqa:F401
from test_ot756_sound import sound_machine  # noqa:F401
from test_ot756_sound_interruptions import (play,ready_completion,
    deliver_completion,consume_completion,close)
from ot756 import sound

WORK_ERROR='Additive rendering exceeds bounded oscillator work'


class CustomWorkError(ValueError):
    pass


def dense_payload(firmware):
    row=next(r for r in inspect_image(firmware.read_bytes())if r['file_id']==0x80000145)
    assert row['issue']is None
    data=row['payload']
    assert sha256(data).hexdigest()=='c5e37ed60039fdec11a646d3e7712facc9cc0e7207af61e97d6c5b34684c558c'
    return data


def native_renderer():
    if additive.backend()!='native segmented oscillators':
        pytest.skip('Optional native additive helper required for this dense-score positive')


def test_actual_dense_logical_midi_renders_at_half_rate_without_changing_work_cap(firmware):
    native_renderer();audio=decode(dense_payload(firmware));before=audio
    assert len(audio.notes)==2320 and audio.duration_us==45283203
    assert additive.MAX_WORK==50_000_000
    pcm,rate=render(audio,22050)
    assert rate==11025 and len(pcm)==2*round(audio.duration_us*rate/1_000_000)
    assert any(pcm)and audio==before and additive.MAX_WORK==50_000_000


def test_actual_native_stream_fallback_keeps_duration_deadline_and_completion(sound_machine,firmware):
    native_renderer();m=sound_machine;data=dense_payload(firmware);decoded=decode(data)
    sound.configure_host(m,dict(playback=False,wav_dump=True,sample_rate=22050))
    row=play(m,data);output=m.host_audio
    assert row['format']=='Standard MIDI'and row['reason']==0
    assert row['duration_us']==decoded.duration_us
    assert row['due']==row['started_ticks']+(decoded.duration_us*sound.RATE+999999)//1_000_000
    assert output.sample_rate==22050 and output.counts['firmware_pcm']==1
    assert output.recent[-1]['input_sample_rate']==11025
    assert output.frames_written==2*round(decoded.duration_us*11025/1_000_000)
    assert sound.take_host_error(m)is None
    ready_completion(m);deliver_completion(m);consume_completion(m)
    assert row['phase']=='complete'and row['data']==data
    close(m);sound.close_host(m)


def test_fallback_rebuilds_nyquist_partials_preserving_pitch_gate_and_source(monkeypatch):
    audio=decode(score());audio=replace(audio,notes=(replace(audio.notes[0],pitch=100),))
    before=audio;calls=[]
    def bounded(voices,rate,duration):
        calls.append((rate,duration,voices))
        if rate!=8000:raise ValueError(WORK_ERROR)
        return bytes(2*round(duration*rate/1_000_000))
    monkeypatch.setattr(additive,'render_additive',bounded)
    pcm,rate=render(audio)
    assert rate==8000 and len(pcm)==2*round(audio.duration_us*rate/1_000_000)
    assert [r for r,_,_ in calls]==[22050,11025,8000]
    assert [len(v[0].partials)for _,_,v in calls]==[3,2,1]
    frequency=440*2**((100-69)/12)
    for selected,duration,voices in calls:
        assert duration==audio.duration_us and voices[0].partials[0].frequency==frequency
        assert voices[0].start==audio.notes[0].start_us/1_000_000
        assert voices[0].gate==audio.notes[0].duration_us/1_000_000
        assert all(p.frequency<selected/2 for p in voices[0].partials)
    assert audio==before


@pytest.mark.parametrize('requested,expected',((96000,[96000,48000,24000,12000,8000]),
    (8000,[8000]),(8001,[8001,8000]),(11025,[11025,8000])))
def test_exact_work_failure_has_finite_floor_and_never_raises_the_cap(monkeypatch,requested,expected):
    rates=[]
    def refused(voices,rate,duration):rates.append(rate);raise ValueError(WORK_ERROR)
    monkeypatch.setattr(additive,'render_additive',refused)
    with pytest.raises(ValueError,match='bounded oscillator work'):render(decode(score()),requested)
    assert rates==expected and additive.MAX_WORK==50_000_000


@pytest.mark.parametrize('error',(ValueError('different renderer refusal'),
    ValueError(WORK_ERROR+'!'),RuntimeError(WORK_ERROR),CustomWorkError(WORK_ERROR)))
def test_unrelated_error_is_not_retried_or_hidden(monkeypatch,error):
    calls=[]
    def failed(*args):calls.append(True);raise error
    monkeypatch.setattr(additive,'render_additive',failed)
    with pytest.raises(type(error))as caught:render(decode(score()))
    assert caught.value is error and calls==[True]


def test_python_fallback_work_failure_is_not_retried_at_other_rates(monkeypatch):
    audio=decode(score());audio=replace(audio,duration_us=50_000_000,
        notes=(replace(audio.notes[0],program=32,duration_us=50_000_000),))
    calls=[]
    def no_native(voices,rate,duration):calls.append(rate);return None
    monkeypatch.setattr(additive,'render_additive',no_native)
    with pytest.raises(ValueError,match='Python sound rendering work bound exceeded'):render(audio)
    assert calls==[22050]


def test_pcm_source_bytes_and_rate_ignore_unused_host_rate_without_synthesis(monkeypatch):
    data=wav_bytes(b'\0\x40\x80\xFF',width=1,rate=8000);audio=decode(data)
    def forbidden(*args):pytest.fail('PCM source attempted host additive synthesis')
    monkeypatch.setattr(additive,'render_additive',forbidden)
    assert render(audio,True)==(audio.pcm,8000)
    assert render(audio,999999)==(audio.pcm,8000)


def test_normal_synthesis_keeps_requested_rate_and_one_call(monkeypatch):
    audio=decode(score());calls=[]
    def actual(voices,rate,duration):
        calls.append((voices,rate,duration));return bytes(2*round(duration*rate/1_000_000))
    monkeypatch.setattr(additive,'render_additive',actual)
    pcm,rate=render(audio,16000)
    assert rate==16000 and len(pcm)==16000 and len(calls)==1
