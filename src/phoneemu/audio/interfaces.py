"""Small sound-device/output contracts shared by handset implementations."""
from typing import Protocol, runtime_checkable


@runtime_checkable
class PCMOutput(Protocol):
    """Decoded sound submitted by a device, independent of guest register state.

    Return values describe host emission only. They must not become chip-ready
    bits or firmware success codes: playback can be muted or unavailable.
    """

    def firmware_pcm(self, pcm: bytes, sample_rate: int, *, channel=0, level=1.0) -> bool: ...
    def firmware_tone(self, frequencies, duration_ms, *, channel=0, level=1.0) -> bool: ...
    def stop(self, channel) -> None: ...


@runtime_checkable
class SoundDevice(Protocol):
    """A handset-selected device adapter owns guest semantics and lifecycle."""

    def snapshot(self) -> dict: ...
    def close(self) -> None: ...
