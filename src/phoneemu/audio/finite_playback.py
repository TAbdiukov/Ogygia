"""Play or capture finite MIDI PCM through the shared audio sink."""
import time


def check_output(audio):
    if audio.errors:
        raise ValueError(f'Host audio output failed: {audio.errors[-1]}')
    if audio.counts.get('device_busy', 0) or audio.counts.get('pcm_stream_owner_lost', 0):
        raise ValueError('Host audio channel could not retain playback ownership')


def _service(audio):
    audio.service()
    check_output(audio)


def play_complete(audio, pcm, rate, level, audible, *, channel):
    """Drain real host playback; mute captures immediately without a device."""
    duration = len(pcm) / (2 * rate)
    started = time.monotonic()
    if duration <= 60:
        if not audio.firmware_pcm_clip(pcm, rate, channel=channel, level=level):
            raise ValueError('Host audio refused the rendered MIDI clip')
        check_output(audio)
        if audible:
            owner = audio.channels.get(channel)
            if owner is None:
                raise ValueError('Host audio did not acquire a playback channel')
            playing, sound = owner
            while playing.get_busy():
                if playing.get_sound() is not sound:
                    raise ValueError('Host MIDI playback owner changed')
                _service(audio)
                if time.monotonic() - started > duration + 10:
                    raise ValueError('Host MIDI playback did not finish within its duration bound')
                time.sleep(0.01)
        return
    # Five-second submissions keep the streaming backlog below sixty seconds.
    chunk = rate * 5 * 2
    for offset in range(0, len(pcm), chunk):
        if audible:
            due = max(0, offset / (rate * 2) - 5)
            while time.monotonic() - started < due:
                _service(audio)
                time.sleep(0.01)
        if not audio.firmware_pcm_append(pcm[offset:offset+chunk], rate, channel=channel, level=level):
            raise ValueError('Host audio refused a bounded MIDI stream chunk')
        check_output(audio)
    audio.finish(channel)
    while audible and channel in audio.snapshot()['finishing_channels']:
        _service(audio)
        if time.monotonic() - started > duration + 10:
            raise ValueError('Host MIDI stream did not drain within its duration bound')
        time.sleep(0.01)
    check_output(audio)
    if audible and not audio.counts.get('played', 0):
        raise ValueError('Host MIDI stream was never submitted for playback')
