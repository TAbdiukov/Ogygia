"""Optional sample-by-sample host transitions on owned SDL mixer channels.

SDL's channel fades change gain once per callback, rather than per sample.
This adapter installs a native effect on only the new Sound's allocated slot.
Its callback never enters Python, allocates memory, or supplies guest events.
Sound samples, caller gain, device time and save-state data remain untouched.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from pathlib import Path
import sys


class TransitionUnavailable(RuntimeError):
    """The optional native/SDL contract cannot handle this host mixer."""


class _Ramp(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint32) for name in (
        'channels', 'attack_frames', 'release_frames', 'release_requested',
        'position', 'release_position', 'released', 'complete')] + [
        ('gain', ctypes.c_double), ('release_gain', ctypes.c_double),
        ('expected_chunk', ctypes.c_void_p), ('get_chunk', ctypes.c_void_p)]


@dataclass
class _Owner:
    channel: object
    sound: object
    index: int
    ramp: _Ramp


def create(mixer):
    """Return a ramp manager, or explicitly reject unavailable host support.

    HostAudio may log this diagnostic and retain its existing fallback. Only
    the currently loaded pygame/SDL mixer and a matching native helper qualify;
    no replacement audio device, global postmix hook or reservation is created.
    """
    if sys.platform != 'win32' or sys.byteorder != 'little':
        raise TransitionUnavailable('native sample transitions require little-endian Windows')
    try:
        import pygame
        from phoneemu.native_hooks import _load_library
        native, _ = _load_library()
        native.phoneemu_audio_ramp_size.argtypes = []
        native.phoneemu_audio_ramp_size.restype = ctypes.c_uint32
        if native.phoneemu_audio_ramp_size() != ctypes.sizeof(_Ramp):
            raise TransitionUnavailable('native sample-transition layout differs; rebuild the helper')
        native.phoneemu_audio_ramp_effect.argtypes = [
            ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        native.phoneemu_audio_ramp_effect.restype = None
        native.phoneemu_audio_ramp_done.argtypes = [ctypes.c_int, ctypes.c_void_p]
        native.phoneemu_audio_ramp_done.restype = None
        native.phoneemu_audio_ramp_request.argtypes = [ctypes.POINTER(_Ramp)]
        native.phoneemu_audio_ramp_request.restype = None

        sdl = ctypes.CDLL(str(Path(pygame.__file__).resolve().parent / 'SDL2_mixer.dll'))
        sdl.Mix_QuerySpec.argtypes = [ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_uint16), ctypes.POINTER(ctypes.c_int)]
        sdl.Mix_QuerySpec.restype = ctypes.c_int
        frequency, audio_format, channels = ctypes.c_int(), ctypes.c_uint16(), ctypes.c_int()
        if not sdl.Mix_QuerySpec(ctypes.byref(frequency), ctypes.byref(audio_format),
                                ctypes.byref(channels)):
            raise TransitionUnavailable('SDL mixer is not open for sample transitions')
        # Effects receive the device's converted format, not the WAV's format.
        if (audio_format.value != 0x8010 or not 1 <= channels.value <= 8
                or not 8000 <= frequency.value <= 96000
                or mixer.get_init() != (frequency.value, -16, channels.value)):
            raise TransitionUnavailable('sample transitions require a matching signed16 LE mixer')
        sdl.Mix_GetChunk.argtypes = [ctypes.c_int]
        sdl.Mix_GetChunk.restype = ctypes.c_void_p
        sdl.Mix_RegisterEffect.argtypes = [ctypes.c_int, ctypes.c_void_p,
                                         ctypes.c_void_p, ctypes.c_void_p]
        sdl.Mix_RegisterEffect.restype = ctypes.c_int
        sdl.Mix_UnregisterEffect.argtypes = [ctypes.c_int, ctypes.c_void_p]
        sdl.Mix_UnregisterEffect.restype = ctypes.c_int
        return RampMixer(mixer, sdl, native, frequency.value, channels.value)
    except TransitionUnavailable:
        raise
    except (AttributeError, ImportError, OSError, ValueError) as error:
        raise TransitionUnavailable(str(error)) from error


class RampMixer:
    """Own effect contexts until SDL's done callback confirms detachment.

    All methods run on the submitting/main thread. The native callback owns
    progress/gain fields; the only concurrent request is an aligned native
    release flag. Once released, samples remain zero until the next reap or
    natural EOF. Neither wall-clock scheduling nor that cleanup changes guest
    completion. SDL channel indices may be recycled by unrelated Sound owners.
    """

    def __init__(self, mixer, sdl, native, sample_rate, channels):
        self.mixer = mixer
        self.sdl = sdl
        self.native = native
        self.sample_rate = sample_rate
        self.channels = channels
        self.effect = ctypes.cast(native.phoneemu_audio_ramp_effect, ctypes.c_void_p)
        self.done = ctypes.cast(native.phoneemu_audio_ramp_done, ctypes.c_void_p)
        self.get_chunk = ctypes.cast(sdl.Mix_GetChunk, ctypes.c_void_p)
        self._owners = {}
        self.closed = False

    def _frames(self, milliseconds):
        if type(milliseconds) is not int or not 1 <= milliseconds <= 1000:
            raise ValueError('Sample transition must be an integer from one through 1000 milliseconds')
        return max(1, round(self.sample_rate * milliseconds / 1000))

    @staticmethod
    def _owns(owner):
        return owner.channel.get_busy() and owner.channel.get_sound() is owner.sound

    def _detach(self, owner):
        if not owner.ramp.complete:
            # Unregister only this callback, preserving unrelated channel effects.
            # SDL serializes unregister/done with its audio callback, so the
            # retained context can be released only after this call returns.
            if not self.sdl.Mix_UnregisterEffect(owner.index, self.effect):
                if not owner.ramp.complete:
                    raise RuntimeError('SDL sample-transition effect did not detach')
        self._owners.pop(id(owner.sound), None)

    def start(self, sound, milliseconds):
        """Allocate automatically (respecting reserved slots), then start smoothly."""
        if self.closed:
            raise RuntimeError('Sample-transition manager is closed')
        frames = self._frames(milliseconds)
        self.reap()
        if self.mixer.get_init() != (self.sample_rate, -16, self.channels):
            raise TransitionUnavailable('SDL mixer format changed after transition setup')
        if id(sound) in self._owners:
            raise ValueError('Sample transitions require a new, unshared Sound')
        channel = owner = None
        sound.set_volume(0.0)
        try:
            channel = sound.play()
            if channel is None:
                return None
            index = next((index for index in range(self.mixer.get_num_channels())
                if self.mixer.Channel(index).get_sound() is sound), None)
            if index is None or channel.get_sound() is not sound:
                raise RuntimeError('SDL did not retain the allocated transition Sound')
            chunk = self.sdl.Mix_GetChunk(index)
            if not chunk:
                raise RuntimeError('SDL transition Sound has no native chunk')
            # The silent primer protects the automatically chosen slot until it
            # is identified. Effects must be installed on its idle slot before
            # audible Channel.play, which otherwise removes an old playing
            # chunk's callbacks. No foreign reservation/gain is changed.
            channel.stop()
            ramp = _Ramp(channels=self.channels, attack_frames=frames,
                         release_frames=frames, expected_chunk=chunk,
                         get_chunk=self.get_chunk.value)
            owner = _Owner(channel, sound, index, ramp)
            self._owners[id(sound)] = owner
            if not self.sdl.Mix_RegisterEffect(index, self.effect, self.done,
                                              ctypes.byref(ramp)):
                self._owners.pop(id(sound), None)
                owner = None
                raise RuntimeError('SDL sample-transition effect registration failed')
            channel.set_volume(1.0)
            sound.set_volume(1.0)
            channel.play(sound)
            return channel
        except Exception:
            if channel is not None and channel.get_sound() is sound:
                channel.stop()
            if owner is not None:
                self._detach(owner)
            raise
        finally:
            sound.set_volume(1.0)

    def release(self, channel, sound, milliseconds):
        """Request an owned ramp; return False for an unmanaged/recycled owner."""
        frames = self._frames(milliseconds)
        owner = self._owners.get(id(sound))
        if owner is None or owner.channel is not channel or not self._owns(owner):
            self.reap()
            return False
        if not owner.ramp.release_requested:
            owner.ramp.release_frames = frames
            self.native.phoneemu_audio_ramp_request(ctypes.byref(owner.ramp))
        return True

    def reap(self):
        """Stop zeroed owned tails; forget only confirmed-detached contexts."""
        for owner in tuple(self._owners.values()):
            if owner.ramp.complete:
                self._owners.pop(id(owner.sound), None)
                continue
            if not self._owns(owner):
                self._detach(owner)
            elif owner.ramp.released == 2:
                owner.channel.stop()
                self._detach(owner)

    def close(self):
        if self.closed:
            return
        self.closed = True
        for owner in tuple(self._owners.values()):
            if self._owns(owner):
                owner.channel.stop()
            self._detach(owner)
