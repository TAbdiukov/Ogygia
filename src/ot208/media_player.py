"""OT-208 factory MIDI resources and rendering for both supported ROMs."""

from struct import unpack_from

from phoneemu.player_media import Track
from ot756.sound_formats import midi_offline

from .firmware import validate_image
from .game_midi_request import ASSET, SIZE
from .host_midi import _render
from .variant import is_unlocked, load_unlocked


def guest_tracks(firmware, volume):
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
        yield Track(name[:-4].replace('_', ' ') + '.mid', raw[start:start + size], group='Ringtones')
    game = ASSET - 0x08000000 if unlocked else 0x268C18
    if raw[game:game + 4] == b'MThd':
        yield Track('F1 Race.mid', raw[game:game + SIZE], group='Games')


def render_track(track, firmware):
    return _render(midi_offline(track.data))
