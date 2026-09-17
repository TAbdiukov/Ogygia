"""Typed 131A/B/C preserve the native reset tuple and register packer."""
import struct

import pytest
from unicorn import UC_HOOK_MEM_WRITE

from ot715.factory_resources import RANGE_CONTROL_FIELDS, RANGE_INIT_PC, RANGE_RESET_PC
from phoneemu.errors import Trap
from phoneemu.memory import MemoryRegion
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def controls(abi):
    abi.range_handle = open_tag(abi, 0x13)
    abi.memory.map(MemoryRegion(0x06004000, 0x1000, 'fixture control storage', 'rw', 0))
    abi.range_writes = []

    def observe(uc, access, address, size, value, data):
        abi.range_writes.append((address, size, value))

    hook = abi.uc.hook_add(UC_HOOK_MEM_WRITE, observe, begin=0x06004800, end=0x060048FF)
    try:
        yield abi
    finally:
        abi.uc.hook_del(hook)


@pytest.mark.parametrize('index', RANGE_CONTROL_FIELDS)
def test_external_range_selector_getter_and_length_return_exact_bytes(controls, index):
    identifier = 0x1300 + index
    assert controls.call(0x03C215BC, controls.range_handle, identifier, 0x00100084) == 0
    pointer = controls.u32(0x00100084)
    assert controls.call(0x03C21620, controls.range_handle, identifier, 0x00100088) == 0
    assert controls.u32(0x00100088) == 1
    assert controls.read(pointer, 1) == RANGE_CONTROL_FIELDS[index]


def test_external_native_initializer_and_reset_helper_pack_the_same_tuple(controls):
    # Native initialization allocates one of these software callback slots.
    # The isolated fixture provides free RAM slots, not a function return.
    controls.write(0x03080720, struct.pack('<I', 0x030806E4))
    for index in range(5):
        controls.write(0x030806E4 + 8 * index, struct.pack('<H', 255))
    assert controls.call(RANGE_INIT_PC) == 0
    assert controls.read(0x030806D2, 3) == b'\0\1\0'
    assert controls.read(0x030806E3, 1) == b'\1'
    assert controls.range_writes == [(0x06004800, 2, 8)]

    def reset_configured(uc, address, size, data):
        controls.pending = ('stop', 'reset_configuration_applied')
        uc.emu_stop()

    controls.write(0x030806D2, b'\x07\x07\x01')
    hook = controls._code_hook(reset_configured, 0x03C1A1A8)
    try:
        controls.cpu.set_reg(13, 0x00100FF0)
        controls.cpu.branch(RANGE_RESET_PC | 1)
        assert controls.run(1, quantum=1000) == 'reset_configuration_applied'
    finally:
        controls.uc.hook_del(hook)
    assert controls.read(0x030806D2, 3) == b'\0\1\0'
    assert controls.range_writes == [(0x06004800, 2, 8)] * 2
    assert controls.read(0x03A00000, len(controls.firmware.data)) == controls.firmware.data


@pytest.mark.parametrize('mutation', ['payload', 'indices', 'init-code', 'reset-code', 'apply-literal'])
@pytest.mark.parametrize('entry', [0x03C215BC, 0x03C21620])
def test_external_range_selector_guards_reject_changed_records_or_consumers(controls, mutation, entry):
    assert controls.call(0x03C215BC, controls.range_handle, 0x131A, 0x00100084) == 0
    record = next(row for row in controls.factory_fallback.records if row['tag'] == 0x13)
    address = {'payload': controls.u32(0x00100084), 'indices': record['index_table'] + 0x34,
               'init-code': RANGE_INIT_PC, 'reset-code': RANGE_RESET_PC,
               'apply-literal': 0x03CEFB9C}[mutation]
    controls.write(address, bytes((controls.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='synthetic range-control'):
        controls.call(entry, controls.range_handle, 0x131A, 0x00100088)


def test_external_neighboring_range_resource_remains_unknown(controls):
    with pytest.raises(Trap, match='no typed value for resource 0x131e'):
        controls.call(0x03C215BC, controls.range_handle, 0x131E, 0x00100084)


def test_external_real_reset_returns_from_native_range_resource_initializer(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=True))

    def checkpoint(uc, address, size, data):
        machine.pending = ('stop', 'native_range_resource_initializer_returned')
        uc.emu_stop()

    machine._code_hook(checkpoint, 0x03C1CB58)
    assert machine.run(3000, quantum=1000) == 'native_range_resource_initializer_returned'
    assert machine.read(0x030806D2, 3) == b'\0\1\0'
    assert machine.read(0x030806E3, 1) == b'\1'
    assert machine.cpu.reg(0) == 0
    assert all(machine.factory_fallback.read_ids[f'0x13{index:02x}'] == 1
               for index in RANGE_CONTROL_FIELDS)
    assert machine.devices.read(0x06004800, 2) == 8
    assert machine.dsp.power_running and machine.dsp.power_transitions == 1
    raw = firmware.read_bytes()
    assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
