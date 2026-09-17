"""Original consumers establish bounded virtual task thresholds and timing."""
import struct

import pytest
from unicorn import UC_HOOK_MEM_READ
from ot715.task_resources import TASK_RESOURCE_FIELDS

from test_ot715_factory_resources import abi, firmware  # noqa: F401


@pytest.mark.parametrize('sample', [0, 1, 127, 255])
def test_external_native_flat_threshold_profile_terminates_at_first_entry(abi, sample):
    threshold, cached, output = 0x030B430E, 0x030B2FB4, 0x00100080
    assert TASK_RESOURCE_FIELDS[0x1E] == bytes(10)
    abi.write(threshold, TASK_RESOURCE_FIELDS[0x1E])
    abi.write(cached, b'\x09')
    reads = []

    def observe(uc, access, address, size, value, data):
        reads.append((address, size))

    hook = abi.uc.hook_add(UC_HOOK_MEM_READ, observe, begin=threshold, end=threshold + 15)
    try:
        assert abi.call(0x03C8D216, sample, output) == 1
        assert abi.read(output, 1) == abi.read(cached, 1) == b'\0'
        assert reads == [(threshold, 1)]
        reads.clear()
        assert abi.call(0x03C8D216, sample, output) == 0
        assert reads == [(threshold, 1)]
    finally:
        abi.uc.hook_del(hook)


@pytest.mark.parametrize('previous,expected', [(100, 100), (8000, 6000)])
def test_external_native_tenths_scaling_preserves_positive_interval_and_caps_it(abi, previous, expected):
    # 3018 is a multiplier in tenths, 3019 a cap in 6000 native units.
    assert TASK_RESOURCE_FIELDS[0x18] + TASK_RESOURCE_FIELDS[0x19] == bytes((10, 1))
    abi.write(0x030B4305, TASK_RESOURCE_FIELDS[0x18] + TASK_RESOURCE_FIELDS[0x19])
    abi.write(0x00100080, struct.pack('<I', 0x03000000 | previous))
    assert abi.call(0x03CAED8C, 0x00100080) == 0x03000000 | expected
    assert abi.u32(0x00100080) == 0x03000000 | expected
