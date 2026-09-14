"""Reusable host audio output and bounded codecs, with no handset dependency."""
from .host import DEFAULT_AUDIO, HostAudio
from .interfaces import PCMOutput, SoundDevice
from .codecs import synthesize_tone, decode_yamaha_adpcm, decode_smaf_wave

__all__ = ['HostAudio', 'DEFAULT_AUDIO', 'PCMOutput', 'SoundDevice', 'synthesize_tone',
           'decode_yamaha_adpcm', 'decode_smaf_wave']
