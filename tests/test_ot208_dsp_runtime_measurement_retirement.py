"""Pending runtime requests retire every native slot's measurement aliases."""
import hashlib

import pytest

from ot208 import dsp_runtime_request as runtime, sherif
from phoneemu.errors import Trap
from test_ot208_dsp_runtime_request import (
    context, configure_fresh_mode, read_fresh_mode, request,
)
from test_ot208_sherif import build_context as build_sherif_context


RESULT_WORDS = (
    0x500000B0, 0x500000B6, 0x500000B8,
    0x500000D0, 0x500000D6, 0x500000D8,
    0x500000F0, 0x500000F6, 0x500000F8,
    0x50000110, 0x50000116, 0x50000118,
)


@pytest.mark.parametrize('address', RESULT_WORDS)
@pytest.mark.parametrize('width', [1, 2, 4, 8])
def test_pending_receive_results_reject_exact_bytes_halfwords_and_larger_accesses(context, address, width):
    assert request(context)
    with pytest.raises(Trap, match='runtime request is pending'):
        context['model'].read_override(address, width, pc=0x081835CE)
    assert context['model'].snapshot()['blocked_reads'] == 1


@pytest.mark.parametrize('address', RESULT_WORDS)
@pytest.mark.parametrize('displacement,width', [(-1, 2), (-3, 4), (1, 1)])
def test_crossing_or_high_byte_access_cannot_escape_retired_halfwords(context, address, displacement, width):
    assert request(context)
    with pytest.raises(Trap, match='runtime request is pending'):
        context['model'].read_override(address + displacement, width)


@pytest.mark.parametrize('address', RESULT_WORDS)
@pytest.mark.parametrize('width', [0, -1, None, True, 2.0])
def test_invalid_access_width_does_not_delegate_a_retired_result_address(context, address, width):
    assert request(context)
    with pytest.raises(Trap, match='invalid access to retired'):
        context['model'].read_override(address, width)


@pytest.mark.parametrize('address', RESULT_WORDS)
def test_disabled_new_admission_cannot_restore_historical_result_words(context, address):
    assert request(context)
    context['model'].enabled = False
    with pytest.raises(Trap, match='runtime request is pending'):
        context['model'].read_override(address, 2)
    assert context['model'].snapshot()['retired_receive_result_word_addresses'] == list(RESULT_WORDS)


def test_before_first_request_all_result_words_delegate_without_learning_or_invalidating(context):
    model = runtime.DSPRuntimeRequestCapture(context['image'], **context['args'])
    for address in RESULT_WORDS:
        assert model.read_override(address, 2, pc=0x081835CE) is None
        assert context['model'].read_override(address, 2, pc=0x081835CE) is None
    assert model.snapshot()['retired_receive_result_word_addresses'] == []
    assert context['reads'] == []
    assert model.snapshot()['blocked_reads'] == 0


@pytest.mark.parametrize('address,width', [
    (0x5000010E, 2), (0x50000112, 2), (0x50000114, 2), (0x5000011A, 2),
    (0x50000120, 2), (0x5000010F, 1), (0x50000112, 1), (0x58000110, 2),
])
def test_nearby_unowned_data_does_not_become_a_generic_retired_range(context, address, width):
    assert request(context)
    before = context['model'].snapshot()
    assert context['model'].read_override(address, width) is None
    assert context['model'].snapshot() == before


def test_snapshot_reports_explicit_aliases_and_keeps_field_meanings_unknown(context):
    assert runtime.RECEIVE_RESULT_WORDS == RESULT_WORDS
    before = context['model'].snapshot()
    assert before['receive_result_word_addresses'] == list(RESULT_WORDS)
    assert before['retired_receive_result_word_addresses'] == []
    assert 'UNKNOWN' in before['receive_result_word_scope']
    assert request(context)
    state = context['model'].snapshot()
    assert state['retired_receive_result_word_addresses'] == list(RESULT_WORDS)
    state['retired_receive_result_word_addresses'].clear()
    assert context['model'].snapshot()['retired_receive_result_word_addresses'] == list(RESULT_WORDS)
    assert state['pending_request_count'] == 1 and state['dsp_execution_acknowledgements_readiness_results_irqs'] == 'unsupported'


def test_retirement_preserves_the_existing_fresh_mcu_a2_exception(context):
    configure_fresh_mode(context)
    assert request(context)
    context['config'].update(runtime_zero_mode_calls=2, runtime_zero_mode_validated_requests=8)
    assert read_fresh_mode(context) == 0
    with pytest.raises(Trap, match='runtime request is pending'):
        context['model'].read_override(0x50000110, 2, pc=runtime.MODE_READ_PC)
    assert context['model'].snapshot()['pending_request_count'] == 1


def test_historical_mcu_sherif_110_cannot_supply_a_fresh_slot3_result(context, monkeypatch):
    monkeypatch.setattr(sherif, 'UNLOCKED_IMAGE_SHA256', hashlib.sha256(context['image']).hexdigest())
    prior = build_sherif_context(context['image'])
    prior['words']['configuration'][0x50000110] = 0xBEEF
    memory = prior['memory']
    assert memory.read_override(0x50000110, 2) == 0xBEEF
    old = memory.snapshot()
    assert request(context)

    def routed_read(address, width):
        value = context['model'].read_override(address, width)
        return value if value is not None else memory.read_override(address, width)

    with pytest.raises(Trap, match='runtime request is pending'):
        routed_read(0x50000110, 2)
    assert memory.snapshot() == old
    assert memory.known_words[0x50000110] == 0xBEEF
    assert context['model'].snapshot()['pending_request_count'] == 1
