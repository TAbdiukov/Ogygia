"""Legacy W5200 image-loading conventions over vendor-neutral parsers.

Auto/raw mode historically infers a raw load base from the first little-endian
word. Keep that compatibility only here; phoneemu.firmware.parse_raw accepts
arbitrary bytes and requires a model-selected address.
"""
from pathlib import Path
from phoneemu.firmware import FirmwareImage, is_bif, parse_bif, parse_raw


class Firmware:
    def __init__(self, path, base=None, format="auto"):
        self.path = Path(path)
        self.file_data = self.path.read_bytes()
        if len(self.file_data) < 4:
            raise ValueError("Firmware image must have a little-endian base word")
        if format not in {"auto", "raw", "bif"}:
            raise ValueError("Invalid image format")
        inferred = int.from_bytes(self.file_data[:4], "little") if base is None else base
        if format == "bif" or (format == "auto" and is_bif(self.file_data)):
            image = parse_bif(self.file_data, inferred)
        else:
            image = parse_raw(self.file_data, inferred)
        if image.base % 4096:
            raise ValueError("Image base must be page aligned for this backend")
        self._image = image
        self.base = image.base
        self.data = image.data
        self.payload_offset = image.payload_offset
        self.format = image.format
        self.sha256 = image.sha256

    def word(self, offset, byteorder="little"):
        return self._image.word(offset, byteorder)

    def file_address(self, offset):
        return self._image.file_address(offset)
