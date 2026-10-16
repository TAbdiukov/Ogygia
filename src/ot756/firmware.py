"""Exact external-image authorization, independent of suffixes and references."""
from hashlib import sha256
from pathlib import Path
import struct

from phoneemu.firmware import FirmwareImage

IMAGE_SIZE = 0x1000000
IMAGE_SHA256 = 'fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880'
VECTOR_OFFSET = 0xC00000
VECTOR_TARGETS = (0x03C005AC, 0x03C0053C, 0x03C0057C, 0x03C00588,
                  0x03C00548, 0x03C00598, 0x40, 0x46C)


def validate_image(data):
    if len(data) != IMAGE_SIZE or sha256(data).hexdigest() != IMAGE_SHA256:
        raise ValueError('Unsupported OT-756 image: requires the validated external 16 MiB image')
    words = struct.unpack_from('<16I', data, VECTOR_OFFSET)
    if words != (0xE59FF018,) * 8 + VECTOR_TARGETS:
        raise ValueError('OT-756 vector/layout identity mismatch')


def is_ot756(path):
    path = Path(path)
    try:
        if path.stat().st_size != IMAGE_SIZE:
            return False
        validate_image(path.read_bytes())
    except (OSError, ValueError):
        return False
    return True


def load_ot756(path, *, base=None, format='auto'):
    if base not in (None, 0x30000000) or format not in ('auto', 'raw', 'ot756-raw'):
        raise ValueError('OT-756 requires its owned raw-image mapping')
    path = Path(path)
    data = path.read_bytes()
    validate_image(data)
    # 0x30000000 is the supplied decompiler view. The machine establishes
    # bounded execution/data mappings separately; this is no physical alias.
    return FirmwareImage(data, data, 0x30000000, 0, 'ot756-raw', path)
