"""Virtual OT-311 factory directory for the truncated repair dump.

Native lookup at 0x03C098C2 walks a linked list whose root literal is
0x03DF9810. That root sits in the missing high window. The repair dump still
contains compiled 0x1002 index tables for tags 0x10, 0x11 and 0x12. This
module rebuilds a labelled virtual directory so those original tables and
native open/getters can run. Payload bytes are provisional board defaults,
not recovered calibration.
"""
import struct

from .hardware import IMAGE_BASE


FACTORY_ROOT = 0x03DF9810
FACTORY_MAP_BASE = 0x03DF9000
# The virtual directory sits below the panel window at 0x03DFD000.
FACTORY_MAP_SIZE = 0x4000
CONFIG_MAP_BASE = 0x03DF8000
CONFIG_MAP_SIZE = 0x1000
PANEL_MAP_BASE = 0x03DFD000
PANEL_MAP_SIZE = 0x1000
PANEL_DESCRIPTORS = (0x03DFD1F4, 0x03DFD1AC, 0x03DFD11C, 0x03DFD0D8)
PANEL_COPY = 0x03DFD801
PANEL_HOOK_A = 0x03DFD811
PANEL_HOOK_B = 0x03DFD821
PANEL_HOOK_C = 0x03DFD831
PANEL_SERIAL = 0x03DFD851
PANEL_SETUP = 0x03DFD861
PANEL_CMD_INIT = 0x03DFD871
PANEL_CMD_CURSOR = 0x03DFD881
PANEL_CMD_ALT = 0x03DFD891
PANEL_CMD_DATA = 0x03DFD8A1
PANEL_CMD_CTRL = 0x03DFD8B1
PANEL_CONFIG = 0x03DFD8C1
PANEL_CMD_BUF = 0x03DFD900

# Surviving compiled index records in the repair dump.
INDEX_RECORDS = {
    0x10: 0x03D9A698,
    0x11: 0x03D9A6C0,
    0x12: 0x03D9A824,
}

# Boot opens these tags. Layouts for 0x13/0x14/0x16/0x17/0x1A/0x71 are absent
# from the dump; the virtual records use type 0x1000 with enough fields for
# the observed boot getters.
BOOT_TAGS = (0x10, 0x11, 0x12, 0x13, 0x16, 0x17, 0x71, 0x1A, 0x14, 0x19)

# Native 0x03C0DA60 walks compiled tag/count tables at 0x03C262C0/0x03C262D6
# and copies each field into the NOR record store. Those tag bodies are in
# the missing high window. Field counts come from the surviving count table.
# Field size 16 is a provisional width: 0x03C0D918 reads 12 bytes of record
# 29, which falls inside tag 0x15. Payloads are zeros, not recovered data.
STORAGE_TAGS = {
    0x15: 0x27,
    0x23: 0x01,
    0x32: 0x01,
    0x41: 0x02,
    0x53: 0x21,
    0x62: 0xAF,
    0x54: 0x05,
    0x91: 0x17,
    0xB1: 0x1B,
}
STORAGE_FIELD_SIZE = 16

# Tags opened after resource-ready. Counts cover the highest field index seen
# in surviving callers. Payload bytes and field widths are provisional.
POST_READY_TAGS = {
    0x30: dict(count=0x23, field_size=16),  # 0x03CA968C reads fields 1..0x22
    0x31: dict(count=0x01, field_size=16),
    0x33: dict(count=0x03, field_size=16),  # fields 0 and 2
    0x40: dict(count=0x0A, field_size=16),  # 0x03C8159E fields 6..9
    0x50: dict(count=0x28, field_size=16),  # 0x03D10556 ids 0x5019/0x5020/0x5027
    0xA0: dict(count=0x09, field_size=32),  # 0x03C0767C copies 0x20 bytes; fields 0,2,4,6,8
    0xA1: dict(count=0x01, field_size=16),
    0xA2: dict(count=0x01, field_size=16),
    0xA3: dict(count=0x01, field_size=16),
    0xA4: dict(count=0x01, field_size=16),
    0xA6: dict(count=0x01, field_size=16),
    # 0x03D5B284 opens tag 0x60 and the field getters read indices through
    # 0xBB. 0x03D5B2DE indexes field 0x8F. Count and width are provisional.
    0x60: dict(count=0xC0, field_size=16),
    # 0x03D810C8 opens 0x73/0x72 and reads fields 0 and 1. 0x03D8114C opens
    # 0x74-0x78 from the compiled table at 0x03D82460. Payloads are provisional.
    0x72: dict(count=0x04, field_size=16),
    0x73: dict(count=0x04, field_size=16),
    0x74: dict(count=0x04, field_size=16),
    0x75: dict(count=0x04, field_size=16),
    0x76: dict(count=0x04, field_size=16),
    0x77: dict(count=0x04, field_size=16),
    0x78: dict(count=0x04, field_size=16),
}

# TENTATIVE one-byte field counts covering the highest boot/index consumers
# seen so far. Tag 0x1A fields are blobs because 0x03C220C4 reads a header.
VIRTUAL_1000 = {
    0x13: dict(count=0x20, field_size=1),
    0x14: dict(count=0x20, field_size=1),
    0x17: dict(count=0x20, field_size=1),
    0x71: dict(count=0x10, field_size=1),
    0x1A: dict(count=0x08, field_size=16),
    # 0x03C0DC02 opens tag 0x16 and reads fields 0, 1 and 3 as pointers.
    # Fields 0 and 1 are compared as halfwords. Equal zeros take the native
    # equal-resource path. These bytes are provisional, not recovered data.
    0x16: dict(count=0x04, field_size=2),
}


def _index_table(firmware, address):
    offset = address - IMAGE_BASE
    following, tag, kind = struct.unpack_from('<IHH', firmware, offset)
    if kind != 0x1002:
        raise ValueError(f'OT311 index at {address:#010x} is not type 0x1002')
    count = struct.unpack_from('<H', firmware, offset + 8)[0]
    offsets = [struct.unpack_from('<H', firmware, offset + 10 + 2 * i)[0]
               for i in range(count + 1)]
    raw = firmware[offset:offset + 10 + 2 * (count + 1)]
    return dict(address=address, next=following, tag=tag, kind=kind,
                count=count, offsets=offsets, raw=raw,
                payload_size=offsets[-1] - offsets[0])


def _payload_1001(tag, size, overrides=None):
    data = bytearray(size)
    if overrides:
        for index, blob in overrides.items():
            data[index:index + len(blob)] = blob
    return data


def _record_1002(next_addr, tag, table):
    # Keep the original count/offset table; rewrite only the list link.
    body = bytearray(table['raw'])
    struct.pack_into('<IHH', body, 0, next_addr, tag, 0x1002)
    return bytes(body)


def _record_1001(next_addr, tag, payload):
    return struct.pack('<IHH', next_addr, tag, 0x1001) + bytes(payload)


def _record_1000(next_addr, tag, count, field_size, payload):
    offsets = []
    data_start = 2 + 2 * (count + 1) + 4  # relative to record start; tag is +4
    # Offsets are relative to the tag field. count sits at tag+4 = record+8.
    first = 4 + 2 + 2 * (count + 1)
    for index in range(count):
        offsets.append(first + index * field_size)
    offsets.append(first + count * field_size)
    header = struct.pack('<IHHH', next_addr, tag, 0x1000, count)
    table = b''.join(struct.pack('<H', value) for value in offsets)
    blob = bytes(payload)
    expected = count * field_size
    if len(blob) != expected:
        raise ValueError(f'OT311 tag {tag:#x} payload is {len(blob)} not {expected}')
    return header + table + blob


def _tag_1a_payload(count, field_size):
    # First two bytes are consumed as a small header by 0x03C220C4.
    # Keep the copy length tiny until the real panel profile is recovered.
    blob = bytearray(count * field_size)
    for index in range(count):
        start = index * field_size
        blob[start] = 4
        blob[start + 1] = 1
    return blob


def build_directory(firmware):
    tables = {tag: _index_table(firmware, address)
              for tag, address in INDEX_RECORDS.items()}
    records = []

    def add(builder):
        records.append(builder)

    # Placeholder links are patched after addresses are known.
    planned = []
    for tag in (0x10, 0x11, 0x12):
        planned.append(('1002', tag, tables[tag]))
        planned.append(('1001', tag, tables[tag]))
    for tag in (0x13, 0x16, 0x17, 0x71, 0x1A, 0x14):
        planned.append(('1000', tag, VIRTUAL_1000[tag]))
    planned.append(('1000', 0x19, dict(count=4, field_size=4)))
    for tag, count in STORAGE_TAGS.items():
        planned.append(('1000', tag, dict(count=count, field_size=STORAGE_FIELD_SIZE)))
    for tag, info in POST_READY_TAGS.items():
        planned.append(('1000', tag, info))

    # First pass: size each record.
    sizes = []
    for kind, tag, info in planned:
        if kind == '1002':
            sizes.append(len(info['raw']))
        elif kind == '1001':
            sizes.append(8 + info['payload_size'])
        else:
            count, field_size = info['count'], info['field_size']
            sizes.append(8 + 2 + 2 * (count + 1) + count * field_size)

    addresses = []
    cursor = FACTORY_ROOT
    for size in sizes:
        if cursor & 3:
            cursor += 4 - (cursor & 3)
        addresses.append(cursor)
        cursor += size
    if cursor & 3:
        cursor += 4 - (cursor & 3)
    end = cursor

    blobs = []
    for index, ((kind, tag, info), address, size) in enumerate(zip(planned, addresses, sizes)):
        next_addr = addresses[index + 1] if index + 1 < len(addresses) else 0
        if kind == '1002':
            blob = _record_1002(next_addr, tag, info)
        elif kind == '1001':
            overrides = {}
            if tag == 0x12:
                # Field 0x10 is the last 2-byte slot; boot tests its first byte
                # against 1. Zero selects the native inactive path.
                field_off = info['offsets'][0x10] - info['offsets'][0]
                overrides[field_off] = b'\x00\x00'
            payload = _payload_1001(tag, info['payload_size'], None)
            if overrides:
                payload = bytearray(payload)
                for start, value in overrides.items():
                    payload[start:start + len(value)] = value
            blob = _record_1001(next_addr, tag, payload)
        else:
            count, field_size = info['count'], info['field_size']
            if tag == 0x1A:
                payload = _tag_1a_payload(count, field_size)
            elif tag == 0x19:
                payload = bytes(count * field_size)
            elif tag == 0x14:
                payload = bytearray(count * field_size)
                payload[0x17] = 0  # boot clamps values >= 4; 2 selects a side path
            elif tag == 0x16:
                # 0x03C0DC02 formats the descriptor RAM window only when the
                # field-0 and field-1 halfwords differ. Equal zeros skip that
                # native formatter and the later scan returns 11 on a blank
                # window. These distinct provisional halfwords select the
                # formatter; they are not recovered factory values.
                payload = bytearray(count * field_size)
                payload[0:2] = (0).to_bytes(2, 'little')
                payload[2:4] = (1).to_bytes(2, 'little')
            elif tag == 0x30:
                # 0x03CA968C copies field 0x1F as the one-byte table count at
                # 0x030200DA, then allocates count and 3*count bytes. A zero
                # count makes that native allocation request size 0. The
                # provisional count 1 is not a recovered factory value.
                payload = bytearray(count * field_size)
                payload[0x1F * field_size] = 1
            else:
                payload = bytes(count * field_size)
            blob = _record_1000(next_addr, tag, count, field_size, payload)
        if len(blob) != size:
            raise ValueError(f'OT311 factory record {tag:#x}/{kind} size mismatch')
        blobs.append((address, blob))

    # Tag 0x19 fields are pointers. Native 0x03C02B74 dereferences them and
    # then indexes 22-byte clock rows. These tables are provisional.
    aux = end
    if aux & 3:
        aux += 4 - (aux & 3)
    clock_rows = aux
    clock_word = clock_rows + 8 * 22
    clock_bytes = clock_word + 4
    clock_hdr = clock_bytes + 16
    aux_end = clock_hdr + 8
    tag19 = next(address for address, blob in blobs
                 if struct.unpack_from('<H', blob, 4)[0] == 0x19)
    # count=4, field_size=4: payload starts at tag+4+2+2*(4+1) = tag+16
    payload_at = tag19 + 4 + 16
    pointers = struct.pack('<4I', clock_rows, clock_word, clock_bytes, clock_hdr)
    blobs = [(address, blob if address != tag19 else blob[:payload_at - address] + pointers)
             for address, blob in blobs]

    image = bytearray(FACTORY_MAP_SIZE)
    for address, blob in blobs:
        start = address - FACTORY_MAP_BASE
        image[start:start + len(blob)] = blob
    image[clock_word - FACTORY_MAP_BASE:clock_word - FACTORY_MAP_BASE + 4] = struct.pack('<I', 0)
    # Header bytes +1/+2 are used as small row indices; keep them at 1.
    image[clock_hdr - FACTORY_MAP_BASE + 1] = 1
    image[clock_hdr - FACTORY_MAP_BASE + 2] = 1
    image[clock_hdr - FACTORY_MAP_BASE + 3] = 1
    if aux_end - FACTORY_MAP_BASE > FACTORY_MAP_SIZE:
        raise ValueError('OT311 virtual factory map is too small for clock tables')
    return dict(root=FACTORY_ROOT, base=FACTORY_MAP_BASE, size=FACTORY_MAP_SIZE,
                end=aux_end, records=[dict(address=address, size=len(blob),
                                       tag=struct.unpack_from('<H', blob, 4)[0],
                                       kind=struct.unpack_from('<H', blob, 6)[0])
                                  for address, blob in blobs],
                image=bytes(image), tables={tag: dict(count=table['count'],
                                                     payload_size=table['payload_size'],
                                                     offsets=table['offsets'])
                                            for tag, table in tables.items()})


def build_panel_image():
    """Virtual compiled panel descriptors referenced by 0x03C278EC.

    Native callers BX through the descriptor slots. Those bodies sit in the
    missing high window, so each observed pointer targets a guarded HLE stub.
    """
    image = bytearray(PANEL_MAP_SIZE)
    for address in PANEL_DESCRIPTORS:
        start = address - PANEL_MAP_BASE
        struct.pack_into('<I', image, start + 0x00, PANEL_SERIAL)
        struct.pack_into('<I', image, start + 0x04, PANEL_HOOK_B)
        struct.pack_into('<I', image, start + 0x08, PANEL_SETUP)
        struct.pack_into('<I', image, start + 0x0C, PANEL_SETUP)
        struct.pack_into('<I', image, start + 0x10, PANEL_CMD_CURSOR)
        struct.pack_into('<I', image, start + 0x18, PANEL_CMD_INIT)
        struct.pack_into('<I', image, start + 0x1C, PANEL_CMD_ALT)
        struct.pack_into('<I', image, start + 0x20, PANEL_CMD_DATA)
        struct.pack_into('<I', image, start + 0x24, PANEL_CMD_CTRL)
        struct.pack_into('<I', image, start + 0x30, PANEL_CONFIG)
        struct.pack_into('<I', image, start + 0x34, PANEL_SETUP)
        struct.pack_into('<I', image, start + 0x38, PANEL_SETUP)
    return bytes(image)
