"""Ordered virtual-record transport, native trailer and provenance completion."""
import hashlib

import pytest

from ot208.nvram_security import VirtualNvramSecurityEngine
from ot208.provisioning import ProvidedClearSecurityEngine
from ot208.security import SE_BASE, SecurityEngine
from phoneemu.errors import Trap


CONTROL, SOURCE, SEED, ENCRYPT, DECRYPT = (SE_BASE + offset for offset in (0xC0, 0xC4, 0xC8, 0xCC, 0xD0))


@pytest.fixture
def engine(monkeypatch):
    # This independent fixture starts after an already completed provisioning
    # block. Real image/SECRO intake is covered by the separate native test.
    def provisioned(self, data):
        SecurityEngine.__init__(self, mode='ui-first')
        self.control = 0xC0E
        self._phase = 'complete'
        self.provisioned_words = 514
        self.completed_provisioning = 1
    monkeypatch.setattr(ProvidedClearSecurityEngine, '__init__', provisioned)
    return VirtualNvramSecurityEngine(b'independent fixture')


def operation(data, *, decrypt=False, action='create'):
    direction = 0 if decrypt else 1
    fields = dict(pc=0x080D685C, lr=0x080D691F, sp=0x40005A6C,
                  direction_selector=direction, operation='decrypt' if decrypt else 'encrypt',
                  source=0x1000, destination=0x1000, length=len(data), seed_pointer=0x2000,
                  seed=0x12345678, mode_word=14, mode=14, control_before=0xC0E,
                  predicted_control=0xC0E, errors=[], word_aligned=True,
                  source_destination_overlap=True, live_source_sha256=hashlib.sha256(data).hexdigest(),
                  arguments=[direction, 0x1000, len(data), 0x2000],
                  expected_output_words=len(data) // 4,
                  trailing_source_only_zeros=(-2 * (len(data) // 4)) & 3)
    provenance = dict(kind='native-nvram', validated=True, action=action,
                      path='Z:\\NVRAM\\NVD_DATA\\ST33A000', basename='ST33A000',
                      caller_lr={'create': 0x081F6229, 'update': 0x081F6387, 'read': 0x081F5FBF}[action],
                      frame_sp=fields['sp'] + 0x18, record_size=8, packed_record_size=12,
                      record_index_or_count=1, encrypted=True, created_in_runtime=action == 'create')
    return fields, provenance


DATA = b'abcdefgh\x90\x94\x00\x00'


def start(engine, data=DATA, *, decrypt=False, action='create'):
    fields, provenance = operation(data, decrypt=decrypt, action=action)
    engine.begin_native_call(fields, source_bytes=data, provenance=provenance)
    engine.write(CONTROL, 4, 0xC0E)
    engine.write(SEED, 4, fields['seed'])
    return fields


def pairs(engine, data, port):
    result = bytearray()
    for offset in range(0, len(data), 4):
        engine.write(SOURCE, 4, int.from_bytes(data[offset:offset + 4], 'little'))
        result.extend(engine.read(port, 4).to_bytes(4, 'little'))
    return bytes(result)


def trailer(engine):
    engine.write(SOURCE, 4, 0)
    engine.write(SOURCE, 4, 0)


def test_native_pairs_and_source_only_trailer_register_then_decode_issued_record(engine):
    start(engine)
    encoded = pairs(engine, DATA, ENCRYPT)
    assert encoded != DATA
    assert engine.nvram_phase == 'trailer' and engine.nvram_codec.snapshot()['registry_blocks'] == 0
    engine.write(SOURCE, 4, 0)
    assert engine.nvram_codec.snapshot()['registry_blocks'] == 0
    engine.write(SOURCE, 4, 0)
    assert engine.nvram_phase == 'idle' and engine.nvram_codec.snapshot()['registry_blocks'] == 1
    assert engine.source_writes == 5 and engine.output_reads == 3
    start(engine, encoded, decrypt=True, action='read')
    assert pairs(engine, encoded, DECRYPT) == DATA
    trailer(engine)
    assert engine.nvram_codec.completed_decryptions == 1


def test_reordered_source_wrong_output_port_and_trailer_reads_do_not_commit(engine):
    start(engine)
    with pytest.raises(Trap, match='source mismatch'):
        engine.write(SOURCE, 4, 0)
    engine.write(SOURCE, 4, int.from_bytes(DATA[:4], 'little'))
    with pytest.raises(Trap, match='matching output'):
        engine.read(DECRYPT, 4)
    engine.read(ENCRYPT, 4)
    pairs(engine, DATA[4:], ENCRYPT)
    with pytest.raises(Trap, match='matching output'):
        engine.read(ENCRYPT, 4)
    with pytest.raises(Trap, match='trailer'):
        engine.write(SOURCE, 4, 1)
    assert engine.nvram_codec.snapshot()['registry_blocks'] == 0


def test_unknown_imported_ciphertext_is_rejected_before_any_output(engine):
    with pytest.raises(Trap, match='not created'):
        start(engine, bytes(12), decrypt=True, action='read')
    assert engine.output_reads == 0 and engine.nvram_operation is None


def test_incomplete_call_cannot_be_replaced_and_stays_unregistered(engine):
    start(engine)
    fields, provenance = operation(DATA)
    with pytest.raises(Trap, match='incomplete call'):
        engine.begin_native_call(fields, source_bytes=DATA, provenance=provenance)
    assert engine.nvram_codec.snapshot()['registry_blocks'] == 0


def test_outside_declared_call_enabled_engine_output_remains_strict(engine):
    engine.write(SEED, 4, 7)
    engine.write(SOURCE, 4, 42)
    with pytest.raises(Trap, match='essential enabled cipher output'):
        engine.read(DECRYPT, 4)
