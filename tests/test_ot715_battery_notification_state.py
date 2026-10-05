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
from test_ot715_factory_resources import firmware  # noqa: F401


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
        machine.cpu.branch(VirtualBattery.FAULT_PRODUCER | 1)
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


@pytest.mark.parametrize('phase', ['producer', 'event-store', 'queued'])
def test_owned_native_notification_archive_restores_once_without_packet_or_analog_repair(
        phone, tmp_path, phase):
    machine = phone
    if phase == 'queued':
        with native_abi(machine):
            assert native_fault_packet(machine) == EXPECTED_PACKET
        arm_consumer(machine)
    else:
        # C06F40 precedes the native source/event stores and retains the
        # producer token. AtC06F42 its observer has captured ownership before
        # the original event STR has committed, covering a second boundary.
        begin_emitter(machine, stop=0x03C06F40 if phase == 'producer' else VirtualBattery.EVENT_STORE)
    provider = machine.virtual_battery
    if phase == 'producer':
        assert provider._fault_producer == {'source': 0x51, 'stack': STACK}
        assert provider._fault_messages == {}
    else:
        assert provider._fault_producer is None and provider._fault_messages == {PACKET: 0x51}
    assert_native_fault_state(machine)
    before_cpu = machine.cpu.snapshot()
    before_packet = machine.read(PACKET, 16)
    before_provider = provider.snapshot()
    before_irq = machine.irq.snapshot()
    assert 'run' not in vars(machine) and 'call' not in vars(machine)
    path = tmp_path / f'virtual-battery-notification-{phase}.ppst'
    save_state(machine, path)
    clone = load_state(machine, path)
    try:
        restored = clone.virtual_battery
        assert restored is not provider and restored.machine is clone
        assert clone.cpu.snapshot() == before_cpu
        assert clone.read(PACKET, 16) == before_packet
        assert restored.snapshot() == before_provider
        assert clone.irq.snapshot() == before_irq
        assert restored.policy == POLICY and len(restored.hooks) == 5
        if phase != 'queued':
            finish_emitter(clone)
        assert restored._fault_producer is None and restored._fault_messages == {PACKET: 0x51}
        with native_abi(clone):
            assert native_consumer(clone) == [('connected', 0x85)]
        assert restored.calibration_fault_reports == 1 and not restored._fault_messages
        assert clone.read(RECORD + 17, 4) == b'\0\x0a\3\0'
        assert clone.read(RECORD + 12, 1) == b'\x64'
        assert clone.read(PACKET, 16) == EXPECTED_PACKET
        assert_native_fault_state(clone)
        # Reusing that native packet no longer has a virtual ownership token.
        # The original5517 failure branch executes, proving one-use scope.
        with native_abi(clone):
            assert native_consumer(clone) == [('failed', b'\x80\1')]
        assert restored.calibration_fault_reports == 1
        assert clone.read(PACKET, 16) == EXPECTED_PACKET
        assert_native_fault_state(clone)
        assert provider.snapshot() == before_provider
        assert machine.read(PACKET, 16) == before_packet
        assert machine.irq.snapshot() == before_irq
        assert clone.read(0x03A00000, len(clone.firmware.data)) == clone.firmware.data
    finally:
        state.dispose(clone)


def test_unrelated_native_publisher_uses_other_stack_without_consuming_owned_fault(phone):
    machine = phone
    begin_emitter(machine, stop=0x03C06F40)
    provider = machine.virtual_battery
    before = provider.snapshot()
    context = machine.cpu.save()
    other_packet = PACKET + 0x100
    machine.write(other_packet, bytes(16))
    for reg, value in {0: other_packet, 4: 5509, 5: 0x22, 13: STACK + 0x1000}.items():
        machine.cpu.set_reg(reg, value)
    machine.cpu.branch(VirtualBattery.EVENT_STORE | 1)
    assert CoreMachine.run(machine, 1, quantum=1) == 'budget_exhausted'
    assert machine.u32(other_packet + 12) == 5509  # Original STR executes.
    assert provider.snapshot() == before
    machine.cpu.restore(context)
    finish_emitter(machine)
    assert provider._fault_producer is None and provider._fault_messages == {PACKET: 0x51}
    assert machine.read(PACKET, 16) == EXPECTED_PACKET
    assert machine.u32(other_packet + 12) == 5509
    assert_native_fault_state(machine)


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
