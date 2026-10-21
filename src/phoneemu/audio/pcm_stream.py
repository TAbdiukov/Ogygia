"""Exact host PCM transport independent of pygame's queued-Sound callbacks.

A continuously looping silent owned Sound supplies SDL callback space. The
native effect copies final PCM from a bounded single-producer/single-consumer
FIFO. It never calls Python, transforms samples, or changes a device clock.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass

from .transitions import RampMixer, TransitionUnavailable, _Ramp, create as create_ramps


class _PCM(_Ramp):
    _fields_ = [('data', ctypes.c_void_p), ('capacity', ctypes.c_uint64),
                ('read_cursor', ctypes.c_int64), ('write_cursor', ctypes.c_int64),
                ('underrun_bytes', ctypes.c_uint64), ('finished', ctypes.c_int64),
                ('callback_bytes', ctypes.c_uint64), ('startup_silence_bytes', ctypes.c_uint64),
                ('started', ctypes.c_uint32), ('reserved', ctypes.c_uint32)]


@dataclass
class _Owner:
    channel: object
    sound: object
    index: int
    ramp: _PCM
    buffer: object
    finished: bool = False


def create(mixer, sample_rate):
    base = create_ramps(mixer)
    if base.sample_rate != sample_rate or base.channels != 1:
        raise TransitionUnavailable('native PCM FIFO requires the final mono mixer format')
    try:
        native = base.native
        native.phoneemu_audio_pcm_size.argtypes = []
        native.phoneemu_audio_pcm_size.restype = ctypes.c_uint32
        if native.phoneemu_audio_pcm_size() != ctypes.sizeof(_PCM):
            raise TransitionUnavailable('native PCM FIFO layout differs; rebuild the helper')
        native.phoneemu_audio_pcm_effect.argtypes = [
            ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        native.phoneemu_audio_pcm_effect.restype = None
        native.phoneemu_audio_pcm_append.argtypes = [
            ctypes.POINTER(_PCM), ctypes.c_void_p, ctypes.c_uint64]
        native.phoneemu_audio_pcm_append.restype = ctypes.c_int
        native.phoneemu_audio_pcm_pending.argtypes = [ctypes.POINTER(_PCM)]
        native.phoneemu_audio_pcm_pending.restype = ctypes.c_int64
        native.phoneemu_audio_pcm_finish.argtypes = [ctypes.POINTER(_PCM)]
        native.phoneemu_audio_pcm_finish.restype = None
        return PCMMixer(base.mixer, base.sdl, native, base.sample_rate, base.channels)
    except (AttributeError, OSError, ValueError) as error:
        raise TransitionUnavailable(str(error)) from error


class PCMMixer(RampMixer):
    """Own FIFO memory until SDL confirms the effect has detached.

    The sixty-second capacity matches HostAudio's existing backlog bound; it
    starts after two actual SDL callback extents have arrived, or immediately
    for a completed short stream. This primes host callback latency once; a
    later producer underrun never restarts that buffering policy. Finish and
    explicit cancellation stay on the submitting thread.
    """
    def __init__(self, *args):
        super().__init__(*args)
        self.effect = ctypes.cast(self.native.phoneemu_audio_pcm_effect, ctypes.c_void_p)

    def append(self, owner, pcm):
        if (not isinstance(pcm, bytes) or len(pcm) % (2 * self.channels)
                or not self._owns(owner) or owner.ramp.complete):
            raise ValueError('Native PCM FIFO requires complete frames and its live owned channel')
        self._append(owner, pcm)

    def _append(self, owner, pcm):
        if self.native.phoneemu_audio_pcm_append(ctypes.byref(owner.ramp),
                                                ctypes.c_char_p(pcm), len(pcm)):
            raise ValueError('Host PCM stream backlog exceeds sixty seconds')

    def pending(self, owner):
        result = self.native.phoneemu_audio_pcm_pending(ctypes.byref(owner.ramp))
        if result < 0:
            raise RuntimeError('Invalid native PCM FIFO cursors')
        return result

    def finish(self, owner):
        if not owner.finished:
            self.native.phoneemu_audio_pcm_finish(ctypes.byref(owner.ramp))
            owner.finished = True

    def start(self, pcm, transition_ms=0):
        if self.closed:
            raise RuntimeError('PCM FIFO manager is closed')
        if type(transition_ms) is not int or not 0 <= transition_ms <= 1000:
            raise ValueError('PCM FIFO transition must be from zero through 1000 milliseconds')
        if not isinstance(pcm, bytes) or not pcm or len(pcm) % (2 * self.channels):
            raise ValueError('Native PCM FIFO requires complete nonempty frames')
        if self.mixer.get_init() != (self.sample_rate, -16, self.channels):
            raise TransitionUnavailable('SDL mixer format changed after PCM FIFO setup')
        self.reap()
        sound = self.mixer.Sound(buffer=bytes(self.sample_rate * 2 * self.channels))
        sound.set_volume(0.0)
        channel = owner = None
        try:
            channel = sound.play()
            if channel is None:
                return None
            index = next((index for index in range(self.mixer.get_num_channels())
                if self.mixer.Channel(index).get_sound() is sound), None)
            if index is None or channel.get_sound() is not sound:
                raise RuntimeError('SDL did not retain the allocated PCM FIFO Sound')
            chunk = self.sdl.Mix_GetChunk(index)
            if not chunk:
                raise RuntimeError('SDL PCM FIFO Sound has no native chunk')
            channel.stop()
            buffer = ctypes.create_string_buffer(self.sample_rate * 2 * self.channels * 60)
            state = _PCM(channels=self.channels,
                attack_frames=(self._frames(transition_ms) if transition_ms else 0),
                expected_chunk=chunk, get_chunk=self.get_chunk.value,
                data=ctypes.addressof(buffer), capacity=len(buffer))
            owner = _Owner(channel, sound, index, state, buffer)
            self._append(owner, pcm)
            self._owners[id(sound)] = owner
            if not self.sdl.Mix_RegisterEffect(index, self.effect, self.done, ctypes.byref(state)):
                self._owners.pop(id(sound), None)
                owner = None
                raise RuntimeError('SDL PCM FIFO effect registration failed')
            channel.set_volume(1.0)
            sound.set_volume(1.0)
            channel.play(sound, loops=-1)
            return owner
        except Exception:
            if channel is not None and channel.get_sound() is sound:
                channel.stop()
            if owner is not None:
                self._detach(owner)
            raise
        finally:
            sound.set_volume(1.0)
