"""Evidence-scoped OT-715 mappings; see docs/devices/alcatel-ot715/ot715-bringup.md."""
from pathlib import Path
import struct

IMAGE_BASE = 0x03000000
VECTOR_OFFSET = 0x200000
CODE_ALIAS = 0x03C00000
VECTOR_TARGETS = (0x03C005B0, 0x03C00544, 0x03C00580, 0x03C0058C,
                  0x03C0054C, 0x03C0059C, 0x40, 0x46C)
MMIO_BASE = 0x06000000
MMIO_SIZE = 0x10000

# These are *observations*, not replacements for guest code.
BOOT_ENTRIES = {
    0x00000000: 'MILESTONE_RESET_VECTOR',
    0x03C005B0: 'MILESTONE_RESET_HANDLER',
    0x03C008A4: 'MILESTONE_THUMB_BOOTSTRAP',
    0x03C42338: 'MILESTONE_OS_BOOTSTRAP',
}


def matches_firmware(path):
    """Recognize only the raw OT-715 layout accepted by this machine.

    File extensions and the first word do not identify this format. Probe the
    native vector opcodes and all eight destinations at their file offset;
    leave missing/unreadable files to the selected loader's normal diagnostic.
    This neither enables compatibility data nor authenticates factory values.
    """
    if path is None:
        return False
    try:
        with Path(path).open('rb') as stream:
            size = stream.seek(0, 2)
            if not VECTOR_OFFSET + 0x1000 <= size <= 0x600000:
                return False
            stream.seek(VECTOR_OFFSET)
            return stream.read(64) == struct.pack('<16I', *((0xE59FF018,) * 8), *VECTOR_TARGETS)
    except OSError:
        return False
