"""Synthetic native records exercise virtual encoding and runtime provenance."""
from dataclasses import FrozenInstanceError
import hashlib
import json

import pytest

from ot208.nvram_codec import (VirtualNvramCodec, PATH_PREFIX, UNLOCKED_SHA256)
from ot208.profile import OT208Profile, load_profile
from phoneemu.errors import Trap


PLAIN = bytes.fromhex('010203040506090c')  # Six payload bytes, lane sums09/0C.
# Historical captured return sites for the original fixture, never authority.
OBSERVED_CALLERS = {'create': 0x081F6229, 'update': 0x081F6387, 'read': 0x081F5FBF}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def packed(payload, padding=None):
    pad = (len(payload) + 2) & 3
    return (payload + bytes((sum(payload[::2]) & 255, sum(payload[1::2]) & 255))
            + (bytes(pad) if padding is None else padding))


def metadata(data, *, action='create', basename='ST33A000', seed=0x12345678,
             record_size=6, count=None, source=0x1D55C, destination=0x1D55C):
    stride = record_size + 2 + ((record_size + 2) & 3)
    if count is None:
        count = len(data) // stride if action == 'read' else 1
    direction = 0 if action == 'read' else 1
    fields = dict(pc=0x080D685C, lr=0x080D691F, sp=0x40005A6C,
                  source=source, destination=destination, length=len(data),
                  direction_selector=direction, operation='decrypt' if direction == 0 else 'encrypt',
                  seed=seed, seed_pointer=0x62D08, mode_word=14, mode=14,
                  control_before=0xC0E, predicted_control=0xC0E, errors=[], word_aligned=True,
                  source_destination_overlap=source < destination + len(data) and destination < source + len(data),
                  arguments=[direction, source, len(data), 0x62D08],
                  live_source_sha256=digest(data), expected_output_words=len(data) // 4,
                  trailing_source_only_zeros=(-2 * (len(data) // 4)) & 3)
    provenance = dict(kind='native-nvram', validated=True, action=action,
                      path=PATH_PREFIX + basename, basename=basename, caller_lr=OBSERVED_CALLERS[action],
                      frame_sp=fields['sp'] + 0x18, record_size=record_size, packed_record_size=stride,
                      record_index_or_count=count, encrypted=True)
    if action == 'create':
        provenance['created_in_runtime'] = True
    return fields, provenance


def begin(codec, data=PLAIN, **options):
    fields, provenance = metadata(data, **options)
    return codec.begin_native_call(fields, data, provenance=provenance)


def finish(codec, operation):
    return codec.complete(operation, output_words=len(operation.output_bytes) // 4,
                          trailing_source_writes=operation.trailing_source_only_zeros)


def test_public_deterministic_encoding_known_vector_and_runtime_only_reverse():
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    operation = begin(codec)
    assert operation.input_bytes == PLAIN
    assert operation.output_bytes.hex() == '56f0b9a880b58700'
    assert codec.snapshot()['registry_blocks'] == 0
    finish(codec, operation)
    reverse = begin(codec, operation.output_bytes, action='read')
    assert reverse.output_bytes == PLAIN
    finish(codec, reverse)
    state = codec.snapshot()
    assert state['completed_encryptions'] == state['completed_decryptions'] == 1
    assert state['registry_blocks'] == 1 and state['registry_bytes'] == 16
    assert state['hardware_cipher'] == 'UNKNOWN' and state['persistent'] is False
    assert state['records'][0]['plaintext_sha256'] == digest(PLAIN)
    json.dumps(state)
    # A fresh codec could mathematically reverse the public encoding, but
    # imported ciphertext never establishes runtime ownership or provenance.
    other = VirtualNvramCodec(UNLOCKED_SHA256)
    with pytest.raises(Trap):
        begin(other, operation.output_bytes, action='read')


def test_exact_known_record_concatenations_support_native_batch_reads():
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    first = begin(codec)
    finish(codec, first)
    second_plain = bytes.fromhex('ffeeddccbbaa9764')
    second = begin(codec, second_plain, action='update', count=2)
    finish(codec, second)
    batch = begin(codec, first.output_bytes + second.output_bytes, action='read')
    assert batch.output_bytes == PLAIN + second_plain
    finish(codec, batch)
    mixed = first.output_bytes + bytes(len(second.output_bytes))
    with pytest.raises(Trap, match='ciphertext was not created'):
        begin(codec, mixed, action='read')
    assert codec.snapshot()['registry_blocks'] == 2


def test_ciphertext_requires_exact_seed_path_and_bytes():
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    operation = begin(codec)
    finish(codec, operation)
    for data, options in [(operation.output_bytes, {'seed': 0x12345679}),
                           (operation.output_bytes[:-1] + bytes([operation.output_bytes[-1] ^ 1]), {}),
                           (operation.output_bytes, {'basename': 'ST33B000'})]:
        with pytest.raises(Trap):
            begin(codec, data, action='read', **options)


def test_no_registration_until_all_outputs_and_native_source_only_trailer_complete():
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    plaintext = packed(bytes(range(10)))
    operation = begin(codec, plaintext, record_size=10)
    assert len(plaintext) == 12 and operation.trailing_source_only_zeros == 2
    for outputs, trailer in [(2, 2), (3, 0), (3, 1), (3, 3), (True, 2)]:
        with pytest.raises(Trap, match='incomplete'):
            codec.complete(operation, output_words=outputs, trailing_source_writes=trailer)
        assert codec.snapshot()['registry_blocks'] == 0
    finish(codec, operation)
    assert codec.snapshot()['registry_blocks'] == 1
    with pytest.raises(Trap, match='pending call'):
        finish(codec, operation)


def test_source_is_copied_and_operations_summaries_do_not_mutate_registry():
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    source = bytearray(PLAIN)
    fields, provenance = metadata(source)
    operation = codec.begin_native_call(fields, source, provenance=provenance)
    source[0] ^= 255
    assert operation.input_bytes == PLAIN
    with pytest.raises(FrozenInstanceError):
        operation.seed = 0
    summary = operation.summary()
    summary['provenance']['basename'] = 'MUTATED!'
    assert operation.summary()['provenance']['basename'] == 'ST33A000'
    finish(codec, operation)
    snapshot = codec.snapshot()
    snapshot['records'][0]['provenance']['basename'] = 'MUTATED!'
    assert codec.snapshot()['records'][0]['provenance']['basename'] == 'ST33A000'


def test_aborted_or_another_codecs_operation_cannot_establish_provenance():
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    operation = begin(codec)
    with pytest.raises(Trap, match='incomplete'):
        begin(codec)
    other = VirtualNvramCodec(UNLOCKED_SHA256)
    with pytest.raises(Trap, match='pending call'):
        finish(other, operation)
    codec.abort(operation)
    with pytest.raises(Trap):
        finish(codec, operation)
    with pytest.raises(Trap):
        begin(codec, operation.output_bytes, action='read')


def test_native_checksum_is_validated_while_pretransformed_payload_and_padding_remain_opaque():
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    bad = PLAIN[:-1] + b'\0'
    with pytest.raises(Trap, match='two-lane record checksum'):
        begin(codec, bad)
    opaque = packed(b'\x80\xff\x10\x01', b'\xaa\x55')
    operation = begin(codec, opaque, record_size=4)
    finish(codec, operation)
    reverse = begin(codec, operation.output_bytes, action='read', record_size=4)
    assert reverse.output_bytes == opaque


def test_create_count_can_exceed_one_but_each_native_write_is_one_stride():
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    operation = begin(codec, count=5)
    assert operation.summary()['provenance']['record_index_or_count'] == 5
    codec.abort(operation)
    with pytest.raises(Trap, match='exactly one packed record'):
        begin(codec, PLAIN + PLAIN, count=2)


@pytest.mark.parametrize('field,value', [
    ('pc', 0x080D69CC), ('lr', -1), ('lr', True), ('mode_word', 15), ('mode', 2),
    ('direction_selector', 7), ('operation', 'decrypt'), ('errors', ['unmapped']),
    ('word_aligned', False), ('live_source_sha256', '0' * 64), ('length', 12),
    ('source', 0x801700D0), ('source', 0xFFFFFFFC), ('destination', 0x08000000),
    ('destination', 0x1D560), ('source_destination_overlap', False),
    ('seed_pointer', 0x801700C8), ('sp', 0x4000A000), ('seed', True),
    ('expected_output_words', 3), ('trailing_source_only_zeros', 2), ('arguments', [0, 0, 0, 0]),
])
def test_native_input_metadata_guards_fail_before_operation_is_issued(field, value):
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    fields, provenance = metadata(PLAIN)
    fields[field] = value
    with pytest.raises(Trap, match='virtual NVRAM|OT208 HLE'):
        codec.begin_native_call(fields, PLAIN, provenance=provenance)
    assert codec.snapshot()['pending'] is None and codec.snapshot()['registry_blocks'] == 0


@pytest.mark.parametrize('field,value', [
    ('kind', 'external'), ('validated', False), ('action', 'read'), ('encrypted', False),
    ('path', 'C:\\imported\\ST33A000'), ('basename', '../evil!'), ('basename', 'LONGER123'),
    ('caller_lr', 0x100000000), ('caller_lr', False), ('frame_sp', 0), ('record_size', 0),
    ('record_size', 5), ('packed_record_size', 12), ('record_index_or_count', 0),
    ('created_in_runtime', False),
])
def test_native_provenance_guards_fail_before_operation_is_issued(field, value):
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    fields, provenance = metadata(PLAIN)
    provenance[field] = value
    with pytest.raises(Trap, match='virtual NVRAM|OT208 HLE'):
        codec.begin_native_call(fields, PLAIN, provenance=provenance)


@pytest.mark.parametrize('caller', [0, 0x08000001, 0x081F622B, 0xFFFFFFFF])
def test_every_caller_can_create_update_and_read_owned_records(caller):
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    for action in ('create', 'update', 'read'):
        payload = encoded if action == 'read' else PLAIN
        fields, provenance = metadata(payload, action=action)
        fields['lr'] = provenance['caller_lr'] = caller
        operation = codec.begin_native_call(fields, payload, provenance=provenance)
        assert dict(operation.provenance)['caller_lr'] == caller
        if action == 'read':
            assert operation.output_bytes == PLAIN
        else:
            encoded = operation.output_bytes
        finish(codec, operation)


def test_global_evidenced_blacklist_reaches_codec_before_issuing_operation(monkeypatch):
    from ot208 import hle_access
    fields, provenance = metadata(PLAIN)
    fields['lr'] = 0x12345679
    denial = hle_access.HLEAccessDenial('virtual-nvram.create', fields['lr'],
        'synthetic misuse fixture', 'test fixture, not an actual firmware finding')
    monkeypatch.setattr(hle_access, 'HLE_ACCESS', hle_access.HLEAccessPolicy((denial,)))
    codec = VirtualNvramCodec(UNLOCKED_SHA256)
    before = codec.snapshot()
    with pytest.raises(Trap, match='access denied.*synthetic misuse fixture'):
        codec.begin_native_call(fields, PLAIN, provenance=provenance)
    assert codec.snapshot() == before


def test_changed_record_layout_unknown_update_or_exhausted_registry_remain_diagnostic():
    codec = VirtualNvramCodec(UNLOCKED_SHA256, max_records=1, max_bytes=16)
    with pytest.raises(Trap, match='not created'):
        begin(codec, action='update')
    operation = begin(codec)
    finish(codec, operation)
    with pytest.raises(Trap, match='capacity'):
        begin(codec, basename='ST33B000')
    with pytest.raises(Trap, match='layout changed'):
        begin(codec, packed(b'\x01\x02\x03\x04'), action='update', record_size=4)
    duplicate = begin(codec)
    finish(codec, duplicate)  # Repeated issued bytes do not consume more storage.
    assert codec.snapshot()['registry_blocks'] == 1


@pytest.mark.parametrize('options', [{'firmware_sha256': '0' * 64}, {'max_records': 0},
    {'max_records': True}, {'max_bytes': 0}, {'max_bytes': -1}])
def test_registry_configuration_is_explicit_and_bounded(options):
    values = dict(firmware_sha256=UNLOCKED_SHA256)
    values.update(options)
    with pytest.raises(ValueError):
        VirtualNvramCodec(**values)


@pytest.mark.parametrize('override', [{'variant': 'original'}, {'mode': 'strict'},
    {'secro_policy': 'strict'}, {'security_engine': False}, {'nvram_policy': 'hardware'}])
def test_virtual_nvram_profile_requires_explicit_unlocked_provisioning(override):
    options = dict(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
                   secro_policy='provided-clear', nvram_policy='virtual')
    options.update(override)
    with pytest.raises(ValueError):
        OT208Profile(**options)


def test_virtual_nvram_is_off_by_default_and_cli_profile_selection_is_explicit():
    assert OT208Profile().nvram_policy == 'strict'
    selected = load_profile(overrides=['variant=alnl1-unlocked', 'ram_size=0xa000', 'mode=ui-first',
                                       'secro_policy=provided-clear', 'nvram_policy=virtual'])
    assert selected.nvram_policy == 'virtual'
