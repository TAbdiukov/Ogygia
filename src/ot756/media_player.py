"""OT-756 factory and committed NOR sounds for the Media Player."""

from phoneemu.player_media import Track

from .firmware import load_ot756
from .host_media import render_midi
from .sound_anthology import REPAIRS, export_score, render_score
from .sound_formats import decode, render
from .sound_inspection import SOUND_DIRECTORY, inspect_guest_sounds, inspect_library


_SOUND_GROUPS = {
    None: 'Factory sounds',
    SOUND_DIRECTORY: 'Melodies',
    '/UD/SOUND/CRAZ': 'Crazy sounds',
    '/UD/SOUND/PRG_MELO': 'Composer',
    '/UD/SOUND/REC': 'Recorded melodies',
    '/UD/INBOX': 'Inbox',
}


def guest_tracks(firmware, volume):
    raw = load_ot756(firmware).data
    rows = inspect_library(raw) if volume is None else inspect_guest_sounds(raw, volume)
    signatures = {b'MThd', b'RIFF', b'.IAL', b'.SEQ'}
    for row in rows:
        if not row['payload'] or row['payload'][:4] not in signatures:
            continue
        directory = row.get('directory')
        group = _SOUND_GROUPS.get(directory)
        if group is None:
            group = 'Folder / ' + directory.removeprefix('/UD/SOUND/D/')
        yield Track(row.get('library_name', row['name']), row['payload'], row['file_id'], group=group)


def render_track(track, firmware):
    data = track.data
    if data.startswith(b'MThd') and track.file_id in REPAIRS:
        score, _ = export_score(track.file_id, data)
        return render_score(score), 22050
    if data.startswith(b'MThd'):
        result = render_midi(data)
        return result['pcm'], result['rate']
    return render(decode(data))
