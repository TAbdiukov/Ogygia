"""Synthetic stream fixtures; supplied phone/reference bytes are never tests."""
import hashlib
import json

import pytest

from ot208.security import SE_BASE, SecurityEngine
from phoneemu.errors import Trap


BASE = SE_BASE
CONTROL, SOURCE, SEED, ENCRYPT, DECRYPT = (BASE + x for x in (0xC0, 0xC4, 0xC8, 0xCC, 0xD0))


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def fixture(tmp_path):
    source = bytes.fromhex('0123456789abcdef10203040')
    output = bytes.fromhex('78563412efcdab9004030201')
    firmware = b'head' + source + b'tail'
    (tmp_path / 'reference.bin').write_bytes(output)
    manifest = dict(firmware_sha256=digest(firmware), source_offset=4,
                    source_sha256=digest(source), length=len(source), seed=0x12345678,
                    mode=14, operation='decrypt', output_path='reference.bin',
                    output_sha256=digest(output))
    path = tmp_path / 'replay.json'
    path.write_text(json.dumps(manifest))
    return dict(path=path, manifest=manifest, firmware=firmware, source=source,
                output=output, output_path=tmp_path / 'reference.bin')


def replay_engine(fixture):
    return SecurityEngine(mode='ui-first', firmware_data=fixture['firmware'],
                          replay_manifest=fixture['path'])


def arm(engine, seed=0x12345678, control=0xC0E):
    engine.write(CONTROL, 4, control)
    engine.write(SEED, 4, seed)


def words(data):
    return [int.from_bytes(data[i:i + 4], 'little') for i in range(0, len(data), 4)]


def test_default_strict_state_accepts_register_writes_but_never_invents_output():
    engine = SecurityEngine()
    assert engine.read(CONTROL, 2) == engine.read(CONTROL, 4) == 0
    arm(engine)
    engine.write(SOURCE, 4, 0x11223344)
    for address in (ENCRYPT, DECRYPT):
        with pytest.raises(Trap, match='algorithm UNKNOWN'):
            engine.read(address, 4)
    assert engine.snapshot()['output_reads'] == 0
    assert not engine.snapshot()['compatibility_not_authenticity']


def test_ui_first_without_external_replay_is_still_strict():
    engine = SecurityEngine(mode='ui-first')
    arm(engine)
    engine.write(SOURCE, 4, 0x11223344)
    with pytest.raises(Trap, match='algorithm UNKNOWN'):
        engine.read(DECRYPT, 4)


def test_documented_dis_passthrough_preserves_full_word_and_requires_paired_input():
    engine = SecurityEngine()
    engine.write(CONTROL, 4, 0xC0F)
    for output_address, value in ((ENCRYPT, 0xFEDCBA98), (DECRYPT, 0)):
        engine.write(SOURCE, 4, value)
        assert engine.read(output_address, 4) == value
        with pytest.raises(Trap):
            engine.read(output_address, 4)
    assert engine.snapshot()['passthrough_words'] == 2
    engine.write(CONTROL, 4, 14)
    engine.write(SOURCE, 4, 0x1234)
    with pytest.raises(Trap):
        engine.read(DECRYPT, 4)


def test_replay_validates_all_words_and_consumes_outputs_exactly_once(fixture):
    engine = replay_engine(fixture)
    arm(engine)
    for source, output in zip(words(fixture['source']), words(fixture['output'])):
        engine.write(SOURCE, 4, source)
        assert engine.read(DECRYPT, 4) == output
    state = engine.snapshot()
    assert state['completed_replays'] == 1
    assert state['replayed_words'] == state['source_writes'] == state['output_reads'] == 3
    assert state['replay_index'] == 3 and not state['replay_seed_armed']
    assert state['compatibility_not_authenticity']
    assert state['replay']['source_sha256'] == digest(fixture['source'])
    assert state['replay']['output_sha256'] == digest(fixture['output'])
    assert not any(key.startswith('_') for key in state['replay'])
    with pytest.raises(Trap):
        engine.read(DECRYPT, 4)
    with pytest.raises(Trap):
        engine.write(SOURCE, 4, words(fixture['source'])[0])


def test_wrong_source_or_port_order_does_not_consume_the_expected_word(fixture):
    engine = replay_engine(fixture)
    arm(engine)
    with pytest.raises(Trap):
        engine.read(DECRYPT, 4)
    first = words(fixture['source'])[0]
    with pytest.raises(Trap, match='ciphertext mismatch'):
        engine.write(SOURCE, 4, first ^ 1)
    engine.write(SOURCE, 4, first)
    with pytest.raises(Trap, match='source overwrite'):
        engine.write(SOURCE, 4, first)
    with pytest.raises(Trap, match='guarded decrypt'):
        engine.read(ENCRYPT, 4)
    assert engine.read(DECRYPT, 4) == words(fixture['output'])[0]
    with pytest.raises(Trap):
        engine.read(DECRYPT, 4)
    assert engine.snapshot()['replay_index'] == 1


@pytest.mark.parametrize('control,seed', [(12, 0x12345678), (14, 1)])
def test_seed_and_mode_guard_reject_before_serving_data(fixture, control, seed):
    engine = replay_engine(fixture)
    arm(engine, seed, control)
    with pytest.raises(Trap, match='seed/mode guard'):
        engine.write(SOURCE, 4, words(fixture['source'])[0])
    assert engine.snapshot()['replayed_words'] == 0


def test_seed_before_control_and_explicit_reseeding_restart_the_guard(fixture):
    engine = replay_engine(fixture)
    engine.write(SEED, 4, 0x12345678)
    engine.write(CONTROL, 4, 14)
    first = words(fixture['source'])[0]
    engine.write(SOURCE, 4, first)
    engine.write(CONTROL, 4, 14)  # Same control write must retain pending input.
    with pytest.raises(Trap, match='partial replay'):
        engine.write(CONTROL, 4, 1)
    assert engine.read(DECRYPT, 4) == words(fixture['output'])[0]
    engine.write(SEED, 4, 0x12345678)
    for source, output in zip(words(fixture['source']), words(fixture['output'])):
        engine.write(SOURCE, 4, source)
        assert engine.read(DECRYPT, 4) == output
    assert engine.snapshot()['completed_replays'] == 1
    engine.write(SEED, 4, 0x12345678)
    for source, output in zip(words(fixture['source']), words(fixture['output'])):
        engine.write(SOURCE, 4, source)
        assert engine.read(DECRYPT, 4) == output
    assert engine.snapshot()['completed_replays'] == 2


def test_dis_transport_does_not_accidentally_arm_external_replay(fixture):
    engine = replay_engine(fixture)
    arm(engine, control=15)
    engine.write(SOURCE, 4, 123)
    assert engine.read(DECRYPT, 4) == 123
    engine.write(CONTROL, 4, 14)
    with pytest.raises(Trap, match='seed/mode guard'):
        engine.write(SOURCE, 4, words(fixture['source'])[0])


def test_replay_requires_explicit_ui_first(fixture):
    with pytest.raises(ValueError, match='ui-first'):
        SecurityEngine(firmware_data=fixture['firmware'], replay_manifest=fixture['path'])


@pytest.mark.parametrize('field,value', [
    ('firmware_sha256', '0' * 64), ('source_sha256', '0' * 64),
    ('output_sha256', '0' * 64), ('source_offset', 100), ('source_offset', 1),
    ('source_offset', -1), ('length', 0), ('length', 5), ('length', 0x1000),
    ('length', True), ('seed', -1), ('seed', 0x100000000), ('mode', 12),
    ('operation', 'encrypt'), ('output_path', ''), ('output_path', None),
])
def test_bad_manifest_ranges_hashes_and_operations_are_rejected(fixture, field, value):
    fixture['manifest'][field] = value
    fixture['path'].write_text(json.dumps(fixture['manifest']))
    with pytest.raises(ValueError):
        replay_engine(fixture)


def test_truncated_or_changed_external_output_is_rejected(fixture):
    fixture['output_path'].write_bytes(fixture['output'][:-1])
    with pytest.raises(ValueError, match='length mismatch'):
        replay_engine(fixture)
    fixture['output_path'].write_bytes(bytes(len(fixture['output'])))
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        replay_engine(fixture)


@pytest.mark.parametrize('address,width', [
    (CONTROL, 1), (CONTROL, 8), (SOURCE, 1), (SOURCE, 2), (SOURCE, True),
    (SEED, 2), (ENCRYPT, 2), (DECRYPT, 2), (BASE + 0xC2, 4), (BASE + 0xD4, 4),
])
def test_exact_address_width_whitelist(address, width):
    engine = SecurityEngine()
    with pytest.raises(Trap):
        engine.read(address, width)
    with pytest.raises(Trap):
        engine.write(address, width, 0)


def test_write_only_and_read_only_registers_remain_strict():
    engine = SecurityEngine()
    for address in (SOURCE, SEED):
        with pytest.raises(Trap):
            engine.read(address, 4)
    for address in (ENCRYPT, DECRYPT):
        with pytest.raises(Trap):
            engine.write(address, 4, 0)
    with pytest.raises(Trap):
        engine.write(CONTROL, 2, 0)


@pytest.mark.parametrize('value', [None, True, -1, 0x100000000])
def test_invalid_word_values_cannot_mutate_control(value):
    engine = SecurityEngine()
    with pytest.raises(Trap):
        engine.write(CONTROL, 4, value)
    assert engine.read(CONTROL, 4) == 0
