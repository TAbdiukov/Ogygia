"""Host mocks for an IRQ precheck; no CPU/firmware is constructed.

These exercise the real model instruction hook and real controller eligibility
predicate at an ordinary unrelated PC. Native vector/return equivalence is a
separate firmware fixture; the mocks count backend-facing CPSR requests only.
"""
from collections import deque
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot756.interrupts import InterruptController, SOURCE_MASK
from ot756.machine import OT756Machine


class CountedCPU:
    def __init__(self, cpsr):
        self.value = cpsr
        self.reads = 0

    @property
    def cpsr(self):
        self.reads += 1
        return self.value


class CountedIRQ(InterruptController):
    def __init__(self, causes, mask, depth):
        super().__init__()
        self.causes, self.mask, self.depth = causes, mask, depth
        self.eligibility_calls = 0

    def eligible_irq(self, cpsr):
        self.eligibility_calls += 1
        return super().eligible_irq(cpsr)


class NoImport:
    def __init__(self):
        self.calls = []

    def prepare(self, address, width):
        self.calls.append((address, width))
        return None


class NoImageImport:
    def __init__(self):
        self.calls = []

    def recognizes(self, address):
        self.calls.append(address)
        return False


class CountedStop:
    def __init__(self):
        self.calls = 0

    def emu_stop(self):
        self.calls += 1


@pytest.mark.parametrize(
    'causes,mask,depth,cpsr,stops,cpsr_reads,eligibility_calls',
    [(0, SOURCE_MASK, 0, 0x33, False, 0, 0),
     (1, SOURCE_MASK, 0, 0x33, False, 0, 0),
     (1, SOURCE_MASK & ~1, 1, 0x33, False, 0, 0),
     (1, SOURCE_MASK & ~1, 0, 0xB3, False, 1, 1),
     (1, SOURCE_MASK & ~1, 0, 0x33, True, 1, 1),
     (1, SOURCE_MASK & ~1, 0, 0x73, True, 1, 1),
     (0, SOURCE_MASK, 0, 0x13, False, 2, 0)],
    ids=('quiet-thumb', 'masked-cause', 'nested-inhibit', 'cpsr-I-masked',
         'eligible-thumb', 'F-mask-does-not-mask-IRQ', 'quiet-arm'))
def test_instruction_irq_precheck_preserves_boundary_history_and_avoids_unused_cpsr_reads(
        causes, mask, depth, cpsr, stops, cpsr_reads, eligibility_calls):
    cpu = CountedCPU(cpsr)
    irq = CountedIRQ(causes, mask, depth)
    rom, tail, gif, uc = NoImport(), NoImport(), NoImageImport(), CountedStop()
    previous = (0x03887F00, 4)
    old_history = [dict(address=previous[0], width=previous[1], state='ARM')]
    machine = SimpleNamespace(cpu=cpu, board=SimpleNamespace(interrupts=irq),
        flash_execute=SimpleNamespace(_poll_witness=SimpleNamespace(active=False)),
        pending=None, rom_library=rom, nor_byte_tail=tail, gif_library=gif,
        jpeg_library=NoImageImport(),
        memory=SimpleNamespace(descriptors=()), instruction_entries=7,
        last_instruction=previous, recent_instructions=deque(deepcopy(old_history), maxlen=32),
        milestones={})
    address, width = 0x03880000, 2 if cpsr & 32 else 4
    hardware_before = irq.snapshot()

    OT756Machine._instruction(machine, uc, address, width, None)

    # Four-byte ARM work also probes the real CP14 opcode route; the empty
    # declared mapping rejects it before any opcode byte read.
    assert cpu.reads == cpsr_reads
    assert irq.eligibility_calls == eligibility_calls
    assert cpu.value == cpsr and irq.snapshot() == hardware_before
    assert uc.calls == int(stops)
    assert machine.pending == (('irq', None) if stops else None)
    assert machine.instruction_entries == 7 + int(not stops)
    assert machine.last_instruction == (previous if stops else (address, width))
    expected_history = old_history if stops else old_history + [dict(
        address=address, width=width, state='Thumb' if cpsr & 32 else 'ARM')]
    assert list(machine.recent_instructions) == expected_history
    expected_import_calls = [] if stops else [(address, width)]
    assert rom.calls == tail.calls == expected_import_calls
    assert gif.calls == ([] if stops else [address])
    assert machine.milestones == {}
