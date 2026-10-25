"""Explicit host-media CLI; never a synthetic native boot/player receipt."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import wave

import pytest

from ot756 import cli,host_media
from ot756.sound_formats import midi
from test_ot756_machine import firmware  # noqa:F401


def vlq(value):
    out=bytearray([value&127]);value>>=7
    while value:out.insert(0,128|(value&127));value>>=7
    return bytes(out)


def smf(ticks=24):
    track=b'\x00\x90\x3C\x64'+vlq(ticks)+b'\x80\x3C\x00\x00\xFF\x2F\x00'
    return b'MThd\x00\x00\x00\x06\x00\x00\x00\x01\x00\x78MTrk'+len(track).to_bytes(4,'big')+track


@pytest.fixture
def host_case(tmp_path,monkeypatch):
    # Declared image-loader fixture for host CLI contracts; no fake phone runs.
    image=tmp_path/'external.bin';image.write_bytes(b'declared image loader input')
    score=tmp_path/'custom.mid';score.write_bytes(smf())
    monkeypatch.setattr(host_media,'load_ot756',lambda path:SimpleNamespace(data=b'declared',sha256='a'*64))
    monkeypatch.setattr(cli,'OT756Machine',lambda *a,**k:pytest.fail('Host MIDI must not construct a CPU/phone'))
    return SimpleNamespace(image=image,score=score,output=tmp_path/'new-output',
        args=[str(image),'--headless','--play-midi',str(score),'--output',str(tmp_path/'new-output')])


@pytest.mark.parametrize('extension',['.mid','.midi','.MID','.MiDi'])
def test_case_insensitive_midi_extensions_capture_without_opening_a_device(host_case,monkeypatch,extension):
    c=host_case;new=c.score.with_suffix(extension)
    if new!=c.score:c.score.rename(new)
    args=[str(new)if arg==str(c.score)else arg for arg in c.args]
    monkeypatch.setattr(host_media.HostAudio,'_open_mixer',lambda *a:pytest.fail('Mute must not open an audio device'))
    assert cli.main(args+['--mute'])==0
    m=json.loads((c.output/'run-manifest.json').read_text())
    assert m['status']=='PASS' and not m['guest_constructed'] and not m['storage_opened']
    assert m['guest_instructions']==0 and not m['requested']['audible']
    assert m['capture']['samples']==2205 and not m['playback_completed']
    assert 'native' in m['scope'] and m['midi']['sha256']==sha256(smf()).hexdigest()


def test_volume_zero_retains_complete_silent_capture(host_case):
    c=host_case
    assert cli.main(c.args+['--volume','0'])==0
    m=json.loads((c.output/'run-manifest.json').read_text())
    with wave.open(str(c.output/'audio.wav'),'rb')as w:pcm=w.readframes(w.getnframes())
    assert len(pcm)==4410 and not any(pcm) and m['requested']['volume']==0 and not m['requested']['audible']


@pytest.mark.parametrize('options',[
    ['--sim'],['--fresh-nvram'],['--read-only-nvram'],['--nvram','phone.nv'],
    ['--config','profile.json'],['--host-set','timing_mode=deterministic'],
    ['--quantum','1000'],['--max-quanta','0'],['--stop-at','KERNEL_ENTRY'],
    ['--lcd-capture'],['--realtime'],['--deterministic'],['--at-list-channels'],
    ['--serial-console','uart0'],['--at-socket','uart0=127.0.0.1:0'],['--at-stdio','uart0']])
def test_guest_and_serial_options_reject_before_output_or_audio(host_case,monkeypatch,options):
    c=host_case
    monkeypatch.setattr(host_media,'HostAudio',lambda *a,**k:pytest.fail('No audio before validation'))
    assert cli.main(c.args+options)==1 and not c.output.exists()


def test_missing_headless_rejects_before_output(host_case):
    c=host_case;args=[a for a in c.args if a!='--headless']
    assert cli.main(args)==1 and not c.output.exists()


@pytest.mark.parametrize('volume',['nan','inf','-1','1.1'])
def test_invalid_volume_rejects_before_output(host_case,volume):
    c=host_case
    assert cli.main(c.args+['--volume',volume])==1 and not c.output.exists()


@pytest.mark.parametrize('kind',['extension','header','truncated','huge','missing'])
def test_invalid_custom_midi_rejects_without_output_or_mutation(host_case,kind):
    c=host_case;args=list(c.args)
    if kind=='extension':
        new=c.score.with_suffix('.wav');c.score.rename(new);args=[str(new)if a==str(c.score)else a for a in args]
    elif kind=='header':c.score.write_bytes(b'not a MIDI')
    elif kind=='truncated':c.score.write_bytes(smf()[:-2])
    elif kind=='huge':c.score.write_bytes(b'MThd'+bytes(1<<20))
    else:c.score.unlink()
    before=c.image.read_bytes()
    assert cli.main(args+['--mute'])==1 and not c.output.exists() and c.image.read_bytes()==before


def test_existing_output_and_input_alias_are_never_overwritten(host_case):
    c=host_case;c.output.mkdir();keep=c.output/'audio.wav';keep.write_bytes(b'private old audio')
    assert cli.main(c.args+['--mute'])==1 and keep.read_bytes()==b'private old audio'


def test_hardlinked_midi_firmware_alias_rejects_before_loader(host_case,monkeypatch):
    c=host_case;c.score.unlink();c.score.hardlink_to(c.image)
    monkeypatch.setattr(host_media,'load_ot756',lambda *a:pytest.fail('Alias must reject before firmware load'))
    before=c.image.read_bytes()
    assert cli.main(c.args+['--mute'])==1 and c.image.read_bytes()==before and not c.output.exists()


def test_renderer_failure_precedes_directory_or_sink_creation(host_case,monkeypatch):
    c=host_case
    monkeypatch.setattr(host_media,'render',lambda *a:(_ for _ in()).throw(ValueError('declared renderer refusal')))
    monkeypatch.setattr(host_media,'HostAudio',lambda *a:pytest.fail('Sink must remain unopened'))
    assert cli.main(c.args+['--mute'])==1 and not c.output.exists()


def test_renderer_capacity_message_subclass_is_not_reclassified(host_case,monkeypatch):
    class CustomError(ValueError):pass
    monkeypatch.setattr(host_media,'render',lambda *a:(_ for _ in()).throw(
        CustomError('Additive rendering exceeds bounded oscillator work')))
    monkeypatch.setattr(host_media,'render_score',lambda *a,**k:pytest.fail('Unrelated renderer errors must propagate'))
    assert cli.main(host_case.args+['--mute'])==1 and not host_case.output.exists()


def test_dense_short_custom_score_uses_bounded_offline_windows_without_raising_live_cap(host_case):
    from phoneemu.audio.additive import _library,MAX_WORK
    if _library()is None:pytest.skip('Native additive helper required for dense offline rendering')
    count=1000
    track=b'\x00\x90\x3C\x40'*count+vlq(720)+b'\x80\x3C\x00'+b'\x00\x80\x3C\x00'*(count-1)+b'\x00\xFF\x2F\x00'
    host_case.score.write_bytes(b'MThd\x00\x00\x00\x06\x00\x00\x00\x01\x00\x78MTrk'+len(track).to_bytes(4,'big')+track)
    assert len(midi(host_case.score.read_bytes()).notes)==count
    assert cli.main(host_case.args+['--mute'])==0
    report=json.loads((host_case.output/'run-manifest.json').read_text())
    assert report['live_limit']=='Additive rendering exceeds bounded oscillator work'
    assert report['offline_windows']['largest_window_work']<=MAX_WORK==50000000
    assert report['capture']['samples']==3*22050


def test_audible_default_waits_for_owned_sound_to_finish_and_closes(host_case,monkeypatch):
    c=host_case;calls=[];sinks=[]
    class Playing:
        def __init__(self,sound):self.sound=sound;self.polls=0
        def get_busy(self):self.polls+=1;return self.polls<4
        def get_sound(self):return self.sound
        def stop(self):calls.append('stop')
    original=host_media.HostAudio
    class Audio(original):
        def __init__(self,*a,**k):super().__init__(*a,**k);sinks.append(self)
        def _play(self,pcm,channel,**kwargs):
            assert self.config['playback'] is True
            sound=object();self.channels[channel]=(Playing(sound),sound)
            self.backend='controlled mixer fixture';self.counts['played']+=1
        def service(self):calls.append('service')
        def close(self):calls.append('close');super().close()
    monkeypatch.setattr(host_media,'HostAudio',Audio)
    monkeypatch.setattr(host_media.time,'sleep',lambda seconds:calls.append('wait'))
    assert cli.main(c.args)==0
    m=json.loads((c.output/'run-manifest.json').read_text())
    assert m['requested']['audible'] and m['playback_completed'] and m['capture']['samples']==2205
    assert calls.count('wait')==3 and calls[-1]=='close' and sinks[0].closed


def test_backend_and_cleanup_failures_remain_visible_in_manifest(host_case,monkeypatch,capsys):
    c=host_case;original=host_media.HostAudio
    class Audio(original):
        def _play(self,*a,**k):self._error('playback','declared device failure')
        def close(self):super().close();raise OSError('declared cleanup failure')
    monkeypatch.setattr(host_media,'HostAudio',Audio)
    assert cli.main(c.args)==1
    m=json.loads((c.output/'run-manifest.json').read_text())
    assert m['status']=='FAIL' and not m['playback_completed']
    assert any('device failure'in e for e in m['errors'])and any('cleanup failure'in e for e in m['errors'])
    assert 'device failure'in capsys.readouterr().out and(c.output/'audio.wav').exists()


def test_long_stream_uses_five_second_chunks_and_drains_without_enqueue_and_exit(monkeypatch):
    now=[0.];submitted=[]
    monkeypatch.setattr(host_media.time,'monotonic',lambda:now[0])
    monkeypatch.setattr(host_media.time,'sleep',lambda seconds:now.__setitem__(0,now[0]+seconds))
    class Audio:
        errors=[];counts=Counter();finishing=False;drain=0
        def firmware_pcm_append(self,pcm,rate,**kwargs):
            submitted.append((now[0],len(pcm)));self.counts['played']+=1;return True
        def finish(self,channel):self.finishing=True
        def service(self):
            if self.finishing:self.drain+=1;self.finishing=self.drain<3
        def snapshot(self):return dict(finishing_channels=[host_media.CHANNEL]if self.finishing else [])
    host_media._play_complete(Audio(),bytes(61*8000*2),8000,.25,True)
    assert len(submitted)==13 and max(n for _,n in submitted)<=5*8000*2
    assert submitted[-1][0]>=55 and now[0]>=55.02


def test_real_external_firmware_gate_and_long_offline_capture_without_guest(firmware,tmp_path,monkeypatch):
    from phoneemu.audio.additive import _library
    if _library()is None:pytest.skip('Native additive helper required for bounded long export')
    source=tmp_path/'long.MIDI';source.write_bytes(smf(15600))  # 65seconds, beyond live60s policy.
    with pytest.raises(ValueError,match='sixty seconds'):midi(source.read_bytes())
    monkeypatch.setattr(cli,'OT756Machine',lambda *a,**k:pytest.fail('No guest construction'))
    output=tmp_path/'long-output'
    assert cli.main([str(firmware),'--headless','--play-midi',str(source),'--mute','--output',str(output)])==0
    m=json.loads((output/'run-manifest.json').read_text())
    assert m['capture']['samples']==65*22050 and m['live_limit']=='MIDI exceeds sixty seconds'
    assert m['offline_windows']['max_window_work']==50000000 and not m['guest_constructed']


@pytest.mark.parametrize('before',[False,True])
def test_public_launcher_routes_play_midi_value_without_mistaking_it_for_firmware(firmware,tmp_path,before):
    from w5200.cli import main
    score=tmp_path/'tiny.midi';score.write_bytes(smf());output=tmp_path/'out'
    options=['--headless','--play-midi',str(score),'--mute','--output',str(output)]
    arguments=options+[str(firmware)]if before else[str(firmware)]+options
    assert main(arguments)==0
    report=json.loads((output/'run-manifest.json').read_text())
    assert report['status']=='PASS' and report['guest_constructed']is False
