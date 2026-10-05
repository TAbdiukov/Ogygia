"""Native missing-calibration packet ownership and virtual battery reporting."""
import pytest
from ot715.battery import VirtualBattery
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware  # noqa: F401
from test_ot715_virtual_battery import (battery, RECORD, original_presence,
    original_report, supported_presence)  # noqa: F401

PACKET, STACK, RETURN = 0x03011000, 0x03030000, 0x03D0F1F8


def prepared_battery(machine):
    supported_presence(machine)
    original_presence(machine)
    original_report(machine)
    assert machine.read(RECORD + 17, 4) == b'\0\x0a\3\0'
    machine.write(0x0307FF76, b'\x51\0')
    machine.write(0x0307FF99, b'\1\0\11')
    machine.write(0x0307FFAC, b'\0')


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
    cpu.branch(VirtualBattery.FAULT_PRODUCER | 1)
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


@pytest.mark.parametrize('flags', [2, 10, 130, 138])
def test_original_connected_branch_keeps_full_service_without_rewriting_fault_packet(battery, flags):
    packet = native_fault_packet(battery)
    battery.write(RECORD + 18, bytes((flags,)))
    assert native_consumer(battery) == [('connected', 0x85)]
    assert battery.read(RECORD + 17, 4) == b'\0\x0a\3\0'
    assert battery.read(RECORD + 12, 1) == b'\x64'
    assert battery.read(PACKET, 16) == packet
    assert battery.virtual_battery.calibration_fault_reports == 1
    assert not battery.virtual_battery._fault_messages
    assert battery.read(0x0307FF99, 3) == b'\1\0\11'
    assert battery.read(VirtualBattery.VALIDITY, 1) == b'\0'


@pytest.mark.parametrize('reason,caller', [(2,0x03C08A33),(1,0x00100001)])
def test_other_native_faults_still_clear_connected_and_publish_failure(battery, reason, caller):
    native_fault_packet(battery, reason=reason, caller=caller)
    assert native_consumer(battery) == [('failed', b'\x80\1')]
    assert battery.read(RECORD + 17, 4) == b'\1\x08\3\2'
    assert battery.virtual_battery.calibration_fault_reports == 0


@pytest.mark.parametrize('enabled', [0, 2])
def test_disabled_native_emitter_does_not_leave_an_unpublished_ownership_token(battery, enabled):
    assert native_fault_packet(battery, enabled=enabled) is None
    assert battery.virtual_battery._fault_producer is None
    assert battery.virtual_battery._fault_messages == {}
    assert battery.virtual_battery.calibration_fault_reports == 0
    native_fault_packet(battery, prepared=True)
    assert native_consumer(battery) == [('connected', 0x85)]
    assert battery.virtual_battery.calibration_fault_reports == 1


@pytest.mark.parametrize('mutation', ['packet','source','size','fault-latch','fault-state',
    'percentage','enable','identity','type','flags','validity','producer-code',
    'consumer-code','input'])
def test_changed_supported_fault_context_stops_without_repairing_other_errors(battery, mutation):
    native_fault_packet(battery)
    addresses = {'packet':PACKET+12,'source':PACKET+10,'size':PACKET+6,
        'fault-latch':RECORD+17,'fault-state':RECORD+20,'percentage':RECORD+12,
        'enable':RECORD+13,'identity':RECORD,'type':RECORD+4,'flags':RECORD+18,
        'validity':VirtualBattery.VALIDITY,'producer-code':0x03C089D8,
        'consumer-code':0x03D4287A}
    if mutation == 'input': battery.serial.endpoint.adc_samples[0] = 763
    else:
        address=addresses[mutation]
        battery.write(address, bytes((battery.read(address,1)[0]^1,)))
    before=battery.read(RECORD,24)
    with pytest.raises(Trap): native_consumer(battery)
    assert battery.read(RECORD,24)==before
    assert battery.virtual_battery.calibration_fault_reports==0
