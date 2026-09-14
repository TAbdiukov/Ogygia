"""Compatibility API; output/codecs are shared, firmware sound is model-owned."""
from phoneemu.audio import synthesize_tone, decode_yamaha_adpcm, decode_smaf_wave
from .sound import DEFAULT_AUDIO, W5200Audio

HostAudio = W5200Audio

__all__ = ['HostAudio', 'DEFAULT_AUDIO', 'synthesize_tone',
           'decode_yamaha_adpcm', 'decode_smaf_wave']
