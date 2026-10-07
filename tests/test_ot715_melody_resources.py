"""Original catalogue/repeat plans are pure and preserve unsupported boundaries."""
from dataclasses import FrozenInstanceError
from hashlib import sha256
import os
from pathlib import Path
import struct

import pytest

from ot715.melody_resources import (
    EXPECTED_SHA256, MelodyResources, _approximate_score, _section,
)
from ot715.sequence import decode_sequence


def words(*values):
    return struct.pack(f'<{len(values)}H', *values)


def descriptor(source=0x90A3A307, *, kind=1, format_id=1, repeats=1, multiplier=1):
    return source.to_bytes(4, 'little') + bytes((kind, format_id, 0, repeats, 255, 255, multiplier, 0))


def resource(body, *, scalar=5208, section_type=1, count=1):
    header = bytearray(24)
    header[:5] = b'.SEQ\1'
    header[18:21] = scalar.to_bytes(3, 'little')
    header[22] = count
    section = bytearray(8)
    section[0] = 0x9E
    section[2] = section_type
    section[3:6] = ((len(body) + 8) // 2).to_bytes(3, 'little')
    return bytes(header + section) + body + b'\x1f\0'


@pytest.fixture(scope='module')
def original():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert sha256(raw).hexdigest() == EXPECTED_SHA256
    return raw


@pytest.fixture(scope='module')
def catalogue(original):
    return MelodyResources(original)


def test_image_admission_never_accepts_unverified_or_mutable_data():
    for data in (b'not a firmware', bytearray(b'not a firmware'), None):
        with pytest.raises(ValueError, match='SHA256'):
            MelodyResources(data)


@pytest.mark.parametrize('change,reason', [
    ('signature', 'header'), ('scalar', 'timebase'), ('sections', 'section'),
    ('type', 'type-one'), ('extent', 'extent'), ('outer', 'ending'), ('end', '01FE'),
])
def test_bounded_section_parser_rejects_unestablished_structure(change, reason):
    data = bytearray(resource(words(0x003B, 0x01FE)))
    if change == 'signature':
        data[0] = 0
    elif change == 'scalar':
        data[18:21] = bytes(3)
    elif change == 'sections':
        data[22] = 2
    elif change == 'type':
        data[26] = 2
    elif change == 'extent':
        data[27:30] = (100).to_bytes(3, 'little')
    elif change == 'outer':
        data[-2:] = bytes(2)
    else:
        data[-4:-2] = bytes(2)
    with pytest.raises(ValueError, match=reason):
        _section(bytes(data))


def test_decoder_only_approximation_does_not_change_native_bytes_or_controls():
    channel = 9
    data = words(0x003B, (60 << 9) | (channel << 5) | 2, (10 << 6) | 40,
                 (10 << 5) | 0x16, (32 << 9) | (channel << 5) | 3,
                 (60 << 9) | (channel << 5) | 4,
                 (61 << 9) | (channel << 5) | 2, (10 << 6) | 40, 0x01FE)
    before = bytes(data)
    with pytest.raises(ValueError, match='instrument/channel volume'):
        decode_sequence(data, tick_microseconds=5000)
    score, approximations = _approximate_score(data, 5000)
    assert data == before
    assert [(note.program, note.volume, note.start_tick) for note in score.notes] == [
        (0, 127, 0), (32, 60, 10)]
    assert len(approximations) == 2
    assert any('ROM percussion' in item for item in approximations)
    assert any('initial volume unknown' in item for item in approximations)
    assert [(item.opcode, item.argument) for item in score.controls] == [
        (0x1B, 1), (3, (32 << 4) | channel), (4, (60 << 4) | channel)]


def test_approximation_cannot_make_unknown_opcode_or_missing_parameter_supported():
    for body in (words(0x17, 0x01FE), words(2), words(0x11, 0x01FE)):
        with pytest.raises(ValueError):
            _approximate_score(body, 5000)


def test_original_catalogue_resolves_files_without_scanning_or_treating_handles_as_pointers(catalogue, original):
    assert len(catalogue.resources) == 46
    assert [item.source for item in catalogue.resources] == list(range(0x90A3A302, 0x90A3A330))
    drum = catalogue.resolve(0x90A3A307)
    assert (drum.filename, drum.address, drum.catalogue_address, len(drum.data)) == (
        'Drum.SEQ', 0x03AFB880, 0x03B3DF68, 134)
    assert drum.data == original[0xFB880:0xFB906]
    for source in (True, None, 0x03AFB880, 0x90A3A300, 0x90A3A330, 0x90A6A60E):
        with pytest.raises(ValueError):
            catalogue.resolve(source)
    with pytest.raises(FrozenInstanceError):
        drum.address = 0


def test_original_startup_plan_matches_accepted_source_transport_and_score(catalogue, original):
    before = sha256(original).hexdigest()
    plan = catalogue.plan(descriptor())
    assert plan.source == 0x90A3A307 and plan.source_kind == plan.format_id == 1
    assert plan.repeats == plan.time_multiplier == 1
    assert plan.section_address == 0x03AFB8A0 and len(plan.section_data) == 100
    assert plan.source_body == original[0xFB8A0:0xFB904]
    assert plan.transport_data == plan.source_body + bytes(12)
    assert plan.tick_microseconds == 5208 and plan.score.duration_us == 3051888
    assert plan.programs == (8,) and plan.score.polyphony == 2
    assert not plan.approximate and not plan.approximations
    assert plan.metadata()['transport_padding_bytes'] == 12
    assert sha256(original).hexdigest() == before


@pytest.mark.parametrize('repeats,multiplier', [(1, 1), (2, 1), (2, 2)])
def test_circus_plan_preserves_native_repeat_endings_and_runtime_scalar(catalogue, repeats, multiplier):
    plan = catalogue.plan(descriptor(0x90A3A31A, repeats=repeats, multiplier=multiplier))
    assert plan.filename == 'Circus.SEQ' and len(plan.section_data) == 708
    assert plan.section_address == 0x03AFC052 and plan.raw_tick_scalar == 2604
    assert plan.source_body == plan.section_data[:-2] * (repeats - 1) + plan.section_data
    assert plan.source_body[-2:] == b'\xfe\1'
    assert plan.transport_data.startswith(plan.source_body) and len(plan.transport_data) % 14 == 0
    assert not any(plan.transport_data[len(plan.source_body):])
    assert len(plan.score.notes) == 139 * repeats and plan.score.polyphony == 8
    assert plan.tick_microseconds == 2604 * multiplier
    assert plan.score.duration_us == 9124416 * repeats * multiplier
    if repeats == 2:
        assert plan.score.notes[139].start_tick == 3504


@pytest.mark.parametrize('input_descriptor,reason', [
    (b'', 'twelve-byte'), (bytes(13), 'twelve-byte'),
    (descriptor(kind=0), 'encoded-file'), (descriptor(format_id=0), 'IAL/VOX'),
    (descriptor(format_id=2), 'IAL/VOX'), (descriptor(repeats=0), 'positive'),
    (descriptor(multiplier=0), 'positive'), (descriptor(0x90A3A300), 'catalogue'),
    (descriptor(0x90A3A31A, repeats=255), 'bounded decoder'),
    (descriptor(0x90A3A31A, repeats=7), 'duration'),
], ids=['empty', 'long', 'memory-source', 'ial-format', 'vox-format', 'zero-repeat',
        'zero-scalar', 'list-handle', 'repeat-byte-bound', 'repeat-duration-bound'])
def test_unsupported_requests_do_not_receive_a_plan(catalogue, input_descriptor, reason):
    with pytest.raises(ValueError, match=reason):
        catalogue.plan(input_descriptor)


def test_strict_plan_rejects_other_instruments_and_unknown_channel_defaults(catalogue):
    with pytest.raises(ValueError, match='instrument programs'):
        catalogue.plan(descriptor(0x90A3A309))  # Fanfar explicitly selects program0.
    with pytest.raises(ValueError, match='instrument/channel volume'):
        catalogue.plan(descriptor(0x90A3A31D))  # Zouk never selects channel9's instrument.
    with pytest.raises(ValueError, match='boolean'):
        catalogue.plan(descriptor(), approximate=1)


def test_explicit_approximation_retains_original_zouk_bytes_and_reports_missing_patch(catalogue):
    plan = catalogue.plan(descriptor(0x90A3A31D), approximate=True)
    assert plan.filename == 'Zouk.SEQ' and len(plan.section_data) == 998
    assert plan.source_body == plan.section_data and plan.score.duration_us == 14655312
    assert plan.programs == (8, 32) and len(plan.score.notes) == 209
    assert plan.approximate and len(plan.approximations) == 2
    assert any('Channel 9' in item and 'ROM percussion' in item for item in plan.approximations)
    assert any('Program 32' in item and 'unknown' in item for item in plan.approximations)
    assert {note.program for note in plan.score.notes if note.channel == 9} == {0}
    assert {note.instrument.preset_id for note in plan.score.notes if note.channel == 9} == {11, 18}


@pytest.mark.parametrize('approximate', [False, True])
def test_no_policy_reinterprets_original_ial_or_vox_as_a_sequence(catalogue, approximate):
    for signature in (b'.IAL', b'.VOX'):
        item = next(resource for resource in catalogue.resources if resource.data[:4] == signature)
        with pytest.raises(ValueError, match='SEQ header'):
            catalogue.plan(descriptor(item.source), approximate=approximate)


def test_mutated_original_image_is_rejected_before_catalogue_resolution(original):
    changed = bytearray(original)
    changed[0xFB650] ^= 1
    with pytest.raises(ValueError, match='SHA256'):
        MelodyResources(bytes(changed))


def test_full_original_catalogue_has_explicit_and_approximate_policy_coverage(catalogue):
    admitted = {False: set(), True: set()}
    for approximate in admitted:
        for item in catalogue.resources:
            try:
                plan = catalogue.plan(descriptor(item.source), approximate=approximate)
            except ValueError:
                continue
            admitted[approximate].add(plan.filename)
            assert plan.resource_data == item.data
    assert admitted[False] == {'Notify.SEQ', 'Drum.SEQ', 'Circus.SEQ'}
    assert admitted[True] == {item.filename for item in catalogue.resources
                              if item.data[:4] == b'.SEQ'}
    assert len(admitted[True]) == 24


def test_original_relative_timebase_controls_are_decoded_without_changing_transported_bytes(catalogue):
    item = next(item for item in catalogue.resources if item.filename == 'Chimeshigh.SEQ')
    plan = catalogue.plan(descriptor(item.source), approximate=True)
    assert plan.source_body == plan.section_data
    assert plan.score.notes[0].duration_ticks == 22
    assert any(control.opcode == 0x1B and control.argument == 2
               for control in plan.score.controls)
    # The original Delay24 stays in the independent absolute-time domain.
    assert plan.score.notes[1].start_tick == 24


def test_instrument_approximation_still_rejects_zero_relative_timebase():
    with pytest.raises(ValueError, match='relative time base'):
        _approximate_score(words(0x001B, (60 << 9) | 2, (2 << 6) | 40, 0x01FE), 5000)
