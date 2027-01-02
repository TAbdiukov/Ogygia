"""OT-715 factory sounds and VOX, SEQ and IAL rendering."""

from dataclasses import replace

from phoneemu.player_media import Track

from .approximate_synthesis import render_approximate_sequence
from .instrument_resources import InstrumentResources
from .melody_resources import MelodyResources, _approximate_score, _section
from .tone import render_ial
from .vox_codec import decode
from .vox_resources import VoxResources, _frames


def guest_tracks(firmware, volume):
    raw = firmware.read_bytes()
    for row in MelodyResources(raw).resources:
        yield Track(row.filename, row.data, row.source, group='Ringtones')
    for row in VoxResources(raw).resources:
        if row.game_slot is not None:
            yield Track(row.filename, row.data, row.source, group='Games')


def playback_notice(track):
    """Describe the synthesis limits of the format selected by the renderer."""
    if track.data.startswith(b'.SEQ'):
        return 'Experimental SEQ synthesis. Programs without a dedicated model use generic voices.'
    if track.data.startswith(b'.IAL'):
        return 'Experimental IAL synthesis. Some notes may sound incorrect.'
    return ''


def render_track(track, firmware):
    data = track.data
    if data.startswith(b'.VOX'):
        _, _, frames, flags = _frames(data)
        result = decode(frames, flags)
        return result.pcm, result.sample_rate
    if data.startswith(b'.SEQ'):
        _, body, tick = _section(data)
        score, _ = _approximate_score(body, tick)
        if firmware is not None:
            instruments = InstrumentResources(firmware.read_bytes())
            score = replace(score, notes=tuple(instruments.resolve(note) for note in score.notes))
        return render_approximate_sequence(score), 22050
    if data.startswith(b'.IAL'):
        return render_ial(data)
    raise ValueError('Expected a supported OT-715 VOX, SEQ or IAL file.')
