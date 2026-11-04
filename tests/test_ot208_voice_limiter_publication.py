"""Native OR1 publication keeps all other SHERIF bits unknown."""
from copy import deepcopy
from hashlib import sha256

import pytest

from ot208 import sherif
from phoneemu.errors import Trap
from tests.test_ot208_sherif import build_context


@pytest.fixture
def memory(monkeypatch):
    image = b'\xA5' * 0x400000  # Synthetic storage fixture, not firmware.
    monkeypatch.setattr(sherif, 'UNLOCKED_IMAGE_SHA256', sha256(image).hexdigest())
    owner = build_context(image)['memory']
    assert owner.try_activate()
    return owner


def publish(memory, **changes):
    arguments = dict(value=1, pc=sherif.VOICE_LIMITER_STORE_PC, voice_request_sha256='ab' * 32)
    arguments.update(changes)
    return memory.record_voice_limiter_bit0_set(**arguments)


def test_only_bit_zero_becomes_known_and_the_request_hash_is_retained(memory):
    old = deepcopy(memory.known_words)
    assert publish(memory)
    assert memory._words[sherif.VOICE_LIMITER_WORD] == 1
    assert memory.word_known_mask(sherif.VOICE_LIMITER_WORD) == 1
    assert memory.known_words == old
    row = memory.snapshot()['partial_words'][sherif.VOICE_LIMITER_WORD]
    assert row == dict(representative=1, known_mask=1, unknown_mask=0xFFFE)
    assert memory.recent[-1]['voice_request_sha256'] == 'ab' * 32
    with pytest.raises(Trap, match='unknown bits'):
        memory.read_override(sherif.VOICE_LIMITER_WORD, 2)


@pytest.mark.parametrize('changes', [dict(value=0), dict(value=True), dict(value=3),
    dict(pc=sherif.VOICE_LIMITER_STORE_PC + 2), dict(pc=False),
    dict(voice_request_sha256=''), dict(voice_request_sha256='AB' * 32),
    dict(voice_request_sha256=True)])
def test_invalid_source_or_value_does_not_publish_any_bit(memory, changes):
    old = deepcopy((memory._words, memory._known_masks, memory.counts['partial_updates']))
    with pytest.raises(Trap):
        publish(memory, **changes)
    assert (memory._words, memory._known_masks, memory.counts['partial_updates']) == old


def test_unconfined_same_site_store_and_replay_remain_diagnostic(memory):
    with pytest.raises(Trap, match='bounded partial-known policy'):
        memory.write_override(sherif.VOICE_LIMITER_WORD, 2, 1, pc=sherif.VOICE_LIMITER_STORE_PC)
    assert publish(memory)
    with pytest.raises(Trap, match='uninitialized word'):
        publish(memory)
    assert memory.word_known_mask(sherif.VOICE_LIMITER_WORD) == 1
    assert memory.counts['partial_updates'] == 1


def test_preexisting_fully_authored_word_cannot_be_replaced_with_partial_evidence(memory):
    assert memory.write_override(sherif.VOICE_LIMITER_WORD, 2, 0xA55A, pc=0x08000000)
    with pytest.raises(Trap, match='uninitialized word'):
        publish(memory)
    assert memory.read_override(sherif.VOICE_LIMITER_WORD, 2) == 0xA55A
