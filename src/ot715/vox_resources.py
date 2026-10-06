"""Read-only plans for the original OT-715 native VOX sound files.

The A6 Games bank and A3 sound catalogue retain their own linked directory
bounds. Plans describe the original eighteen-byte stream1 records, including
the native command90-to3C rewrite. They neither open guest files nor decode
audio, allocate transport state, select factory flags or supply completions.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import struct

from .melody_resources import MelodyResources, EXPECTED_SHA256, IMAGE_BASE
from .resources import inspect_directory


GAME_BANK = 0x03B3AE0C
GAME_CATALOGUE = 0x03B3F9B8
GAME_COUNT = 0x03B3F9B4
FRAME_BYTES = 18
ENCODED_BYTES = 14
GAME_SLOTS = (0, 12, 13, 10, 4, 11, 17, 2, 3, 14, 15, 5, 6, 16, 7, 8, 9, 1)


@dataclass(frozen=True)
class VoxResource:
    source: int
    filename: str
    catalogue_address: int
    address: int
    data: bytes
    game_slot: int | None


@dataclass(frozen=True)
class VoxPlan:
    descriptor: bytes
    source: int
    source_kind: int
    format_id: int
    repeats: int
    time_multiplier: int
    filename: str
    catalogue_address: int
    resource_address: int
    resource_data: bytes
    source_body: bytes
    transport_data: bytes
    encoded_frames: tuple[bytes, ...]
    frame_flags: tuple[int, ...]
    game_slot: int | None
    mode: int = 12
    stream_id: int = 1
    # Original PC-suite ExportVox identifies gsm_hr; independently paired
    # native VOX/WAV assets establish the 8kHz,160-sample frame contract.
    # These are decoded media properties, not inferred ARM/DSP clock fields.
    codec: str = 'GSM-HR'
    sample_rate: int = 8000
    samples_per_frame: int = 160

    @property
    def frame_count(self):
        return len(self.encoded_frames)

    @property
    def transport_padding_bytes(self):
        return 0

    @property
    def sample_count(self):
        return self.frame_count * self.samples_per_frame

    def metadata(self):
        return dict(source=self.source, source_kind=self.source_kind, format_id=self.format_id,
                    descriptor_hex=self.descriptor.hex(), filename=self.filename,
                    catalogue_address=self.catalogue_address, resource_address=self.resource_address,
                    resource_bytes=len(self.resource_data), source_bytes=len(self.source_body),
                    source_sha256=sha256(self.source_body).hexdigest(),
                    transport_bytes=len(self.transport_data), transport_padding_bytes=0,
                    frame_count=self.frame_count, encoded_bytes_per_frame=ENCODED_BYTES,
                    game_slot=self.game_slot, repeats=self.repeats,
                    time_multiplier=self.time_multiplier, mode=self.mode, stream_id=self.stream_id,
                    codec=self.codec, sample_rate=self.sample_rate,
                    samples_per_frame=self.samples_per_frame, sample_count=self.sample_count,
                    duration_us=self.sample_count * 1_000_000 // self.sample_rate,
                    factory_flags=None)


def _read(raw, address, size):
    offset = address - IMAGE_BASE
    if size < 0 or offset < 0 or offset + size > len(raw):
        raise ValueError('OT715 VOX resource points outside the original image')
    return raw[offset:offset + size]


def _frames(data):
    if not isinstance(data, bytes) or data[:4] != b'.VOX':
        raise ValueError('OT715 VOX requires the original four-byte header')
    body = data[4:]
    if not body or len(body) % FRAME_BYTES:
        raise ValueError('OT715 VOX requires complete eighteen-byte frames')
    encoded, flags, transport = [], [], bytearray()
    for index, offset in enumerate(range(0, len(body), FRAME_BYTES)):
        frame = body[offset:offset + FRAME_BYTES]
        marker, flag = struct.unpack_from('<H', frame)[0], struct.unpack_from('<H', frame, 16)[0]
        if marker != 0x0990:
            raise ValueError('OT715 VOX requires native command0990 and its nine-word count')
        if flag != (0x4200 if index % 12 == 11 else 0x0200):
            raise ValueError('OT715 VOX frame flags differ from the original cadence')
        encoded.append(frame[2:16])
        flags.append(flag)
        transport.extend(b'\x3c\x09' + frame[2:])
    return body, bytes(transport), tuple(encoded), tuple(flags)


class VoxResources:
    def __init__(self, raw):
        if not isinstance(raw, bytes) or sha256(raw).hexdigest() != EXPECTED_SHA256:
            raise ValueError('OT715 VOX admission requires the exact original image SHA256')
        bank = [entry for entry in inspect_directory(raw)['entries'] if entry['tag'] == 0xA6]
        if (len(bank) != 1 or bank[0]['kind'] != 0x1000
                or bank[0]['address'] + 4 != GAME_BANK or bank[0]['next'] != 0x03B3DE2C):
            raise ValueError('OT715 VOX linked Games bank differs')
        count = int.from_bytes(_read(raw, GAME_BANK + 4, 2), 'little')
        if count != 18 or int.from_bytes(_read(raw, GAME_COUNT, 4), 'little') != count:
            raise ValueError('OT715 VOX native Games bank/catalogue counts differ')
        offsets = struct.unpack('<19H', _read(raw, GAME_BANK + 6, 38))
        if (offsets[0] != 44 or any(a >= b for a, b in zip(offsets, offsets[1:]))
                or GAME_BANK + offsets[-1] != bank[0]['next']):
            raise ValueError('OT715 VOX Games directory overlaps or differs from its linked sentinel')
        resources = []
        for index in range(count):
            record_address = GAME_CATALOGUE + 56 * index
            row = _read(raw, record_address, 56)
            length, _, identifier = struct.unpack_from('<IIH', row)
            if identifier != 0xA600 + index or length != offsets[index + 1] - offsets[index]:
                raise ValueError('OT715 VOX Games catalogue ID/extent differs from its bank')
            filename = row[10:].split(b'\0', 1)[0].decode('ascii')
            if not filename or '/' in filename or '\\' in filename or not filename.endswith('.vox'):
                raise ValueError('OT715 VOX Games filename is outside its native catalogue shape')
            address = GAME_BANK + offsets[index]
            data = _read(raw, address, length)
            _frames(data)
            resources.append(VoxResource(0x90A60000 | identifier, filename, record_address,
                                         address, data, GAME_SLOTS[index]))
        # The distinct existing A3 directory validates its own u32 offsets,
        # catalogue lengths and external zero alignment before VOX framing.
        for resource in MelodyResources(raw).resources:
            if resource.data[:4] == b'.VOX':
                _frames(resource.data)
                resources.append(VoxResource(resource.source, resource.filename,
                                             resource.catalogue_address, resource.address,
                                             resource.data, None))
        self.resources = tuple(resources)
        self._by_source = {resource.source: resource for resource in resources}

    def resolve(self, source):
        if type(source) is not int or source not in self._by_source:
            raise ValueError('OT715 VOX source requires an original A6/A3 encoded-file handle')
        return self._by_source[source]

    def plan(self, descriptor):
        if not isinstance(descriptor, bytes) or len(descriptor) != 12:
            raise ValueError('OT715 VOX requires its native twelve-byte descriptor')
        if (descriptor[4:7] != b'\1\2\0' or descriptor[7] not in (1, 2)
                or descriptor[8:12] != bytes((255, 255, 1, 0))):
            raise ValueError('OT715 VOX requires the observed encoded-file format2 descriptor shape')
        source = int.from_bytes(descriptor[:4], 'little')
        resource = self.resolve(source)
        repeats = descriptor[7]
        if repeats == 2 and resource.game_slot is not None:
            raise ValueError('OT715 VOX two-pass preview requires an original A3 sound source')
        body, transport, encoded, flags = _frames(resource.data)
        # The native format2 file consumer rewinds to body offset4 between
        # passes, without another header or START. Codec history is continuous.
        return VoxPlan(descriptor, source, 1, 2, repeats, 1, resource.filename,
                       resource.catalogue_address, resource.address, resource.data,
                       body, transport * repeats, encoded * repeats, flags * repeats, resource.game_slot)
