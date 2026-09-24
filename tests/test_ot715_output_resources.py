"""Original resource, range-check, output-store and timer-request instructions."""
import pytest

from ot715.audio import AudioControl
from ot715.machine import OT715Machine
from ot715.output_resources import (OUTPUT_FIELDS, PROFILE_CACHE, DRIVER_CACHE)
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def output_abi(abi):
    handle = open_tag(abi, 0x13)
    abi.write(0x03084322, handle.to_bytes(2, 'little'))
    pointers = {}
    for index, value in OUTPUT_FIELDS.items():
        assert abi.call(0x03C215BC, handle, 0x1300 + index, 0x00100080) == 0
        pointers[index] = abi.u32(0x00100080)
        assert abi.read(pointers[index], len(value)) == value
        assert abi.call(0x03C21620, handle, 0x1300 + index, 0x00100080) == 0
        assert abi.u32(0x00100080) == len(value)
    abi.w32(PROFILE_CACHE, pointers[3])
    abi.w32(DRIVER_CACHE, pointers[3])
    abi.audio = AudioControl(silent=True)
    abi.map_device(0x06008000, 0x1000, abi.audio)
    abi.output_pointers = pointers
    return abi


@pytest.mark.parametrize('level', [2, 255, 0xFFFFFFFF])
def test_native_public_count_and_driver_limit_reject_unsupported_levels(output_abi, level):
    machine = output_abi
    assert machine.call(0x03C0654E, 1, 10, level) == 0x10004006
    assert machine.call(0x03C1A00E, level) == 1
    assert machine.audio.writes == 0
    guard = machine.factory_fallback.output_resources
    assert guard.count_checks == guard.level_checks == 1
    assert guard.table_reads == 0


def run_to(machine, entry, checkpoint, *arguments):
    observed = []
    def reached(uc, address, size, data):
        observed.append(machine.cpu.snapshot())
        machine.pending = ('stop', 'native_request_boundary')
        uc.emu_stop()
    hook = machine._code_hook(reached, checkpoint)
    machine.cpu.set_reg(13, 0x00100FF0)
    machine.cpu.set_reg(14, 0x00100001)
    for register, value in enumerate(arguments):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(entry | 1)
    try:
        assert machine.run(1, quantum=10000) == 'native_request_boundary'
    finally:
        machine.uc.hook_del(hook)
    return observed[0]


@pytest.mark.parametrize('level', [0, 1])
def test_native_valid_count_proceeds_to_real_message_allocation(output_abi, level):
    state = run_to(output_abi, 0x03C0654E, 0x03C38BAE, 1, 10, level)
    registers = state['registers']
    assert registers[0:2] == [0, 0x14]
    assert registers[3] == registers[13]  # Original output-pointer stack argument.
    assert registers[4] == level and registers[6] == 1 and registers[7] == 10
    assert registers[14] == 0x03C06573
    assert output_abi.factory_fallback.output_resources.count_checks == 1


@pytest.mark.parametrize('level,value', [(0, 3), (1, 0x8003)])
def test_native_mode_zero_table_produces_original_off_on_halfword(output_abi, level, value):
    machine = output_abi
    original = machine.read(0x03CEF9C4, 0x88)
    assert machine.call(0x03CEF9C4, level, 763) == level
    assert machine.audio.read(0x06008020, 2) == value
    assert machine.audio.writes == 1
    guard = machine.factory_fallback.output_resources
    assert guard.table_reads == guard.output_writes == 1
    assert machine.read(0x03CEF9C4, 0x88) == original


def test_original_driver_initializer_caches_complete_profile_and_routes_output(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path)
    guard = machine.factory_fallback.output_resources
    # Start this isolated initializer with the typed factory input; the
    # separate ABI fixture exercises original lookup and length handling.
    guard.field(3, length=False)
    pointer = guard.fields[3][0]
    machine.cpu.set_reg(0, pointer)
    machine.cpu.set_reg(13, 0x03010000)
    machine.cpu.set_reg(14, 0x03000001)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original_driver_initialized')
        uc.emu_stop()
    machine._code_hook(returned, 0x03000000)
    machine.cpu.branch(0x03C19FD9)
    try:
        machine._run_cpu(1000)
        assert machine.pending == ('stop', 'original_driver_initialized')
        assert machine.cpu.reg(0) == 0
        assert machine.u32(PROFILE_CACHE) == machine.u32(DRIVER_CACHE) == pointer
        assert machine.audio.read(0x06008020, 2) == 3
        assert 0x06008020 in machine.audio.written
        assert 0x06008020 not in machine.devices.shadow
        assert bytes(machine.flash.data) == firmware.read_bytes()
    finally:
        machine.power_idle.close()
        machine.factory_fallback.close()
        machine.flash_bus.close()


def test_native_timer_helper_uses_cached_period_and_original_kernel_request(output_abi):
    machine = output_abi
    machine.w32(0x0307EC70, 0x03012000)
    machine.write(0x0307EC80, b'\xff\xff')
    machine.write(0x0307EC84, b'\x0a')
    state = run_to(machine, 0x03C065F4, 0x03C38DE4)
    registers = state['registers']
    assert registers[:4] == [0x0307EC80, 0x03012000, 10, 4]
    assert machine.u32(registers[13]) == 0
    assert registers[14] == 0x03C06613


def test_output_profile_keeps_later_native_halfwords_aligned_without_exposing_padding(output_abi):
    machine = output_abi
    record = next(row for row in machine.factory_fallback.records if row['tag'] == 0x13)
    for index in range(0x10, 0x15):
        offset = int.from_bytes(machine.read(record['index_table'] + 2 * index, 2), 'little')
        assert (record['node'] + 4 + offset) % 2 == 0
    handle = int.from_bytes(machine.read(0x03084322, 2), 'little')
    for entry in (0x03C215BC, 0x03C21620):
        with pytest.raises(Trap, match='no typed value.*0x1305'):
            machine.call(entry, handle, 0x1305, 0x00100080)


@pytest.mark.parametrize('fault', ['mode', 'count', 'profile_pointer', 'driver_pointer', 'code', 'index'])
def test_unknown_modes_indices_and_changed_profile_trap_before_native_table_read(output_abi, fault):
    machine = output_abi
    level = 0
    if fault == 'mode':
        machine.write(machine.output_pointers[3] + 3, b'\1')
    elif fault == 'count':
        machine.write(machine.output_pointers[4], b'\3')
    elif fault == 'profile_pointer':
        machine.w32(DRIVER_CACHE, machine.output_pointers[3] + 1)
    elif fault == 'driver_pointer':
        machine.w32(DRIVER_CACHE, 0x03011000)
    elif fault == 'code':
        machine.write(0x03CEF9D0, b'\0')
    else:
        level = 2
    with pytest.raises(Trap, match='OT715 output'):
        machine.call(0x03CEF9C4, level, 763)
    assert machine.audio.writes == 0


def test_output_guard_hooks_close_idempotently(output_abi):
    guard = output_abi.factory_fallback.output_resources
    assert guard.hooks
    guard.close()
    guard.close()
    assert guard.hooks == []
