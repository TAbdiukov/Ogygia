"""Compatible complete states cannot restore obsolete startup code guards."""
from hashlib import sha256

import pytest

from ot715 import state
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, load_state, save_state
from test_ot715_dsp_guard import guarded, stream_stop_request  # noqa: F401
from test_ot715_factory_resources import firmware  # noqa: F401


NEW_STARTS = {0x03CD84FA, 0x03CD8FAE, 0x03CDD7D4}


def legacy_cache(machine, guard):
    """Emulate only the narrower derived lists in preceding complete archives."""
    machine.dsp_mailbox.guard = guard
    stream_stop_request(machine, guard)
    for name in ('stream_stop_code', 'stream_release_code'):
        current = getattr(guard, name)
        assert NEW_STARTS <= {address for address, _ in current}
        setattr(guard, name, [(address, expected) for address, expected in current
                             if address not in NEW_STARTS])


def native_state(machine):
    guard = machine.dsp_mailbox.guard
    return (export_context(machine.cpu.save(), machine.cpu),
            sha256(machine.read(0, 0x60000)).hexdigest(),
            sha256(machine.read(0x03000000, 0x200000)).hexdigest(),
            sha256(machine.flash.data).hexdigest(),
            machine.irq.snapshot(), machine.timers.snapshot(),
            machine.dsp_mailbox.snapshot(),
            dict(guard.transmitted_words), guard.stream_stop_consumed,
            guard.stream_stop_inflight, guard.stream_release_consumed,
            guard.stream_release_inflight)


@pytest.mark.parametrize('reserved', [False, True])
def test_legacy_complete_state_refreshes_provenance_without_changing_native_state(
        guarded, tmp_path, reserved):
    machine, guard = guarded
    legacy_cache(machine, guard)
    if reserved:
        guard.staged(guard.STREAM_STOP)
    path = tmp_path / 'previous-complete-cache.ppst'
    before = native_state(machine)
    save_state(machine, path)
    restored = load_state(machine, path)
    try:
        clone_guard = restored.dsp_mailbox.guard
        assert native_state(restored) == before
        assert NEW_STARTS.isdisjoint(address for address, _ in guard.stream_stop_code)
        for name, ranges in (('stream_stop_code', clone_guard.STREAM_STOP_RANGES),
                             ('stream_release_code', clone_guard.STREAM_RELEASE_RANGES)):
            assert getattr(clone_guard, name) == [
                (start, restored.firmware.data[start + delta:end + delta])
                for start, end, delta in ranges]
        assert clone_guard(clone_guard.STREAM_STOP)
        assert native_state(restored) == before
    finally:
        state.dispose(restored)


@pytest.mark.parametrize('address', [0x03CD8500, 0x03CD8FCC, 0x03CDD7D4])
def test_restored_legacy_cache_still_rejects_changed_dispatcher_feeder_or_table(
        guarded, tmp_path, address):
    machine, guard = guarded
    legacy_cache(machine, guard)
    guard.staged(guard.STREAM_STOP)  # Reservation must not bypass code provenance.
    path = tmp_path / 'previous-reserved-stop.ppst'
    save_state(machine, path)
    restored = load_state(machine, path)
    try:
        clone_guard = restored.dsp_mailbox.guard
        original = restored.read(address, 1)
        restored.write(address, bytes((original[0] ^ 1,)))
        with pytest.raises(Trap, match='stream stop original code changed'):
            clone_guard(clone_guard.STREAM_STOP)
        assert clone_guard.stream_stop_consumed == 1
        assert clone_guard.stream_stop_inflight == clone_guard.STREAM_STOP
        assert restored.dsp_mailbox.stream_stop_completions == 0
    finally:
        state.dispose(restored)
