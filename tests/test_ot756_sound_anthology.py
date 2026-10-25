"""Offline export, original resource bounds and sample-exact container checks."""
from array import array
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys

import pytest

from ot756.sound_formats import Audio,Note,midi,midi_offline,render
from ot756.sound_inspection import inspect_library,_factory_sounds,InspectionError
from ot756.sound_anthology import (export_score,render_score,chapter_text,mux_verify,
                                   build_anthology,REPAIRS)
from test_ot756_machine import firmware  # noqa:F401


@pytest.fixture
def native_renderer():
    from phoneemu.audio.additive import _library
    if _library() is None:pytest.skip('Optional native additive helper is required for offline PCM comparisons')


@pytest.fixture
def media_tools():
    filename=os.environ.get('OT756_FFMPEG')
    if not filename:pytest.skip('Set OT756_FFMPEG for external media-tool checks')
    ffmpeg=Path(filename)
    ffprobe=ffmpeg.with_name('ffprobe'+ffmpeg.suffix)
    assert ffmpeg.is_file() and ffprobe.is_file(),'Explicit media tools must exist'
    return ffmpeg,ffprobe


def test_all_link_members_resolve_complete_native_files(firmware):
    raw=firmware.read_bytes();files=inspect_library(raw)
    assert len(files)==len({r['file_id']for r in files})==78
    kinds=Counter('MIDI'if r['payload'].startswith(b'MThd')else 'AMR'if r['payload'].startswith(b'#!AMR\n')
        else 'WAVE'if r['payload'].startswith(b'RIFF')else 'MP3'for r in files)
    assert kinds=={'MIDI':55,'AMR':16,'WAVE':3,'MP3':4}
    factory=[r for r in files if r['source']=='factory ROM filesystem']
    assert len(factory)==34
    assert [r for r in factory if r['file_id']==0x90A1A122][0]['size']==5030
    for r in factory:
        assert r['payload']==raw[r['payload_offset']:r['payload_offset']+r['size']]
    for r in files:
        if r['payload'].startswith(b'MThd'):
            score,repair=export_score(r['file_id'],r['payload'])
            assert score.duration_us>0 and score.notes
            assert (repair is not None)==(r['file_id']in REPAIRS)
    assert sha256(firmware.read_bytes()).digest()==sha256(raw).digest()


@pytest.mark.parametrize('offset',[0x92D334,0x92D338,0x92D33C,0x92D340,0x92D330,
                                  0x92D3D0,0x92D3D4,0x92D3D8])
def test_factory_group_offset_record_and_extent_mutations_reject(firmware,offset):
    raw=bytearray(firmware.read_bytes());raw[offset]^=0x80
    with pytest.raises(InspectionError):_factory_sounds(bytes(raw))


@pytest.mark.parametrize('kind',['short','wrong','mutable'])
def test_library_identity_gate_precedes_output(firmware,tmp_path,kind):
    raw=firmware.read_bytes()
    candidate=raw[:-1]if kind=='short'else bytes(len(raw))if kind=='wrong'else bytearray(raw)
    with pytest.raises(ValueError):build_anthology(candidate,tmp_path/'no-output','absent','absent')
    assert not list(tmp_path.iterdir())


def vlq(value):
    result=bytearray([value&127]);value>>=7
    while value:result.insert(0,128|(value&127));value>>=7
    return bytes(result)


def score_bytes(tracks=1,ticks=240):
    track=b'\x00\x90\x3C\x64'+vlq(ticks)+b'\x80\x3C\x00\x00\xFF\x2F\x00'
    return b'MThd'+struct.pack('>IHHH',6,0 if tracks==1 else 1,tracks,120)+(b'MTrk'+len(track).to_bytes(4,'big')+track)*tracks


def test_explicit_offline_limits_do_not_change_runtime_track_or_duration_caps():
    with pytest.raises(ValueError):midi(score_bytes(17))
    assert len(midi_offline(score_bytes(17)).notes)==17
    with pytest.raises(ValueError,match='sixty seconds'):midi(score_bytes(ticks=30000))
    score=midi_offline(score_bytes(ticks=30000))
    assert score.duration_us==125_000_000 and score.notes[0].duration_us==125_000_000
    with pytest.raises(ValueError):midi_offline(score_bytes(17),max_tracks=16)


@pytest.mark.parametrize('limits',[dict(max_tracks=True),dict(max_tracks=65),dict(max_events=262145),
    dict(max_notes=32769),dict(max_duration_us=600000001)])
def test_offline_policy_is_finite_and_typed(limits):
    with pytest.raises(ValueError):midi_offline(score_bytes(),**limits)


def test_repairs_require_exact_id_hash_and_span_and_keep_runtime_strict(firmware):
    files={r['file_id']:r for r in inspect_library(firmware.read_bytes())}
    for fid in REPAIRS:
        data=files[fid]['payload']
        with pytest.raises(ValueError):midi(data)
        score,repair=export_score(fid,data)
        assert len(score.notes)>0 and repair['original_sha256']==sha256(data).hexdigest()
        assert repair['native_equivalent']==(fid==0x80000143)
        with pytest.raises(ValueError):export_score(fid,data[:-1])
        with pytest.raises(ValueError):export_score(42,data)


@pytest.mark.parametrize('chunk',[167,2049,8001,16000])
def test_windowed_render_is_exact_full_model_pcm_for_overlapping_fractional_notes(chunk,native_renderer):
    audio=Audio('Standard MIDI',3_500_001,(Note(0,60,0,100,100,8001,2500000),
        Note(1,65,40,90,127,333333,2800000),Note(2,74,70,67,42,1500000,500000)))
    full,rate=render(audio,8000)
    assert render_score(audio,8000,chunk_frames=chunk)==full


def test_long_sustain_keeps_absolute_phase_attack_release_and_chunk_independence(native_renderer):
    note=Note(0,60,40,100,90,333333,114000000)
    audio=Audio('Standard MIDI',115000000,(note,))
    pcm=render_score(audio,8000,chunk_frames=8000)
    assert pcm==render_score(audio,8000,chunk_frames=12345)
    values=array('h');values.frombytes(pcm)
    if sys.byteorder!='little':values.byteswap()
    frequency=440*2**((60-69)/12);gain=5000*(100/127)*(90/127)
    for frame in (8001,400003,904001,915000):
        age=frame/8000-note.start_us/1e6
        expected=gain*min(1,age/.004)*math.exp(-max(0,age-114)/.025)*sum(
            level*math.sin(math.tau*frequency*k*age)*(.65+.35*math.exp(-age/1.2))
            for k,level in ((1,.65),(2,.3),(3,.2),(4,.1)))
        assert abs(values[frame]-round(expected))<=1


def test_dense_window_splits_before_computation_without_changing_pcm_or_work_cap(monkeypatch,native_renderer):
    from phoneemu.audio import additive
    audio=Audio('MIDI',3000000,tuple(Note(i,48+i,40,80,90,33333,2500000)for i in range(4)))
    expected=render_score(audio,8000,chunk_frames=16000)
    monkeypatch.setattr(additive,'MAX_WORK',160000)  # Stricter fixture bound, never a raised runtime cap.
    stats={};actual=render_score(audio,8000,chunk_frames=16000,stats=stats)
    assert actual==expected and stats['splits']>0 and stats['windows']>2
    assert stats['largest_window_work']<=stats['max_window_work']==160000


@pytest.mark.parametrize('change',[dict(rate=7999),dict(chunk_frames=0),dict(chunk_frames=16001)])
def test_offline_renderer_rejects_invalid_window_policy(change):
    args=dict(rate=8000,chunk_frames=8000);args.update(change)
    with pytest.raises(ValueError):render_score(Audio('MIDI',1000000),**args)


def test_actual_chapters_escaping_gaps_and_lossless_pcm_roundtrip(media_tools,tmp_path):
    ffmpeg,ffprobe=media_tools;rate=8000
    a=array('h',[0]*8137);a[0]=1234;a[-1]=-2345
    b=array('h',[0]*4003);b[0]=3456;b[-1]=-4567
    if sys.byteorder!='little':a.byteswap();b.byteswap()
    pcm=a.tobytes()+bytes(rate*2)+b.tobytes()
    raw=tmp_path/'input.s16le';raw.write_bytes(pcm)
    rows=[dict(title='A=;#\\\nline',start_sample=0,end_sample=16137),
          dict(title='Б конец',start_sample=16137,end_sample=20140)]
    meta=tmp_path/'chapters.ffmetadata';meta.write_text(chapter_text(rows,rate),encoding='utf-8',newline='\n')
    result=mux_verify(raw,meta,tmp_path/'test.mka',rows,rate,ffmpeg,ffprobe)
    assert result['samples']==20140 and result['pcm_sha256']==sha256(pcm).hexdigest()
    assert pcm[8137*2:16137*2]==bytes(rate*2)
    assert struct.unpack_from('<h',pcm,16137*2)[0]==3456
    before=(tmp_path/'test.mka').read_bytes()
    with pytest.raises(ValueError):mux_verify(raw,meta,tmp_path/'test.mka',rows,rate,ffmpeg,ffprobe)
    assert (tmp_path/'test.mka').read_bytes()==before


def test_existing_output_rejected_without_changes(firmware,tmp_path):
    before=tmp_path/'keep';before.write_bytes(b'preserve')
    with pytest.raises(ValueError,match='new output'):build_anthology(firmware.read_bytes(),tmp_path,'absent','absent')
    assert before.read_bytes()==b'preserve'


def test_artifact_copy_finds_explicit_source_root_and_missing_input_fails_without_writes(tmp_path):
    root=Path(__file__).resolve().parents[1]
    copy=tmp_path/'render.py';copy.write_bytes((root/'scripts/render_ot756_anthology.py').read_bytes())
    result=subprocess.run([sys.executable,str(copy),str(tmp_path/'missing.bin'),
        '--repo-root',str(root),'--output',str(tmp_path/'no'),'--ffmpeg','absent'],capture_output=True)
    assert result.returncode==1 and not (tmp_path/'no').exists()
