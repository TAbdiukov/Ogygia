"""Payload-driven best-effort audio, without firmware/transport success claims."""
import io
import math
import struct
import wave

import pytest

from ot756.sound_formats import decode,midi,render


def vlq(value):
    result=[value&127];value>>=7
    while value:result.insert(0,128|(value&127));value>>=7
    return bytes(result)


def track(events):
    raw=b''.join(vlq(delta)+event for delta,event in events)
    return b'MTrk'+len(raw).to_bytes(4,'big')+raw


def smf(*tracks,division=480):
    return b'MThd'+struct.pack('>IHHH',6,0 if len(tracks)==1 else 1,len(tracks),division)+b''.join(tracks)


def score(pitch=69,duration=480):
    return smf(track(((0,bytes((0x90,pitch,100))),(duration,bytes((0x80,pitch,0))),(0,b'\xff\x2f\0'))))


def test_midi_pitch_gate_velocity_and_header_timebase_are_authoritative():
    audio=midi(score())
    assert audio.duration_us==500000 and audio.format=='Standard MIDI'
    assert len(audio.notes)==1
    note=audio.notes[0]
    assert (note.pitch,note.velocity,note.start_us,note.duration_us,note.volume)==(69,100,0,500000,100)
    assert decode(score(),seq_tick_us=1)==decode(score(),seq_tick_us=999999)


def test_format1_tempo_track_changes_time_without_accumulated_rounding():
    tempo=track(((0,b'\xff\x51\3\x07\xa1\x20'),(480,b'\xff\x51\3\x0f\x42\x40'),(480,b'\xff\x2f\0')))
    notes=track(((0,b'\x90\x45\x64'),(960,b'\x80\x45\0'),(0,b'\xff\x2f\0')))
    audio=decode(smf(tempo,notes))
    assert audio.duration_us==audio.notes[0].duration_us==1500000


def test_running_status_polyphony_and_velocity_zero_note_off():
    audio=decode(smf(track(((0,b'\x90\x45\x64'),(0,b'\x48\x64'),
                            (480,b'\x45\0'),(0,b'\x48\0'),(0,b'\xff\x2f\0')))))
    assert [n.pitch for n in audio.notes]==[69,72]
    assert all(n.start_us==0 and n.duration_us==500000 for n in audio.notes)


def test_original_midi_program_volume_expression_and_sustain_values_override_defaults():
    audio=decode(smf(track(((0,b'\xc0\x08'),(0,b'\xb0\x07\x20'),(0,b'\xb0\x0b\x40'),
        (0,b'\x90\x45\x64'),(120,b'\xb0\x40\x7f'),(120,b'\x80\x45\0'),
        (240,b'\xb0\x40\0'),(0,b'\xff\x2f\0')))))
    assert (audio.notes[0].program,audio.notes[0].volume,audio.notes[0].duration_us)==(8,16,500000)


@pytest.mark.parametrize('data',(
    b'',b'not a sound',b'MThd',b'MThd'+bytes(10),
    score()[:-1],score()+b'junk',score().replace(b'MTrk',b'wrong',1),
    smf(track(((0,b'\x45\x64'),(0,b'\xff\x2f\0')))),
    smf(track(((0,b'\xff\x51\3\0\0\0'),(0,b'\xff\x2f\0')))),
    smf(track(((0,b'\x90\x45\xff'),(0,b'\xff\x2f\0')))),
    smf(track(((0,b'\x90\x45\x64'),))),
    smf(track(((0,b'\xf0\x7f'),))),
    smf(track(((0,b'\x90\x45\x64'),(480,b'\x80\x45\0'),(0,b'\xff\x2f\0'))),division=0xE728),
    smf(track(((0,b'\x90\x45\x64'),(480*121,b'\x80\x45\0'),(0,b'\xff\x2f\0')))),
))
def test_unknown_truncated_or_out_of_bound_payloads_are_never_guessed_pcm(data):
    with pytest.raises(ValueError):decode(data)


@pytest.mark.parametrize('value',(bytearray(score()),memoryview(score()),1,None))
def test_decoder_requires_owned_immutable_payload_bytes(value):
    with pytest.raises(ValueError):decode(value)


def wav_bytes(samples,*,rate=16000,channels=1,width=2):
    out=io.BytesIO()
    with wave.open(out,'wb') as stream:
        stream.setnchannels(channels);stream.setsampwidth(width);stream.setframerate(rate)
        stream.writeframes(samples)
    return out.getvalue()


def test_wave_rate_width_samples_and_channel_order_override_synthesis_defaults():
    raw=struct.pack('<hhhh',1000,-1000,3000,1000)
    audio=decode(wav_bytes(raw,channels=2))
    assert audio.sample_rate==16000 and audio.duration_us==125
    assert render(audio,22050)==(struct.pack('<hh',0,2000),16000)


def test_unsigned8_wave_is_biased_from_its_actual_header():
    audio=decode(wav_bytes(bytes((0,128,255)),width=1,rate=8000))
    assert audio.pcm==struct.pack('<hhh',-32768,0,32512) and audio.sample_rate==8000


@pytest.mark.parametrize('width,channels,rate',((3,1,16000),(2,3,16000),(2,1,4000)))
def test_unimplemented_wave_layouts_decline_explicitly(width,channels,rate):
    with pytest.raises(ValueError):decode(wav_bytes(bytes(width*channels),width=width,channels=channels,rate=rate))


@pytest.mark.parametrize('rate',(8000,22050))
def test_midi_render_produces_real_bounded_pcm_at_payload_pitch(rate):
    pcm,actual_rate=render(decode(score()),rate)
    assert actual_rate==rate and len(pcm)==round(rate/2)*2
    samples=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
    assert max(samples)>100 and min(samples)<-100
    start=round(rate*.05);end=round(rate*.2)
    def energy(frequency):
        return abs(sum(complex(math.cos(-math.tau*frequency*i/rate),math.sin(-math.tau*frequency*i/rate))*samples[i]
                       for i in range(start,end)))
    assert energy(440)>5*energy(660)


def test_ignored_midi_metadata_counts_toward_the_same_parser_work_bound(monkeypatch):
    from ot756 import sound_formats
    monkeypatch.setattr(sound_formats,'MAX_EVENTS',2)
    data=smf(track(((0,b'\xff\x01\0'),(0,b'\xff\x01\0'),(0,b'\xff\x2f\0'))))
    with pytest.raises(ValueError,match='event bound'):decode(data)


@pytest.mark.parametrize('change',('negative-time','note-time','program','volume','pcm-rate'))
def test_host_renderer_refuses_unbounded_or_inconsistent_score_metadata(change):
    from dataclasses import replace
    from ot756.sound_formats import Audio
    audio=decode(score());note=audio.notes[0]
    if change=='negative-time':audio=replace(audio,duration_us=-1)
    elif change=='note-time':audio=replace(audio,notes=(replace(note,start_us=500000),))
    elif change=='program':audio=replace(audio,notes=(replace(note,program=True),))
    elif change=='volume':audio=replace(audio,notes=(replace(note,volume=128),))
    else:audio=Audio('WAVE PCM',1,pcm=b'\0\0',sample_rate=0)
    with pytest.raises(ValueError):render(audio)


def ial(payload,tempo=60,volume=11):
    return b'.IAL'+len(payload).to_bytes(2,'little')+b'\x10\x20'+((tempo<<6)|volume).to_bytes(2,'big')+payload


def seq(payload):
    return b'.SEQ'+b'\x1e\0\1'+((len(payload)+8)//2).to_bytes(3,'little')+bytes(2)+payload


def test_header_identified_ial_reuses_only_pure_tempo_pitch_and_volume_decode():
    audio=decode(ial(bytes((0x10,0x40,0x0F))))
    assert audio.format=='OT IAL' and audio.duration_us==1000000
    note=audio.notes[0]
    assert (note.pitch,note.volume,note.start_us,note.duration_us)==(60,93,0,1000000)
    assert 'header tempo' in audio.timing


def test_header_identified_seq_uses_supplied_absolute_tick_and_native_note_fields():
    # Synthetic type1 section; no OT715 image, mailbox, pitch table or resource.
    payload=struct.pack('<6H',(8<<9)|3,(70<<9)|4,(69<<9)|2,(10<<6)|63,(10<<5)|0x16,0x01FE)
    audio=decode(seq(payload),seq_tick_us=7000);note=audio.notes[0]
    assert audio.format=='OT SEQ' and audio.duration_us==70000
    assert (note.pitch,note.program,note.volume,note.velocity,note.duration_us)==(69,8,70,127,70000)
    assert decode(seq(payload)).duration_us==100000 and 'provisional' in audio.timing


@pytest.mark.parametrize('payload',(b'.IAL',ial(b'\x10'),b'.SEQ'+bytes(12),seq(b'\x17\0\xfe\1')))
def test_header_bridge_unknown_commands_and_truncations_decline(payload):
    with pytest.raises(ValueError):decode(payload)
