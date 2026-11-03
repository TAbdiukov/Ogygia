"""Meter restoration keeps real instruction admissions without host pointers."""
import copy
import ctypes

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0

from test_sparse_code_hash import sparse  # noqa: F401
from test_sparse_code_hooks import core, dispatcher


def run(uc, count):
    uc.emu_start(uc.reg_read(UC_ARM_REG_PC), 0x2000, count=count)


def test_actual_native_continuation_matches_after_fresh_meter_and_context_restore(sparse):
    sparse.reset_meter()
    run(sparse.uc, 2)
    saved, context = sparse.meter_snapshot(), sparse.uc.context_save()
    assert saved['entries'] == 2 and saved['last_seen_admitted']
    expected_calls = []
    sparse.add(0x1008, lambda *a: expected_calls.append(sparse.instruction_entries))
    run(sparse.uc, 5)
    expected = sparse.meter_snapshot()

    other = core('native')
    replacement = dispatcher(other)
    actual_calls = []
    replacement.add(0x1008, lambda *a: actual_calls.append(replacement.instruction_entries))
    table = (replacement.hook, replacement._state.addresses, replacement._state.count,
             ctypes.addressof(replacement._state), replacement._state.stopped)
    replacement.restore_meter(saved)
    other.uc.context_restore(context)
    assert table == (replacement.hook, replacement._state.addresses, replacement._state.count,
                     ctypes.addressof(replacement._state), replacement._state.stopped)
    run(other.uc, 5)
    assert actual_calls == expected_calls == [2, 3, 4, 5, 6]
    assert replacement.meter_snapshot() == expected
    assert other.uc.reg_read(UC_ARM_REG_R0) == sparse.uc.reg_read(UC_ARM_REG_R0) == 2
    assert other.uc.reg_read(UC_ARM_REG_PC) == sparse.uc.reg_read(UC_ARM_REG_PC)


def test_pending_stop_nonadmission_is_preserved_without_restoring_its_gate(sparse):
    sparse.reset_meter()
    gate = sparse.helper.pending_code_hook(sparse.uc, lambda uc, *a: uc.emu_stop())
    gate.arm()
    run(sparse.uc, 5)
    saved = sparse.meter_snapshot()
    assert saved['entries'] == 0 and saved['last_seen_address'] == 0x1000
    assert not saved['last_seen_admitted']
    other = core('native')
    replacement = dispatcher(other)
    replacement.restore_meter(saved)
    assert replacement.meter_snapshot() == saved
    gate.disarm()
    run(sparse.uc, 1)
    run(other.uc, 1)
    assert replacement.meter_snapshot() == sparse.meter_snapshot()


@pytest.mark.parametrize('change', [
    lambda s: s.update(enabled=1), lambda s: s.update(last_seen_admitted=0),
    lambda s: s.update(entries=True), lambda s: s.update(entries=-1),
    lambda s: s.update(entries=1 << 64), lambda s: s.update(last_address=1 << 64),
    lambda s: s.update(last_seen_address=-1), lambda s: s.update(last_size=1 << 32),
    lambda s: s.update(last_seen_size=-1), lambda s: s.pop('entries'),
    lambda s: s.update(callback=1234), lambda s: s.update(meaning='committed work'),
    lambda s: s.update(last_seen_admitted=True), lambda s: s.update(last_address=0x1000),
    lambda s: s.update(enabled=False, entries=1),
])
def test_bad_meter_history_is_rejected_before_any_native_mutation(sparse, change):
    sparse.reset_meter()
    before = sparse.meter_snapshot()
    data = copy.deepcopy(before)
    change(data)
    with pytest.raises(ValueError):
        sparse.restore_meter(data)
    assert sparse.meter_snapshot() == before


def test_disabled_and_full_width_scalars_roundtrip(sparse):
    disabled = sparse.meter_snapshot()
    sparse.restore_meter(disabled)
    assert sparse.meter_snapshot() == disabled
    large = dict(disabled, enabled=True, entries=(1 << 64) - 2,
        last_address=(1 << 64) - 1, last_size=4,
        last_seen_address=(1 << 64) - 1, last_seen_size=4, last_seen_admitted=True)
    sparse.restore_meter(large)
    assert sparse.meter_snapshot() == large


@pytest.mark.parametrize('field', ['last_seen_address', 'last_seen_size'])
def test_admitted_position_must_match_the_last_counted_instruction(sparse, field):
    sparse.reset_meter()
    run(sparse.uc, 1)
    saved = sparse.meter_snapshot()
    wrong = dict(saved)
    wrong[field] += 2
    with pytest.raises(ValueError, match='history'):
        sparse.restore_meter(wrong)
    assert sparse.meter_snapshot() == saved


def test_restore_during_sparse_or_pending_dispatch_and_after_close_is_rejected(sparse):
    sparse.reset_meter()
    saved = sparse.meter_snapshot()
    def rejected(*args):
        with pytest.raises(RuntimeError, match='during dispatch'):
            sparse.restore_meter(saved)
    sparse.add(0x1000, rejected)
    run(sparse.uc, 1)
    pending = sparse.helper.pending_code_hook(sparse.uc, rejected)
    pending.arm()
    run(sparse.uc, 1)
    pending.disarm()
    sparse.close()
    with pytest.raises(RuntimeError, match='closed'):
        sparse.restore_meter(saved)
