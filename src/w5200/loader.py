from pathlib import Path
import struct
import hashlib

class Firmware:
    def __init__(self, path, base=None, format="auto"):
        self.path = Path(path)
        self.file_data = self.path.read_bytes()
        self.data = self.file_data
        if len(self.data) < 4: raise ValueError("Firmware image must have a little-endian base word")
        self.base = struct.unpack_from("<I", self.data)[0] if base is None else base
        self.payload_offset = 0
        if format not in {"auto", "raw", "bif"}: raise ValueError("Invalid image format")
        is_bif = len(self.data)>=8 and struct.unpack_from("<I", self.data, 4)[0]-struct.unpack_from("<I",self.data)[0]==len(self.data)-8
        if format=="bif" and not is_bif: raise ValueError("Invalid BIF start/end header")
        if format=="bif" or (format=="auto" and is_bif):
            self.payload_offset=8
            self.data=self.data[8:]
        if self.base % 4096: raise ValueError("Image base must be page aligned for this backend")
        if self.base + len(self.data) > 0x100000000: raise ValueError("Image exceeds ARM address space")
        self.sha256 = hashlib.sha256(self.file_data).hexdigest()
    def word(self, offset): return struct.unpack_from("<I", self.file_data, offset)[0]
