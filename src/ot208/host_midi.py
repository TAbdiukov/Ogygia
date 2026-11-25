"""Explicit local MIDI audition using the OT-208 host audio path."""
from hashlib import sha256
import json
import math
import wave

from phoneemu.audio import HostAudio
from phoneemu.audio.finite_playback import check_output, play_complete
from ot756.sound_anthology import render_score
from ot756.sound_formats import MAX_BYTES, MAX_DURATION_US, MAX_NOTES, midi_offline, render

from .native_audio_bridge import CHANNEL
from .variant import load_unlocked


def _prepare(args, retain_machine):
    if not args.headless:
        raise ValueError('--play-midi requires --headless')
    if args.firmware is None:
        raise ValueError('--play-midi requires the external unlocked OT-208 firmware package')
    if (retain_machine is not None or args.max_quanta is not None
            or any((args.config, args.overrides, args.host_config, args.host_set,
                args.load_state, args.save_state, args.storage, args.storage_read_only,
                args.stop_at, args.exit_on_stop, args.at_list_channels, args.at_console,
                args.at_stdio, args.at_socket))):
        raise ValueError('--play-midi only accepts host playback and capture options')
    volume = 0.25 if args.volume is None else args.volume
    if not math.isfinite(volume) or not 0 <= volume <= 1:
        raise ValueError('--volume must be a finite number from 0 through 1')
    source, output = args.play_midi, args.output
    if output.exists() or output.is_symlink():
        raise ValueError('--play-midi requires a new output directory')
    if source.suffix.casefold() not in ('.mid', '.midi') or not source.is_file():
        raise ValueError('--play-midi requires an existing .mid or .midi file')
    if args.firmware.is_file() and source.samefile(args.firmware):
        raise ValueError('MIDI and firmware inputs must be separate')
    package = args.firmware if args.firmware.is_dir() else args.firmware.parent
    if output.resolve().is_relative_to(package.resolve()):
        raise ValueError('Capture output must stay outside the external firmware package')
    image, _ = load_unlocked(args.firmware)
    with source.open('rb') as stream:
        data = stream.read(MAX_BYTES + 1)
    score = midi_offline(data)
    if score.duration_us <= 0:
        raise ValueError('MIDI has no positive playback duration')
    return image, data, score, volume


def _render(score):
    if score.duration_us <= MAX_DURATION_US and len(score.notes) <= MAX_NOTES:
        try:
            return render(score, 22050)
        except ValueError as error:
            if str(error) not in ('Additive rendering exceeds bounded oscillator work',
                                  'Python sound rendering work bound exceeded'):
                raise
    return render_score(score, 22050), 22050


def play_midi(args, *, retain_machine=None):
    image, data, score, volume = _prepare(args, retain_machine)
    pcm, rate = _render(score)
    if not pcm or len(pcm) % 2:
        raise ValueError('MIDI produced no complete audio samples')
    audible = not args.mute and volume > 0
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    capture = output / 'audio.wav'
    report = dict(
        schema='ot208-host-midi-v1', machine='alcatel-ot208',
        scope='Standalone host approximation using the OT-208 MIDI voices',
        firmware_sha256=image.sha256, input_sha256=sha256(data).hexdigest(),
        score_duration_us=score.duration_us, notes=len(score.notes),
        sample_rate=rate, rendered_frames=len(pcm) // 2,
        rendered_sha256=sha256(pcm).hexdigest(), volume=volume,
        guest_executed=False, storage_opened=False, playback_requested=audible,
    )
    audio = HostAudio(dict(enabled=True, volume=1.0, playback=audible, wav_dump=True,
                           keyclick_fallback=False, buffer_frames=256),
                      lambda *args, **kwargs: None, output)
    try:
        try:
            play_complete(audio, pcm, rate, volume, audible, channel=CHANNEL)
        finally:
            audio.close()
        check_output(audio)
        with wave.open(str(capture), 'rb') as stream:
            if (stream.getnchannels(), stream.getsampwidth(), stream.getframerate(),
                    stream.getnframes()) != (1, 2, rate, len(pcm) // 2):
                raise ValueError('MIDI capture did not retain the full rendered audio')
        report.update(status='complete', playback_completed=audible)
    except KeyboardInterrupt:
        report.update(status='interrupted', playback_completed=False)
        return 130
    except (ValueError, OSError, wave.Error, EOFError) as error:
        report.update(status='failed', playback_completed=False, error=str(error))
        raise ValueError(str(error)) from error
    finally:
        (output / 'run-manifest.json').write_text(json.dumps(report, indent=2) + '\n',
                                                   encoding='utf-8')
    print(f'OT-208 MIDI audio saved to {capture}')
    return 0
