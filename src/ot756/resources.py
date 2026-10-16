"""Bounded, read-only inspection of OT-756's original resource directory.

These helpers describe bytes. They do not open native handles, allocate guest
descriptors, change reference counts, or establish physical memory aliases.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import struct


SUPPORTED_IMAGE_SIZE = 0x1000000
SUPPORTED_IMAGE_SHA256 = "fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880"
RESOURCE_ANCHOR = 0x03800034
DESCRIPTOR_ADDRESS = 0x031635A0
DESCRIPTOR_COUNT = 50
DESCRIPTOR_SIZE = 20


class ResourceError(ValueError):
    """Invalid resource metadata or an unbacked inspection address."""


@dataclass(frozen=True)
class ResourceMapping:
    """One half-open data-pointer range backed by an explicit raw-file range."""

    raw_start: int
    address_start: int
    size: int
    name: str

    @property
    def address_end(self) -> int:
        return self.address_start + self.size


# Binary directory consistency establishes these *inspection* translations.
# The second range is a separate factory-data window, not a global alias delta.
OT756_RESOURCE_MAPPINGS = (
    ResourceMapping(0x800000, 0x03800000, 0x800000, "image-resource/code-data"),
    ResourceMapping(0x7FC000, 0x02FFC000, 0x4000, "factory-data"),
)


class ResourceImage:
    def __init__(self, raw: bytes, mappings: tuple[ResourceMapping, ...]):
        self.raw = bytes(raw)
        self.mappings = tuple(mappings)
        for mapping in self.mappings:
            if (mapping.size <= 0 or mapping.raw_start < 0
                    or mapping.raw_start + mapping.size > len(self.raw)
                    or mapping.address_start < 0 or mapping.address_end > 0x100000000):
                raise ResourceError(f"invalid backing range: {mapping.name}")
        for index, mapping in enumerate(self.mappings):
            for other in self.mappings[index + 1:]:
                if max(mapping.address_start, other.address_start) < min(mapping.address_end, other.address_end):
                    raise ResourceError("ambiguous overlapping address ranges")

    def raw_offset(self, address: int, size: int = 1) -> int:
        if address < 0 or size < 0 or address + size > 0x100000000:
            raise ResourceError(f"invalid extent: address={address:#x}, size={size:#x}")
        for mapping in self.mappings:
            if mapping.address_start <= address < mapping.address_end and address + size <= mapping.address_end:
                return mapping.raw_start + address - mapping.address_start
        raise ResourceError(f"unbacked extent: address={address:#010x}, size={size:#x}")

    def read(self, address: int, size: int) -> bytes:
        offset = self.raw_offset(address, size)
        return self.raw[offset:offset + size]


def supported_resource_image(raw: bytes) -> ResourceImage:
    """Select known data ranges only for the exact externally supplied image."""
    if len(raw) != SUPPORTED_IMAGE_SIZE or hashlib.sha256(raw).hexdigest() != SUPPORTED_IMAGE_SHA256:
        raise ResourceError("unsupported OT-756 image identity; resource mapping was not selected")
    return ResourceImage(raw, OT756_RESOURCE_MAPPINGS)


@dataclass(frozen=True)
class ResourceRecord:
    address: int
    raw_offset: int
    next_address: int
    tag: int
    kind: int


@dataclass(frozen=True)
class ResourceField:
    index: int
    address: int
    raw_offset: int
    length: int


@dataclass(frozen=True)
class ResourceLayout:
    tag: int
    data_record: ResourceRecord
    index_record: ResourceRecord
    offset_width: int
    fields: tuple[ResourceField, ...]


@dataclass(frozen=True)
class ResourceInventory:
    image: ResourceImage
    records: tuple[ResourceRecord, ...]
    termination: str
    terminal_address: int
    diagnostic: str | None = None

    def layout(self, tag: int) -> ResourceLayout:
        """Resolve native inline/split metadata without creating a guest handle."""
        if not 1 <= tag <= 0xFF:
            raise ResourceError("resource tag must be in [1, 255]")
        matches = [record for record in self.records if record.tag == tag]
        if not matches:
            raise ResourceError(f"resource tag {tag:#x} is absent from the traversed chain")
        first = matches[0]
        if first.kind in (0x1000, 0x1003):
            data_record = index_record = first
        elif first.kind in (0x1001, 0x1002):
            if len(matches) < 2 or {first.kind, matches[1].kind} != {0x1001, 0x1002}:
                raise ResourceError(f"resource tag {tag:#x} has missing or duplicate split metadata")
            pair = (first, matches[1])
            data_record = next(record for record in pair if record.kind == 0x1001)
            index_record = next(record for record in pair if record.kind == 0x1002)
        else:
            raise ResourceError(f"unsupported resource kind {first.kind:#x} for tag {tag:#x}")
        wide = index_record.kind == 0x1003
        width = 4 if wide else 2
        count = struct.unpack("<H", self.image.read(index_record.address + 8, 2))[0]
        table = index_record.address + (12 if wide else 10)
        packed = self.image.read(table, width * (count + 1))
        if index_record.next_address > index_record.address and index_record.address < index_record.next_address < table + len(packed):
            raise ResourceError(f"resource tag {tag:#x} index overlaps the next record")
        offsets = struct.unpack(f"<{count + 1}{'I' if wide else 'H'}", packed)
        if any(end < start for start, end in zip(offsets, offsets[1:])):
            raise ResourceError(f"resource tag {tag:#x} has descending offsets")
        data_base = data_record.address + 4
        # Inline offsets cannot point into their own directory/index header.
        minimum_offset = (table + len(packed) - data_base) if data_record is index_record else 4
        if offsets[0] < minimum_offset:
            raise ResourceError(f"resource tag {tag:#x} points into its metadata")
        if data_record.next_address > data_record.address and data_base + offsets[-1] > data_record.next_address:
            raise ResourceError(f"resource tag {tag:#x} payload overlaps the next record")
        fields = []
        for index, (start, end) in enumerate(zip(offsets, offsets[1:])):
            address = data_base + start
            raw_offset = self.image.raw_offset(address, end - start)
            fields.append(ResourceField(index, address, raw_offset, end - start))
        return ResourceLayout(tag, data_record, index_record, width, tuple(fields))


def inspect_directory(image: ResourceImage, *, anchor: int = RESOURCE_ANCHOR,
                      max_records: int = 256) -> ResourceInventory:
    """Follow next:u32/tag:u16/kind:u16, stopping diagnostically on bad links."""
    if max_records <= 0:
        raise ResourceError("max_records must be positive")
    address = anchor
    records: list[ResourceRecord] = []
    seen: set[int] = set()
    while address:
        if address == 0xFFFFFFFF:
            return ResourceInventory(image, tuple(records), "erased_link", address, "erased link is not a null terminator")
        if address in seen:
            return ResourceInventory(image, tuple(records), "cycle", address, "directory link revisits a record")
        if len(records) >= max_records:
            return ResourceInventory(image, tuple(records), "record_limit", address, "bounded record limit reached")
        if address & 3:
            return ResourceInventory(image, tuple(records), "unaligned_link", address, "directory record is not word-aligned")
        try:
            raw_offset = image.raw_offset(address, 8)
            next_address, tag, kind = struct.unpack("<IHH", image.read(address, 8))
        except ResourceError as exc:
            return ResourceInventory(image, tuple(records), "unbacked_link", address, str(exc))
        records.append(ResourceRecord(address, raw_offset, next_address, tag, kind))
        seen.add(address)
        address = next_address
    return ResourceInventory(image, tuple(records), "null", 0)


@dataclass(frozen=True)
class NativeResourceDescriptor:
    """Passive decode of one 20-byte native RAM descriptor; no lifetime emulation."""

    index: int
    tag: int
    data_base: int
    index_table: int
    auxiliary: int
    reference_count: int
    wide_offsets: bool

    @classmethod
    def decode(cls, index: int, raw: bytes) -> NativeResourceDescriptor:
        if not 0 <= index < DESCRIPTOR_COUNT or len(raw) != DESCRIPTOR_SIZE:
            raise ResourceError("descriptor requires index [0, 50) and exactly 20 bytes")
        if raw[17] not in (0, 1):
            raise ResourceError("descriptor has an invalid wide-offset flag")
        tag = struct.unpack_from("<H", raw)[0]
        data_base, index_table, auxiliary = struct.unpack_from("<III", raw, 4)
        return cls(index, tag, data_base, index_table, auxiliary, raw[16], bool(raw[17]))
