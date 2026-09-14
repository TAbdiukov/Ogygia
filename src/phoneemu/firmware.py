"""Firmware containers independent of CPU state, vendor and memory mapping.

BIF start/end fields are always little endian: that is a file protocol choice,
not the CPU's byte order. Parsing never constructs or changes a CPU. Generic
raw images require an explicit base and preserve every byte, including images
shorter than a word. Backend page alignment belongs to the memory mapper.
"""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import struct


ADDRESS_SPACE_SIZE = 1 << 32


def _extent(base, length):
    if type(base) is not int or not 0 <= base < ADDRESS_SPACE_SIZE:
        raise ValueError("Image base must be an unsigned 32-bit address")
    if base + length > ADDRESS_SPACE_SIZE:
        raise ValueError("Image exceeds ARM address space")


@dataclass(frozen=True)
class FirmwareImage:
    file_data: bytes
    data: bytes
    base: int
    payload_offset: int
    format: str
    path: Path | None = None

    @property
    def sha256(self):
        return hashlib.sha256(self.file_data).hexdigest()

    def word(self, offset, byteorder="little"):
        """Read a file word; callers choose guest data order independently."""
        if byteorder not in {"little", "big"}:
            raise ValueError("Word byteorder must be little or big")
        if type(offset) is not int or offset < 0 or offset + 4 > len(self.file_data):
            raise ValueError("Firmware word lies outside the file")
        return int.from_bytes(self.file_data[offset:offset + 4], byteorder)

    def file_address(self, offset):
        """Translate a payload file offset, rejecting container-header bytes."""
        if type(offset) is not int or not self.payload_offset <= offset < len(self.file_data):
            raise ValueError("File offset lies outside the mapped payload")
        return self.base + offset - self.payload_offset


def is_bif(data):
    if len(data) < 8:
        return False
    start, end = struct.unpack_from("<II", data)
    return end >= start and end - start == len(data) - 8


def parse_bif(data, base_override=None):
    """Parse a checked little-endian [start, exclusive-end] BIF container."""
    data = bytes(data)
    if not is_bif(data):
        raise ValueError("Invalid BIF start/end header")
    start, _ = struct.unpack_from("<II", data)
    base = start if base_override is None else base_override
    payload = data[8:]
    _extent(base, len(payload))
    return FirmwareImage(data, payload, base, 8, "bif")


def parse_raw(data, base):
    """Keep an arbitrary byte sequence at an explicitly selected load address."""
    data = bytes(data)
    _extent(base, len(data))
    return FirmwareImage(data, data, base, 0, "raw")


def load_firmware(path, format="auto", base=None):
    """Load a container or explicitly based raw image without touching a CPU."""
    path = Path(path)
    data = path.read_bytes()
    if format not in {"auto", "raw", "bif"}:
        raise ValueError("Invalid image format")
    if format == "bif" or (format == "auto" and is_bif(data)):
        image = parse_bif(data, base)
    else:
        if base is None:
            raise ValueError("Raw firmware requires an explicit image base")
        image = parse_raw(data, base)
    return FirmwareImage(image.file_data, image.data, image.base,
                         image.payload_offset, image.format, path)
