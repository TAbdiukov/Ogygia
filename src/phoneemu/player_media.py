"""Read-only sound catalogues, playback dispatch and WAV export."""

from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
import os
import wave

from .device_definition import device_ids, get_device_definition, load_device_entrypoint


MAX_INPUT = 1024 * 1024


def player_devices():
    return tuple(device_id for device_id in device_ids()
                 if get_device_definition(device_id).media_extensions)


@dataclass(frozen=True)
class Track:
    name: str
    data: bytes
    file_id: int | None = None
    path: Path | None = None


@dataclass(frozen=True)
class AudioClip:
    pcm: bytes
    rate: int

    @property
    def duration(self):
        return len(self.pcm) / (self.rate * 2)


def open_track(source, device_id):
    extensions = get_device_definition(device_id).media_extensions
    path = Path(source).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in extensions:
        raise ValueError('Choose a sound file supported by this phone.')
    with path.open('rb') as stream:
        data = stream.read(MAX_INPUT + 1)
    if not 0 < len(data) <= MAX_INPUT:
        raise ValueError('The sound file must be between one byte and one MiB.')
    return Track(path.name, data, path=path)


def guest_tracks(device_id, firmware, volume=None):
    """Read complete sounds from firmware or a committed storage snapshot."""
    read = load_device_entrypoint(device_id, 'media_library')
    return tuple(read(firmware, volume))


def render_track(device_id, track, firmware=None):
    render = load_device_entrypoint(device_id, 'media_render')
    pcm, rate = render(track, firmware)
    if not pcm or len(pcm) % 2:
        raise ValueError('The sound contains no complete audio samples.')
    return AudioClip(pcm, rate)


def save_wav(clip, destination, *, protected=()):
    path = Path(destination).resolve()
    for source in protected:
        if source is not None and (path == source.resolve()
                or path.exists() and source.is_file() and path.samefile(source)):
            raise ValueError('Choose a different path to preserve the input file.')
    with NamedTemporaryFile(dir=path.parent, prefix='.ogygia-audio-', delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with wave.open(str(temporary), 'wb') as stream:
            stream.setparams((1, 2, clip.rate, 0, 'NONE', 'not compressed'))
            stream.writeframes(clip.pcm)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
