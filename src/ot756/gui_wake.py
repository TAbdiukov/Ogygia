"""Original OT756 one-shot GUI timer and its receive-frame proofs."""

GUI_TIMER = 0x03E38BD8
GUI_TIMER_ARGS = (1, 3, 0, 1, 3)
GUI_TIMER_RECEIPTS = (0x033C9EF0, 0x033C9EEC, 0x033C9EEE)
GUI_ENTRY, GUI_CHANNEL = 0x03E3D585, 0x032A69E4
WAKE_CODE = ((0x03E38BD8, 0x03E38C04), (0x03E3D5B4, 0x03E3D7DC),
             (0x03DF4EDC, 0x03DF4F02), (0x03DF5590, 0x03DF55D6),
             (0x03DF5A66, 0x03DF5D22), (0x03B7D944, 0x03B7D9E0),
             (0x03B6A0A8, 0x03B6A0D4), (0x03B7FCB8, 0x03B7FD44),
             (0x03B81240, 0x03B812A8), (0x03B80F0C, 0x03B80F30),
             (0x03B69FC0, 0x03B69FD8), (0x03B6B6D4, 0x03B6B728),
             (0x03B7F504, 0x03B7F524))
COPIED_TIMER_CODE = (0x1BC14, 0xFDB170, 0xB4)


def blocked_gui(read, descriptor, pool, count, stride):
    """Find the original GUI task in its indefinite receive wait."""
    def integer(address, size=4):
        return int.from_bytes(read(address, size), 'little')

    matches = []
    for tcb in range(pool, pool + count * stride, stride):
        base, size = integer(tcb+0x18), integer(tcb+0x1C)
        if not 0 < size <= 0x100000 or base & 3 or integer(base) != GUI_ENTRY:
            continue
        saved = integer(tcb+0x14)
        if (integer(tcb+0x29, 1) != 4 or saved & 3
                or not base <= saved < saved+0x7C <= base+size):
            return None
        chain = read(saved, 0x7C)
        def word(offset):
            return int.from_bytes(chain[offset:offset+4], 'little')

        receive, output, channel = saved+0x50, saved+0x70, word(0x40)
        if (integer(tcb+0x20) != channel+0x0C
                or word(0) != tcb or word(8) != tcb
                or word(0x24) != 0x03B80F27 or word(0x2C) != 0x03B81297
                or word(0x30) != channel+0x0C or word(0x34) != 0x03B8126D
                or word(0x38) != output or word(0x3C) != 0x03B7FCEB
                or word(0x4C) != 0x0001B94B
                or word(0x50) != output or word(0x58) != channel+0x0C
                or word(0x6C) != 0x03E3D6A3
                or integer(channel+0x0C) != 0x00010001
                or integer(channel+0x10) != tcb):
            return None
        bound = int.from_bytes(descriptor[:2], 'little')
        delta = channel-int.from_bytes(descriptor[8:12], 'little')
        if (delta < 0 or delta % 0x28 or delta//0x28 > bound
                or delta//0x28 != integer(GUI_CHANNEL, 2)):
            return None
        read(base, size)
        matches.append(dict(tcb=tcb, base=base, size=size, saved=saved,
                            receive=receive, output=output, channel=channel, chain=chain))
    return matches[0] if len(matches) == 1 else None


def timer_receipt_in_use(read, timer_id):
    return any(int.from_bytes(read(a, 2), 'little') == timer_id for a in GUI_TIMER_RECEIPTS)


def timer_receipts_idle(read):
    return all(read(a, 2) == b'\xFF\xFF' for a in GUI_TIMER_RECEIPTS)


def timer_packet(read, native_output, lower, upper):
    """Identify an actual GUI timer packet and protect its receive storage."""
    if native_output[0] != 1:
        return None
    address = int.from_bytes(native_output[4:8], 'little')
    if read(address, 16)[12:16] != b'\x00\x60\x00\x00':
        return None
    if address < upper and lower < address+24:
        raise ValueError('Original GUI timer packet overlaps the borrowed stack')
    packet = read(address, 24)
    if packet[20:22] != b'\x01\x03':
        return None
    timer_id = int.from_bytes(packet[16:18], 'little')
    return dict(address=address, signature=packet, timer_id=timer_id,
                matched=timer_receipt_in_use(read, timer_id))
