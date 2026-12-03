"""Controlled instruction-history contracts; fixtures are not boot evidence.

The host cases count model CPSR requests. The original-code fragment observes
backend state independently, so four-byte Thumb BL cannot be mistaken for ARM.
"""
from collections import deque
from copy import deepcopy
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.interrupts import SOURCE_MASK
from ot756.machine import OT756Machine
from test_ot756_instruction_irq_precheck import CountedCPU, CountedIRQ, CountedStop, NoImport, NoImageImport
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401


@pytest.mark.parametrize('width,cpsr,reads,state', [
    (2, 0x33, 0, 'Thumb'),
    (4, 0x33, 2, 'Thumb'),
    (4, 0x13, 2, 'ARM'),
    (0, 0x33, 1, 'Thumb'),
    (0, 0x13, 1, 'ARM'),
], ids=('thumb16', 'thumb-bl32', 'arm32', 'unknown-thumb', 'unknown-arm'))
def test_history_width_shortcut_uses_live_cpsr_for_four_or_unknown_bytes(width, cpsr, reads, state):
    cpu, irq, stop = CountedCPU(cpsr), CountedIRQ(0, SOURCE_MASK, 0), CountedStop()
    rom, tail, gif = NoImport(), NoImport(), NoImageImport()
    previous = (0x03887F00, 4)
    initial = [dict(address=previous[0], width=4, state='ARM')]
    machine = SimpleNamespace(cpu=cpu, board=SimpleNamespace(interrupts=irq),
        flash_execute=SimpleNamespace(_poll_witness=SimpleNamespace(active=False)),
        pending=None, rom_library=rom, nor_byte_tail=tail, gif_library=gif,
        jpeg_library=NoImageImport(),
        memory=SimpleNamespace(descriptors=()), instruction_entries=7,
        last_instruction=previous, recent_instructions=deque(deepcopy(initial), maxlen=32),
        milestones={})
    hardware = irq.snapshot()
    OT756Machine._instruction(machine, stop, 0x03880000, width, None)
    # Width4 has one CP14-recognition CPSR read plus the history-label read.
    assert cpu.reads == reads and cpu.value == cpsr
    assert irq.eligibility_calls == stop.calls == 0 and irq.snapshot() == hardware
    assert machine.pending is None and machine.instruction_entries == 8
    assert machine.last_instruction == (0x03880000, width)
    assert list(machine.recent_instructions) == initial + [
        dict(address=0x03880000, width=width, state=state)]
    assert rom.calls == tail.calls == [(0x03880000, width)]
    assert gif.calls == [0x03880000]
    assert machine.milestones == {}


def test_original_arm_bx_and_thumb_bl_history_matches_direct_backend_state(controlled_library):
    """Synthetic register entry, original copied/ROM instructions only; no boot."""
    machine = controlled_library
    assert machine.cpu.model.backend_model == 'TI925T'
    assert machine.read(0x35C, 4) == machine.firmware.data[0xC0035C:0xC00360]
    assert machine.read(0x03CD70C6, 8) == machine.firmware.data[0xCD70C6:0xCD70CE]
    # Original ARM BX LR enters the original Thumb PUSH/SUB/BL sequence.
    # Stop by the backend's instruction budget before executing the callee.
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0xA0000013)
    machine.cpu.set_reg(13, 0x50080)
    machine.cpu.set_reg(14, 0x03CD70C7)
    machine.cpu.branch(0x35C)
    reference = deque(machine.recent_instructions, maxlen=32)
    observed = []
    before_entries = machine.instruction_entries
    before_ticks = machine.board.timers.elapsed_ticks, machine.board.timers.epochs
    before_irq = machine.board.interrupts.snapshot()
    before_imports = machine.rom_library.calls, machine.nor_byte_tail.calls
    def observe(uc, address, width, data):
        assert machine.pending is None
        cpsr = uc.reg_read(UC_ARM_REG_CPSR)
        entry = dict(address=address, width=width, state='Thumb' if cpsr & 32 else 'ARM')
        reference.append(entry); observed.append(entry)
        assert list(machine.recent_instructions) == list(reference)
        assert width != 2 or cpsr & 32
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try: machine.cpu.run(4)
    finally: machine.uc.hook_del(hook)
    assert observed == [
        dict(address=0x35C, width=4, state='ARM'),
        dict(address=0x03CD70C6, width=2, state='Thumb'),
        dict(address=0x03CD70C8, width=2, state='Thumb'),
        dict(address=0x03CD70CA, width=4, state='Thumb')]
    assert machine.instruction_entries == before_entries + 4
    assert machine.last_instruction == (0x03CD70CA, 4)
    assert machine.cpu.reg(15) == 0x03CD7EF4
    assert machine.cpu.reg(14) == 0x03CD70CF and machine.cpu.reg(13) == 0x50020
    assert machine.cpu.cpsr == 0xA0000033
    assert before_ticks == (machine.board.timers.elapsed_ticks, machine.board.timers.epochs)
    assert before_irq == machine.board.interrupts.snapshot()
    assert before_imports == (machine.rom_library.calls, machine.nor_byte_tail.calls)
