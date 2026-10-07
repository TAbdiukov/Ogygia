"""External native startup flags preserve the uncalibrated rejection path."""
from test_ot715_factory_resources import assert_virtual_nor_views
import pytest

from ot715.analog_flags import ANALOG_FLAG_FIELDS, BATTERY_TYPE, CALIBRATION_VALID, FLAG_LOADS, MODE_CACHE
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def flags(abi):
    handle = open_tag(abi, 0x11)
    abi.write(0x0308464E, handle.to_bytes(2, 'little'))
    abi.analog_handle = handle
    return abi


def native_slice(machine, start, stop, registers=None):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native analog flags checkpoint')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.set_reg(13, 0x00100FF0)
        for register, value in (registers or {}).items():
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(start | 1)
        assert machine.run(1, quantum=10000) == 'native analog flags checkpoint'
    finally:
        machine.uc.hook_del(hook)


def test_external_flags_getter_retains_original_four_byte_schema(flags):
    assert flags.call(0x03C215BC, flags.analog_handle, 0x1107, 0x00100084) == 0
    pointer = flags.u32(0x00100084)
    assert flags.call(0x03C21620, flags.analog_handle, 0x1107, 0x00100088) == 0
    assert flags.u32(0x00100088) == 4
    assert flags.read(pointer, 4) == ANALOG_FLAG_FIELDS[7] == bytes(4)


def test_external_native_startup_queues_flags_event_without_board_status_condition(flags):
    flags.write(0x0307FF74, (0x2468).to_bytes(2, 'little'))
    native_slice(flags, 0x03C07726, 0x03C06F1C)
    assert flags.cpu.reg(0) == 0x1600
    assert flags.cpu.reg(1) == 0x2468
    assert flags.read(0x0307FFB5, 1) == b'\1'
    # Original dispatch data, not an invented host event binding.
    assert flags.read(0x03C46C94, 4) == b'\0\x16\x0d\0'
    assert flags.u32(0x03C46C3C + 13 * 4) == 0x03C0897D


@pytest.mark.parametrize('battery_type', range(4))
def test_external_native_flags_keep_uncalibrated_reason_one_before_control_write(flags, battery_type):
    flags.write(BATTERY_TYPE, bytes((battery_type,)))
    flags.write(CALIBRATION_VALID, b'\0')
    def control_forbidden(uc, address, size, data):
        raise AssertionError('uncalibrated startup must reject before board-control write')
    hook = flags._code_hook(control_forbidden, 0x03C1B360)
    try:
        native_slice(flags, 0x03C089A2, 0x03C07D88)
    finally:
        flags.uc.hook_del(hook)
    assert flags.cpu.reg(0) == 1
    assert flags.read(MODE_CACHE, 1) == b'\1'
    assert flags.read(CALIBRATION_VALID, 1) == b'\0'
    assert flags.factory_fallback.analog_flags.indexed_reads == 1
    assert flags.factory_fallback.read_ids['0x1107'] == 1
    assert_virtual_nor_views(flags)


@pytest.mark.parametrize('battery_type', range(4))
def test_external_native_summary_consumes_zero_bit_seven(flags, battery_type):
    # Fixture-only alternative state exercises a second real indexed consumer;
    # production leaves the erased-tail calibration-valid flag unchanged.
    flags.write(CALIBRATION_VALID, b'\1')
    flags.write(0x0307FFA3, b'\1')
    flags.write(BATTERY_TYPE, bytes((battery_type,)))
    flags.write(MODE_CACHE, b'\1')
    flags.call(0x03C0773A, 0x03010000)
    assert flags.read(0x03010000, 5) == bytes((0, 0, 0, 3, 1))
    assert flags.factory_fallback.analog_flags.indexed_reads == 1


def test_external_native_second_flags_check_retains_class_five_rejection(flags):
    flags.write(BATTERY_TYPE, b'\1')
    flags.write(0x0307FFA3, b'\5')
    native_slice(flags, 0x03C089EE, 0x03C07D88,
                 {5: BATTERY_TYPE, 6: MODE_CACHE, 7: 0x1107})
    assert flags.cpu.reg(0) == 3
    assert flags.factory_fallback.analog_flags.indexed_reads == 1


@pytest.mark.parametrize('pc', FLAG_LOADS)
@pytest.mark.parametrize('battery_type', [4, 255])
def test_external_each_indexed_consumer_rejects_out_of_bounds_type(flags, pc, battery_type):
    flags.call(0x03C215BC, flags.analog_handle, 0x1107, 0x00100084)
    pointer = flags.u32(0x00100084)
    flags.write(BATTERY_TYPE, bytes((battery_type,)))
    with pytest.raises(Trap, match='four rows'):
        native_slice(flags, pc, pc + 2, {0: pointer, 1: battery_type})


@pytest.mark.parametrize('mutation', ['payload', 'instruction', 'literal', 'metadata', 'validity-code'])
def test_external_flags_reject_changed_native_contract(flags, mutation):
    pointer = flags.factory_fallback.analog_flags.pointer
    address = {'payload': pointer, 'instruction': 0x03C089B4,
               'literal': 0x03C08A40, 'metadata': 0x03F0BFE8 + 10 + 14,
               'validity-code': 0x03C1C3BE}[mutation]
    flags.write(address, bytes((flags.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='analog startup flags|runtime metadata'):
        flags.call(0x03C215BC, flags.analog_handle, 0x1107, 0x00100084)


@pytest.mark.parametrize('mutation', ['pointer', 'selected-type'])
def test_external_indexed_flags_reject_changed_pointer_or_type_register(flags, mutation):
    flags.call(0x03C215BC, flags.analog_handle, 0x1107, 0x00100084)
    pointer = flags.u32(0x00100084)
    flags.write(BATTERY_TYPE, b'\1')
    with pytest.raises(Trap, match='pointer changed|four rows'):
        native_slice(flags, FLAG_LOADS[0], FLAG_LOADS[0] + 2,
                     {0: pointer + (mutation == 'pointer'),
                      1: 0 if mutation == 'selected-type' else 1})
