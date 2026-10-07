"""One-use native battery-notification ownership survives complete archives."""
from contextlib import contextmanager

import pytest

from ot715 import state
from ot715.battery import POLICY, VirtualBattery
from ot715.factory_resources import ANALOG_TYPE_GLOBAL
from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.machine import CoreMachine
from phoneemu.savestates import load_state, save_state
from test_ot715_battery_notifications import (
    PACKET, RECORD, RETURN, STACK, native_consumer, native_fault_packet, prepared_battery,
)
from test_ot715_factory_resources import firmware, assert_virtual_nor_views  # noqa: F401


FIXTURE_RETURN, FIXTURE_STACK = 0x030FF000, 0x030FEFF0
EMITTER_ENABLE = 0x0307FFB5  # Original C07024 literal, not an inferred latch.
EXPECTED_PACKET = bytes(5) + b'\x80\x10\0\xff\xff\x51\0' + (5517).to_bytes(4, 'little')


@contextmanager
def native_abi(machine):
    """Temporary ABI/RTOS boundaries; no fixture callbacks enter an archive."""
    hooks = []
    def mutex(uc, address, size, data):
        machine.cpu.return_call(0)
    for pc in (0x03C41620, 0x03C41630):
        hooks.append(machine._code_hook(mutex, pc))
    def returned(uc, address, size, data):
        machine.pending = ('stop', 'returned')
        uc.emu_stop()
    hooks.append(machine._code_hook(returned, FIXTURE_RETURN))

    def run(max_quanta=1, *, quantum=10000):
        # Existing ABI helpers use an unmapped1M fixture return address. Use
        # this phone's ordinary RAM return observer for that caller boundary.
        # Native internal call/return PCs and device time are left alone.
        if machine.cpu.reg(14) == 0x00100001:
            machine.cpu.set_reg(14, FIXTURE_RETURN | 1)
        return CoreMachine.run(machine, max_quanta, quantum=quantum)

    def call(entry, *arguments):
        cpu = machine.cpu
        cpu.set_reg(13, FIXTURE_STACK)
        cpu.set_reg(14, FIXTURE_RETURN | 1)
        for reg, value in enumerate(arguments):
            cpu.set_reg(reg, value)
        cpu.branch(entry | 1)
        assert run(20, quantum=10000) == 'returned'
        assert cpu.reg(13) == FIXTURE_STACK
        return cpu.reg(0)

    assert 'run' not in vars(machine) and 'call' not in vars(machine)
    machine.run, machine.call = run, call
    try:
        yield machine
    finally:
        del machine.run, machine.call
        for hook in hooks:
            machine.uc.hook_del(hook)


@pytest.fixture
def phone(firmware, tmp_path):
    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
        profile=OT715Profile(auto_power_on=False), audio_config={'playback': False})
    try:
        with native_abi(machine):
            machine.write(0x0308431C, b'\1')
            assert machine.call(0x03C213DC, 0x11, 0x030FF100) == 0
            machine.write(0x0308464E, machine.read(0x030FF100, 2))
            assert machine.call(0x03C077EA) == 4
            assert machine.factory_fallback.analog_ready
            machine.write(VirtualBattery.CACHE, b'\xff')
            machine.write(VirtualBattery.STATE, b'\4')
            machine.write(VirtualBattery.VALIDITY, b'\0')
            machine.write(ANALOG_TYPE_GLOBAL, b'\1')
            # The complete phone's cold initialized RAM still has power-fault
            # bits; this isolated ABI fixture has not run their initialization.
            # C37C54 reads this original input through C1CB74/C1CB7A. Supply
            # the inactive input used by ResourceAbiMachine, then let D42A20
            # derive the component summary. Do not fabricate its output byte.
            assert machine.u32(0x03C1CC4C) == 0x030808EC
            machine.write(0x030808EC, bytes(4))
        yield machine
    finally:
        state.dispose(machine)


def begin_emitter(machine, *, stop):
    """Original producer through a selected clean pre-store boundary."""
    with native_abi(machine):
        prepared_battery(machine)
        def allocate(uc, address, size, data):
            cpu = machine.cpu
            assert (cpu.reg(0), cpu.reg(1)) == (0, 16)
            machine.write(PACKET, bytes(16))
            machine.write(PACKET + 6, b'\x10\0')
            machine.w32(cpu.reg(3), PACKET)
            cpu.return_call(0)
        def reached(uc, address, size, data):
            machine.pending = ('stop', 'native fault producer suspended')
            uc.emu_stop()
        hooks = [machine._code_hook(allocate, 0x03C38BAE),
                 machine._code_hook(reached, stop)]
        machine.write(EMITTER_ENABLE, b'\1')
        machine.w32(STACK + 28, 0x03C08A33)
        for reg, value in {0: 5517, 1: 0x51, 4: 1, 13: STACK, 14: 0x95FD}.items():
            machine.cpu.set_reg(reg, value)
        machine.cpu.branch(0x03C07E10 | 1)
        try:
            assert CoreMachine.run(machine, 1, quantum=10000) == 'native fault producer suspended'
        finally:
            for hook in hooks:
                machine.uc.hook_del(hook)
    assert 'run' not in vars(machine) and 'call' not in vars(machine)


def finish_emitter(machine):
    queued = []
    def publish(uc, address, size, data):
        assert machine.cpu.reg(0) == PACKET
        queued.append(machine.read(PACKET, 16))
        machine.cpu.return_call(0)
    def reached(uc, address, size, data):
        machine.pending = ('stop', 'native fault packet queued')
        uc.emu_stop()
    hooks = [machine._code_hook(publish, 0x03C38B54),
             machine._code_hook(reached, 0x03C07E14)]
    try:
        assert CoreMachine.run(machine, 1, quantum=10000) == 'native fault packet queued'
    finally:
        for hook in hooks:
            machine.uc.hook_del(hook)
    assert queued == [EXPECTED_PACKET]


def arm_consumer(machine):
    for reg, value in {0: RECORD, 1: PACKET, 13: STACK, 14: RETURN | 1}.items():
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(0x03D42851)


def assert_native_fault_state(machine):
    assert machine.read(VirtualBattery.ANALOG_STATE, 1) == b'\11'
    assert machine.read(VirtualBattery.VALIDITY, 1) == b'\0'
    assert machine.read(VirtualBattery.CACHE, 1) == b'\xff'
    assert machine.read(0x0307FF99, 3) == b'\1\0\11'


@pytest.mark.parametrize('phase',['producer','event-store','queued'])
def test_native_fault_archive_keeps5517_and_failure_without_virtual_translation(phone,tmp_path,phase):
    machine = phone
    if phase == 'queued':
        with native_abi(machine): assert native_fault_packet(machine) == EXPECTED_PACKET
        arm_consumer(machine)
    else:
        begin_emitter(machine,stop=0x03C06F40 if phase == 'producer' else 0x03C06F42)
    before = machine.cpu.snapshot(),machine.read(PACKET,16),machine.virtual_battery.snapshot()
    path = tmp_path/f'native-battery-failure-{phase}.ppst'
    save_state(machine,path)
    clone = load_state(machine,path)
    try:
        assert clone.cpu.snapshot() == before[0]
        assert clone.read(PACKET,16) == before[1]
        if phase != 'queued': finish_emitter(clone)
        with native_abi(clone):
            assert native_consumer(clone) == [('failed',b'\x80\1')]
        assert clone.read(RECORD+17,4) == b'\1\x08\3\2'
        assert clone.read(RECORD+12,1) == b'\xff'
        assert clone.read(PACKET,16) == EXPECTED_PACKET
        assert_native_fault_state(clone)
        assert not hasattr(clone.virtual_battery,'_fault_messages')
        assert before == (machine.cpu.snapshot(),machine.read(PACKET,16),machine.virtual_battery.snapshot())
        assert_virtual_nor_views(clone)
    finally: state.dispose(clone)


def test_v2_battery_archive_rejects_before_clone_construction(phone, tmp_path, monkeypatch):
    machine = phone
    current = state.configuration
    def previous(phone):
        value = current(phone)
        value['virtual_battery'] = {**value['virtual_battery'], 'policy': 'connected-full-native-report-v2'}
        return value
    path = tmp_path / 'virtual-battery-v2-policy.ppst'
    with monkeypatch.context() as old:
        old.setattr(state, 'configuration', previous)
        save_state(machine, path)
    before = machine.cpu.snapshot(), machine.virtual_battery.snapshot(), machine.irq.snapshot()
    def forbidden(_):
        pytest.fail('V2 battery archive must reject before constructing a clone')
    monkeypatch.setattr(state, 'construct', forbidden)
    with pytest.raises(ValueError, match='different device, firmware, CPU/backend version or configuration'):
        load_state(machine, path)
    assert (machine.cpu.snapshot(), machine.virtual_battery.snapshot(), machine.irq.snapshot()) == before
