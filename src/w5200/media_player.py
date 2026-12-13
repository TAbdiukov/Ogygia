"""LG W5200 sound resources and SMAF decoding for the Media Player."""

from binascii import crc_hqx

from phoneemu.audio.codecs import decode_smaf_wave, parse_smaf_wave
from phoneemu.audio.smaf_score import decode_smaf_score, render_smaf_score
from phoneemu.player_media import Track

from .loader import Firmware


def guest_tracks(firmware, volume):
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


def render_track(track, firmware):
    try:
        pcm, rate, _ = decode_smaf_wave(track.data)
    except ValueError:
        score = decode_smaf_score(track.data)
        return render_smaf_score(score), 22050
    return pcm, rate
