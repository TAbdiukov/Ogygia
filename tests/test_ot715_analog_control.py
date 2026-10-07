"""Original state-one analog control and disabled-period consumers."""
from test_ot715_factory_resources import assert_virtual_nor_views
import hashlib

import pytest

from ot715.analog_control import (
    ANALOG_CONTROL_FIELDS, BATTERY_TYPE, CONTROL_LOAD, CONTROL_PACKET,
    PERIOD_DESCRIPTOR, PERIOD_LOAD, REQUEST, SELECTOR,
)
from ot715.interrupts import InterruptController
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def control(abi):
    handle = open_tag(abi, 0x11)
    abi.write(0x0308464E, handle.to_bytes(2, 'little'))
    abi.analog_handle = handle
    abi.map_device(0x06002000, 0x1000, InterruptController(), 'original critical-section gate')
    abi.write(SELECTOR, b'\1')
    abi.write(BATTERY_TYPE, b'\1')
    abi.write(CONTROL_PACKET, bytes.fromhex('ce a0'))
    abi.w32(REQUEST + 8, PERIOD_DESCRIPTOR)
    abi.w32(REQUEST + 4, 1)
    return abi


def native_slice(machine, start, stop, registers=None):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native analog control checkpoint')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.set_reg(13, 0x00100FF0)
        for register, value in (registers or {}).items():
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(start | 1)
        assert machine.run(1, quantum=10000) == 'native analog control checkpoint'
    finally:
        machine.uc.hook_del(hook)


def getter(machine, identifier):
    assert machine.call(0x03C215BC, machine.analog_handle, identifier, 0x00100084) == 0
    return machine.u32(0x00100084)


def test_external_original_metadata_and_getters_preserve_control_and_period_widths(control):
    for index, expected in ANALOG_CONTROL_FIELDS.items():
        pointer = getter(control, 0x1100 + index)
        assert control.call(0x03C21620, control.analog_handle, 0x1100 + index, 0x00100088) == 0
        assert control.u32(0x00100088) == len(expected)
        assert control.read(pointer, len(expected)) == expected
    assert control.read(0x03F0C0A4, 4) == bytes.fromhex('90019401')


@pytest.mark.parametrize('battery_type', range(4))
@pytest.mark.parametrize('cached', [0xA0, 0xCF])
def test_external_original_indexed_load_and_board_packet_preserve_lower_bits(control, battery_type, cached):
    control.write(BATTERY_TYPE, bytes((battery_type,)))
    control.write(CONTROL_PACKET, bytes((0xCE, cached)))
    control.write(0x0307FF9B, b'\x09')
    control.write(0x030808E7, b'\0')
    control.write(0x03000680, b'\xff\xff')
    original = control.firmware.data
    # Run the native resource wrapper, indexed LDRB, critical section and
    # packet mutation, stopping at the original synchronous writer's entry.
    native_slice(control, 0x03C083FA, 0x03C1AF40,
                 {4: BATTERY_TYPE, 5: SELECTOR})
    assert (control.cpu.reg(0), control.cpu.reg(1)) == (CONTROL_PACKET, 2)
    assert control.read(CONTROL_PACKET, 2) == bytes((0xCE, cached & 0x3F))
    assert control.read(0x0307FF9B, 1) == b'\x09'
    assert control.read(0x030808E7, 1) == b'\0'
    assert control.read(0x03000680, 2) == b'\xff\xff'
    guard = control.factory_fallback.analog_control
    assert guard.control_reads == guard.control_applications == 1
    assert_virtual_nor_views(control)


@pytest.mark.parametrize('mutation', ['pointer', 'selected-type', 'type-four', 'state',
                                    'packet-command', 'adc-start'])
def test_external_control_consumer_rejects_unestablished_context_before_packet_write(control, mutation):
    pointer = getter(control, 0x1159)
    selected = 1
    if mutation == 'pointer':
        pointer += 1
    elif mutation == 'selected-type':
        selected = 0
    elif mutation == 'type-four':
        selected = 4
        control.write(BATTERY_TYPE, b'\4')
    elif mutation == 'state':
        control.write(SELECTOR, b'\2')
    elif mutation == 'packet-command':
        control.write(CONTROL_PACKET, b'\xcc')
    elif mutation == 'adc-start':
        control.write(CONTROL_PACKET + 1, b'\xb0')
    before = control.read(CONTROL_PACKET, 2)
    with pytest.raises(Trap, match='analog control'):
        native_slice(control, CONTROL_LOAD, CONTROL_LOAD + 2, {0: pointer, 1: selected})
    assert control.read(CONTROL_PACKET, 2) == before


@pytest.mark.parametrize('mutation', ['data', 'instruction', 'literal', 'board-helper',
                                    'zero-branch', 'metadata'])
def test_external_resources_reject_changed_native_contract(control, mutation):
    pointer, _ = control.factory_fallback.analog_control.fields[0x59]
    address = {'data': pointer, 'instruction': CONTROL_LOAD, 'literal': 0x03C08640,
               'board-helper': 0x03C1B4C6, 'zero-branch': 0x03C095AE,
               'metadata': 0x03F0C0A4}[mutation]
    control.write(address, bytes((control.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='analog control|runtime metadata'):
        getter(control, 0x1159)


def test_external_period_initializer_and_no_submit_branch_remain_native(control):
    # The native initializer overwrites an old magnitude and preserves the
    # request handle while selecting unit5 / periodic-flag1 itself.
    control.w32(PERIOD_DESCRIPTOR, 37)
    control.write(PERIOD_DESCRIPTOR + 4, bytes.fromhex('ffff0200'))
    control.call(0x03C08366, 1)
    assert control.read(PERIOD_DESCRIPTOR, 8) == bytes.fromhex('00000000ffff0501')
    guard = control.factory_fallback.analog_control
    assert guard.period_reads == 1 and guard.period_initialized
    before = control.read(REQUEST, 0x34)

    def forbidden(uc, address, size, data):
        raise AssertionError('zero period must return before submitting or allocating a timer')

    hooks = [control._code_hook(forbidden, pc) for pc in
             (0x03C08AE4, 0x03C38E06, 0x03C38E44)]
    try:
        assert control.call(0x03C095A0, REQUEST) == 0
    finally:
        for hook in hooks:
            control.uc.hook_del(hook)
    assert control.read(REQUEST, 0x34) == before
    assert guard.zero_submissions == 1
    assert_virtual_nor_views(control)


@pytest.mark.parametrize('mutation', ['pointer', 'descriptor-base', 'descriptor-pointer', 'unit', 'state'])
def test_external_period_load_rejects_wrong_consumer_context(control, mutation):
    pointer = getter(control, 0x114E)
    registers = {0: pointer, 4: REQUEST, 5: 5}
    if mutation == 'pointer':
        registers[0] += 1
    elif mutation == 'descriptor-base':
        registers[4] += 4
    elif mutation == 'descriptor-pointer':
        control.w32(REQUEST + 8, PERIOD_DESCRIPTOR + 4)
    elif mutation == 'unit':
        registers[5] = 4
    else:
        control.write(SELECTOR, b'\3')
    with pytest.raises(Trap, match='analog control'):
        native_slice(control, PERIOD_LOAD, PERIOD_LOAD + 2, registers)


@pytest.mark.parametrize('mutation', ['magnitude', 'unit', 'flag', 'descriptor-pointer', 'uninitialized'])
def test_external_submit_cannot_turn_disabled_period_into_active_timer(control, mutation):
    if mutation == 'uninitialized':
        getter(control, 0x114E)
    else:
        control.call(0x03C08366, 1)
        address = {'magnitude': PERIOD_DESCRIPTOR, 'unit': PERIOD_DESCRIPTOR + 6,
                   'flag': PERIOD_DESCRIPTOR + 7, 'descriptor-pointer': REQUEST + 8}[mutation]
        control.write(address, bytes((control.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='analog control'):
        control.call(0x03C095A0, REQUEST)


@pytest.mark.parametrize('identifier', [0x1156, 0x1157, 0x1158, 0x114D, 0x114F, 0x1150])
def test_other_state_selected_fields_remain_strict(control, identifier):
    with pytest.raises(Trap, match='no typed value'):
        getter(control, identifier)


def test_external_real_reset_board_write_and_period_init_preserve_native_calibration(firmware, tmp_path):
    from ot715.machine import OT715Machine
    file_hash = hashlib.sha256(firmware.read_bytes()).digest()
    machine = OT715Machine(firmware, output_dir=tmp_path, native_hooks='python')
    before = {}

    def entering(uc, address, size, data):
        before['nor'] = bytes(machine.flash.data)
        before['validity'] = machine.read(0x030808E7, 1)
        before['analog_state'] = machine.read(0x0307FF9B, 1)
        before['calibration'] = machine.read(0x03000680, 2)
        before['adc_started'] = machine.serial.endpoint.adc_started
        before['zero_submissions'] = machine.factory_fallback.analog_control.zero_submissions

    def done(uc, address, size, data):
        machine.pending = ('stop', 'original state-one control returned')
        uc.emu_stop()

    machine._code_hook(entering, 0x03C083FE)
    machine._code_hook(done, 0x03C0841E)
    try:
        assert machine.run(12000) == 'original state-one control returned'
        assert before['validity'] == machine.read(0x030808E7, 1) == b'\1'
        assert before['analog_state'] == machine.read(0x0307FF9B, 1)
        assert before['calibration'] == machine.read(0x03000680, 2)
        assert machine.read(CONTROL_PACKET, 2) == bytes.fromhex('ce20')
        assert machine.serial.endpoint.transactions[-1]['tx'] == 'ce20'
        assert machine.serial.endpoint.registers[0x0E] == (1, 0x20)
        assert machine.serial.endpoint.adc_started == before['adc_started']
        guard = machine.factory_fallback.analog_control
        assert guard.control_reads == guard.control_applications == guard.period_reads == 1
        assert guard.period_initialized
        # C08414 skips this helper only for state9. Valid calibration retains
        # the original C0841A call, whose zero period returns without scheduling.
        assert guard.zero_submissions == before['zero_submissions']+1 == 1
        assert machine.read(PERIOD_DESCRIPTOR, 4) == bytes(4)
        assert machine.read(PERIOD_DESCRIPTOR + 6, 2) == b'\5\1'
        # Boot's preceding real filesystem formatting is allowed. Only this
        # operation must leave NOR unchanged; external firmware always stays intact.
        assert bytes(machine.flash.data) == before['nor']
        assert_virtual_nor_views(machine)
        assert hashlib.sha256(firmware.read_bytes()).digest() == file_hash
    finally:
        machine.factory_fallback.close()
