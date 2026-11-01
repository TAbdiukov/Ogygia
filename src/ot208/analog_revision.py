"""Explicit virtual analog-revision input; no inferred handset identity."""
import hashlib

from phoneemu.errors import Trap
from .variant import UNLOCKED_IMAGE_SHA256


ADDRESS = 0x80500004
IMAGE_BASE, IMAGE_SIZE = 0x08000000, 0x400000
# Each instruction span includes the read and branch selecting a workaround.
# Separate literal spans include the MIXED base, compared revision and masks.
CONSUMERS = {
    0x080D8D6E: ('afe-initialization', ((0x080D8D68, 0x1C), (0x080D8E08, 0x10))),
    0x080EC38E: ('bfe-initialization', ((0x080EC38C, 0x1E), (0x080EC3F0, 0x10))),
    0x08184372: ('audio-configuration', ((0x0818436A, 0x22), (0x081843B0, 8))),
}


class AnalogRevisionInput:
    def __init__(self, firmware_data, *, memory_read, value=None):
        if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
            raise ValueError('Analog revision input requires the verified external unlocked image buffer')
        image = bytes(firmware_data)
        if len(image) != IMAGE_SIZE or hashlib.sha256(image).hexdigest() != UNLOCKED_IMAGE_SHA256:
            raise ValueError('Analog revision input unlocked image identity mismatch')
        if value is not None and (type(value) is not int or not 0 <= value <= 0xFFFF):
            raise ValueError('Analog revision input must be None or an explicit unsigned halfword')
        if not callable(memory_read):
            raise ValueError('Analog revision input requires ordinary-memory access')
        self.value = value
        self._read = memory_read
        self._expected = {
            pc: tuple((address, image[address - IMAGE_BASE:address - IMAGE_BASE + size])
                      for address, size in spans)
            for pc, (_, spans) in CONSUMERS.items()}
        self.read_counts = {pc: 0 for pc in CONSUMERS}

    @staticmethod
    def _width(width):
        if type(width) is not int or width != 2:
            raise Trap('Unsupported OT208 analog revision access: exact halfword required')

    def read_override(self, address, width, *, pc):
        if type(address) is not int or address != ADDRESS:
            return None
        self._width(width)
        if type(pc) is not int or pc not in self._expected:
            raise Trap('Unsupported OT208 analog revision read: unapproved native consumer')
        if self.value is None:
            raise Trap('OT208 analog revision is UNKNOWN: explicit virtual input is not configured')
        for code_address, expected in self._expected[pc]:
            # All extents are fixed ROM spans, never guest pointers or MMIO.
            try:
                live = self._read(code_address, len(expected))
            except Exception as error:
                raise Trap('Unsupported OT208 analog revision read: native code is unreadable') from error
            if not isinstance(live, (bytes, bytearray, memoryview)) or bytes(live) != expected:
                raise Trap('Unsupported OT208 analog revision read: native code or literal changed')
        self.read_counts[pc] += 1
        return self.value

    def write_override(self, address, width, value, *, pc=None):
        if type(address) is not int or address != ADDRESS:
            return False
        self._width(width)
        raise Trap('Unsupported OT208 analog revision write: identity input is read-only')

    def snapshot(self):
        return {
            'configured': self.value is not None,
            'value': self.value,
            'read_counts': dict(self.read_counts),
            'policy': 'EMULATOR POLICY: explicit virtual analog revision input',
            'physical_phone_revision': 'UNKNOWN',
            'scope': 'verified unlocked native consumers only; no analog calibration, RF or completion output',
        }
