"""Original consumers establish capacity/class bounds for missing task data."""
import struct

import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.task_resources import TASK_RESOURCE_FIELDS
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import firmware  # noqa: F401


@pytest.fixture
def native(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=False),
                          stop_at='MILESTONE_THUMB_BOOTSTRAP')
    assert machine.run(500) == 'MILESTONE_THUMB_BOOTSTRAP'
    machine.memory.map(MemoryRegion(0x00100000, 0x1000, 'fixture stack/return', 'rwx', 0))

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'native_consumer_returned')
        uc.emu_stop()

    machine._code_hook(returned, 0x00100000)
    return machine


def test_external_original_list_initializer_fits_exactly_four_three_byte_entries(native):
    # 03C8B85C copies twelve bytes before consulting the resource capacity.
    # Four is therefore the minimum capacity for both original allocations.
    native.memory.map(MemoryRegion(0x00200000, 12, 'fixture source entries', 'rw', 0))
    native.memory.map(MemoryRegion(0x00201000, 12, 'fixture entry allocation', 'rw', 0))
    native.memory.map(MemoryRegion(0x00202000, 4, 'fixture order allocation', 'rw', 0))
    entries = bytes(range(1, 13))
    native.write(0x00200000, entries)
    native.write(0x030B2E8C, struct.pack('<II', 0x00201000, 0x00202000))
    assert TASK_RESOURCE_FIELDS[0x1F] == b'\x04'
    native.write(0x030B4318, TASK_RESOURCE_FIELDS[0x1F])
    native.cpu.set_reg(0, 0x00200000)
    native.cpu.set_reg(13, 0x00100FF0)
    native.cpu.set_reg(14, 0x00100001)
    native.cpu.branch(0x03C8B843)
    assert native.run(10) == 'native_consumer_returned'
    assert native.read(0x00201000, 12) == entries
    assert native.read(0x00202000, 4) == b'\x03\x02\x01\x00'
    assert native.cpu.reg(13) == 0x00100FF0


def test_external_original_class_one_projection_uses_existing_table(native):
    # Execute the constructor's original table-copy tail, after allocation.
    # This isolated stack is its normal three-register/PC saved frame; no
    # instruction, function return or table bytes are replaced.
    assert TASK_RESOURCE_FIELDS[0x27] == b'\x01'
    native.write(0x030B4321, TASK_RESOURCE_FIELDS[0x27])
    native.write(0x00100FE0, struct.pack('<IIII', 0, 0, 0, 0x00100001))
    native.cpu.set_reg(3, 6)  # Original predecessor's table row stride.
    native.cpu.set_reg(4, 0x030B4318)
    native.cpu.set_reg(13, 0x00100F70)
    native.cpu.branch(0x00022DF7)
    assert native.run(10) == 'native_consumer_returned'
    assert native.read(0x00033548, 6) == b'\x01\x01\x02\x01\x02\x04'
    # The native tail swaps source fields two/three in its cached layout.
    assert native.read(0x030B4322, 6) == b'\x01\x01\x01\x02\x02\x04'
    assert native.cpu.reg(13) == 0x00100FF0
