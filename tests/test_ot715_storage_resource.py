"""Native filesystem capacity policy and original-reset initialization."""
import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


def test_external_capacity_reservation_has_an_aligned_native_word(abi):
    handle = open_tag(abi, 0x13)
    assert abi.call(0x03C215BC, handle, 0x1300, 0x00100084) == 0
    pointer = abi.u32(0x00100084)
    assert pointer % 4 == 0 and abi.u32(pointer) == 0
    assert abi.call(0x03C21620, handle, 0x1300, 0x00100088) == 0
    assert abi.u32(0x00100088) == 4


@pytest.mark.parametrize('free,reserve,expected', [
    (0, 0, 0), (1, 0, 1), (0x100000, 0, 0x100000),
    (0xFFFFFFFF, 0, 0xFFFFFFFF), (32, 64, 0), (64, 64, 0), (96, 64, 32),
])
def test_external_native_free_space_subtracts_reservation_without_underflow(abi, free, reserve, expected):
    # Fixture values characterize the unmodified arithmetic, including the
    # nonzero reserve the missing factory value could have provided.
    abi.write(0x030804B0, free.to_bytes(4, 'little'))
    abi.write(0x030803B8, reserve.to_bytes(4, 'little'))
    assert abi.call(0x03C194AE, 0) == expected
    assert abi.call(0x03C194AE, 1) == free


def test_external_native_boot_completes_calendar_and_filesystem_initialization(firmware, tmp_path):
    raw = firmware.read_bytes()
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=True))

    def checkpoint(uc, address, size, data):
        machine.pending = ('stop', 'native_filesystem_initialized')
        uc.emu_stop()

    machine._code_hook(checkpoint, 0x03C1C9BA)
    assert machine.run(2500, quantum=1000) == 'native_filesystem_initialized'
    assert machine.cpu.reg(0) == 0
    assert machine.read(0x030803AC, 1) == b'\x01'
    assert machine.u32(0x030803B8) == 0
    assert machine.factory_fallback.read_ids['0x1300'] == 1
    assert machine.factory_fallback.read_ids['0x1308'] == 1
    assert machine.factory_fallback.panel_initializations == 1
    assert machine.read(0x03000760, 10) == machine.read(0x03000774, 10)
    assert machine.flash.completed == machine.flash.failed == 0
    assert machine.flash.pending is None
    assert machine.flash.writable_ranges == ((0x03A00000, 0x03AF0000),)
    assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
    assert firmware.read_bytes() == raw
