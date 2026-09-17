"""Read-only diagnostics for the firmware's physical linked resource directory."""
import struct

FLASH_BASE = 0x03A00000
ROOT = 0x03BFC014
# Observed native bootstrap opens, including the later clock-table request.
REQUIRED_BOOT_TAGS = (0x10, 0x11, 0x12, 0x13, 0x17, 0x1A, 0x14, 0x19)


def inspect_directory(raw, root=ROOT):
    """Describe actual bytes, never repair pointers or manufacture records.

    Raw Thumb 03c2144e..6a follows next:u32 and compares tag:u16 at +4.
    A zero next ends the list; erased FFFFFFFF does not. The external image's
    physical mapping is kept explicit so another bank can be modeled later.
    """
    entries, visited = [], set()
    address = root
    reason = 'entry limit'
    for _ in range(4096):
        offset = address - FLASH_BASE
        if offset < 0 or offset + 8 > len(raw):
            reason = 'outside supplied physical image'
            break
        if address in visited:
            reason = 'cycle'
            break
        if raw[offset:offset+8] == b'\xff' * 8:
            reason = 'erased linked record'
            break
        visited.add(address)
        following, tag, kind = struct.unpack_from('<IHH', raw, offset)
        entries.append(dict(address=address, next=following, tag=tag, kind=kind))
        if following == 0:
            reason = 'terminated'
            break
        address = following
    tags = {entry['tag'] for entry in entries}
    return dict(root=root, entries=entries, stop_address=address, reason=reason,
                missing_boot_tags=[tag for tag in REQUIRED_BOOT_TAGS if tag not in tags])
