"""Independent bytes verify the explicitly selected provisioning device policy."""
import hashlib
import json
from types import SimpleNamespace

import pytest

from ot208 import provisioning as policy
from ot208.profile import OT208Profile, load_profile
from ot208.security import SE_BASE, SecurityEngine
from phoneemu.errors import Trap


CONTROL, SOURCE, SEED, ENCRYPT, DECRYPT = (SE_BASE + offset for offset in (0xC0, 0xC4, 0xC8, 0xCC, 0xD0))


def digest(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def synthetic(monkeypatch):
    # A complete independent image tests the production size/range checks;
    # only the expected digests are substituted. No phone bytes are fixtures.
    image = bytearray(b'\xFF' * 0x400000)
    payload = bytes((index * 37 + index // 7) & 255 for index in range(policy.SECRO_LENGTH))
    image[policy.SECRO_OFFSET:policy.SECRO_OFFSET + len(payload)] = payload
    monkeypatch.setattr(policy, 'UNLOCKED_SHA256', digest(image))
    monkeypatch.setattr(policy, 'SECRO_SHA256', digest(payload))
    profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
                          mode='ui-first', secro_policy='provided-clear')
    engine = policy.create_security_engine(profile, image)
    engine.write(CONTROL, 4, 0xC00)  # Observed native initialization.
    fields = dict(pc=policy.NATIVE_PC, lr=0x080D691F, sp=0x4000575C,
                  direction_selector=0, operation='decrypt', source=policy.SECRO_SOURCE,
                  length=policy.SECRO_LENGTH, destination=policy.SECRO_DESTINATION,
                  seed=policy.SECRO_SEED, seed_pointer=0x40005778,
                  mode_word=14, mode=14, control_before=0xC00, predicted_control=0xC0E,
                  source_file_offset=policy.SECRO_OFFSET,
                  expected_output_words=policy.SECRO_LENGTH // 4, trailing_source_only_zeros=0,
                  live_source_sha256=policy.SECRO_SHA256, image_source_sha256=policy.SECRO_SHA256,
                  errors=[], word_aligned=True, source_destination_overlap=False,
                  arguments=[0, policy.SECRO_SOURCE, policy.SECRO_LENGTH, 0x40005778],
                  engine_counts_at_entry=dict(seed_writes=0, source_writes=0, output_reads=0),
                  status='attempted')
    return engine, fields, payload, image, profile


def start(synthetic):
    engine, fields, _, _, _ = synthetic
    engine.begin_native_call(fields)
    engine.write(CONTROL, 4, 0xC0E)
    engine.write(SEED, 4, policy.SECRO_SEED)
    return engine


def words(data):
    return [int.from_bytes(data[index:index + 4], 'little') for index in range(0, len(data), 4)]


def test_exact_native_operation_supplies_only_known_bytes_and_disarms(synthetic):
    engine, fields, payload, image, _ = synthetic
    before = bytes(image)
    start(synthetic)
    output = bytearray()
    for word in words(payload):
        engine.write(SOURCE, 4, word)
        output.extend(engine.read(DECRYPT, 4).to_bytes(4, 'little'))
    assert bytes(output) == payload
    assert bytes(image) == before
    state = engine.snapshot()
    assert state['provisioning']['phase'] == 'complete'
    assert state['provisioning']['completed'] == 1
    assert state['provisioning']['words'] == state['source_writes'] == state['output_reads'] == 514
    assert state['replayed_words'] == state['passthrough_words'] == 0
    assert state['replay'] is None and state['algorithm'] == 'UNKNOWN'
    assert state['compatibility_not_authenticity']
    assert state['provisioning']['native_cipher_output_authenticity'] == 'UNKNOWN'
    assert 'supplied unlocked clear-SECRO provisioning' in state['policy']
    json.dumps(state)  # No payload bytes escape in snapshots.
    with pytest.raises(Trap):
        engine.read(DECRYPT, 4)
    with pytest.raises(Trap, match='already armed or consumed'):
        engine.begin_native_call(fields)
    engine.write(SEED, 4, policy.SECRO_SEED)
    engine.write(SOURCE, 4, words(payload)[0])
    with pytest.raises(Trap, match='algorithm UNKNOWN'):
        engine.read(DECRYPT, 4)
    assert engine.output_reads == 514


def test_selecting_policy_without_native_arming_cannot_supply_output(synthetic):
    engine, _, payload, _, _ = synthetic
    engine.write(CONTROL, 4, 0xC0E)
    engine.write(SEED, 4, policy.SECRO_SEED)
    engine.write(SOURCE, 4, words(payload)[0])
    with pytest.raises(Trap, match='algorithm UNKNOWN'):
        engine.read(DECRYPT, 4)
    assert engine.output_reads == 0


@pytest.mark.parametrize('key,value', [
    ('pc', 0x080D69CC), ('lr', -1), ('lr', True), ('direction_selector', 1), ('operation', 'encrypt'),
    ('source', 0x083FA004), ('length', 0x804), ('destination', 0x1E5AC), ('seed', 0),
    ('mode_word', 15), ('mode', 2), ('control_before', 0), ('predicted_control', 0xC0F),
    ('source_file_offset', 0), ('expected_output_words', 513), ('trailing_source_only_zeros', 2),
    ('live_source_sha256', '0' * 64), ('image_source_sha256', '0' * 64), ('status', 'completed'),
    ('errors', ['unmapped']), ('word_aligned', False), ('source_destination_overlap', True),
    ('seed_pointer', 0x40005779), ('sp', 0xFFFFFFFF), ('arguments', [1, 2, 3, 4]),
    ('arguments', [False, policy.SECRO_SOURCE, policy.SECRO_LENGTH, 0x40005778]),
    ('engine_counts_at_entry', dict(seed_writes=1, source_writes=0, output_reads=0)),
])
def test_native_abi_and_live_source_guards_reject_before_arming(synthetic, key, value):
    engine, fields, _, _, _ = synthetic
    fields[key] = value
    with pytest.raises(Trap, match='provided-clear SECRO|OT208 HLE'):
        engine.begin_native_call(fields)
    assert engine.snapshot()['provisioning']['phase'] == 'unarmed'
    assert engine.output_reads == engine.source_writes == 0


@pytest.mark.parametrize('caller', [0, 0x080D691D, 0xFFFFFFFF])
def test_known_clear_data_service_is_available_to_unseen_callers(synthetic, caller):
    engine, fields, payload, _, _ = synthetic
    fields['lr'] = caller
    start(synthetic)
    output = bytearray()
    for word in words(payload):
        engine.write(SOURCE, 4, word)
        output.extend(engine.read(DECRYPT, 4).to_bytes(4, 'little'))
    assert bytes(output) == payload
    assert engine.completed_provisioning == 1


def test_global_evidenced_blacklist_reaches_clear_service_before_arming(synthetic, monkeypatch):
    from ot208 import hle_access
    engine, fields, _, _, _ = synthetic
    fields['lr'] = 0x12345679
    denial = hle_access.HLEAccessDenial('provided-clear-secro', fields['lr'],
        'synthetic misuse fixture', 'test fixture, not an actual firmware finding')
    monkeypatch.setattr(hle_access, 'HLE_ACCESS', hle_access.HLEAccessPolicy((denial,)))
    before = engine.snapshot()
    with pytest.raises(Trap, match='access denied.*synthetic misuse fixture'):
        engine.begin_native_call(fields)
    assert engine.snapshot() == before


def test_missing_metadata_or_changed_engine_state_cannot_arm(synthetic):
    engine, fields, _, _, _ = synthetic
    for invalid in (None, {}, {'pc': policy.NATIVE_PC}):
        with pytest.raises(Trap):
            engine.begin_native_call(invalid)
    engine.write(SEED, 4, policy.SECRO_SEED)
    with pytest.raises(Trap, match='engine state'):
        engine.begin_native_call(fields)


def test_ordered_words_ports_seed_and_control_remain_strict(synthetic):
    engine, fields, payload, _, _ = synthetic
    engine.begin_native_call(fields)
    with pytest.raises(Trap):
        engine.write(SEED, 4, policy.SECRO_SEED)
    with pytest.raises(Trap):
        engine.write(CONTROL, 4, 0xC0F)
    engine.write(CONTROL, 4, 0xC0E)
    with pytest.raises(Trap):
        engine.write(SEED, 4, 0)
    engine.write(SEED, 4, policy.SECRO_SEED)
    first = words(payload)[0]
    with pytest.raises(Trap, match='source mismatch'):
        engine.write(SOURCE, 4, first ^ 1)
    with pytest.raises(Trap):
        engine.read(DECRYPT, 4)
    engine.write(SOURCE, 4, first)
    with pytest.raises(Trap, match='source overwrite'):
        engine.write(SOURCE, 4, first)
    with pytest.raises(Trap):
        engine.read(ENCRYPT, 4)
    with pytest.raises(Trap):
        engine.write(SEED, 4, policy.SECRO_SEED)
    with pytest.raises(Trap):
        engine.write(CONTROL, 4, 0xC0E)
    assert engine.read(DECRYPT, 4) == first
    assert engine.output_reads == engine.provisioned_words == 1


@pytest.mark.parametrize('port,width', [(CONTROL, 1), (CONTROL, 2), (SOURCE, 1), (SOURCE, 2),
    (SEED, 2), (ENCRYPT, 2), (DECRYPT, 2), (SE_BASE + 0xD4, 4)])
def test_exact_access_widths_are_preserved(synthetic, port, width):
    engine = start(synthetic)
    with pytest.raises(Trap):
        engine.write(port, width, 0)
    if not (port == CONTROL and width == 2):
        with pytest.raises(Trap):
            engine.read(port, width)
    assert engine.read(CONTROL, 2) == 0xC0E
    assert engine.output_reads == 0


def test_external_buffer_is_copied_and_both_image_and_section_are_hash_guarded(synthetic, monkeypatch):
    engine, _, payload, image, profile = synthetic
    image[policy.SECRO_OFFSET] ^= 1
    with pytest.raises(ValueError, match='image identity mismatch'):
        policy.create_security_engine(profile, image)
    monkeypatch.setattr(policy, 'UNLOCKED_SHA256', digest(image))
    with pytest.raises(ValueError, match='input identity mismatch'):
        policy.create_security_engine(profile, image)
    assert engine._provisioned_bytes == payload
    with pytest.raises(ValueError, match='image identity mismatch'):
        policy.create_security_engine(profile, image[:-1])


@pytest.mark.parametrize('override', [
    {'variant': 'original'}, {'mode': 'strict'}, {'security_engine': False},
    {'security_replay': 'external.json'}, {'secro_policy': 'identity'},
])
def test_profile_requires_explicit_unlocked_ui_first_and_rejects_replay(override):
    options = dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first', secro_policy='provided-clear')
    options.update(override)
    with pytest.raises(ValueError):
        OT208Profile(**options)


def test_default_and_legacy_ui_first_policy_stay_strict_and_factory_revalidates(synthetic):
    assert OT208Profile().secro_policy == 'strict'
    selected = load_profile(overrides=['variant=alnl1-unlocked', 'ram_size=0xa000',
                                       'mode=ui-first', 'secro_policy=provided-clear'])
    assert selected.secro_policy == 'provided-clear'
    _, _, _, image, _ = synthetic
    for mode in ('strict', 'ui-first'):
        engine = policy.create_security_engine(OT208Profile(mode=mode), image)
        assert type(engine) is SecurityEngine
        engine.write(SOURCE, 4, 1)
        with pytest.raises(Trap, match='algorithm UNKNOWN'):
            engine.read(DECRYPT, 4)
    invalid = SimpleNamespace(secro_policy='provided-clear', variant='original', mode='ui-first',
                              security_engine=True, security_replay=None)
    with pytest.raises(ValueError):
        policy.create_security_engine(invalid, image)
