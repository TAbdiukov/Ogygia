"""The bounded native OR8 record never learns physical VLB bit3 readback."""
from copy import deepcopy

import pytest

from ot208.afe_config import AFEConfiguration
from phoneemu.errors import Trap


ADDRESS, STORE_PC = 0x80400018, 0x08185530


def cleared_request():
    model = AFEConfiguration({}, retain_iir_request=True)
    assert model.write_override(ADDRESS, 2, 8)
    model.record_vlb_masked_clear(value=0, pc=0x080D8D4E)
    assert model.backing[ADDRESS] == 0 and model.word_known_mask(ADDRESS) == 0xFFF7
    return model


def test_masked_set_keeps_bit3_unknown_and_records_only_the_actual_bus_request():
    model = cleared_request()
    before = dict(model.backing)
    model.record_vlb_masked_set(value=8, pc=STORE_PC)
    state = model.snapshot()['iir_request']
    assert model.backing[ADDRESS] == 8 and model.word_known_mask(ADDRESS) == 0xFFF7
    assert state['current_bus_word'] == state['retained_bus_word'] == 8
    assert state['known_mask'] == 0xFFF7 and state['unknown_mask'] == 8
    assert state['requests'] == 2 and state['opaque_masked_sets'] == state['opaque_masked_clears'] == 1
    assert state['native_zero_overwrites'] == 0 and not model._vlb_partial_recorded
    assert state['physical_bit3'].startswith('UNKNOWN')
    assert 'no audio/filter execution' in state['effects']
    assert {key: value for key, value in model.backing.items() if key != ADDRESS} == {
        key: value for key, value in before.items() if key != ADDRESS}
    with pytest.raises(Trap, match='readback remains UNKNOWN'):
        model.read_override(ADDRESS, 2)


@pytest.mark.parametrize('changes', [dict(value=0), dict(value=1), dict(value=0xFFFF),
    dict(value=True), dict(value=8.0), dict(value=None), dict(pc=STORE_PC + 2),
    dict(pc=True), dict(pc=float(STORE_PC)), dict(pc=None)])
def test_wrong_value_or_store_pc_changes_no_owner_state(changes):
    model = cleared_request()
    before = deepcopy(vars(model))
    with pytest.raises(Trap, match='masked-set provenance/value'):
        model.record_vlb_masked_set(**(dict(value=8, pc=STORE_PC) | changes))
    assert vars(model) == before


@pytest.mark.parametrize('failure', ['disabled', 'no_request', 'no_clear', 'known_zero_overwrite',
    'lost_unknown', 'missing_partial', 'no_clear_count', 'extra_clear_count',
    'no_request_count', 'extra_request_count', 'prior_zero_clear', 'wrong_bus', 'bool_bus'])
def test_missing_prior_request_and_masked_clear_proof_never_admits_the_set(failure):
    if failure in ('disabled', 'no_request'):
        model = AFEConfiguration({}, retain_iir_request=failure != 'disabled')
    elif failure == 'no_clear':
        model = AFEConfiguration({}, retain_iir_request=True)
        model.write_override(ADDRESS, 2, 8)
    else:
        model = cleared_request()
        if failure == 'known_zero_overwrite':
            model.write_override(ADDRESS, 2, 0)
        elif failure == 'lost_unknown':
            model._vlb_unknown_mask = 0
        elif failure == 'missing_partial':
            model._vlb_partial_recorded = False
        elif failure in ('no_clear_count', 'extra_clear_count'):
            model.vlb_masked_clears = 0 if failure == 'no_clear_count' else 2
        elif failure in ('no_request_count', 'extra_request_count'):
            model.iir_request_count = 0 if failure == 'no_request_count' else 2
        elif failure == 'prior_zero_clear':
            model.iir_request_clears = 1
        else:
            model.backing[ADDRESS] = 8 if failure == 'wrong_bus' else False
    before = deepcopy(vars(model))
    with pytest.raises(Trap, match='masked-set provenance/value'):
        model.record_vlb_masked_set(value=8, pc=STORE_PC)
    assert vars(model) == before


def test_duplicate_masked_set_does_not_increment_requests_or_rewrite_proof():
    model = cleared_request()
    model.record_vlb_masked_set()
    before = deepcopy(vars(model))
    with pytest.raises(Trap, match='masked-set provenance/value'):
        model.record_vlb_masked_set()
    assert vars(model) == before
    with pytest.raises(Trap, match='readback remains UNKNOWN'):
        model.read_override(ADDRESS, 2)


def test_only_a_real_full_native_zero_overwrite_releases_the_unknown_lane():
    model = cleared_request()
    model.record_vlb_masked_set()
    assert model.word_known_mask(ADDRESS) == 0xFFF7
    assert model.write_override(ADDRESS, 2, 0)
    assert model.word_known_mask(ADDRESS) == 0xFFFF and model.read_override(ADDRESS, 2) == 0
    state = model.snapshot()['iir_request']
    assert state['requests'] == 2 and state['native_zero_overwrites'] == 1
    assert state['opaque_masked_clears'] == state['opaque_masked_sets'] == 1
    before = deepcopy(vars(model))
    with pytest.raises(Trap, match='masked-set provenance/value'):
        model.record_vlb_masked_set()
    assert vars(model) == before


def test_held_counter_upgrade_preserves_the_existing_partial_proof_and_guest_word():
    model = cleared_request()
    del model.vlb_masked_sets  # The earlier live owner lacks only this new metadata counter.
    before_word, before_mask, before_requests = model.backing[ADDRESS], model.word_known_mask(ADDRESS), model.iir_request_count
    model.initialize_vlb_knowledge()
    assert model.backing[ADDRESS] == before_word and model.word_known_mask(ADDRESS) == before_mask
    assert model.iir_request_count == before_requests and model.vlb_masked_clears == 1
    assert model.vlb_masked_sets == 0 and model._vlb_partial_recorded
    model.record_vlb_masked_set()
    assert model.vlb_masked_sets == 1 and model.iir_request_count == 2
    assert model.word_known_mask(ADDRESS) == 0xFFF7
