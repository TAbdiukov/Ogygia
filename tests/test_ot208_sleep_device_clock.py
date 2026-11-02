"""Peripheral deadlines advance during sleep without admitting CPU steps.

Sleep admission is an explicit stub here; the exact native SLEEP_CON contract
has its own component tests. Timers, interrupt controller and CPU are real.
"""
import os
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from test_ot208_deadline_reschedule import machine_fixture, GPT, CIRQ, LINE, BIT, ENTRY


class Sleeping:
    def __init__(self, machine):
        self.machine, self.sleeping, self.wakes = machine, True, []

    def wake(self, interrupt_snapshot, *, time):
        self.wakes.append(dict(interrupts=interrupt_snapshot, time=time,
            instructions=self.machine.instruction_clock(), pc=self.machine.cpu.reg(15)))
        self.sleeping = False

    def snapshot(self):
        return dict(sleeping=self.sleeping, wake_count=len(self.wakes), fixture='sleep already admitted')


def gpt_machine(tmp_path, monkeypatch):
    # Actual MOV/MSR clear the CPU I bit. The following ADD must not execute
    # before the real pending timer IRQ enters the actual exception vector.
    program = [0xE3A00013, 0xE121F000, 0xE2877001, 0xEAFFFFFD]
    machine, stores, entries = machine_fixture(tmp_path, monkeypatch, program)
    machine.idle_sleep = Sleeping(machine)
    return machine, entries


def start_oneshot(machine):
    machine.board.write(GPT + 4, 2, 1)
    machine.board.write(GPT, 2, 0x8000)


def test_gpt_wake_advances_only_device_clock_while_cpu_i_bit_is_still_masked(tmp_path, monkeypatch):
    machine, entries = gpt_machine(tmp_path, monkeypatch)
    machine.board.write(GPT + 0x1C, 2, 1)  # Real free counter shares this slow domain.
    start_oneshot(machine)
    machine.advance_sleep_until_irq()
    sleep = machine.idle_sleep
    assert machine.instruction_clock() == 0 and machine.device_clock() == 32
    assert machine._sleep_elapsed_ticks == 32 and machine.cpu.reg(15) == ENTRY
    assert machine.cpu.reg(7) == 0 and machine.cpu.cpsr & 0x80
    assert not sleep.sleeping and len(sleep.wakes) == 1
    assert sleep.wakes[0]['instructions'] == 0 and sleep.wakes[0]['time'] == 32
    assert sleep.wakes[0]['interrupts']['can_deliver']
    assert machine.timers.last_clock == 32 and machine.timers.expirations == [1, 0]
    assert machine.board.read(GPT + 0x20, 2) == 1
    assert machine.board.read(0x80200230, 4) == 1  # Timestamp uses device time too.
    assert machine.interrupts.asserted & BIT and entries == []
    state = machine.diagnostic('checked')
    assert state['instruction_admissions'] == 0 and state['device_clock_ticks'] == 32
    assert state['sleep_elapsed_ticks'] == 32


def test_run_preserves_cpu_budget_across_sleep_and_native_cpsr_unmask_takes_irq(tmp_path, monkeypatch):
    machine, entries = gpt_machine(tmp_path, monkeypatch)
    start_oneshot(machine)
    assert machine.run(1, quantum=3) == 'budget_exhausted'
    assert machine.idle_sleep.wakes[0]['instructions'] == 0
    assert machine.instruction_clock() == 3 and machine.device_clock() == 35
    assert machine._sleep_elapsed_ticks == 32
    assert len(entries) == 1 and entries[0][0] == 2
    assert machine.cpu.cpsr & 0x1F == 0x12 and machine.cpu.reg(15) == 0x18
    assert machine.cpu.reg(7) == 0 and machine.device_transaction is None


def test_already_eligible_controller_request_wakes_without_advancing_any_clock(tmp_path, monkeypatch):
    machine, entries = gpt_machine(tmp_path, monkeypatch)
    machine.interrupts.request(LINE)
    machine.advance_sleep_until_irq()
    assert not machine.idle_sleep.sleeping
    assert machine.idle_sleep.wakes[0]['time'] == 0
    assert machine.instruction_clock() == machine.device_clock() == machine._sleep_elapsed_ticks == 0
    assert machine.cpu.cpsr & 0x80 and entries == []


def test_queued_host_contact_irq_is_published_before_sleep_deadlines_and_wakes_at_zero_time(tmp_path, monkeypatch):
    machine, entries = gpt_machine(tmp_path, monkeypatch)
    monkeypatch.setattr(machine, 'native_irq_line', lambda logical: {8: 7, 10: LINE}[logical])
    machine.interrupts.write(CIRQ + 0x20, 4, 1 << 7)
    assert machine.set_contact(11, True)
    assert machine._pending_contact_irq and not machine.interrupts.can_deliver
    machine.advance_sleep_until_irq()  # There is deliberately no timer wake deadline.
    assert not machine._pending_contact_irq and machine.interrupts.pending & (1 << 7)
    assert not machine.idle_sleep.sleeping and machine.idle_sleep.wakes[0]['time'] == 0
    assert machine.idle_sleep.wakes[0]['interrupts']['can_deliver']
    assert machine.instruction_clock() == machine.device_clock() == 0
    assert machine.native_key_event_count == 0 and entries == []


def test_masked_timer_source_cannot_wake_cpu_and_missing_further_deadline_is_diagnostic(tmp_path, monkeypatch):
    machine, entries = gpt_machine(tmp_path, monkeypatch)
    machine.interrupts.write(CIRQ + 0x24, 4, BIT)
    start_oneshot(machine)
    with pytest.raises(Trap, match='no modeled peripheral wake deadline'):
        machine.advance_sleep_until_irq()
    assert machine.idle_sleep.sleeping and not machine.idle_sleep.wakes
    assert machine.instruction_clock() == 0 and machine.device_clock() == 32
    assert machine.interrupts.asserted & BIT and not machine.interrupts.can_deliver
    assert machine.timers.status == 1 and entries == []


def test_sleep_without_any_real_device_deadline_does_not_invent_a_wakeup(tmp_path, monkeypatch):
    machine, entries = gpt_machine(tmp_path, monkeypatch)
    with pytest.raises(Trap, match='no modeled peripheral wake deadline'):
        machine.advance_timed_devices()
    assert machine.idle_sleep.sleeping and not machine.idle_sleep.wakes
    assert machine.instruction_clock() == machine.device_clock() == 0 and entries == []


def test_real_unlocked_tdma_constructor_uses_sleep_clock_for_pulse_and_native_irq(monkeypatch):
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    events, holder = [], {}
    def trace(category, event, **fields):
        if event == 'native_irq_entry':
            machine = holder['machine']
            events.append((machine.instruction_clock(), machine.device_clock(), fields))
    selected = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
        entry=ENTRY, reset_cpsr=0xD3, remap=False, nor_identification=False,
        assert_bootstrap=False, boot_power=False, boot_inputs=False,
        security_engine=False, capture_frames=False)
    machine = OT208Machine(value, selected, trace=trace)
    holder['machine'] = machine
    machine.write(ENTRY, struct.pack('<4I', 0xE3A00013, 0xE121F000, 0xE2877001, 0xEAFFFFFD))
    machine.write(0x18, struct.pack('<I', 0xEAFFFFFE))
    monkeypatch.setattr(machine, 'native_irq_line', lambda logical: {1: 0, 2: 1, 10: 9}[logical])
    machine.interrupts.write(CIRQ + 0x30, 4, 1)
    machine.interrupts.write(CIRQ + 0x20, 4, 1)
    machine.board.write(0x80200014, 2, 7)
    machine.board.write(0x80200150, 2, 2)
    machine.idle_sleep = Sleeping(machine)
    machine.advance_timed_devices()
    assert machine.instruction_clock() == 0 and machine.device_clock() == 224
    assert machine.tdma_clock.total_qbits == 7 and machine.tdma_clock.irq_levels[1]
    assert machine.board.read(0x80200230, 4) == 7
    assert machine.idle_sleep.wakes[0]['instructions'] == 0
    assert machine.run(1, quantum=3) == 'budget_exhausted'
    assert [(instructions, time) for instructions, time, fields in events] == [(2, 226)]
    assert machine.cpu.cpsr & 0x1F == 0x12 and machine.cpu.reg(7) == 0
    assert machine.instruction_clock() == 3 and machine.device_clock() == 227
