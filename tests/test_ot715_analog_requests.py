"""Original analog request code consumes bounded offline history counts."""
import hashlib

import pytest

from ot715.analog_requests import ANALOG_REQUEST_FIELDS, BATTERY_TYPE
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


@pytest.fixture
def requests(abi):
    handle = open_tag(abi, 0x11)
    abi.write(0x0308464E, handle.to_bytes(2, 'little'))
    abi.analog_handle = handle
    return abi


def native_slice(machine, start, stop, registers=None):
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native analog checkpoint')
        uc.emu_stop()
    hook = machine._code_hook(reached, stop)
    try:
        machine.cpu.set_reg(13, 0x00100FF0)
        for register, value in (registers or {}).items():
            machine.cpu.set_reg(register, value)
        machine.cpu.branch(start | 1)
        assert machine.run(1, quantum=10000) == 'native analog checkpoint'
    finally:
        machine.uc.hook_del(hook)


def test_external_native_count_getter_preserves_original_four_byte_length(requests):
    assert requests.call(0x03C215BC, requests.analog_handle, 0x113A, 0x00100084) == 0
    pointer = requests.u32(0x00100084)
    assert requests.call(0x03C21620, requests.analog_handle, 0x113A, 0x00100088) == 0
    assert requests.u32(0x00100088) == 4
    assert requests.read(pointer, 4) == ANALOG_REQUEST_FIELDS[0x3A] == bytes(4)


def test_external_native_zero_timer_resource_executes_original_no_schedule_branch(requests):
    assert requests.call(0x03C21620, requests.analog_handle, 0x1116, 0x00100088) == 0
    assert requests.u32(0x00100088) == 1
    visits = []

    def timer_forbidden(uc, address, size, data):
        raise AssertionError('zero timer magnitude must not schedule an event')

    def original_branch(uc, address, size, data):
        visits.append((address, requests.cpu.reg(0), requests.cpu.reg(4)))

    hooks = [requests._code_hook(timer_forbidden, 0x03C38E06),
             requests._code_hook(original_branch, 0x03C06D3A)]
    try:
        # Original getter, byte load, argument setup and timer helper. The
        # early branch returns its selector7; it does not manufacture success0.
        native_slice(requests, 0x03C07712, 0x03C07726)
    finally:
        for hook in hooks:
            requests.uc.hook_del(hook)
    assert visits == [(0x03C06D3A, 7, 0)]
    assert requests.cpu.reg(0) == 7
    assert requests.factory_fallback.read_ids['0x1116'] == 1


@pytest.mark.parametrize('mutation', ['data', 'consumer', 'helper'])
def test_external_timer_resource_rejects_changed_zero_period_contract(requests, mutation):
    pointer, _ = requests.factory_fallback.analog_requests.fields[0x16]
    address = {'data': pointer, 'consumer': 0x03C0771A, 'helper': 0x03C06D16}[mutation]
    requests.write(address, bytes((requests.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='analog request'):
        requests.call(0x03C215BC, requests.analog_handle, 0x1116, 0x00100084)


@pytest.mark.parametrize('battery_type', range(4))
def test_external_native_zero_history_branch_does_not_allocate(requests, battery_type):
    requests.write(BATTERY_TYPE, bytes((battery_type,)))
    visits = []
    def allocator_forbidden(uc, address, size, data):
        raise AssertionError('zero history count must not allocate a sample buffer')
    def original_zero_branch(uc, address, size, data):
        visits.append(address)
    hooks = [requests._code_hook(allocator_forbidden, 0x03C384A0),
             requests._code_hook(original_zero_branch, 0x03C09764)]
    try:
        # Start after the independently initialized RTOS primitives and before
        # the original resource wrapper. r4=0/r5=1 are the native entry values.
        native_slice(requests, 0x03C0973C, 0x03C0977A, {4: 0, 5: 1})
    finally:
        for hook in hooks:
            requests.uc.hook_del(hook)
    assert visits == [0x03C09764]
    assert requests.read(0x0307FEE8, 9) == bytes(7) + b'\1\0'
    assert requests.read(0x0307FEFC, 3) == b'\0\0\x0b'
    assert requests.factory_fallback.analog_requests.count_reads == 1
    assert requests.read(0x03A00000, len(requests.firmware.data)) == requests.firmware.data


def test_external_native_history_reset_leaves_zero_count_state_unchanged(requests):
    requests.write(BATTERY_TYPE, b'\1')
    before = bytes(7) + b'\1\0'
    requests.write(0x0307FEE8, before)
    native_slice(requests, 0x03C08FD0, 0x03C08FEA, {6: 0})
    assert requests.read(0x0307FEE8, 9) == before
    assert requests.factory_fallback.analog_requests.count_reads == 1


@pytest.mark.parametrize('battery_type', [4, 126, 255])
def test_external_count_index_stops_before_reading_neighboring_resources(requests, battery_type):
    requests.write(BATTERY_TYPE, bytes((battery_type,)))
    with pytest.raises(Trap, match='four count rows'):
        native_slice(requests, 0x03C0973C, 0x03C0977A, {4: 0, 5: 1})
    assert requests.read(0x0307FEE8, 9) == bytes(9)


@pytest.mark.parametrize('mutation', ['data', 'instruction', 'literal', 'metadata'])
def test_external_count_guard_rejects_changed_native_contract(requests, mutation):
    guard = requests.factory_fallback.analog_requests
    pointer, _ = guard.fields[0x3A]
    address = {'data': pointer, 'instruction': 0x03C0974C,
               'literal': 0x03C09810, 'metadata': 0x03F0BFE8 + 10 + 2 * 0x3A}[mutation]
    requests.write(address, bytes((requests.read(address, 1)[0] ^ 1,)))
    with pytest.raises(Trap, match='analog request|runtime metadata'):
        requests.call(0x03C215BC, requests.analog_handle, 0x113A, 0x00100084)


def test_external_active_history_update_traps_before_unallocated_buffer_access(requests):
    requests.write(BATTERY_TYPE, b'\1')
    requests.write(0x0307FEE8, bytes(7) + b'\1\0')
    before = requests.read(0x0307FEE8, 12)
    with pytest.raises(Trap, match='charging-history update requires'):
        requests.call(0x03C09030, 0x0307FEE8, 763, 1)
    assert requests.read(0x0307FEE8, 12) == before


def test_external_real_reset_completes_original_analog_request_initializer(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    original_hash = hashlib.sha256(firmware.read_bytes()).digest()
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=True))
    def initialized(uc, address, size, data):
        machine.pending = ('stop', 'native analog request initializer returned')
        uc.emu_stop()
    machine._code_hook(initialized, 0x03C07680)
    try:
        assert machine.run(6000, quantum=1000) == 'native analog request initializer returned'
        assert machine.read(0x0307FEE8, 9) == bytes(7) + b'\1\0'
        assert machine.factory_fallback.analog_requests.count_reads == 1
        assert machine.read(0x03A00000, len(machine.firmware.data)) == bytes(machine.flash.data) == machine.firmware.data
        assert hashlib.sha256(firmware.read_bytes()).digest() == original_hash
    finally:
        machine.factory_fallback.close()
