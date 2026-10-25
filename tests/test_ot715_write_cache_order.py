"""OT-715 read history precedes invalidation by its owning device bus."""
import os
from types import SimpleNamespace

import pytest

from ot715.devices import Devices
from ot715.machine import OT715Machine
from ot715.state import dispose
from phoneemu.native_hooks import NativeHooks


class CounterHistory:
    def __init__(self, machine, events):
        self.machine, self.events = machine, events
        self.pending = True
        self.invalidations = 0

    def flush(self):
        self.events.append('counter-flush')
        if self.pending:
            self.machine.devices._recent.append(
                ('read', 0x060028C8, 2, 1, 1, True, 0x03C00942, 0x33, 0, False))
            self.pending = False

    def before_write(self):
        self.flush()
        self.invalidations += 1
        self.events.append('counter-invalidate')


def fixture_bus():
    events = []
    machine = OT715Machine.__new__(OT715Machine)
    machine.cpu = SimpleNamespace(execution_position=lambda: (0x03C0B1C4, 0x33))
    machine.time = 0
    machine.pending = None
    machine.host_clock = None
    machine.trace = lambda *args, **kwargs: None
    machine.devices = Devices(machine, trace_mmio=False)
    gate = CounterHistory(machine, events)
    machine.irq_gate_reads = machine.devices._gate_reads = gate

    def poll_flush():
        events.append('poll-flush')
        machine.devices._recent.append(
            ('read', 0x06006028, 2, 0, 2, True, 0x544A, 0x33, 0, False))
    machine.poll_reads = SimpleNamespace(flush=poll_flush,
        after_write=lambda address, size, value: events.append(
            ('poll-after-write', address, size, value)))
    peripheral = SimpleNamespace(write=lambda address, size, value: events.append(
        ('mutation', address, size, value)))
    machine.devices.route(0x06002800, 0x06002900, peripheral)
    return machine, gate, peripheral, events


def test_standard_bus_write_publishes_ordered_history_and_invalidates_once():
    machine, gate, peripheral, events = fixture_bus()
    machine.device_write(machine.devices, 0x060028DC, 2, 3)
    assert events == ['counter-flush', 'poll-flush', 'counter-flush',
                      'counter-invalidate', ('mutation', 0x060028DC, 2, 3),
                      ('poll-after-write', 0x060028DC, 2, 3)]
    assert gate.invalidations == 1
    # Earlier original counter transactions stay before cached DSP reads and
    # the new write. Inspect compact rows without triggering another drain.
    assert [(r[0], r[1]) for r in machine.devices._recent] == [
        ('read', 0x060028C8), ('read', 0x06006028), ('write', 0x060028DC)]
    assert machine.devices.writes == 1


def test_direct_devices_write_retains_its_own_invalidation():
    machine, gate, peripheral, events = fixture_bus()
    machine.devices.write(0x060028DC, 2, 3)
    assert events == ['counter-flush', 'counter-invalidate',
                      ('mutation', 0x060028DC, 2, 3)]
    assert gate.invalidations == 1
    assert [(r[0], r[1]) for r in machine.devices._recent] == [
        ('read', 0x060028C8), ('write', 0x060028DC)]


@pytest.mark.parametrize('address,size,value', [
    (0x04000000, 2, 0xAA),  # NOR bus, outside Devices.
    (0x06009000, 2, 0x40),  # LCD bus, outside Devices.
])
def test_external_bus_write_keeps_invalidation_and_poll_drain(address, size, value):
    machine, gate, peripheral, events = fixture_bus()
    machine.device_write(peripheral, address, size, value)
    assert events == ['counter-flush', 'poll-flush',
                      ('mutation', address, size, value)]
    # These independent peripherals cannot change the Devices gate value.
    # History is still published, but its valid cache is not invalidated.
    assert gate.invalidations == 0 and gate.pending is False
    assert [(r[0], r[1]) for r in machine.devices._recent] == [
        ('read', 0x060028C8), ('read', 0x06006028)]


def test_original_fast_counter_history_survives_standard_and_direct_writes(tmp_path, monkeypatch):
    firmware = os.environ.get('OT715_FIRMWARE')
    if not firmware:
        pytest.skip('OT715_FIRMWARE is required for original gate-load evidence')
    if not NativeHooks('auto').counter_mmio_available:
        pytest.skip('optional counter-MMIO native extension is unavailable')
    class Trace:
        categories = set()

        def __call__(self, *args, **kwargs):
            pass
    trace = Trace()
    machine = OT715Machine(firmware, native_hooks='native', trace=trace,
                          fresh_nvram=True, read_only_nvram=True, output_dir=tmp_path,
                          audio_config={'enabled': False})
    try:
        gate = machine.irq_gate_reads
        assert gate.enabled
        pending = machine.irq.pending
        # Original Thumb LDRH establishes the fast transaction rule.
        for _ in range(2):
            machine.cpu.set_reg(0, 0x060028C8)
            machine.cpu.branch(0x03C00943)
            machine._run_cpu(1)
        before = gate.before_write
        calls = []
        def invalidate():
            calls.append(machine.irq.gate_depth)
            return before()
        monkeypatch.setattr(gate, 'before_write', invalidate)
        machine.irq_boundary.running = True
        gate.begin_slice()
        try:
            machine.cpu.set_reg(0, 0x060028C8)
            machine.cpu.branch(0x03C00943)
            machine.cpu.run(1)
            assert gate.pending_reads == 1
            machine.device_write(machine.devices, 0x060028DC, 2, 3)
            assert calls == [3] and gate.pending_reads == 0
            assert machine.devices.reads == 3
            assert [(r['operation'], r['address']) for r in machine.devices.recent] == [
                ('read', 0x060028C8), ('read', 0x060028C8),
                ('read', 0x060028C8), ('write', 0x060028DC)]
            machine.devices.write(0x060028DC, 2, 0)
            assert calls == [3, 3]
            # All retained hardware values and source state stay unchanged.
            assert machine.irq.shadow[0x060028DC] == 0
            assert machine.irq.gate_depth == 3 and machine.irq.pending == pending
            assert machine.time == 0
        finally:
            machine.irq_boundary.running = False
            gate.end_slice()
    finally:
        dispose(machine)
