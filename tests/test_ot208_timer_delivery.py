"""Machine slices stop at GPT deadlines and use the guest-installed IRQ map."""
from types import SimpleNamespace

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.timers import GPTTimers, BASE as GPT
from ot208.interrupts import InterruptController, MASK32
from phoneemu.machine import CoreMachine


def machine_fixture(monkeypatch, *, variant='original', installed=True, bootstrap=True):
    now, slices, exceptions, reads = [0], [], [], []
    machine = object.__new__(OT208Machine)
    machine.profile = OT208Profile(variant=variant, ram_size=0xA000)
    machine.virtual_rtc_power_off = None
    machine.uarts = SimpleNamespace(channels=())
    machine.virtual_headset = None
    machine.flash_bus = None
    machine.trace = lambda *args, **kwargs: None
    machine.milestones = {'native_scatterload_complete': bootstrap}
    machine._pending_contact_irq = False
    table = bytearray(range(32))
    table[9], table[10] = table[10], table[9]
    inverse = bytearray(32)
    for hardware, logical in enumerate(table):
        inverse[logical] = hardware
    offset = 0x22DA74 if variant == 'alnl1-unlocked' else 0x22DBD8
    data = bytearray(offset + 32)
    data[offset:offset + 32] = table
    machine.firmware = SimpleNamespace(data=bytes(data))
    def read(address, count):
        reads.append((address, count))
        return bytes(inverse) if installed else bytes([0xA5]) * count
    machine.read = read
    machine.instruction_clock = lambda: now[0]
    machine.timers = GPTTimers(machine.instruction_clock, instructions_per_tick=32)
    machine.tdma_clock = None
    machine.irq_unmask_gate = SimpleNamespace(arm=lambda: None, disarm=lambda: None)
    machine.interrupts = InterruptController(reset_mask=MASK32 & ~(1 << 9), reset_mode=1 << 9)
    def take_exception(kind):
        exceptions.append((kind, now[0]))
        return True
    machine.cpu = SimpleNamespace(take_exception=take_exception, reg=lambda n: 0)
    def execute(self, quanta, *, quantum):
        assert self is machine and quanta == 1
        slices.append(quantum)
        now[0] += quantum
        return 'budget_exhausted'
    monkeypatch.setattr(CoreMachine, 'run', execute)
    return machine, now, slices, exceptions, reads


@pytest.mark.parametrize('variant', ['original', 'alnl1-unlocked'])
def test_deadline_bounds_cpu_work_then_publishes_mapped_timer_level(monkeypatch, variant):
    machine, now, slices, exceptions, _ = machine_fixture(monkeypatch, variant=variant)
    machine.timers.write(GPT + 0x14, 2, 0)
    machine.timers.write(GPT + 4, 2, 3)
    machine.timers.write(GPT, 2, 0x8000)
    # With 32 admissions per default tick and prescaler0, each GPT count
    # takes two instruction admissions. The first timeout is six admissions.
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert slices == [6] and now[0] == 6 and exceptions == []
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert exceptions == [('irq', 6)]
    assert machine.interrupts.asserted == 1 << 9
    assert machine.interrupts.read(0x80020040, 4) == 9
    assert machine.timers.read(GPT + 0x10, 2) == 1
    machine.interrupts.write(0x8002002C, 4, 1 << 9)
    # Read-clear status withdraws the device level at the next run boundary.
    machine.run(1, quantum=7)
    assert exceptions == [('irq', 6)]
    assert machine.interrupts.asserted == 0
    assert not machine.interrupts.can_deliver


def test_uninstalled_map_never_receives_host_created_interrupt_mapping(monkeypatch):
    machine, now, _, exceptions, reads = machine_fixture(monkeypatch, installed=False)
    machine.timers.write(GPT + 0x14, 2, 0)
    machine.timers.write(GPT + 4, 2, 1)
    machine.timers.write(GPT, 2, 0x8000)
    machine.run(2, quantum=100)
    assert machine.timers.status == 1
    assert machine.interrupts.asserted == 0 and exceptions == []
    assert reads and set(reads) == {(0xE5D8, 32)}


def test_timer_before_native_bootstrap_does_not_read_or_install_guest_map(monkeypatch):
    machine, _, _, _, reads = machine_fixture(monkeypatch, bootstrap=False)
    machine.run(1, quantum=10)
    assert reads == []


def test_explicit_smaller_cpu_budget_wins_over_later_timer_deadline(monkeypatch):
    machine, _, slices, _, _ = machine_fixture(monkeypatch)
    machine.timers.write(GPT + 4, 2, 100)
    machine.timers.write(GPT, 2, 0x8000)
    machine.run(1, quantum=5)
    assert slices == [5]
