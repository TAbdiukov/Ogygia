"""Caller access is default-allow; synthetic denials are contract fixtures."""
from dataclasses import FrozenInstanceError
import json

import pytest

import ot208.hle_access as access
from ot208.hle_access import (HLE_ACCESS, HLEAccessDenial, HLEAccessPolicy,
                              require_hle_access)
from phoneemu.errors import Trap


def denial(service='fixture.service', caller=0x12345679):
    # This is an isolated policy fixture, not evidence of a real blocked caller.
    return HLEAccessDenial(service, caller, 'Synthetic fixture misuse',
                           'test_ot208_hle_access.py: synthetic contract fixture')


@pytest.mark.parametrize('caller', [0, 1, 2, 0x08000001, 0x40000F7E, 0xFFFFFFFF])
def test_global_policy_allows_unseen_callers_without_address_or_alignment_whitelist(caller):
    assert require_hle_access('previously unseen service', caller) is None
    assert HLE_ACCESS.snapshot() == dict(version=1, default='allow', denials=[])


def test_new_service_remains_allowed_without_claiming_it_is_implemented():
    # Access permission alone cannot provide a handler, return value or MMIO input.
    assert require_hle_access('future.unimplemented.service', 0x87654321) is None
    assert require_hle_access('*', 0) is None  # No wildcard interpretation.


def test_evidenced_denial_is_exact_to_one_service_and_caller():
    entry = denial()
    policy = HLEAccessPolicy((entry,))
    with pytest.raises(Trap) as raised:
        require_hle_access(entry.service, entry.caller, policy=policy)
    message = str(raised.value)
    assert entry.reason in message and entry.evidence in message
    assert '0x12345679' in message
    assert policy.require('another.service', entry.caller) is None
    assert policy.require(entry.service, entry.caller + 1) is None
    assert require_hle_access(entry.service, entry.caller) is None


def test_current_global_policy_applies_to_an_already_imported_gate(monkeypatch):
    entry = denial()
    monkeypatch.setattr(access, 'HLE_ACCESS', HLEAccessPolicy((entry,)))
    with pytest.raises(Trap):
        require_hle_access(entry.service, entry.caller)
    with pytest.raises(Trap):
        require_hle_access(entry.service, entry.caller, policy=None)
    assert require_hle_access('another.service', entry.caller) is None
    assert require_hle_access(entry.service, entry.caller,
                              policy=HLEAccessPolicy()) is None


@pytest.mark.parametrize('caller', [-1, 0x100000000, True, False, 1.0, '0x1234', None])
def test_invalid_caller_identity_is_rejected_without_coercion(caller):
    with pytest.raises(Trap, match='caller'):
        require_hle_access('service', caller)
    with pytest.raises(ValueError, match='caller'):
        HLEAccessDenial('service', caller, 'reason', 'evidence')


@pytest.mark.parametrize('service', ['', ' \t', None, 123])
def test_invalid_service_identity_is_not_treated_as_an_unseen_service(service):
    with pytest.raises(Trap, match='service'):
        require_hle_access(service, 1)
    with pytest.raises(ValueError, match='service'):
        HLEAccessDenial(service, 1, 'reason', 'evidence')


@pytest.mark.parametrize('field,value', [
    ('reason', ''), ('reason', '  '), ('reason', None),
    ('evidence', ''), ('evidence', '\n'), ('evidence', None),
])
def test_denials_require_explicit_reason_and_evidence(field, value):
    fields = dict(service='fixture.service', caller=1, reason='reason', evidence='evidence')
    fields[field] = value
    with pytest.raises(ValueError):
        HLEAccessDenial(**fields)


@pytest.mark.parametrize('entries', [[], [denial()], (None,), ({'caller': 1},)])
def test_policy_rejects_mutable_or_untyped_denial_entries(entries):
    with pytest.raises(ValueError, match='tuple'):
        HLEAccessPolicy(entries)


def test_duplicate_service_caller_denials_are_rejected_instead_of_masking_evidence():
    first = denial()
    second = HLEAccessDenial(first.service, first.caller, 'Another fixture reason',
                             'Another synthetic evidence reference')
    with pytest.raises(ValueError, match='unique'):
        HLEAccessPolicy((first, second))


def test_entries_and_policy_are_immutable_and_diagnostics_are_detached():
    entry = denial()
    policy = HLEAccessPolicy((entry,))
    with pytest.raises(FrozenInstanceError):
        entry.reason = 'changed'
    with pytest.raises(FrozenInstanceError):
        policy.denials = ()
    view = policy.snapshot()
    view['default'] = 'deny'
    view['denials'][0]['caller'] = 0
    view['denials'].clear()
    assert policy.snapshot() == dict(version=1, default='allow', denials=[entry.snapshot()])
    with pytest.raises(Trap):
        policy.require(entry.service, entry.caller)
    assert policy.require(entry.service, 0) is None


def test_snapshot_has_stable_order_independent_of_entry_construction_order():
    entries = (denial('z', 1), denial('a', 2), denial('a', 1))
    first = HLEAccessPolicy(entries)
    second = HLEAccessPolicy(tuple(reversed(entries)))
    assert first.snapshot() == second.snapshot()
    assert [(row['service'], row['caller']) for row in first.snapshot()['denials']] == [
        ('a', 1), ('a', 2), ('z', 1)]
    assert json.dumps(first.snapshot(), sort_keys=True) == json.dumps(second.snapshot(), sort_keys=True)


@pytest.mark.parametrize('policy', [False, (), {}, 'allow'])
def test_explicit_policy_argument_cannot_replace_the_contract_with_untyped_data(policy):
    with pytest.raises(ValueError, match='HLEAccessPolicy'):
        require_hle_access('service', 1, policy=policy)
