"""Original A6/A3 VOX plans preserve payloads and strict native boundaries."""
from dataclasses import FrozenInstanceError
from hashlib import sha256
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot715.vox_resources import VoxResources, _frames, _read, IMAGE_BASE, EXPECTED_SHA256
from test_ot715_keypad_firmware import native_keypad  # noqa: F401


def descriptor(source=0x90A6A60E, repeats=1):
    return struct.pack('<IBBBBHBB', source, 1, 2, 0, repeats, 0xFFFF, 1, 0)


@pytest.fixture(scope='module')
def original():
    filename = os.environ.get('OT715_FIRMWARE')
    if not filename:
        pytest.skip('Set OT715_FIRMWARE to the external original OT-715 raw image')
    raw = Path(filename).read_bytes()
    assert sha256(raw).hexdigest() == EXPECTED_SHA256
    return raw


@pytest.fixture(scope='module')
def resources(original):
    return VoxResources(original)


def test_unknown_or_mutable_image_is_not_admitted():
    for value in (None, b'unknown image', bytearray(b'unknown image')):
        with pytest.raises(ValueError, match='SHA256'):
            VoxResources(value)


def test_reads_require_a_bounded_physical_image_address():
    for address, size in ((IMAGE_BASE - 1, 1), (IMAGE_BASE, -1), (IMAGE_BASE + 4, 1)):
        with pytest.raises(ValueError, match='outside'):
            _read(bytes(4), address, size)


def test_actual_games_and_sound_catalogues_keep_distinct_linked_bounds(resources, original):
    games = [resource for resource in resources.resources if resource.game_slot is not None]
    sounds = [resource for resource in resources.resources if resource.game_slot is None]
    assert len(games) == 18 and len(sounds) == 12
    assert [resource.source for resource in games] == list(range(0x90A6A600, 0x90A6A612))
    assert sorted(resource.game_slot for resource in games) == list(range(18))
    assert [resource.source for resource in sounds] == list(range(0x90A3A324, 0x90A3A330))
    assert sum(resources.plan(descriptor(resource.source)).frame_count for resource in games) == 678
    for resource in resources.resources:
        offset = resource.address - IMAGE_BASE
        assert resource.data == original[offset:offset + len(resource.data)]
    assert sha256(original).hexdigest() == EXPECTED_SHA256


@pytest.mark.parametrize('source,name,address,length,slot,frames', [
    (0x90A6A60E, 'shoot_1.vox', 0x03B3D47A, 1030, 7, 57),
    (0x90A6A60F, 'shoot_2.vox', 0x03B3D880, 940, 8, 52),
    (0x90A6A607, 'explode_1.vox', 0x03B3C1F2, 472, 2, 26),
    (0x90A3A324, 'Bird.VOX', 0x03AFD840, 4000, None, 222),
])
def test_original_observed_game_effects_and_distinct_a3_sound(
        resources, source, name, address, length, slot, frames):
    plan = resources.plan(descriptor(source))
    assert (plan.filename, plan.resource_address, len(plan.resource_data),
            plan.game_slot, plan.frame_count) == (name, address, length, slot, frames)
    assert (plan.source_kind, plan.format_id, plan.mode, plan.stream_id) == (1, 2, 12, 1)
    assert (plan.repeats, plan.time_multiplier) == (1, 1)
    assert plan.resource_data[:4] == b'.VOX'
    assert plan.source_body == plan.resource_data[4:]
    assert len(plan.transport_data) == len(plan.source_body) == frames * 18
    assert plan.transport_padding_bytes == 0
    assert len(plan.encoded_frames) == frames and all(len(body) == 14 for body in plan.encoded_frames)
    assert plan.metadata()['duration_us'] == frames * 20_000
    assert plan.metadata()['factory_flags'] is None
    assert (plan.codec, plan.sample_rate, plan.samples_per_frame, plan.sample_count) == (
        'GSM-HR', 8000, 160, frames * 160)
    with pytest.raises(FrozenInstanceError):
        plan.mode = 11


def test_all_native_transport_frames_change_only_command_byte(resources):
    for resource in resources.resources:
        plan = resources.plan(descriptor(resource.source))
        for index, offset in enumerate(range(0, len(plan.source_body), 18)):
            source = plan.source_body[offset:offset + 18]
            transport = plan.transport_data[offset:offset + 18]
            assert source[:2] == b'\x90\x09'
            assert transport[:2] == b'\x3c\x09'
            assert transport[1:] == source[1:]
            assert plan.encoded_frames[index] == source[2:16]
            assert plan.frame_flags[index] == int.from_bytes(source[16:], 'little')
            assert plan.frame_flags[index] == (0x4200 if index % 12 == 11 else 0x0200)


def test_original_a3_cow_preview_repeats_only_native_body_and_keeps_continuous_frames(resources):
    single = resources.plan(descriptor(0x90A3A326))
    preview = resources.plan(descriptor(0x90A3A326, repeats=2))
    assert preview.repeats == 2 and preview.frame_count == 126
    assert preview.resource_data == single.resource_data
    assert preview.source_body == single.source_body
    assert preview.transport_data == single.transport_data * 2
    assert preview.encoded_frames == single.encoded_frames * 2
    assert preview.frame_flags == single.frame_flags * 2
    assert preview.sample_count == 126 * 160
    assert preview.transport_padding_bytes == 0


@pytest.mark.parametrize('source,repeats', [(0x90A6A60E, 2), (0x90A6A60F, 2),
                                          (0x90A3A326, 0), (0x90A3A326, 3)])
def test_two_pass_a3_preview_never_expands_games_or_unknown_repeat_policies(resources, source, repeats):
    with pytest.raises(ValueError, match='descriptor shape|A3 sound source'):
        resources.plan(descriptor(source, repeats=repeats))


@pytest.mark.parametrize('source', [True, None, 0x03B3D47A, 0x90A6A612,
                                  0x90A6A5FF, 0x90A3A307, 0x90A3A323])
def test_handles_cannot_select_ram_unknown_entries_or_seq(resources, source):
    with pytest.raises(ValueError, match='encoded-file'):
        resources.resolve(source)


@pytest.mark.parametrize('offset', range(4, 12))
def test_unobserved_descriptor_fields_cannot_borrow_a_valid_resource(resources, offset):
    request = bytearray(descriptor())
    request[offset] ^= 1
    with pytest.raises(ValueError, match='descriptor shape'):
        resources.plan(bytes(request))


@pytest.mark.parametrize('data', [None, bytearray(descriptor()), b'', descriptor()[:-1]])
def test_native_descriptor_requires_twelve_immutable_bytes(resources, data):
    with pytest.raises(ValueError, match='twelve-byte'):
        resources.plan(data)


@pytest.mark.parametrize('data,reason', [
    (b'.SEQ', 'header'), (bytearray(b'.VOX'), 'header'), (b'.VOX', 'complete'),
    (b'.VOX' + b'\x90\x09' + bytes(14) + b'\x00\x02\0', 'complete'),
    (b'.VOX' + b'\x8f\x09' + bytes(14) + b'\x00\x02', '0990'),
    (b'.VOX' + b'\x90\x08' + bytes(14) + b'\x00\x02', '0990'),
    (b'.VOX' + b'\x90\x09' + bytes(14) + b'\x00\x42', 'cadence'),
])
def test_unknown_frame_commands_counts_and_flags_remain_explicit(data, reason):
    with pytest.raises(ValueError, match=reason):
        _frames(data)


def test_original_factory_extraction_has_only_two_bits_and_same_column7_consumers(native_keypad):
    core, _, _ = native_keypad
    stop = 0x03C041A4

    def observed(uc, address, size, data):
        core.pending = ('stop', address)
        uc.emu_stop()

    core.uc.hook_add(UC_HOOK_CODE, observed, begin=stop, end=stop)
    core.uc.hook_add(UC_HOOK_CODE, observed, begin=0x03C05284, end=0x03C05284)
    core.uc.hook_add(UC_HOOK_CODE, observed, begin=0x03C02F72, end=0x03C02F72)
    # These are isolated ordinary caller frames for the original extraction
    # and both column7 consumers; no factory getter, runtime flag or DSP is supplied.
    stack, value_pointer, flags_pointer = 0x03090000, 0x03000200, 0x0307EBA4
    core.w32(stack + 0x48, flags_pointer)
    for value in range(256):
        core.write(value_pointer, bytes((value,)))
        core.cpu.set_reg(13, stack)
        core.cpu.set_reg(0, value_pointer)
        core.cpu.branch(0x03C0419B)
        assert core.run(1, quantum=100) == stop
        assert core.read(flags_pointer + 1, 1) == bytes(((value >> 4) & 3,))
        core.cpu.set_reg(1, flags_pointer)
        core.cpu.branch(0x03C05273)
        assert core.run(1, quantum=100) == 0x03C05284
        assert core.cpu.reg(0) == 10
        core.cpu.set_reg(2, flags_pointer)
        core.cpu.branch(0x03C02F65)
        assert core.run(1, quantum=100) == 0x03C02F72
        assert core.cpu.reg(3) == 10
