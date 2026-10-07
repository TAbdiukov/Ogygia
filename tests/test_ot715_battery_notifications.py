"""Native missing-calibration packet ownership and virtual battery reporting."""
import pytest
from ot715.battery import VirtualBattery
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware  # noqa: F401
from test_ot715_virtual_battery import (battery, RECORD, initialize_component,
    original_report)  # noqa: F401

PACKET, STACK, RETURN = 0x03011000, 0x03030000, 0x03D0F1F8


def prepared_battery(machine):
    initialize_component(machine,machine.call)
    original_report(machine)
    assert machine.read(RECORD+12,1) == machine.read(VirtualBattery.CACHE,1)
    # Declared isolated consumer input: connected flags, no prior fault.
    # The original5517 dispatcher must clear these, never substitute5505.
    machine.write(RECORD+17,b'\0\x0a\3\0')
    machine.write(0x0307FF76,b'\x51\0')
    machine.write(0x0307FF99,b'\1\0\11')
    machine.write(0x0307FFAC,b'\0')


def native_fault_packet(machine, *, reason=1, caller=0x03C08A33, enabled=1, prepared=False):
    """Original emitter/store/publish; only isolated heap/queue are fixtures."""
    if not prepared:
        prepared_battery(machine)
    queued = []
    def allocate(uc, address, size, data):
        cpu = machine.cpu
        assert cpu.reg(0) == 0 and cpu.reg(1) == 16
        machine.write(PACKET, bytes(16))
        machine.write(PACKET + 6, b'\x10\0')
        machine.write(cpu.reg(3), PACKET.to_bytes(4, 'little'))
        cpu.return_call(0)
    def publish(uc, address, size, data):
        assert machine.cpu.reg(0) == PACKET
        queued.append(machine.read(PACKET, 16))
        machine.cpu.return_call(0)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'fault packet queued')
        uc.emu_stop()
    hooks = [machine._code_hook(allocate, 0x03C38BAE),
             machine._code_hook(publish, 0x03C38B54),
             machine._code_hook(returned, 0x03C07E14)]
    machine.write(0x0307FFB5, bytes((enabled,)))  # Original C07024 emitter-enable literal.
    machine.write(STACK + 28, caller.to_bytes(4, 'little'))
    cpu = machine.cpu
    for reg, value in {0:5517, 1:0x51, 4:reason, 13:STACK, 14:0x95FD}.items():
        cpu.set_reg(reg, value)
    cpu.branch(0x03C07E10 | 1)
    try:
        assert machine.run(1, quantum=10000) == 'fault packet queued'
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    expected = b'\x80\x10\0\xff\xff\x51\0' + (5517).to_bytes(4, 'little')
    if enabled != 1:
        assert queued == []
        return None
    assert queued == [bytes(5) + expected]
    return queued[0]


def native_consumer(machine):
    notifications = []
    def connected(uc, address, size, data):
        assert machine.cpu.reg(0) == RECORD
        notifications.append(('connected', machine.cpu.reg(1)))
        machine.cpu.return_call(0)
    def failed(uc, address, size, data):
        cpu = machine.cpu
        assert cpu.reg(1) == 6 and cpu.reg(2) == 0
        pointer = cpu.reg(3)
        notifications.append(('failed', machine.read(pointer + 19, 2)))
        cpu.return_call(0)
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'native battery consumer returned')
        uc.emu_stop()
    hooks = [machine._code_hook(connected, 0x03D50BE4),
             machine._code_hook(failed, 0x03D0AF14),
             machine._code_hook(returned, RETURN)]
    for reg, value in {0:RECORD, 1:PACKET, 13:STACK, 14:RETURN | 1}.items():
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(0x03D42851)
    try:
        assert machine.run(1, quantum=10000) == 'native battery consumer returned'
        assert machine.cpu.reg(13) == STACK
    finally:
        for hook in hooks: machine.uc.hook_del(hook)
    return notifications


@pytest.mark.parametrize('reason,caller',[(1,0x03C08A33),(2,0x03C08A33),(1,0x00100001)])
def test_native5517_always_retains_original_fault_packet_and_failure_branch(battery,reason,caller):
    packet = native_fault_packet(battery,reason=reason,caller=caller)
    assert native_consumer(battery) == [('failed',b'\x80\1')]
    assert battery.read(RECORD+17,4) == b'\1\x08\3\2'
    assert battery.read(RECORD+12,1) == b'\x64'
    assert battery.read(PACKET,16) == packet
    assert not hasattr(battery.virtual_battery,'_fault_messages')
    assert battery.read(VirtualBattery.VALIDITY,1) == b'\1'


@pytest.mark.parametrize('enabled',[0,2])
def test_disabled_native_fault_emitter_has_no_replacement_or_token(battery,enabled):
    assert native_fault_packet(battery,enabled=enabled) is None
    assert not hasattr(battery.virtual_battery,'_fault_producer')
    native_fault_packet(battery,prepared=True)
    assert native_consumer(battery) == [('failed',b'\x80\1')]
