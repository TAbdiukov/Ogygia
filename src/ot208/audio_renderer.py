"""Bounded host PCM from actual MIDI/WAVE bytes, independent of guest hardware.

The format-only decoder/voices are shared with OT-756. No OT-756 firmware ABI,
DSP reply, completion, chip instrument or physical sample claim is imported.
"""
from dataclasses import dataclass
from hashlib import sha256

from ot756.sound_formats import MAX_BYTES, decode, render


@dataclass(frozen=True)
class RenderedAudio:
    pcm: bytes
    sample_rate: int
    source_format: str
    source_sha256: str
    duration_us: int
    notes: tuple
    source_samples: bool

    def snapshot(self):
        return dict(source_format=self.source_format, source_sha256=self.source_sha256,
            pcm_sha256=sha256(self.pcm).hexdigest(), pcm_bytes=len(self.pcm),
            sample_rate=self.sample_rate, channels=1, sample_width=2,
            duration_us=self.duration_us, rendered_frames=len(self.pcm)//2,
            note_count=len(self.notes), source_samples=self.source_samples,
            rendering=('actual payload PCM; stereo folded to mono' if self.source_samples
                else 'host approximation: MIDI timing/pitch/program/velocity, generic additive voices'),
            physical_dsp_timbre_samples_timing='UNKNOWN; no guest response or completion supplied')


def render_payload(payload, *, sample_rate=22050):
    """Render a complete bounded standard container; never guess its format."""
    if type(payload) is not bytes or not 0 < len(payload) <= MAX_BYTES:
        raise ValueError('Audio requires complete immutable source bytes of at most one MiB')
    if type(sample_rate) is not int or not 8000 <= sample_rate <= 96000:
        raise ValueError('Audio sample rate must be an integer from8000 through96000')
    midi = payload.startswith(b'MThd')
    wave = payload.startswith(b'RIFF') and payload[8:12] == b'WAVE'
    if not midi and not wave:
        raise ValueError('Only complete Standard MIDI and RIFF/WAVE PCM have an evidenced host decoder')
    if wave and (len(payload) < 12 or int.from_bytes(payload[4:8], 'little')+8 != len(payload)):
        raise ValueError('WAVE container extent must match the actual native byte extent')
    score = decode(payload)
    if not 0 < score.duration_us <= 60_000_000:
        raise ValueError('Audio duration must be positive and at most sixty seconds')
    pcm, rate = render(score, sample_rate)
    if type(pcm) is not bytes or not pcm or len(pcm) & 1:
        raise ValueError('Audio renderer did not produce complete signed16 mono PCM')
    return RenderedAudio(pcm, rate, score.format, sha256(payload).hexdigest(),
        score.duration_us, tuple(score.notes), wave)
