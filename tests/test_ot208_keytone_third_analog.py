"""Conditional future-return guards after an actual-bound third-output proof."""
import copy
import struct

import pytest

from phoneemu.errors import Trap
from ot208.virtual_keytone_start import ADDRESS, FRAME_SP, POLL_PC, VirtualKeytoneStart
from tests.test_ot208_virtual_keytone_start import keytone_evidence, keytone_fixture
from tests.test_ot208_keytone_queued_zero import wait_with_zero, returned, digest


def third_wait(f):
    zero = wait_with_zero(f)
    third = dict(enabled=True, firmware_sha256=f.owner.snapshot()['firmware_sha256'], sequence_pending=False,
        mcu_ff_requests=1, pending_power_request=True, authored_bus_word=0xFF,
        representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0,
        captured_request=dict(address=0x80500208, width=2, value=0xFF, pc=0x080D8EAA, proof=dict(
            keytone_request_sha256=digest(f.owner._request), keytone_sleep_call_sha256=digest(f.owner._sleep_call),
            second_zero_request_sha256=digest(zero['captured_request']))))
    before = f.owner.snapshot()
    f.owner.configure_queued_ff_snapshot(lambda: third)
    assert f.owner.snapshot() == before
    struct.pack_into('<8I', f.low, 0x45B7C, 3, 3, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF)
    return zero, third


def test_conditional_third_queue_does_not_add_input_credit_or_change_request(keytone_fixture):
    f = keytone_fixture
    zero, third = third_wait(f)
    request = copy.deepcopy(f.owner._request)
    returned(f)
    assert f.owner.read_override(ADDRESS, 2, pc=POLL_PC, sp=FRAME_SP) == 2
    assert f.owner._request == request and f.owner.snapshot()['issued_test_inputs'] == 2
    assert zero['unknown_mask'] == third['unknown_mask'] == 0xFFE0


@pytest.mark.parametrize('queue', [(2, 1), (2, 2), (3, 2)])
def test_captured_third_output_cannot_roll_back_to_an_earlier_queue(keytone_fixture, queue):
    f = keytone_fixture
    third_wait(f)
    struct.pack_into('<2I', f.low, 0x45B7C, *queue)
    with pytest.raises(Trap): returned(f)
    assert f.owner.snapshot()['issued_start_replies'] == 0


@pytest.mark.parametrize('change', [
    lambda z, t: t['captured_request']['proof'].update(keytone_request_sha256='0' * 64),
    lambda z, t: t['captured_request']['proof'].update(keytone_sleep_call_sha256='0' * 64),
    lambda z, t: t['captured_request']['proof'].update(second_zero_request_sha256='0' * 64),
    lambda z, t: t.update(unknown_mask=0),
    lambda z, t: t['captured_request'].update(value=0),
    lambda z, t: z['captured_request']['proof'].update(keytone_request_sha256='0' * 64),
])
def test_third_request_and_prior_zero_proofs_must_match_the_same_actual_wait(keytone_fixture, change):
    f = keytone_fixture
    zero, third = third_wait(f)
    change(zero, third)
    with pytest.raises(Trap): returned(f)
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_uncaptured_third_queue_remains_strict_even_with_prior_zero_proof(keytone_fixture):
    f = keytone_fixture
    wait_with_zero(f)
    struct.pack_into('<8I', f.low, 0x45B7C, 3, 3, 0x80500208, 0xFF, 0x80500208, 0, 0x80500208, 0xFF)
    with pytest.raises(Trap): returned(f)


def test_binding_is_single_and_snapshot_history_is_unchanged(keytone_fixture):
    f = keytone_fixture
    before = f.owner.snapshot()
    callback = lambda: dict(mcu_ff_requests=0)
    f.owner.configure_queued_ff_snapshot(callback)
    assert f.owner.snapshot() == before
    with pytest.raises(ValueError): f.owner.configure_queued_ff_snapshot(callback)
    with pytest.raises(ValueError): VirtualKeytoneStart(f.image, **f.kwargs, queued_ff_snapshot=1)
