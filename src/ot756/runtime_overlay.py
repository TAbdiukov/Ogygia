"""Bounded native copy/transform RAM, independently backed from its NOR source."""
from phoneemu.firmware import FirmwareImage
from phoneemu.memory import MemoryRegion
from .firmware import validate_image

POLICY = 'ot756-native-transformed-code-ram-zero-v1'
BASE, SIZE = 0x033FE000, 0x1608
END = BASE + SIZE
NAME = 'OT756 native transformed-code RAM'
SOURCE = 0x02FF8000
# Actual packed metadata records: count, destination, source, then two 20-byte
# native transform inputs. These are individually verified file offsets.
TRANSFORMS = ((0xCDBF07, BASE, SOURCE, 0x502),
              (0xCDBF4F, 0x033FE502, 0x02FF8502, 0x734),
              (0xCDBF97, 0x033FF128, 0x02FF9128, 0x44),
              (0xCDBFDF, 0x033FF170, 0x02FF9170, 0x490))


def _field(data, offset, tag, size):
    """Read only the packed field forms proved by original FC99D0/CD7420."""
    end = offset + 4 + size
    if (offset < 0 or end > len(data)
            or int.from_bytes(data[offset:offset+2], 'big') != (0xE000 | tag)
            or int.from_bytes(data[offset+2:offset+4], 'big') != size):
        raise ValueError('OT756 runtime-overlay metadata field/layout mismatch')
    return data[offset+4:end]


def _value(data, offset, tag):
    return int.from_bytes(_field(data, offset, tag, 4), 'little')


def validate_image_contract(image):
    """Check actual raw identity and the original metadata behind this mapping."""
    if (type(image) is not FirmwareImage or type(image.file_data) is not bytes
            or image.data is not image.file_data or image.payload_offset != 0
            or image.format != 'ot756-raw'):
        raise ValueError('OT756 runtime-overlay requires its immutable raw image')
    data = image.file_data
    validate_image(data)
    if (_value(data, 0xCDBD47, 0x700) != SIZE
            or _value(data, 0xCDBD4F, 5) != SOURCE
            or _value(data, 0xCDBD77, 0x600) != SIZE
            or _value(data, 0xCDBD7F, 4) != BASE
            or _value(data, 0xCDBD87, 5) != BASE):
        raise ValueError('OT756 runtime-overlay copy extent/source mismatch')
    previous_end = BASE
    for offset, destination, source, size in TRANSFORMS:
        if (_value(data, offset, 0x60) != size
                or _value(data, offset+8, 4) != destination
                or _value(data, offset+16, 5) != source
                or not BASE <= previous_end <= destination < destination+size <= END
                or not SOURCE <= source < source+size <= SOURCE+SIZE):
            raise ValueError('OT756 runtime-overlay transform extent/source mismatch')
        _field(data, offset+24, 6, 20)
        _field(data, offset+48, 7, 20)
        previous_end = destination+size


def map_overlay(machine):
    validate_image_contract(machine.firmware)
    # Zero is explicit virtual initial state. Original FCBC5A copies the full
    # extent, then CD7570 transforms it; no host code/payload is installed here.
    return machine.memory.map(MemoryRegion(BASE, SIZE, NAME, 'rwx', 0))


def validate_state(machine):
    validate_image_contract(machine.firmware)
    regions = [region for region in machine.memory.descriptors if region.base == BASE]
    if len(regions) != 1 or regions[0] != MemoryRegion(BASE, SIZE, NAME, 'rwx', 0):
        raise ValueError('OT756 runtime-overlay mapping/permissions mismatch')
    # Contents are ordinary mutable guest RAM, including native transformed
    # instructions. The shared state loader restores them with TB invalidation.
