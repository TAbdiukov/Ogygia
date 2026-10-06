"""Optional held host oscillator, stopped by its device's original lifecycle.

An infinitely looping silent SDL chunk supplies callback space, not a sampled
period. The native effect advances a fractional phase through a bounded cycle
table; neither chunk boundaries nor rounded period length determine pitch.
No guest events, registers or clock decisions occur on the audio thread.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
import math

from .transitions import RampMixer, TransitionUnavailable, _Ramp, create as create_ramps


class _Oscillator(_Ramp):
    _fields_ = [('table', ctypes.POINTER(ctypes.c_int16)),
                ('table_frames', ctypes.c_uint32),
                ('phase', ctypes.c_double), ('step', ctypes.c_double),
                ('level', ctypes.c_double)]


@dataclass
class _Owner:
    channel: object
    sound: object
    index: int
    ramp: _Oscillator
    table: object  # Retain the immutable native buffer until SDL detaches.


def create(mixer):
    base = create_ramps(mixer)
    try:
        native = base.native
        native.phoneemu_audio_held_size.argtypes = []
        native.phoneemu_audio_held_size.restype = ctypes.c_uint32
        if native.phoneemu_audio_held_size() != ctypes.sizeof(_Oscillator):
            raise TransitionUnavailable('native held-oscillator layout differs; rebuild the helper')
        native.phoneemu_audio_held_effect.argtypes = [
            ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        native.phoneemu_audio_held_effect.restype = None
        return OscillatorMixer(base.mixer, base.sdl, native, base.sample_rate, base.channels)
    except (AttributeError, OSError, ValueError) as error:
        raise TransitionUnavailable(str(error)) from error


class OscillatorMixer(RampMixer):
    """Retain held tones until explicit release, replacement or owner close."""

    def __init__(self, *args):
        super().__init__(*args)
        self.effect = ctypes.cast(self.native.phoneemu_audio_held_effect, ctypes.c_void_p)

    def start(self, table_pcm, frequency, milliseconds, *, level=1.0, phase_cycles=0.0):
        if self.closed:
            raise RuntimeError('Held-oscillator manager is closed')
        frames = self._frames(milliseconds)
        if (not isinstance(table_pcm, bytes) or len(table_pcm) % 2
                or not 64 <= len(table_pcm)//2 <= 8192):
            raise ValueError('Held oscillator requires 64 through 8192 signed16 LE cycle samples')
        if not math.isfinite(frequency) or not 0 < frequency < self.sample_rate/2:
            raise ValueError('Held oscillator frequency exceeds the host Nyquist contract')
        if not math.isfinite(level) or not 0 <= level <= 1 or not math.isfinite(phase_cycles):
            raise ValueError('Held oscillator level or phase is invalid')
        if self.mixer.get_init() != (self.sample_rate, -16, self.channels):
            raise TransitionUnavailable('SDL mixer format changed after oscillator setup')
        self.reap()
        # A silent loop never runs out of PCM while the hardware remains on.
        # Native generation is independent of the loop's arbitrary 512 frames.
        sound = self.mixer.Sound(buffer=bytes(512 * 2 * self.channels))
        channel = owner = None
        sound.set_volume(0.0)
        try:
            channel = sound.play(loops=-1)
            if channel is None:
                return None
            index = next((index for index in range(self.mixer.get_num_channels())
                if self.mixer.Channel(index).get_sound() is sound), None)
            if index is None or channel.get_sound() is not sound:
                raise RuntimeError('SDL did not retain the allocated oscillator Sound')
            chunk = self.sdl.Mix_GetChunk(index)
            if not chunk:
                raise RuntimeError('SDL oscillator Sound has no native chunk')
            channel.stop()
            count = len(table_pcm)//2
            table = (ctypes.c_int16 * count).from_buffer_copy(table_pcm)
            state = _Oscillator(channels=self.channels, attack_frames=frames,
                release_frames=frames, expected_chunk=chunk, get_chunk=self.get_chunk.value,
                table=table, table_frames=count, phase=(phase_cycles % 1)*count,
                step=frequency/self.sample_rate*count, level=level)
            owner = _Owner(channel, sound, index, state, table)
            self._owners[id(sound)] = owner
            if not self.sdl.Mix_RegisterEffect(index, self.effect, self.done, ctypes.byref(state)):
                self._owners.pop(id(sound), None)
                owner = None
                raise RuntimeError('SDL held-oscillator effect registration failed')
            channel.set_volume(1.0)
            sound.set_volume(1.0)
            channel.play(sound, loops=-1)
            return channel, sound
        except Exception:
            if channel is not None and channel.get_sound() is sound:
                channel.stop()
            if owner is not None:
                self._detach(owner)
            raise
        finally:
            sound.set_volume(1.0)
