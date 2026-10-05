"""Bounded original channel6 protocol and two-sample detection consumer."""
import pytest

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from ot715.serial import BoardControlEndpoint
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware, open_tag  # noqa: F401


def call_original(machine, entry, *arguments):
    machine.cpu.set_reg(13, 0x03002000)
    machine.cpu.set_reg(14, 0x03001001)
    for register, value in enumerate(arguments): machine.cpu.set_reg(register, value)
    machine.cpu.branch(entry | 1)

    def returned(uc, address, size, data):
        machine.pending = ('stop', 'original ADC helper returned')
        uc.emu_stop()

    hook = machine._code_hook(returned, 0x03001000)
    try:
        result = machine.run(200, quantum=64)
        assert result == 'original ADC helper returned', (result, machine.cpu.snapshot(), machine.serial.snapshot())
        assert machine.cpu.reg(13) == 0x03002000
        return machine.cpu.reg(0)
    finally:
        machine.uc.hook_del(hook)


@pytest.mark.parametrize('backend', ['python', 'native'])
def test_original_channel6_start_poll_and_big_endian_result_twice(firmware, tmp_path, backend):
    machine = OT715Machine(firmware, native_hooks=backend, output_dir=tmp_path,
                          profile=OT715Profile(auto_power_on=False))
    try:
        def initialized(uc, address, size, data):
            machine.pending = ('stop', 'original board inputs initialized')
            uc.emu_stop()
        hook = machine._code_hook(initialized, 0x03C258F8)
        try:
            assert machine.run(3000, quantum=1000) == 'original board inputs initialized'
        finally:
            machine.uc.hook_del(hook)
        assert machine.serial.endpoint.adc_samples[6] == 1023
        machine.write(0x0307DFA3, b'\xce\x20')
        machine.serial.endpoint.exchange(b'\xce\x20')
        before = machine.serial.endpoint.adc_completed
        for count in (1, 2):
            assert call_original(machine, 0x03C1B5AA, 6) == 1
            assert machine.read(0x0307DFA3, 2) == b'\xce\x26'
            machine.write(0x03004000, b'\xA5' * 8)
            call_original(machine, 0x03C1B6F6, 0x03004000, 0x03004004)
            assert machine.read(0x03004000, 1) == b'\1'
            assert machine.read(0x03004004, 2) == b'\xff\3'
            assert machine.read(0x03004001, 3) == b'\xA5' * 3
            assert machine.read(0x03004006, 2) == b'\xA5' * 2
            assert machine.serial.endpoint.adc_started == before + count
            assert machine.serial.endpoint.adc_completed == before + count
        transactions = list(machine.serial.endpoint.transactions)
        assert [row['tx'] for row in transactions if row['tx'].startswith('ce')][-3:] == ['ce20', 'ce36', 'ce36']
        assert [row['value'] for row in transactions if row['tx'].startswith('a8')][-2:] == [1023, 1023]
        assert all(row['value'] in (0, 1) for row in transactions if row['tx'].startswith('ea'))
        native_callback(machine, int.from_bytes(machine.read(0x03004004, 2), 'little'))
        assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data
    finally:
        machine.factory_fallback.close()
        machine.power_idle.close()


def native_callback(machine, sample):
    request, message = 0x030842E4, 0x0300B168
    # Isolated request submitted to the existing queue; the callback itself
    # selects the message, stores its sample and reaches the original RTOS send.
    machine.write(request, bytes(28))
    machine.w32(request + 4, 0xA0)
    machine.w32(request + 16, message)
    machine.write(request + 20, b'\10')
    machine.write(message, b'\xA5' * 24)
    machine.w32(message + 12, 0x1985)
    machine.write(message + 20, b'\1\0')
    machine.write(0x0307FEF4, bytes(12))
    machine.w32(0x0307FEF8, request)
    machine.write(0x0307FEFE, b'\10')
    machine.cpu.set_reg(13, 0x03002000)
    machine.cpu.set_reg(14, 0x03001001)
    machine.cpu.set_reg(0, sample)
    machine.cpu.set_reg(1, 6)
    machine.cpu.branch(0x03C08BCF)

    def send_ready(uc, address, size, data):
        machine.pending = ('stop', 'original ADC completion event ready')
        uc.emu_stop()

    hook = machine._code_hook(send_ready, 0x03C38B54)
    try:
        assert machine.run(200, quantum=64) == 'original ADC completion event ready'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(0) == message
    assert machine.u32(message + 12) == 0x1985
    assert machine.read(message + 16, 2) == sample.to_bytes(2, 'little')
    assert machine.read(message + 18, 2) == b'\10\xA5'
    assert machine.read(message + 20, 4) == b'\1\0\xA5\xA5'
    assert machine.u32(0x0307FEF8) == 0
    assert machine.read(0x0307FEFE, 1) == b'\x0b'
    assert machine.u32(request + 4) == 0xA4


def test_channel6_is_transaction_driven_and_other_unconfigured_channels_still_trap():
    endpoint = BoardControlEndpoint(adc_samples={6: 1023})
    endpoint.exchange(b'\xce\x26')
    endpoint.advance(20)
    assert endpoint.adc_started == endpoint.adc_completed == 0
    endpoint.exchange(b'\xce\x36')
    assert endpoint.exchange(b'\xea\0') == b'\0\0'
    with pytest.raises(Trap, match='before a completed conversion'):
        endpoint.exchange(b'\xa8\0\0')
    endpoint.advance(1)
    assert endpoint.exchange(b'\xea\0') == b'\0\0'
    endpoint.advance(1)
    assert endpoint.exchange(b'\xea\0') == b'\0\1'
    assert endpoint.exchange(b'\xa8\0\0') == b'\0\3\xff'
    with pytest.raises(Trap, match='channel 7 has no configured sample'):
        endpoint.exchange(b'\xce\x37')
    assert endpoint.adc_started == endpoint.adc_completed == 1


@pytest.mark.parametrize('compatible', [False, True])
def test_machine_sample_policy_is_limited_to_ot_factory_profile(firmware, tmp_path, compatible):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
        profile=OT715Profile(factory_resource_fallback=compatible, auto_power_on=False))
    try:
        endpoint = machine.serial.endpoint
        assert endpoint.adc_samples == ({0: 800, 2: 128, 6: 1023} if compatible else None)
        if compatible:
            with pytest.raises(Trap, match='channel 7 has no configured sample'):
                endpoint.exchange(b'\xce\x37')
        else:
            endpoint.exchange(b'\xce\x36')
            endpoint.advance(100)
            assert endpoint.adc_started == endpoint.adc_completed == 0
            with pytest.raises(Trap, match='unknown board-control read'):
                endpoint.exchange(b'\xa8\0\0')
    finally:
        if machine.factory_fallback is not None: machine.factory_fallback.close()
        if machine.power_idle is not None: machine.power_idle.close()


def native_consumer(machine, sample, *, stop=None):
    stack, message = 0x00100FC0, 0x03001000
    machine.write(message + 16, sample.to_bytes(2, 'little'))
    machine.write(message + 20, b'\1\0')
    machine.write(stack, b'\xA5' * 12)
    machine.w32(stack + 8, message)
    machine.cpu.set_reg(13, stack)
    machine.cpu.set_reg(4, 0x030842B8)
    machine.cpu.set_reg(5, 0x03084188)
    machine.cpu.branch(0x03C2025D)
    hook = None
    if stop:
        def reached(uc, address, size, data):
            machine.pending = ('stop', 'original first ADC sample stored')
            uc.emu_stop()
        hook = machine._code_hook(reached, stop)
    try:
        return machine.run(1, quantum=2000)
    finally:
        if hook is not None: machine.uc.hook_del(hook)


@pytest.mark.parametrize('first,second,average', [(1023, 1023, 1023), (0, 1023, 511), (1022, 1023, 1022)])
def test_original_two_sample_consumer_passes_native_average_to_classifier(abi, first, second, average):
    handle = open_tag(abi, 0x11)
    abi.write(0x0308464E, handle.to_bytes(2, 'little'))
    abi.write(0x030842BE, b'\1')  # Original request generation matches event+14.
    abi.write(0x030842C2, b'\0')
    assert native_consumer(abi, first, stop=0x03C202B4) == 'original first ADC sample stored'
    assert abi.read(0x030842B4, 2) == first.to_bytes(2, 'little')
    assert abi.read(0x030842C2, 1) == b'\1'
    values = []

    def classify(uc, address, size, data):
        values.append((abi.cpu.reg(0), abi.cpu.reg(2)))
        abi.pending = ('stop', 'original ADC average classifier entered')
        uc.emu_stop()

    hook = abi._code_hook(classify, 0x03C209FE)
    try:
        assert native_consumer(abi, second) == 'original ADC average classifier entered'
    finally:
        abi.uc.hook_del(hook)
    assert values == [(average, 3)]
    assert abi.read(0x030842B6, 2) == second.to_bytes(2, 'little')
    assert abi.read(0x030842C2, 1) == b'\0'
    assert abi.read(0x03A00000, len(abi.firmware.data)) == abi.firmware.data
