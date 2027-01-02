"""Read-only sound catalogues, playback dispatch and sound export."""

from collections.abc import Iterable
from contextlib import contextmanager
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
    group: str | None = None


@dataclass(frozen=True)
class SoundGroup:
    name: str | None
    tracks: tuple[Track, ...]


class GuestCatalogue:
    """Keep named groups in discovery order and put untagged tracks last."""

    def __init__(self, tracks: Iterable[Track] = ()):
        grouped: dict[str | None, list[Track]] = {}
        for track in tracks:
            grouped.setdefault(track.group, []).append(track)
        if None in grouped:
            grouped[None] = grouped.pop(None)
        self.groups = tuple(
            SoundGroup(name, tuple(sorted(members, key=lambda track: track.name.casefold())))
            for name, members in grouped.items()
        )
        self.tracks = tuple(track for group in self.groups for track in group.tracks)
        if any(group.name is not None for group in self.groups):
            self.rows = tuple(row for group in self.groups for row in (group, *group.tracks))
        else:
            self.rows = self.tracks

    def step(self, selected: Track | None, offset: int) -> tuple[Track, int] | None:
        """Return the next track and its display row, skipping any headings."""
        if not self.tracks:
            return None
        current = next((index for index, track in enumerate(self.tracks) if track is selected), -1)
        track = self.tracks[min(max(0, current + offset), len(self.tracks) - 1)]
        row = next(index for index, item in enumerate(self.rows) if item is track)
        return track, row

    def page(self, first: int, capacity: int) -> tuple[tuple[Track | SoundGroup, ...], int, int]:
        """Return a page and its start and end offsets in the track count."""
        rows = self.rows[first:first + capacity]
        if len(rows) > 1 and isinstance(rows[-1], SoundGroup):
            rows = rows[:-1]
        before = sum(isinstance(row, Track) for row in self.rows[:first])
        after = before + sum(isinstance(row, Track) for row in rows)
        return rows, before, after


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


@contextmanager
def _audio_output(destination, protected):
    path = Path(destination).resolve()
    existing = path.exists()
    for source in protected:
        if source is None:
            continue
        source = source.resolve()
        if (path == source
                or existing and source.is_dir() and path.is_relative_to(source)
                or existing and source.is_file() and path.samefile(source)):
            raise ValueError('Choose a different path to preserve the input file.')
    with NamedTemporaryFile(dir=path.parent, prefix='.ogygia-audio-', delete=False) as stream:
        temporary = Path(stream.name)
    try:
        yield temporary
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save_original(track, destination, *, protected=()):
    if track.path is not None:
        raise ValueError('Choose a sound from the Guest sound library.')
    with _audio_output(destination, protected) as temporary:
        temporary.write_bytes(track.data)


def save_wav(clip, destination, *, protected=()):
    with _audio_output(destination, protected) as temporary:
        with wave.open(str(temporary), 'wb') as stream:
            stream.setparams((1, 2, clip.rate, 0, 'NONE', 'not compressed'))
            stream.writeframes(clip.pcm)
