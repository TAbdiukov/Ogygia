"""Native mask/CPSR stores must not lose a finite level interrupt pulse."""
from dataclasses import replace

import pytest

from ot208.tdma_clock import TDMAClock, BASE as TDMA
from test_ot208_deadline_reschedule import machine_fixture, ENTRY


@pytest.mark.parametrize('initially_masked, expected_entry', [(False, 227), (True, 229)])
def test_mid_quantum_controller_unmask_delivers_level_before_pulse_withdrawal(
        tmp_path, monkeypatch, initially_masked, expected_entry):
    # These independently authored ARM instructions unmask hardware0 at3.
    # The second fragment then clears the CPU I-bit with an actual MSR at5.
    if initially_masked:
        program = [0xE59F0018, 0xE3A01001, 0xE5801000, 0xE3A02013,
                   0xE121F002, 0xE2877001, 0xEAFFFFFD, 0xE1A00000, 0x80020020]
    else:
        program = [0xE59F0010, 0xE3A01001, 0xE5801000, 0xE2877001,
                   0xEAFFFFFD, 0xE1A00000, 0x80020020]
    machine, _, entries = machine_fixture(tmp_path, monkeypatch, program,
        irq_enabled=not initially_masked, extra={0x100: [0xEAFFFFFE]})
    machine.profile = replace(machine.profile, variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first')
    monkeypatch.setattr(machine, 'native_irq_line', lambda logical: {10: 9, 1: 0, 2: 1}[logical])
    machine.interrupts.write(0x80020030, 4, 1)  # Hardware0 is a sustained level.
    machine.tdma_clock = TDMAClock(machine.instruction_clock, instructions_per_qbit=32,
        timed_events=True, on_irq=machine.tdma_irq_changed, on_event=machine.tdma_event)
    machine.tdma_clock.write(TDMA + 0x14, 2, 7)
    machine.tdma_clock.write(TDMA + 0x150, 2, 2)
    machine.cpu.branch(0x100)
    machine.run(1, quantum=224)  # Initial position copy at counter2/clock64.
    machine.run(1, quantum=160)  # Actual pulse assertion at counter7/clock224.
    assert machine.instruction_clock() == 224 and machine.interrupts.asserted & 1
    assert machine.interrupts.mask & 1 and not machine.interrupts.can_deliver
    machine.cpu.branch(ENTRY)
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert len(entries) == 1 and entries[0][0] == expected_entry
    assert machine.cpu.reg(7) == 0  # The first post-unmask ADD never retires.
    assert machine.instruction_clock() == 256 and not machine.interrupts.asserted & 1
    assert machine.interrupts.pending & 1 == 0 and machine.device_transaction is None
    assert machine.cpu.cpsr & 0x1F == 0x12
    machine.run(1, quantum=1)
    assert len(entries) == 1
