"""Evidence-scoped OT-311 mappings; see docs/devices/alcatel-ot311/."""
from pathlib import Path
import struct

IMAGE_BASE = 0x03C00000
IMAGE_WINDOW = 0x200000
IMAGE_SIZE = 0x1A0000
VECTOR_OPCODES = (0xE59FF018,) * 7 + (0xE51FF004,)
VECTOR_TARGETS = (0x03C01198, 0x03C01138, 0x03C01168, 0x03C01174,
                  0x03C01140, 0x03C01184, 0x0000003C)
FIQ_STUB = 0xE24EE004
VECTOR_TABLE = struct.pack('<16I', *VECTOR_OPCODES, *VECTOR_TARGETS, FIQ_STUB)
RESET_HANDLER = 0x03C01198
THUMB_C_ENTRY = 0x03C0140C
SCATTER_TABLE = 0x03C257EC
MMIO_BASE = 0x06000000
MMIO_SIZE = 0x10000
LOW_RAM_SIZE = 0x60000
MAIN_RAM_BASE = 0x03000000
MAIN_RAM_SIZE = 0x100000
# Native 0x03C0A0DC selects descriptor 0x03C262EC: base 0x03FA0000, stride
# 0x10000, count 2. The relocated program routine issues AMD NOR unlock and
# program cycles against that window. Physical chip identity remains UNKNOWN;
# the mapped extent follows the descriptor the firmware itself walks.
PROBE_RAM_BASE = 0x03FA0000
PROBE_RAM_SIZE = 0x20000
HIGH_IMAGE_START = IMAGE_BASE + IMAGE_SIZE  # 0x03DA0000 for the repair dump

BOOT_ENTRIES = {
    0x00000000: 'MILESTONE_RESET_VECTOR',
    RESET_HANDLER: 'MILESTONE_RESET_HANDLER',
    THUMB_C_ENTRY: 'MILESTONE_THUMB_C_ENTRY',
}


def matches_vector_table(data):
    return len(data) >= 64 and data[:64] == VECTOR_TABLE


def image_covers_high_calls(size):
    return type(size) is int and size >= IMAGE_WINDOW
