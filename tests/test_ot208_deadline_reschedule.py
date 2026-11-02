"""Real synthetic ARM stores/loads exercise timer fences and pin withdrawal.

The test programs are independent of phone firmware. A fixture mapping assigns
GPT logical10 to hardware9; native map construction has separate coverage.
"""
from dataclasses import replace
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.tdma_clock import BASE as TDMA, TDMAClock


GPT, CIRQ, ENTRY = 0x80100000, 0x80020000, 0x80
LINE, BIT = 9, 1 << 9


def machine_fixture(tmp_path, monkeypatch, program, *, irq_enabled=False, extra=None):
    image = bytearray(0x1000)
    struct.pack_into('<I', image, 0x18, 0xEAFFFFFE)  # Independent IRQ-vector self-branch.
    for address, words in {ENTRY: program, **(extra or {})}.items():
        struct.pack_into('<' + 'I' * len(words), image, address, *words)
    path = tmp_path / 'independent-timer-fixture.bin'
    path.write_bytes(image)
    entries, holder = [], {}
    def trace(category, event, **fields):
        if category == 'cpu' and event == 'native_irq_entry':
            entries.append((holder['machine'].instruction_clock(), dict(fields)))
    profile = OT208Profile(entry=ENTRY, reset_cpsr=0x13 if irq_enabled else 0xD3,
        remap=False, nor_identification=False, assert_bootstrap=False,
        startup_config=False, boot_power=False, security_engine=False,
        seed_completion=False, boot_inputs=False, capture_frames=False)
    machine = OT208Machine(path, profile, trace=trace)
    holder['machine'] = machine
    def mapped(logical):
        assert logical == 10
        return LINE
    monkeypatch.setattr(machine, 'native_irq_line', mapped)
    machine.interrupts.write(CIRQ + 0x30, 4, BIT)  # Level sensitivity.
    machine.interrupts.write(CIRQ + 0x20, 4, BIT)  # Unmask the fixture GPT line.
    accepted = []
    original_write = machine.board.write
    def write(address, width, value):
        original_write(address, width, value)
        if GPT <= address < GPT + 0x1000:
            accepted.append((machine.cpu.reg(15), address, width, value, machine.instruction_clock()))
    monkeypatch.setattr(machine.board, 'write', write)
    return machine, accepted, entries


def test_mid_quantum_enable_rebounds_at37_without_spending_quantum_on_config_fences(tmp_path, monkeypatch):
    # Period STRH is instruction3; EN STRH is instruction5. Default prescaler4
    # and ratio32 give32 admissions/count, so one-shot period1 expires at37.
    program = [0xE59F0018, 0xE3A01001, 0xE1C010B4, 0xE3A01902, 0xE1C010B0,
               0xE2877001, 0xEAFFFFFD, 0xE1A00000, GPT]
    machine, stores, irq_entries = machine_fixture(tmp_path, monkeypatch, program, irq_enabled=True)
    assert machine.timers.instructions_until_timeout() is None
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert stores == [(ENTRY + 8, GPT + 4, 2, 1, 3),
                      (ENTRY + 16, GPT, 2, 0x8000, 5)]
    assert machine.instruction_clock() == 37
    assert machine.cpu.reg(7) == 16 and machine.cpu.reg(15) == ENTRY + 20
    assert machine.device_transaction is None
    assert machine.timers.last_clock == 37 and machine.timers.expirations == [1, 0]
    assert machine.timers.status == 1 and machine.interrupts.asserted & BIT
    assert irq_entries == []  # The genuine device deadline ends this logical quantum.
    # The next outer boundary enters the real ARM IRQ before another ADD runs.
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert len(irq_entries) == 1 and irq_entries[0][0] == 37
    assert machine.cpu.cpsr & 0x1F == 0x12 and machine.cpu.reg(15) == 0x18
    assert machine.cpu.reg(7) == 16 and machine.device_transaction is None


@pytest.mark.parametrize('channels, expected_status', [((0,), 1), ((8,), 2), ((0, 8), 3)])
def test_real_status_read_withdraws_level_before_native_eoi_inside_same_quantum(
        tmp_path, monkeypatch, channels, expected_status):
    # A separate handler fragment reads GPT_STATUS, acknowledges the native
    # controller, then reads its next cause, all within one CPU quantum.
    handler = [0xE59F0018, 0xE1D011B0, 0xE59F2014, 0xE3A03009,
               0xE5823044, 0xE5924040, 0xEAFFFFFE, 0xE1A00000, GPT, CIRQ]
    machine, _, _ = machine_fixture(tmp_path, monkeypatch, [0xEAFFFFFE], extra={0x100: handler})
    for control in channels:
        machine.board.write(GPT + control + 4, 2, 1)
        machine.board.write(GPT + control, 2, 0x8000)
    machine.run(1, quantum=32)
    # Establish the device request explicitly to isolate the read-clear case
    # from any difference in whether run() synchronizes its final boundary.
    machine.timers.advance()
    machine.publish_timer_irq()
    assert machine.timers.status == expected_status
    assert machine.interrupts.read(CIRQ + 0x40, 4) == LINE
    assert machine.interrupts.active == LINE and machine.interrupts.asserted & BIT
    before_eoi = []
    original_write = machine.board.write
    def write(address, width, value):
        if address == CIRQ + 0x44:
            before_eoi.append((machine.timers.status, machine.interrupts.asserted & BIT))
        original_write(address, width, value)
    monkeypatch.setattr(machine.board, 'write', write)
    machine.cpu.branch(0x100)
    assert machine.run(1, quantum=6) == 'budget_exhausted'
    assert machine.cpu.reg(1) == expected_status
    assert before_eoi == [(0, 0)]  # Pin withdrawal precedes the EOI store.
    assert machine.cpu.reg(4) == 0x100  # No repeated cause after acknowledging the cleared device.
    assert machine.timers.status == 0 and not machine.interrupts.can_deliver
    assert not machine.interrupts.asserted & BIT and machine.device_transaction is None


def test_direct_host_timer_configuration_cannot_consume_or_extend_finite_cpu_budget(tmp_path, monkeypatch):
    machine, _, entries = machine_fixture(tmp_path, monkeypatch, [0xE2877001, 0xEAFFFFFD])
    machine.board.write(GPT + 4, 2, 1)
    machine.board.write(GPT, 2, 0x8000)
    assert machine.instruction_clock() == 0
    assert machine.run(1, quantum=7) == 'budget_exhausted'
    assert machine.instruction_clock() == 7 and machine.cpu.reg(7) == 4
    assert machine.timers.expirations == [0, 0] and entries == []
    assert machine.device_transaction is None


@pytest.mark.parametrize('quantum', [0, -1, -1.5, 1.5, float('nan'), float('inf'), True, False, '10'])
def test_invalid_logical_quantum_is_rejected_before_guest_or_device_time_advances(tmp_path, monkeypatch, quantum):
    machine, stores, entries = machine_fixture(tmp_path, monkeypatch, [0xE2877001, 0xEAFFFFFD])
    with pytest.raises(ValueError, match='positive integer'):
        machine.run(1, quantum=quantum)
    assert machine.instruction_clock() == 0 and machine.cpu.reg(7) == 0
    assert stores == entries == [] and machine.device_transaction is None


def test_repeated_enable_disable_fences_share_one_finite_logical_budget(tmp_path, monkeypatch):
    # Each enable introduces a32-admission deadline; the next STRH cancels it.
    # A fence must neither end the logical quantum nor replenish its allowance.
    program = [0xE59F0018, 0xE3A01902, 0xE3A02000, 0xE1C010B0,
               0xE1C020B0, 0xE2877001, 0xEAFFFFFB, 0xE1A00000, GPT]
    machine, stores, entries = machine_fixture(tmp_path, monkeypatch, program)
    machine.board.write(GPT + 4, 2, 1)
    stores.clear()
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert machine.instruction_clock() == 100 and machine.cpu.reg(7) == 24
    assert len(stores) == 49
    assert all(address == GPT and width == 2 for _, address, width, _, _ in stores)
    assert [value for _, _, _, value, _ in stores] == [0x8000, 0] * 24 + [0x8000]
    assert [clock for _, _, _, _, clock in stores[:4]] == [4, 5, 8, 9]
    assert machine.timers.expirations == [0, 0] and entries == []
    assert machine.device_transaction is None


def test_live_gpt_prescaler_can_introduce_earlier_deadline_during_cpu_slice(tmp_path, monkeypatch):
    # Initial period10/prescaler4 expires after320 admissions. The real STRH at3
    # selects prescaler0. Its retained fraction leaves19 admissions to timeout.
    program = [0xE59F0010, 0xE3A01000, 0xE1C011B4, 0xE2877001,
               0xEAFFFFFD, 0xE1A00000, GPT]
    machine, stores, _ = machine_fixture(tmp_path, monkeypatch, program)
    machine.board.write(GPT + 4, 2, 10)
    machine.board.write(GPT, 2, 0x8000)
    stores.clear()
    assert machine.timers.instructions_until_timeout() == 320
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert stores == [(ENTRY + 8, GPT + 0x14, 2, 0, 3)]
    assert machine.instruction_clock() == 22 and machine.cpu.reg(7) == 10
    assert machine.timers.expirations == [1, 0] and machine.timers.status == 1
    assert machine.cpu.reg(15) == ENTRY + 16 and machine.device_transaction is None


def test_mid_quantum_tdma_enable_reschedules_before_already_active_position(tmp_path, monkeypatch):
    program = [0xE59F0010, 0xE3A01002, 0xE1C015B0, 0xE2877001,
               0xEAFFFFFD, 0xE1A00000, TDMA + 0x100]
    machine, _, entries = machine_fixture(tmp_path, monkeypatch, program, irq_enabled=True)
    # This synthetic machine changes only the profile's device-routing selector;
    # it does not load, imitate or claim execution of an unlocked firmware boot.
    machine.profile = replace(machine.profile, variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first')
    monkeypatch.setattr(machine, 'native_irq_line', lambda logical: {10: LINE, 1: 0, 2: 1}[logical])
    machine.interrupts.write(CIRQ + 0x20, 4, 1)
    machine.tdma_clock = TDMAClock(machine.instruction_clock, instructions_per_qbit=1,
        timed_events=True, on_irq=machine.tdma_irq_changed, on_event=machine.tdma_event)
    machine.tdma_clock.write(TDMA + 0x14, 2, 7)
    assert machine.tdma_clock.instructions_until_event() is None
    stores = []
    original_write = machine.board.write
    def write(address, width, value):
        original_write(address, width, value)
        if address == TDMA + 0x150:
            stores.append((machine.cpu.reg(15), width, value, machine.instruction_clock()))
    monkeypatch.setattr(machine.board, 'write', write)
    # Copy finishes at2, nativeenableoccursat3, so the next comparator match7
    # is earlier than the originally computed100-admission CPU allowance.
    assert machine.run(1, quantum=100) == 'budget_exhausted'
    assert stores == [(ENTRY + 8, 2, 2, 3)]
    assert machine.instruction_clock() == 7 and machine.cpu.reg(7) == 2
    assert machine.tdma_clock.event_counts['ctirq1'] == 1
    assert machine.tdma_clock.irq_levels[1] and machine.interrupts.asserted & 1
    assert entries == [] and machine.device_transaction is None
    machine.run(1, quantum=1)
    assert len(entries) == 1 and entries[0][0] == 7
    assert machine.cpu.reg(15) == 0x18 and machine.cpu.reg(7) == 2
