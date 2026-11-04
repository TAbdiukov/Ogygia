from copy import deepcopy

import pytest

from ot208.limiter_stop_source import ABSENT, FALSE, ZERO, EMPTY, genuinely_unissued
from ot208.virtual_wt_stop_cycle import VirtualWTStopCycle


@pytest.fixture
def owner():
    value = VirtualWTStopCycle.__new__(VirtualWTStopCycle)
    value.enabled = False
    for name in ABSENT: setattr(value, name, None)
    for name in FALSE: setattr(value, name, False)
    for name in ZERO: setattr(value, name, 0)
    for name in EMPTY: setattr(value, name, [])
    return value


@pytest.mark.parametrize('enabled', [True, False])
def test_pristine_enabled_or_disabled_source_is_readonly(owner, enabled):
    owner.enabled = enabled
    before = deepcopy(vars(owner))
    assert genuinely_unissued(owner) is True
    assert vars(owner) == before


@pytest.mark.parametrize('field', ['_pre', '_request', '_saw_store', '_event', '_completed',
    '_stage', '_inputs', '_shutdown_stores', '_shutdown_dequeue', '_invalid', '_native_state2'])
def test_any_actual_admission_store_input_or_stage_cannot_be_relabelled_unissued(owner, field):
    value = {} if field in ABSENT else True if field in FALSE else 1 if field in ZERO else [0]
    setattr(owner, field, value)
    before = deepcopy(vars(owner))
    assert genuinely_unissued(owner) is False
    assert vars(owner) == before


@pytest.mark.parametrize('field', ['_pre', '_saw_store', '_inputs', '_am_cursor', 'enabled'])
def test_incomplete_private_source_is_unknown(owner, field):
    delattr(owner, field)
    assert genuinely_unissued(owner) is False


def test_boolean_counter_and_nonboolean_selection_are_not_native_provenance(owner):
    owner._event = False
    assert genuinely_unissued(owner) is False
    owner._event = 0
    owner.enabled = 0
    assert genuinely_unissued(owner) is False
