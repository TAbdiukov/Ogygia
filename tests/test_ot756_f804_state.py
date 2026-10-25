"""Exact complete policy compatibility; no state or settings migration."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from types import SimpleNamespace

from ot756_sound_state_helpers import before_sound_variants

import pytest

from test_ot756_mailbox_rx_state import project_legacy_window

from ot756 import state
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.savestates import _identity, _json, _matches_identity, load_state
from ot756_sim_state_helpers import legacy_projection
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_mailbox_rx_state import capture, write_fixture
from test_ot756_mailbox_transport_state import protected
from test_ot756_battery_state import EXPECTED_CATALOG, PRIOR_CURRENT, PREVIOUS_GIF, PREVIOUS_NOR


PRE_BATTERY = {
    'false': 'f7d0bc756bb9d3bac560cbd28247093830fddf6ab51f47e8e061e0004ac39020',
    'true': 'ba14db68fc98c63c03df3dff1a4a6d4b9350f9f6b5fd80dbd05b481ad467a8a7',
}
PREVIOUS_FULL = {
    (False, False): '35442c76369ebfba27f0f1fcec84bcb15e1d4d94deae9e1dca7b63ff334b9972',
    (False, True): '361daa2a7555e90c5e0b535ee8b8d623df9fcd77f92c28d4b7f7e36de4648bca',
    (True, False): '92da8fa469175c6ca933eb0f9c71c4c71e8b0cee7ed0bb05c18a768ce65852af',
    (True, True): '38e90a1f578ca77d57e3f194f4efa88fe244fcad70a30fab97ae26aeb669d27f',
}


def configured(available=False, battery=True):
    return SimpleNamespace(profile=OT756Profile(virtual_external_port=available,
        virtual_full_battery=battery), firmware=SimpleNamespace(sha256='a'*64),
        cpu=SimpleNamespace(model=SimpleNamespace(backend_model='TI925T')))


@pytest.mark.parametrize('available', (False, True))
@pytest.mark.parametrize('battery', (False, True))
def test_all_18_or7_previous_identities_and_order_are_byte_exact(available, battery):
    m = configured(available, battery)
    current = state._before_window_configuration(state._before_card_transport_configuration(state.configuration(m)))
    variants = before_sound_variants(m)
    assert variants[-1] == state._before_bank2_configuration(state.configuration(m))
    variants = variants[:-1]  # Retain the pinned pre-bank2 catalog below.
    key = str(available).lower()
    expected = [*EXPECTED_CATALOG[key], PRIOR_CURRENT[key], PREVIOUS_GIF[key],
                PREVIOUS_NOR[key], PRE_BATTERY[key]]
    assert [sha256(_json(c)).hexdigest() for c in variants[:-11]] == expected
    assert len(variants) == (18 if available else 29)
    assert sha256(_json(variants[-11])).hexdigest() == PREVIOUS_FULL[available, battery]
    assert set(current) == set(variants[-11]) and current['profile'] == variants[-11]['profile']
    assert {k for k in current if current[k] != variants[-11][k]} == set(state._F804_CURRENT_POLICIES)
    identity = _identity(m, state)
    for previous in variants:
        assert _matches_identity(m, state, dict(identity,
            configuration_sha256=sha256(_json(previous)).hexdigest()))


@pytest.mark.parametrize('changed', ('ROM-only', 'input-only', 'foreign-ROM', 'old-source0'))
def test_mixed_or_foreign_policy_compositions_are_not_compatible(changed):
    m = configured()
    config = deepcopy(state.configuration(m))
    if changed == 'ROM-only':
        config['property_word_policy'] = state._F804_PREVIOUS_POLICIES['property_word_policy']
    elif changed == 'input-only':
        config['rom_library_policy'] = state._F804_PREVIOUS_POLICIES['rom_library_policy']
    elif changed == 'foreign-ROM':
        config['rom_library_policy'] += '-unknown'
    else:
        config['source0_timer_policy'] = state._QUEUED_ACK_CURRENT_POLICIES['source0_timer_policy']
    identity = dict(_identity(m, state), configuration_sha256=sha256(_json(config)).hexdigest())
    assert not _matches_identity(m, state, identity)


@pytest.mark.parametrize('battery', (False, True))
def test_preceding_full_policy_restores_all_guest_and_device_state(
        controlled_library, firmware, tmp_path, battery):
    m = controlled_library if not battery else OT756Machine(firmware,
        replace(controlled_library.profile, virtual_full_battery=True),
        output=tmp_path/'full-battery', fresh=True, read_only=True)
    manifest, blobs = capture(m, tmp_path/'current.ppst')
    legacy_projection(m,manifest)
    previous = state._before_f804_configuration(state.configuration(m))
    assert previous == before_sound_variants(m)[:-1][-11]
    manifest['identity']['configuration_sha256'] = sha256(_json(previous)).hexdigest()
    project_legacy_window(manifest['graph'])
    path = tmp_path/'CONTROLLED-preceding-full-policy.ppst'
    write_fixture(path, manifest, blobs)
    before = protected(m)
    clone = load_state(m, path)
    assert clone is not m and protected(clone) == before == protected(m)
    assert state.configuration(clone) == state.configuration(m)
    assert set(vars(clone.board.property_word)) == {'machine'}
    assert clone.board.property_word.machine is clone


def test_mixed_archive_rejects_before_constructing_a_replacement(
        controlled_library, tmp_path, monkeypatch):
    m = controlled_library
    manifest, blobs = capture(m, tmp_path/'current.ppst')
    mixed = state.configuration(m)
    mixed['rom_library_policy'] = state._F804_PREVIOUS_POLICIES['rom_library_policy']
    manifest['identity']['configuration_sha256'] = sha256(_json(mixed)).hexdigest()
    project_legacy_window(manifest['graph'])
    path = tmp_path/'CONTROLLED-mixed-policy.ppst'
    write_fixture(path, manifest, blobs)
    before = protected(m)
    monkeypatch.setattr(state, 'construct', lambda _: pytest.fail('foreign policy constructed a machine'))
    with pytest.raises(ValueError):
        load_state(m, path)
    assert protected(m) == before
