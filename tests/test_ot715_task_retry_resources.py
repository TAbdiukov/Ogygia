"""Original task retry arithmetic; no inferred wall-clock unit or timer HLE."""
import pytest

from ot715.task_resources import TASK_RESOURCE_FIELDS
from test_ot715_factory_resources import assert_virtual_nor_views
from test_ot715_factory_resources import abi, firmware  # noqa: F401


POLICY_CACHE = 0x030B42FB
RETRY_STATE = 0x030B4674
RETRY_INTERVAL = RETRY_STATE + 12
RETRY_COUNT, RETRY_THRESHOLD = RETRY_STATE + 24, RETRY_STATE + 25


@pytest.fixture
def retry(abi):
    # Cached native fields 300E/F/3010/3011, in that order. These explicit
    # provisional values mean threshold1, interval100, cap100, scale10/10.
    policy = b''.join(TASK_RESOURCE_FIELDS[index] for index in (0x0E, 0x0F, 0x10, 0x11))
    assert policy == bytes((1, 1, 1, 10))
    abi.write(POLICY_CACHE, policy)
    return abi


def assert_nor_unchanged(machine):
    assert_virtual_nor_views(machine)


def test_external_original_retry_initializer_retains_positive_bounded_policy(retry):
    retry.write(RETRY_STATE, b'\xff' * 28)
    assert retry.call(0x03CADA64) == RETRY_STATE
    assert retry.read(RETRY_COUNT, 2) == b'\x00\x01'
    assert retry.u32(RETRY_INTERVAL) == 100
    # Unrelated state survives: the host supplies neither a constructor nor a
    # status result. Only the original three stores initialized these fields.
    assert retry.read(RETRY_STATE, 12) == b'\xff' * 12
    assert retry.read(RETRY_STATE + 16, 8) == b'\xff' * 8
    assert_nor_unchanged(retry)


@pytest.mark.parametrize('interval,expected', [(0, 0), (1, 1), (50, 50), (100, 100), (150, 100), (25500, 100)])
def test_external_original_retry_scale_and_cap_use_native_integer_arithmetic(retry, interval, expected):
    def after_native_update(uc, address, size, data):
        retry.pending = ('stop', 'native_retry_interval_updated')
        uc.emu_stop()

    hook = retry._code_hook(after_native_update, 0x03CAE248)
    try:
        retry.write(RETRY_INTERVAL, interval.to_bytes(4, 'little'))
        retry.cpu.set_reg(6, RETRY_STATE)
        retry.cpu.set_reg(13, 0x00100FF0)
        retry.cpu.branch(0x03CAE22D)
        assert retry.run(1, quantum=1000) == 'native_retry_interval_updated'
    finally:
        retry.uc.hook_del(hook)
    assert retry.u32(RETRY_INTERVAL) == retry.cpu.reg(0) == expected
    assert_nor_unchanged(retry)


def test_external_threshold_one_enters_native_backoff_after_first_counter_increment(retry):
    retry.call(0x03CADA64)
    observed = []

    def branch_boundary(uc, address, size, data):
        observed.append(address)
        retry.pending = ('stop', 'native_retry_branch')
        uc.emu_stop()

    hooks = [retry._code_hook(branch_boundary, pc) for pc in (0x03CAE1E2, 0x03CAE210)]
    try:
        retry.cpu.set_reg(6, RETRY_STATE)
        retry.cpu.branch(0x03CAE201)
        assert retry.run(1, quantum=1000) == 'native_retry_branch'
    finally:
        for hook in hooks:
            retry.uc.hook_del(hook)
    assert observed == [0x03CAE210]
    assert retry.read(RETRY_COUNT, 1) == b'\x01'
    assert retry.u32(RETRY_INTERVAL) == 100
    # The observer stops before the real delayed-path helper executes. This
    # establishes the comparison, not successful scheduling or elapsed time.
    assert_nor_unchanged(retry)


@pytest.mark.parametrize('numerator,expected', [(0, 0), (9, 0), (10, 1), (1000, 100), (1009, 100)])
def test_external_interworking_retry_scale_helper_divides_by_ten(retry, numerator, expected):
    # Thumb03C3ADEC exchanges into original ARM03C3ADF0 constant-division code.
    assert retry.call(0x03C3ADEC, numerator) == expected
    assert_nor_unchanged(retry)
