"""Conditional synthetic future-wait fixtures for the actual passive zero proof."""
import copy
import hashlib
import json
import struct

import pytest

from phoneemu.errors import Trap
from ot208.virtual_keytone_start import VirtualKeytoneStart, ADDRESS, FRAME_SP, SLEEP_CALL, SLEEP_RETURN, POLL_PC, KERNEL_CLOCK
from tests.test_ot208_virtual_keytone_start import keytone_evidence, keytone_fixture, initial_poll


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def wait_with_zero(f):
    """Synthetic future component state; actual zero native regression is separate."""
    initial_poll(f)
    f.regs[0], f.regs[15] = 2, SLEEP_CALL
    f.owner.observe_native_instruction(SLEEP_CALL)
    state = dict(enabled=True, firmware_sha256=f.owner.snapshot()['firmware_sha256'], sequence_pending=False,
        mcu_zero_requests=1, pending_power_request=True, representative=0, known_mask=0x1F, unknown_mask=0xFFE0,
        captured_request=dict(address=0x80500208, width=2, value=0, pc=0x080D8EAA, proof=dict(
            keytone_request_sha256=digest(f.owner._request), keytone_sleep_call_sha256=digest(f.owner._sleep_call))))
    before = f.owner.snapshot()
    f.owner.configure_queued_zero_snapshot(lambda: state)
    assert f.owner.snapshot() == before  # Callback binding rebases no request/age/input.
    struct.pack_into('<I', f.low, 0x45B80, 2)
    return state


def returned(f):
    f.clock['now'] += 100
    offset = KERNEL_CLOCK - 0x40000000
    struct.pack_into('<I', f.sram, offset, struct.unpack_from('<I', f.sram, offset)[0] + 2)
    f.regs[0:4] = [0xABC, 0xDEF, 0x123, 0x456]
    f.regs[12], f.regs[14], f.regs[15] = 0x789, 0x08101B23, SLEEP_RETURN
    f.owner.observe_native_instruction(SLEEP_RETURN)
    f.regs[0], f.regs[5], f.regs[15] = 0x58000400, 1, POLL_PC


def test_actual_bound_zero_allows_only_matching_dequeued_context_after_native_wait(keytone_fixture):
    f = keytone_fixture
    state = wait_with_zero(f)
    original_request = copy.deepcopy(f.owner._request)
    returned(f)
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 2
    assert f.owner._request == original_request and f.owner.snapshot()['issued_test_inputs'] == 2
    assert state['unknown_mask'] == 0xFFE0 and f.word == [1, 0xFFFF]


@pytest.mark.parametrize('change', [
    lambda f, s: struct.pack_into('<I', f.low, 0x45B80, 1),
    lambda f, s: s['captured_request']['proof'].update(keytone_request_sha256='0' * 64),
    lambda f, s: s['captured_request']['proof'].update(keytone_sleep_call_sha256='0' * 64),
    lambda f, s: s.update(unknown_mask=0),
    lambda f, s: s['captured_request'].update(value=1),
    lambda f, s: s.update(mcu_zero_requests=0),
])
def test_rolledback_queue_or_other_zero_proof_cannot_grant_the_preapproved_reply(keytone_fixture, change):
    f = keytone_fixture
    state = wait_with_zero(f)
    change(f, state)
    with pytest.raises(Trap): returned(f)
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_consumed_zero_cannot_be_moved_before_the_actual_sleep_call(keytone_fixture):
    f = keytone_fixture
    initial_poll(f)
    struct.pack_into('<I', f.low, 0x45B80, 2)
    f.owner.configure_queued_zero_snapshot(lambda: dict(mcu_zero_requests=1))
    f.regs[0], f.regs[15] = 2, SLEEP_CALL
    with pytest.raises(Trap): f.owner.observe_native_instruction(SLEEP_CALL)
    assert f.owner.snapshot()['native_sleep_call'] is None


def test_missing_passive_owner_does_not_normalize_a_changed_queue(keytone_fixture):
    f = keytone_fixture
    initial_poll(f)
    f.regs[0], f.regs[15] = 2, SLEEP_CALL
    f.owner.observe_native_instruction(SLEEP_CALL)
    struct.pack_into('<I', f.low, 0x45B80, 2)
    with pytest.raises(Trap): returned(f)
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_callback_binding_is_single_and_never_changes_snapshot_or_credits(keytone_fixture):
    f = keytone_fixture
    before = f.owner.snapshot()
    callback = lambda: dict(mcu_zero_requests=0)
    f.owner.configure_queued_zero_snapshot(callback)
    assert f.owner.snapshot() == before
    with pytest.raises(ValueError): f.owner.configure_queued_zero_snapshot(callback)
    with pytest.raises(ValueError): VirtualKeytoneStart(f.image, **f.kwargs, queued_zero_snapshot=1)
