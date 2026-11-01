import hashlib
import os

import pytest

from ot208 import analog_revision as revision
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * revision.IMAGE_SIZE)
    monkeypatch.setattr(revision, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(image).hexdigest())
    reads = []

    def read(address, size):
        assert revision.IMAGE_BASE <= address < address + size <= revision.IMAGE_BASE + len(image)
        reads.append((address, size))
        return bytes(image[address - revision.IMAGE_BASE:address - revision.IMAGE_BASE + size])

    def create(value=None):
        return revision.AnalogRevisionInput(image, memory_read=read, value=value)

    return image, reads, read, create


@pytest.mark.parametrize('pc', revision.CONSUMERS)
def test_unconfigured_input_stays_diagnostic_without_reading_code_or_counting(fixture, pc):
    _, reads, _, create = fixture
    input = create()
    with pytest.raises(Trap, match='UNKNOWN.*not configured'):
        input.read_override(revision.ADDRESS, 2, pc=pc)
    assert reads == []
    assert not input.snapshot()['configured']
    assert not any(input.read_counts.values())


@pytest.mark.parametrize('pc', revision.CONSUMERS)
@pytest.mark.parametrize('value', [0, 0x1234, 0x8C01, 0x8D00, 0xFFFF])
def test_explicit_input_checks_each_native_code_and_literal_span(fixture, pc, value):
    _, reads, _, create = fixture
    input = create(value)
    assert input.read_override(revision.ADDRESS, 2, pc=pc) == value
    assert reads == list(revision.CONSUMERS[pc][1])
    assert input.read_counts[pc] == 1
    snapshot = input.snapshot()
    assert snapshot['configured'] and snapshot['value'] == value
    assert 'EMULATOR POLICY' in snapshot['policy']
    assert snapshot['physical_phone_revision'] == 'UNKNOWN'
    snapshot['read_counts'][pc] = 42
    assert input.read_counts[pc] == 1


@pytest.mark.parametrize('width', [0, 1, 3, 4, 8, None, True, 2.0])
def test_width_is_preserved_and_rejection_has_no_side_effect(fixture, width):
    _, reads, _, create = fixture
    input = create(0x1234)
    with pytest.raises(Trap, match='halfword'):
        input.read_override(revision.ADDRESS, width, pc=0x080EC38E)
    with pytest.raises(Trap, match='halfword'):
        input.write_override(revision.ADDRESS, width, 0)
    assert not reads and not any(input.read_counts.values())


@pytest.mark.parametrize('pc', [0, 0x080EC38D, 0x080EC38F, 0x080D8D76, 0x08184374,
                              0x80500004, None, True, float(0x080EC38E)])
def test_other_callers_never_receive_a_revision(fixture, pc):
    _, reads, _, create = fixture
    input = create(0x1234)
    with pytest.raises(Trap, match='unapproved native consumer'):
        input.read_override(revision.ADDRESS, 2, pc=pc)
    assert reads == [] and not any(input.read_counts.values())


@pytest.mark.parametrize('pc', revision.CONSUMERS)
@pytest.mark.parametrize('span_index', [0, 1])
def test_live_code_or_literal_mutation_disproves_the_guard(fixture, pc, span_index):
    image, _, _, create = fixture
    input = create(0x1234)
    address = revision.CONSUMERS[pc][1][span_index][0]
    image[address - revision.IMAGE_BASE] ^= 1
    with pytest.raises(Trap, match='code or literal changed'):
        input.read_override(revision.ADDRESS, 2, pc=pc)
    assert not any(input.read_counts.values())


@pytest.mark.parametrize('result', [None, b'', b'\xA5', 123])
def test_incomplete_ordinary_code_capture_is_diagnostic(fixture, result):
    image, _, _, _ = fixture
    input = revision.AnalogRevisionInput(image, memory_read=lambda address, size: result, value=0x1234)
    with pytest.raises(Trap, match='code or literal changed'):
        input.read_override(revision.ADDRESS, 2, pc=0x080EC38E)
    assert not any(input.read_counts.values())


def test_ordinary_read_failure_is_diagnostic(fixture):
    image, _, _, _ = fixture

    def read(address, size):
        raise ValueError('unmapped')

    input = revision.AnalogRevisionInput(image, memory_read=read, value=0x1234)
    with pytest.raises(Trap, match='unreadable'):
        input.read_override(revision.ADDRESS, 2, pc=0x080EC38E)


@pytest.mark.parametrize('value', [-1, 0x10000, True, False, 0.0, '8c01', b'00'])
def test_invalid_configured_value_is_rejected(fixture, value):
    with pytest.raises(ValueError, match='unsigned halfword'):
        fixture[3](value)


def test_identity_is_read_only_and_unrelated_addresses_are_unowned(fixture):
    _, reads, _, create = fixture
    input = create(0x1234)
    with pytest.raises(Trap, match='read-only'):
        input.write_override(revision.ADDRESS, 2, 0, pc=0x080EC38E)
    for address in (0x80500000, 0x80500005, 0x80500008, None, True, float(revision.ADDRESS)):
        assert input.read_override(address, 2, pc=0x080EC38E) is None
        assert input.write_override(address, 2, 0) is False
    assert reads == [] and not any(input.read_counts.values())


def test_wrong_external_image_and_missing_memory_callback_are_rejected(fixture):
    image, _, read, _ = fixture
    with pytest.raises(ValueError, match='image identity'):
        revision.AnalogRevisionInput(image[:-1], memory_read=read)
    changed = bytearray(image)
    changed[-1] ^= 1
    with pytest.raises(ValueError, match='image identity'):
        revision.AnalogRevisionInput(changed, memory_read=read)
    with pytest.raises(ValueError, match='external unlocked image buffer'):
        revision.AnalogRevisionInput('not an image', memory_read=read)
    with pytest.raises(ValueError, match='ordinary-memory'):
        revision.AnalogRevisionInput(image, memory_read=None)


def test_real_external_unlocked_native_consumers_and_strict_default():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    image, _ = load_unlocked(path)

    def read(address, size):
        assert revision.IMAGE_BASE <= address < address + size <= revision.IMAGE_BASE + len(image.data)
        return image.data[address - revision.IMAGE_BASE:address - revision.IMAGE_BASE + size]

    strict = revision.AnalogRevisionInput(image.data, memory_read=read)
    for pc in revision.CONSUMERS:
        with pytest.raises(Trap, match='not configured'):
            strict.read_override(revision.ADDRESS, 2, pc=pc)
    # This is an explicit synthetic test input, not a detected revision.
    input = revision.AnalogRevisionInput(image.data, memory_read=read, value=0x1234)
    for pc in revision.CONSUMERS:
        # Thumb LDRH (immediate) is 10001 imm5 Rn Rd. This checks the actual
        # caller positions without embedding any original instruction bytes.
        instruction = int.from_bytes(read(pc, 2), 'little')
        assert instruction & 0xF800 == 0x8800
        assert input.read_override(revision.ADDRESS, 2, pc=pc) == 0x1234
