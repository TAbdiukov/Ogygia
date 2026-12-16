"""Read-only admission plans for original OT-715 A3 SEQ resources.

The original A0 catalogue selects files through the A3 offset directory.
Native 03C03F70 selects their type-one section and multiplies its 24-bit
timebase by the request scalar; 03C03CF4 omits the intermediate 01FE when
repeating a section. Plans describe those original bytes without opening a
guest file, allocating RAM, starting DSP work or supplying a completion.

Strict admission requires explicit program8 and channel volume. Approximate
admission reports substitute voices and missing channel initial state in the
host plan.
This planner admits SEQ only. The shared catalogue also supplies IAL files to
the separate native tone-register path. VOX codecs and unknown SEQ commands
remain unsupported under either policy.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import struct

from .approximate_synthesis import MODELED_PROGRAMS
from .sequence import MAX_BYTES, SequenceScore, decode_sequence
from .instrument_resources import InstrumentResources


EXPECTED_SHA256 = '00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462'
IMAGE_BASE = 0x03A00000
BANK_ADDRESS, CATALOGUE_ADDRESS = 0x03AFB644, 0x03B3DE50
CATALOGUE_COUNT_ADDRESS = 0x03B3DE4C
RECORD_BYTES, TRANSPORT_CHUNK_BYTES = 56, 14
MELODIC_RESET_POLICY = 'mseq-melodic-reset-piano-rom-kit-v2'


@dataclass(frozen=True)
class MelodyResource:
    source: int
    filename: str
    catalogue_address: int
    address: int
    data: bytes


@dataclass(frozen=True)
class MelodyPlan:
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
    section_address: int
    section_header: bytes
    section_data: bytes
    source_body: bytes
    raw_tick_scalar: int
    tick_microseconds: int
    transport_data: bytes
    score: SequenceScore
    approximate: bool
    approximations: tuple[str, ...]

    @property
    def programs(self):
        return tuple(sorted({note.program for note in self.score.notes if note.instrument is None}))

    def metadata(self):
        return dict(source=self.source, source_kind=self.source_kind, format_id=self.format_id,
                    descriptor_hex=self.descriptor.hex(), filename=self.filename,
                    catalogue_address=self.catalogue_address, resource_address=self.resource_address,
                    resource_bytes=len(self.resource_data), section_address=self.section_address,
                    section_bytes=len(self.section_data), repeats=self.repeats,
                    time_multiplier=self.time_multiplier, raw_tick_scalar=self.raw_tick_scalar,
                    tick_microseconds=self.tick_microseconds, source_bytes=len(self.source_body),
                    source_sha256=sha256(self.source_body).hexdigest(),
                    transport_bytes=len(self.transport_data),
                    transport_padding_bytes=len(self.transport_data) - len(self.source_body),
                    programs=self.programs, approximate=self.approximate,
                    instrument_resolutions=[asdict(instrument) for instrument in
                        sorted({note.instrument for note in self.score.notes if note.instrument},
                               key=lambda value: (value.selector, value.synthesis_pitch, value.map_address))],
                    approximations=self.approximations,
                    duration_us=self.score.duration_us, notes=len(self.score.notes),
                    polyphony=self.score.polyphony)


def _read(raw, address, size):
    offset = address - IMAGE_BASE
    if size < 0 or offset < 0 or offset + size > len(raw):
        raise ValueError('OT715 melody catalogue points outside the original image')
    return raw[offset:offset + size]


def _section(data):
    if (not isinstance(data, bytes) or len(data) < 34 or data[:4] != b'.SEQ'
            or data[4] & 15 != 1):
        raise ValueError('OT715 melody requires its complete supported SEQ header')
    scalar = int.from_bytes(data[18:21], 'little')
    if not scalar or data[22] != 1:
        raise ValueError('OT715 melody requires a positive timebase and one established section')
    header = data[24:32]
    extent = int.from_bytes(header[3:6], 'little') * 2
    if header[0] & 63 != 0x1E or header[2] & 63 != 1:
        raise ValueError('OT715 melody requires the original type-one SEQ section')
    if extent < 10 or 24 + extent + 2 != len(data) or data[-2:] != b'\x1f\0':
        raise ValueError('OT715 melody section extent or outer file ending differs')
    body = data[32:24 + extent]
    if body[-2:] != b'\xfe\1':
        raise ValueError('OT715 melody section lacks its final 01FE')
    return header, body, scalar


def _approximate_score(body, tick_microseconds):
    """Add decoder-only defaults for channels lacking state before first use.

    These commands are never transported to the DSP or inserted in guest RAM.
    Remove their synthetic controls from the returned score metadata; its notes
    retain the explicitly reported approximation until an original change.
    Alcatel MSEQ section 4.1.3.3 specifies the usual melodic reset as classic
    piano; independent Jazz/Latinos/Reggae field events corroborate that routing.
    Channel 9's instrument is resolved separately from the original ROM kit
    map by the image-bound planner. Its decoder-only program context is not a
    melodic patch request. See ot715-rom-percussion-selection.md.
    """
    words = struct.unpack(f'<{len(body) // 2}H', body)
    instruments, volumes = set(), set()
    missing_instruments, missing_volumes = set(), set()
    position = 0
    while position < len(words):
        word = words[position]
        position += 1
        opcode, channel = word & 31, (word >> 5) & 15
        if word == 0x01FE:
            break
        if opcode in (2, 0x17):
            if position >= len(words):
                raise ValueError('OT715 melody has a truncated two-word command')
            position += 1
            if opcode == 2:
                if channel not in instruments:
                    missing_instruments.add(channel)
                if channel not in volumes:
                    missing_volumes.add(channel)
        elif opcode == 3:
            instruments.add(channel)
        elif opcode == 4:
            volumes.add(channel)
    prefix, approximations = [], []
    for channel in sorted(missing_instruments):
        program = 0
        prefix.append((program << 9) | (channel << 5) | 3)
        if channel == 9:
            approximations.append(f'Channel {channel} has no melodic program request; '
                'decoder-only context 0 requires original ROM percussion resolution')
        else:
            approximations.append(f'Channel {channel} initial instrument unknown; '
                'inferred MSEQ melodic reset program 0; decoder-only approximation')
    for channel in sorted(missing_volumes):
        prefix.append((127 << 9) | (channel << 5) | 4)
        approximations.append(f'Channel {channel} initial volume unknown; decoder-only volume 127 approximation')
    prefixed = struct.pack(f'<{len(prefix)}H', *prefix) + body
    if len(prefixed) > MAX_BYTES:
        raise ValueError('OT715 approximate melody exceeds the bounded decoder')
    score = decode_sequence(prefixed, tick_microseconds=tick_microseconds)
    return replace(score, controls=score.controls[len(prefix):]), approximations


class MelodyResources:
    def __init__(self, raw):
        if not isinstance(raw, bytes) or sha256(raw).hexdigest() != EXPECTED_SHA256:
            raise ValueError('OT715 melody admission requires the exact original image SHA256')
        self.raw = raw
        self.instruments = InstrumentResources(raw)
        header = _read(raw, BANK_ADDRESS, 8)
        if header[:4] != bytes((0xA3, 0, 3, 0x10)):
            raise ValueError('OT715 melody A3 bank header differs')
        count = int.from_bytes(header[4:], 'little')
        if count != 48 or int.from_bytes(_read(raw, CATALOGUE_COUNT_ADDRESS, 4), 'little') != 46:
            raise ValueError('OT715 melody A0/A3 catalogue counts differ')
        offsets = struct.unpack('<49I', _read(raw, BANK_ADDRESS + 8, 49 * 4))
        if offsets[0] != 8 + 49 * 4 or any(a >= b for a, b in zip(offsets, offsets[1:])):
            raise ValueError('OT715 melody A3 directory overlaps or starts outside its data')
        resources = []
        for index in range(46):
            record_address = CATALOGUE_ADDRESS + index * RECORD_BYTES
            record = _read(raw, record_address, RECORD_BYTES)
            size, _, identifier = struct.unpack_from('<IIH', record)
            bank_index = identifier - 0xA300
            if bank_index != index + 2:
                raise ValueError('OT715 melody catalogue ID differs from its A3 link')
            address = BANK_ADDRESS + offsets[bank_index]
            extent = offsets[bank_index + 1] - offsets[bank_index]
            if not size or size > extent or extent - size > 3:
                raise ValueError('OT715 melody catalogue size differs from its A3 extent')
            if any(_read(raw, address + size, extent - size)):
                raise ValueError('OT715 melody A3 alignment padding changed')
            name = record[10:].split(b'\0', 1)[0].decode('ascii').rstrip('.')
            data = _read(raw, address, size)
            if not name or data[:4] != ('.' + name.rsplit('.', 1)[-1]).encode('ascii'):
                raise ValueError('OT715 melody filename and native format signature differ')
            resources.append(MelodyResource(0x90A30000 | identifier, name,
                                            record_address, address, data))
        self.resources = tuple(resources)

    def resolve(self, source):
        if type(source) is not int:
            raise ValueError('OT715 melody source requires an encoded A3 catalogue handle')
        for resource in self.resources:
            if source == resource.source:
                return resource
        raise ValueError(f'OT715 melody source is outside its A3 sound catalogue: {source:#x}')

    def plan(self, descriptor, *, approximate=False):
        if type(approximate) is not bool:
            raise ValueError('OT715 melody approximation policy must be boolean')
        if not isinstance(descriptor, bytes) or len(descriptor) != 12:
            raise ValueError('OT715 melody requires its native twelve-byte descriptor')
        source = int.from_bytes(descriptor[:4], 'little')
        kind, format_id, repeats, multiplier = descriptor[4], descriptor[5], descriptor[7], descriptor[10]
        if kind != 1 or format_id != 1:
            raise ValueError('OT715 melody stream admission supports encoded-file SEQ only; IAL/VOX use separate or unimplemented paths')
        if not repeats or not multiplier:
            raise ValueError('OT715 melody repeat count and time multiplier must be positive')
        resource = self.resolve(source)
        header, data, scalar = _section(resource.data)
        tick_microseconds = scalar * multiplier
        if tick_microseconds > 0xFFFFFF:
            raise ValueError('OT715 melody multiplied timebase exceeds its DSP 24-bit field')
        size = (len(data) - 2) * repeats + 2
        if size > MAX_BYTES:
            raise ValueError('OT715 repeated melody exceeds the bounded decoder')
        body = data[:-2] * (repeats - 1) + data
        if approximate:
            score, approximations = _approximate_score(body, tick_microseconds)
        else:
            score = decode_sequence(body, tick_microseconds=tick_microseconds)
            approximations = []
        score = replace(score, notes=tuple(self.instruments.resolve(note) for note in score.notes))
        # The original channel9 dispatch does not consult a melodic program.
        # Preserve such commands in the trace, while checking programs actually
        # used by the melodic path rather than rejecting an ignored selection.
        programs = {control.argument >> 4 for control in score.controls
                    if control.opcode == 3 and control.argument & 15 != 9}
        programs.update(note.program for note in score.notes if note.instrument is None)
        if not approximate and programs - {8}:
            raise ValueError(f'OT715 melody instrument programs are unsupported under this policy: {sorted(programs)}')
        if not score.notes or not 0 < score.duration_us <= 60_000_000 or len(score.notes) > 1024:
            raise ValueError('OT715 melody exceeds its bounded sixty-second/1024-note synthesis plan')
        for program in sorted(programs - {8}):
            if program in MODELED_PROGRAMS:
                approximations.append(f'Program {program} timbre requires explicit approximate synthesis; '
                                      'original DSP patch unknown')
            else:
                approximations.append(f'Program {program} uses the generic OT-756 voice; '
                                      'original DSP patch unknown')
        padding = (-len(body)) % TRANSPORT_CHUNK_BYTES
        return MelodyPlan(descriptor, source, kind, format_id, repeats, multiplier,
                          resource.filename, resource.catalogue_address, resource.address, resource.data,
                          resource.address + 32, header, data, body, scalar, tick_microseconds,
                          body + bytes(padding), score, approximate, tuple(approximations))
