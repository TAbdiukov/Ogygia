"""Synthetic metadata-only cursor tests; no firmware execution or input claim.

The external image supplies constructor identity only. Every ownership record,
counter, context permission and callback below is an explicitly labelled test
double. These cases never run a CPU, supply a virtual hardware word or use SDL.
"""
import copy
import os
from types import SimpleNamespace

import pytest

from ot208.variant import load_unlocked, UNLOCKED_IMAGE_SHA256
from ot208.virtual_keytone_start import VirtualKeytoneStart, ADDRESS, REQUEST_PC, FRAME_SP
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def external_image():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware:
        pytest.skip('external unlocked image is required for constructor identity')
    return load_unlocked(firmware)[0].data


@pytest.fixture
def cursor_fixture(external_image):
    f = SimpleNamespace(image=external_image, total=1, snapshot_calls=0, counter_calls=0,
        word=(3, 0xFFFF), state=dict(enabled=True, active=True,
            firmware_sha256=UNLOCKED_IMAGE_SHA256, counts=dict(writes=1), recent=[]))

    def snapshot():
        f.snapshot_calls += 1
        return copy.deepcopy(f.state)

    def count():
        f.counter_calls += 1
        return f.total

    def unused(*args, **kwargs):
        pytest.fail('cursor-only observer consulted guest context or an unrelated predecessor')

    f.snapshot, f.count = snapshot, count
    f.kwargs = dict(memory_read=unused, registers=unused, authored_word=lambda: f.word,
        sherif_snapshot=snapshot, second_vbi_snapshot=unused, operation_snapshot=unused,
        med_cycle_snapshot=unused, second_fir_snapshot=unused, afe_start_snapshot=unused,
        initial_ack_snapshot=unused, wt_stop_snapshot=unused, device_clock=unused)
    f.owner = VirtualKeytoneStart(external_image, **(f.kwargs | dict(sherif_write_count=count)))
    return f


def observe(f, address=0x58000218, value=0, pc=0x080DA2F4):
    return f.owner.observe_native_request(address, 2, value, pc=pc, sp=FRAME_SP)


def set_total(f, total):
    f.total = total
    f.state['counts']['writes'] = total


def synthetic_idle(f, *, enabled=False):
    """Test-only metadata, deliberately not an observed/issued idle0 input."""
    f.owner.enabled = enabled
    f.owner._idle = dict(write_baseline=10, device_tick=100, kernel_clock=20)
    f.owner._observed_total = 10
    set_total(f, 10)


def test_thousand_pre_idle_writes_use_only_cheap_counter_and_create_no_credit(cursor_fixture):
    f = cursor_fixture
    before = f.owner.snapshot()
    for total in range(1, 1001):
        set_total(f, total)
        assert observe(f) is False
    state = f.owner.snapshot()
    assert f.counter_calls == 1000 and f.snapshot_calls == 0
    assert state == before | {'observed_absolute_writes': 1000}
    assert state['recorded_native_requests'] == state['issued_test_inputs'] == 0


def test_optional_default_fallback_matches_the_same_absolute_cursor_observations(cursor_fixture):
    f = cursor_fixture
    f.owner = VirtualKeytoneStart(f.image, **f.kwargs)
    for total in (1, 7, 999):
        set_total(f, total)
        assert observe(f) is False
        assert f.owner.snapshot()['observed_absolute_writes'] == total
    assert f.snapshot_calls == 3 and f.counter_calls == 0
    assert f.owner.snapshot()['recorded_native_requests'] == 0


def test_legacy_owner_without_optional_attribute_uses_existing_full_snapshot(cursor_fixture):
    f = cursor_fixture
    del f.owner._write_count  # Explicit legacy host object shape, not lost guest history.
    set_total(f, 14)
    assert observe(f) is False
    assert f.snapshot_calls == 1 and f.counter_calls == 0
    assert f.owner.snapshot()['observed_absolute_writes'] == 14


def test_disabled_observer_keeps_tracking_without_spending_or_enabling_inputs(cursor_fixture):
    f = cursor_fixture
    assert f.owner.enabled is False
    set_total(f, 27)
    assert observe(f, ADDRESS, 0, pc=0x08187F10) is False
    state = f.owner.snapshot()
    assert state['enabled'] is False and state['observed_absolute_writes'] == 27
    assert state['issued_test_inputs'] == state['recorded_native_requests'] == 0
    assert f.snapshot_calls == 0 and f.counter_calls == 1


@pytest.mark.parametrize('value', [True, 0, -1, 1.0, None])
def test_cheap_scalar_must_be_an_exact_positive_integer_before_any_owner_mutation(cursor_fixture, value):
    f = cursor_fixture
    set_total(f, value)
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        observe(f)
    assert f.owner.snapshot() == before
    assert f.counter_calls == 1 and f.snapshot_calls == 0


def test_callback_failure_propagates_without_snapshot_fallback_or_owner_mutation(cursor_fixture):
    f = cursor_fixture

    def failed():
        raise RuntimeError('explicit synthetic counter callback failure')

    f.owner._write_count = failed
    before = f.owner.snapshot()
    with pytest.raises(RuntimeError, match='synthetic counter callback failure'):
        observe(f)
    assert f.owner.snapshot() == before and f.snapshot_calls == 0


@pytest.mark.parametrize('enabled', [False, True])
def test_after_idle_unrelated_writes_preserve_continuous_cursor_tracking(cursor_fixture, enabled):
    f = cursor_fixture
    synthetic_idle(f, enabled=enabled)
    before = f.owner.snapshot()
    for total in (11, 12, 13):
        set_total(f, total)
        assert observe(f) is False
    assert f.owner.snapshot() == before | {'observed_absolute_writes': 13}
    assert f.counter_calls == 3 and f.snapshot_calls == 0


@pytest.mark.parametrize('total', [10, 12])
def test_replayed_or_gapped_cursor_invalidates_instead_of_rebasing(cursor_fixture, total):
    f = cursor_fixture
    synthetic_idle(f)
    set_total(f, total)
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        observe(f)
    expected = dict(reason='accepted-write observer gap', observed_total=total)
    assert f.owner.snapshot() == before | {'invalidating_native_write': expected}
    assert f.owner.snapshot()['observed_absolute_writes'] == 10
    assert f.snapshot_calls == 0


@pytest.mark.parametrize('spent', ['request', 'reply'])
def test_same_control_rewrite_still_invalidates_an_existing_token(cursor_fixture, spent):
    f = cursor_fixture
    synthetic_idle(f)
    f.owner._request = {'source': 'synthetic metadata only'}
    if spent == 'reply':
        f.owner._reply = {'value': 2, 'synthetic': True}
    set_total(f, 11)
    before = f.owner.snapshot()
    assert observe(f, ADDRESS, 1, pc=REQUEST_PC) is False
    expected = dict(address=ADDRESS, width=2, value=1, pc=REQUEST_PC)
    assert f.owner.snapshot() == before | dict(observed_absolute_writes=11, invalidating_native_write=expected)
    assert f.snapshot_calls == 0


@pytest.mark.parametrize('bad', ['inactive', 'disabled', 'firmware', 'mask', 'full-cursor'])
def test_essential_history_still_reads_full_authority_and_rejects_bad_proof(cursor_fixture, bad):
    f = cursor_fixture
    synthetic_idle(f)
    if bad == 'inactive':
        f.state['active'] = False
    elif bad == 'disabled':
        f.state['enabled'] = False
    elif bad == 'firmware':
        f.state['firmware_sha256'] = '0' * 64
    elif bad == 'mask':
        f.word = (3, 1)
    else:
        f.state['counts']['writes'] = 11  # Cheap counter10 cannot bless full-authority mismatch.
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        f.owner._history(3)
    assert f.owner.snapshot() == before
    assert f.snapshot_calls == 1 and f.counter_calls == 0


def test_valid_essential_history_uses_full_snapshot_even_when_counter_exists(cursor_fixture):
    f = cursor_fixture
    synthetic_idle(f)
    f.state['recent'] = [dict(operation='write', address=0x58000218, width=2, pc=0x080DA2F4)]
    before = f.owner.snapshot()
    assert f.owner._history(3) == (10, f.state['recent'])
    assert f.owner.snapshot() == before
    assert f.snapshot_calls == 1 and f.counter_calls == 0


def test_synthetic_new_request_still_performs_full_history_after_cheap_counter(cursor_fixture):
    """Local context permissions are labelled stubs; this is not native acceptance."""
    f = cursor_fixture
    synthetic_idle(f)
    set_total(f, 11)
    f.word = (1, 0xFFFF)
    f.state['recent'] = [dict(operation='write', address=ADDRESS, width=2, pc=REQUEST_PC)]
    f.owner._context = lambda *args, **kwargs: 'explicit-synthetic-frame-proof'
    f.owner._predecessors = lambda **kwargs: 'explicit-synthetic-parent-proof'
    f.owner._clock_state = lambda: (101, 20)
    assert observe(f, ADDRESS, 1, pc=REQUEST_PC) is True
    state = f.owner.snapshot()
    assert state['request']['write_ordinal'] == 11
    assert state['request']['source'] == 'continuously-observed-new-native-store'
    assert state['request']['frame_sha256'] == 'explicit-synthetic-frame-proof'
    assert state['recorded_native_requests'] == 1 and state['issued_start_replies'] == 0
    assert f.counter_calls == f.snapshot_calls == 1


def test_invalid_counter_after_idle_is_atomic_and_does_not_mark_a_gap(cursor_fixture):
    f = cursor_fixture
    synthetic_idle(f)
    f.total = None
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        observe(f)
    assert f.owner.snapshot() == before and f.owner.snapshot()['invalidating_native_write'] is None


@pytest.mark.parametrize('value', [0, False, [], object()])
def test_optional_counter_callback_must_be_callable_or_absent(cursor_fixture, value):
    f = cursor_fixture
    with pytest.raises(ValueError):
        VirtualKeytoneStart(f.image, **(f.kwargs | dict(sherif_write_count=value)))
