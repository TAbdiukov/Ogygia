"""Read-only guest sound catalogues and model-specific host decoders."""

from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from struct import unpack_from
import os
import wave

MAX_INPUT = 1024 * 1024
FORMATS = {
    'lg-w5200': ('.mmf',),
    'alcatel-ot715': ('.vox', '.seq', '.ial'),
    'alcatel-ot756': ('.mid', '.midi', '.wav', '.seq', '.ial'),
    'alcatel-ot208': ('.mid', '.midi'),
}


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
    path = Path(source).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in FORMATS[device_id]:
        raise ValueError('Choose a sound file supported by this phone.')
    with path.open('rb') as stream:
        data = stream.read(MAX_INPUT + 1)
    if not 0 < len(data) <= MAX_INPUT:
        raise ValueError('The sound file must be between one byte and one MiB.')
    return Track(path.name, data, path=path)


def _w5200_tracks(firmware):
    from binascii import crc_hqx
    from w5200.loader import Firmware
    from phoneemu.audio.codecs import parse_smaf_wave
    from phoneemu.audio.smaf_score import decode_smaf_score

    raw = Firmware(firmware).data
    cursor = 0
    while (offset := raw.find(b'MMMD', cursor)) != -1:
        cursor = offset + 4
        size = int.from_bytes(raw[cursor:cursor + 4], 'big') + 8
        if not 18 <= size <= 65535 or offset + size > len(raw):
            continue
        data = raw[offset:offset + size]
        if crc_hqx(data[:-2], 0xffff) ^ 0xffff != int.from_bytes(data[-2:], 'big'):
            continue
        cursor = offset + size
        try:
            parse_smaf_wave(data)
        except ValueError:
            try:
                decode_smaf_score(data)
            except ValueError:
                continue
        yield Track(f'SMAF sound {offset:06X}.mmf', data)


def _ot208_tracks(firmware):
    from ot208.firmware import validate_image
    from ot208.game_midi_request import ASSET, SIZE
    from ot208.variant import is_unlocked, load_unlocked

    unlocked = is_unlocked(firmware)
    if unlocked:
        raw = load_unlocked(firmware)[0].data
    else:
        raw = firmware.read_bytes()
        validate_image(raw)
    # The native 56-byte ringtone rows contain a name, type, pointer and length.
    for index in range(16):
        row = 0x292A30 + 56 * index
        address, size, kind = unpack_from('<III', raw, row + 8)
        name = raw[row + 20:row + 56].split(b'\0', 1)[0].decode('ascii')
        start = address - 0x08000000
        if (kind != 0x11 or not name.endswith('_mid')
                or not 0 <= start < start + size <= len(raw)
                or raw[start:start + 4] != b'MThd'):
            raise ValueError('The OT-208 ringtone directory differs from its ROM layout.')
        yield Track(name[:-4].replace('_', ' ') + '.mid', raw[start:start + size])
    game = ASSET - 0x08000000 if unlocked else 0x268C18
    if raw[game:game + 4] == b'MThd':
        yield Track('F1 Race.mid', raw[game:game + SIZE])


def guest_tracks(device_id, firmware, volume=None):
    """Read complete sound resources from ROM or an immutable OT-756 NOR snapshot."""
    if device_id == 'lg-w5200':
        return tuple(_w5200_tracks(firmware))
    if device_id == 'alcatel-ot715':
        from ot715.melody_resources import MelodyResources
        from ot715.vox_resources import VoxResources

        raw = firmware.read_bytes()
        resources = {row.source: row for row in MelodyResources(raw).resources}
        resources.update((row.source, row) for row in VoxResources(raw).resources)
        return tuple(Track(row.filename, row.data, row.source) for row in resources.values())
    if device_id == 'alcatel-ot756':
        from ot756.firmware import load_ot756
        from ot756.sound_inspection import inspect_library, inspect_guest_sounds

        raw = load_ot756(firmware).data
        rows = inspect_library(raw) if volume is None else inspect_guest_sounds(raw, volume)
        names = {b'MThd', b'RIFF', b'.IAL', b'.SEQ'}
        return tuple(Track(row.get('library_name', row['name']), row['payload'], row['file_id'])
                     for row in rows if row['payload'] and row['payload'][:4] in names)
    if device_id == 'alcatel-ot208':
        return tuple(_ot208_tracks(firmware))
    raise ValueError('No media player is available for this phone.')


def _w5200_pcm(data):
    from phoneemu.audio.codecs import decode_smaf_wave
    from phoneemu.audio.smaf_score import decode_smaf_score, render_smaf_score

    try:
        pcm, rate, _ = decode_smaf_wave(data)
    except ValueError:
        score = decode_smaf_score(data)
        return render_smaf_score(score), 22050
    return pcm, rate


def _ot715_pcm(data, firmware):
    if data.startswith(b'.VOX'):
        from ot715.vox_codec import decode
        from ot715.vox_resources import _frames

        _, _, frames, flags = _frames(data)
        result = decode(frames, flags)
        return result.pcm, result.sample_rate
    if data.startswith(b'.SEQ'):
        from dataclasses import replace
        from ot715.approximate_synthesis import render_approximate_sequence
        from ot715.instrument_resources import InstrumentResources
        from ot715.melody_resources import _approximate_score, _section

        _, body, tick = _section(data)
        score, _ = _approximate_score(body, tick)
        if firmware is not None:
            instruments = InstrumentResources(firmware.read_bytes())
            score = replace(score, notes=tuple(instruments.resolve(note) for note in score.notes))
        return render_approximate_sequence(score), 22050
    if data.startswith(b'.IAL'):
        from ot715.tone import render_ial

        return render_ial(data)
    raise ValueError('Expected a supported OT-715 VOX, SEQ or IAL file.')


def render_track(device_id, track, firmware=None):
    data = track.data
    if device_id == 'lg-w5200':
        pcm, rate = _w5200_pcm(data)
    elif device_id == 'alcatel-ot715':
        pcm, rate = _ot715_pcm(data, firmware)
    elif device_id == 'alcatel-ot756':
        from ot756.host_media import render_midi
        from ot756.sound_anthology import REPAIRS, export_score, render_score
        from ot756.sound_formats import decode, render

        if data.startswith(b'MThd') and track.file_id in REPAIRS:
            score, _ = export_score(track.file_id, data)
            pcm, rate = render_score(score), 22050
        elif data.startswith(b'MThd'):
            result = render_midi(data)
            pcm, rate = result['pcm'], result['rate']
        else:
            pcm, rate = render(decode(data))
    elif device_id == 'alcatel-ot208':
        from ot208.host_midi import _render
        from ot756.sound_formats import midi_offline

        pcm, rate = _render(midi_offline(data))
    else:
        raise ValueError('No media player is available for this phone.')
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
