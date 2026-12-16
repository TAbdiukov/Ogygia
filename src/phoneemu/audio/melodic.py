"""Generic melodic voice used by the Alcatel OT-756 sound renderer."""

import math

from .additive import Partial, Voice


def voice_for_program(program, frequency, sample_rate, *, start, gate, gain):
    """Build the generic OT-756 voice at the caller's pitch, time and level."""
    sustained = (program >> 3) in (4, 5, 6)
    harmonics = ((1, .65), (2, .3), (3, .2), (4, .1)) if sustained else ((1, .8), (2, .25), (3, .1))
    partials = tuple(Partial(frequency * harmonic, level, 1.2, sustain=.65 if sustained else .1)
                     for harmonic, level in harmonics if frequency * harmonic < sample_rate / 2)
    return Voice(start, gate, .004, .025, gain, partials)


def mix_voice(mixed, voice, sample_rate, first, end):
    """Apply the generic voice to a wide mix when the native mixer is unavailable."""
    for index in range(first, end):
        elapsed = index / sample_rate - voice.start
        attack = min(1, max(0, elapsed / voice.attack))
        release = math.exp(-max(0, elapsed - voice.gate) / voice.release)
        mixed[index] += voice.gain * (attack * release) * sum(
            partial.amplitude * math.sin(math.tau * partial.frequency * elapsed)
            * (partial.sustain + (1 - partial.sustain) * math.exp(-elapsed / partial.decay))
            for partial in voice.partials)
