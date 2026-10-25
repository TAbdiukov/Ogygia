"""Explicit host MIDI playback/capture with OT756 voices, without a guest CPU.

This path does not open phone storage or manufacture native player acceptance.
The ordinary sound decoder/renderer handles short scores. Longer valid scores
use the bounded offline parser/window renderer, without factory-file repairs.
"""
from hashlib import sha256
import json
import math
from pathlib import Path
import time
import wave

from phoneemu.audio import HostAudio
from .firmware import load_ot756
from .sound_formats import MAX_BYTES,decode,render,midi_offline
from .sound_anthology import render_score

CHANNEL='ot756-host-midi'


def _prepare(args,observer_factory,diagnostic_profile):
    if not args.headless:raise ValueError('--play-midi requires --headless')
    if observer_factory is not None or diagnostic_profile is not False:
        raise ValueError('--play-midi is separate from guest diagnostic validation')
    supplied=('config','host_config','nvram','operator_name','stop_at')
    conflicts=('host_set','fresh_nvram','read_only_nvram','sim','lcd_capture','deterministic','realtime',
        'at_list_channels','at_console','at_stdio','at_socket')
    if (any(getattr(args,key,None)is not None for key in supplied)
            or any(getattr(args,key,None) for key in conflicts)
            or args.quantum is not None or args.max_quanta is not None):
        raise ValueError('--play-midi does not accept guest, SIM, storage, configuration or serial options')
    if args.firmware is None:raise ValueError('OT756 firmware is required for --play-midi model validation')
    volume=.25 if args.volume is None else args.volume
    if type(volume) not in (int,float) or not math.isfinite(volume) or not 0<=volume<=1:
        raise ValueError('Host audio volume must be finite from zero through one')
    source=Path(args.play_midi)
    if source.suffix.casefold()not in('.mid','.midi'):
        raise ValueError('--play-midi requires a .mid or .midi file')
    output=Path(args.output)
    if output.exists():raise ValueError('--play-midi requires a new output directory; existing files are never replaced')
    firmware=Path(args.firmware)
    if (source.resolve()==firmware.resolve()
            or source.exists()and firmware.exists()and source.samefile(firmware)):
        raise ValueError('MIDI and firmware inputs must be separate')
    image=load_ot756(firmware)
    if not source.is_file() or not 0<source.stat().st_size<=MAX_BYTES:
        raise ValueError('MIDI input must be an existing regular file of at most one MiB')
    with source.open('rb') as stream:data=stream.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES or not data.startswith(b'MThd'):
        raise ValueError('MIDI input requires a bounded complete Standard MIDI header')
    live_error=None;details=None
    try:score=decode(data)
    except ValueError as error:
        live_error=str(error)
        score=midi_offline(data)  # Strict syntax; never the anthology's sealed file repairs.
    if score.duration_us<=0:raise ValueError('MIDI has no positive playback duration')
    if live_error is None:
        try:
            pcm,rate=render(score,22050);engine='OT756 live sound decoder and approximate voice renderer'
        except ValueError as error:
            if (type(error)is not ValueError or str(error)not in(
                    'Additive rendering exceeds bounded oscillator work',
                    'Python sound rendering work bound exceeded')):raise
            live_error=str(error)
    if live_error is not None:
        details={};pcm=render_score(score,22050,stats=details);rate=22050
        engine='OT756 voices with explicit bounded offline score/window renderer'
    if not pcm or len(pcm)&1:raise ValueError('MIDI renderer produced no complete audio samples')
    return dict(image=image,source=source,data=data,output=output,volume=float(volume),
                score=score,pcm=pcm,rate=rate,engine=engine,live_limit=live_error,details=details)


def _audio_errors(audio):
    if audio.errors:raise ValueError('Host audio output failed: '+str(audio.errors[-1]))
    if audio.counts.get('device_busy',0) or audio.counts.get('pcm_stream_owner_lost',0):
        raise ValueError('Host audio channel could not retain playback ownership')


def _service(audio):
    audio.service();_audio_errors(audio)


def _play_complete(audio,pcm,rate,level,audible):
    """Drain real host playback; mute captures immediately without a device."""
    duration=len(pcm)/(2*rate);started=time.monotonic()
    if duration<=60:
        if not audio.firmware_pcm_clip(pcm,rate,channel=CHANNEL,level=level):
            raise ValueError('Host audio refused the rendered MIDI clip')
        _audio_errors(audio)
        if audible:
            owner=audio.channels.get(CHANNEL)
            if owner is None:raise ValueError('Host audio did not acquire a playback channel')
            playing,sound=owner
            while playing.get_busy():
                if playing.get_sound()is not sound:raise ValueError('Host MIDI playback owner changed')
                _service(audio)
                if time.monotonic()-started>duration+10:raise ValueError('Host MIDI playback did not finish within its duration bound')
                time.sleep(.01)
        return
    # Only the offline path exceeds60s, at the host mixer's own22050 rate.
    # Five-second submissions keep the existing stream backlog below60s.
    chunk=rate*5*2
    for offset in range(0,len(pcm),chunk):
        if audible:
            due=max(0,offset/(rate*2)-5)
            while time.monotonic()-started<due:
                _service(audio);time.sleep(.01)
        if not audio.firmware_pcm_append(pcm[offset:offset+chunk],rate,channel=CHANNEL,level=level):
            raise ValueError('Host audio refused a bounded MIDI stream chunk')
        _audio_errors(audio)
    audio.finish(CHANNEL)
    while audible and CHANNEL in audio.snapshot()['finishing_channels']:
        _service(audio)
        if time.monotonic()-started>duration+10:raise ValueError('Host MIDI stream did not drain within its duration bound')
        time.sleep(.01)
    _audio_errors(audio)
    if audible and not audio.counts.get('played',0):
        raise ValueError('Host MIDI stream was never submitted for playback')


def play_midi(args,*,observer_factory=None,diagnostic_profile=False):
    prepared=_prepare(args,observer_factory,diagnostic_profile)
    output=prepared['output'];pcm,rate=prepared['pcm'],prepared['rate']
    audible=not args.mute and prepared['volume']>0
    # Input/decoder/renderer/path validation is complete before any output exists.
    output.mkdir(parents=True,exist_ok=False)
    events=[];errors=[];audio=None;status=1;result='FAIL';started=time.monotonic()
    report=dict(schema='ot756-host-midi-playback-v1',machine='alcatel-ot756',
        scope='Explicit host-engine MIDI playback/capture; no guest CPU, boot, native file/player route or NOR access',
        firmware=dict(sha256=prepared['image'].sha256,size=len(prepared['image'].data)),
        midi=dict(name=prepared['source'].name,bytes=len(prepared['data']),sha256=sha256(prepared['data']).hexdigest()),
        engine=prepared['engine'],live_limit=prepared['live_limit'],offline_windows=prepared['details'],
        score=dict(duration_us=prepared['score'].duration_us,notes=len(prepared['score'].notes)),
        rendered=dict(sample_rate=rate,samples=len(pcm)//2,sha256=sha256(pcm).hexdigest()),
        requested=dict(mute=bool(args.mute),volume=prepared['volume'],audible=audible),
        guest_constructed=False,guest_instructions=0,storage_opened=False)
    def trace(category,event,**values):
        if len(events)<128:events.append(dict(category=category,event=event,**values))
    try:
        # Apply requested gain through the existing level multiplier. Config
        # volume1 lets --volume0 still capture proper zero-valued PCM.
        audio=HostAudio(dict(enabled=True,volume=1.,playback=audible,wav_dump=True,
            keyclick_fallback=False,buffer_frames=256),trace,output)
        _play_complete(audio,pcm,rate,prepared['volume'],audible)
        _audio_errors(audio)
        status=0;result='HOST_MIDI_PLAYED_AND_CAPTURED'if audible else 'HOST_MIDI_CAPTURED'
    except KeyboardInterrupt:
        status=130;result='HOST_INTERRUPTED'
    except Exception as error:
        errors.append(str(error))
    finally:
        if audio is not None:
            try:audio.close();_audio_errors(audio)
            except Exception as error:errors.append('Audio cleanup: '+str(error))
            try:report['host_audio']=audio.snapshot()
            except Exception as error:errors.append('Audio report: '+str(error))
        capture=output/'audio.wav'
        try:
            with wave.open(str(capture),'rb') as stream:
                count,channels,width,capture_rate=(stream.getnframes(),stream.getnchannels(),stream.getsampwidth(),stream.getframerate())
                samples=stream.readframes(count)
            if channels!=1 or width!=2 or len(samples)!=count*2:
                raise ValueError('Host capture does not contain complete mono16 PCM')
            if status==0 and count!=round(len(pcm)//2*capture_rate/rate):
                raise ValueError('Host capture did not retain the full rendered MIDI')
            report['capture']=dict(path='audio.wav',samples=count,sample_rate=capture_rate,
                sha256=sha256(capture.read_bytes()).hexdigest(),pcm_sha256=sha256(samples).hexdigest())
        except Exception as error:errors.append('Capture: '+str(error))
        if errors:status=1;result='FAIL'
        report.update(status='PASS'if status==0 else 'INTERRUPTED'if status==130 else 'FAIL',
            result=result,exit_status=status,errors=errors,host_elapsed_seconds=time.monotonic()-started,
            playback_completed=status==0 and audible,events=events)
        (output/'run-manifest.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    if errors:print('[emulator] '+'; '.join(errors),flush=True)
    print(json.dumps(dict(result=result,exit_status=status,output=str(output.resolve()),
                          audio=str(capture.resolve())),ensure_ascii=False),flush=True)
    return status
