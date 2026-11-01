"""Guest stores and native readback exercise the executable NOR backing."""
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


def make_program_machine(tmp_path, data=0x1234, initial=0xFFFF):
    image = bytearray(b'\xFF' * 0x4000)
    cycles = ((0x08003AAA, 0xAA), (0x08003554, 0x55),
              (0x08003AAA, 0xA0), (0x08003004, data))
    instructions, literals = [], []
    # Four architectural LDR/LDR/STRH sequences, then LDRH target and a loop.
    literal_base = 0x1040
    for index, (address, value) in enumerate(cycles):
        pc = 0x1000 + 12 * index
        instructions.extend((0xE59F0000 | (literal_base + 8 * index - pc - 8),
                             0xE59F1000 | (literal_base + 8 * index + 4 - pc - 12),
                             0xE1C010B0))
        literals.extend((address, value))
    instructions.extend((0xE1D020B0, 0xEAFFFFFE))
    struct.pack_into('<' + 'I' * len(instructions), image, 0x1000, *instructions)
    struct.pack_into('<8I', image, literal_base, *literals)
    struct.pack_into('<H', image, 0x3004, initial)
    path = tmp_path / 'synthetic-flash.img'
    path.write_bytes(image)
    machine = OT208Machine(path, OT208Profile(entry=0x08001000, remap=False))
    machine.flash.writable_regions = ((0x3000, 0x4000),)
    machine.flash_bus.enabled = True
    return machine, path, bytes(image)


def test_native_program_readback_preserves_command_array_and_external_input(tmp_path):
    machine, path, original = make_program_machine(tmp_path)
    assert machine.run(1, quantum=13) == 'budget_exhausted'
    assert machine.cpu.reg(2) == 0x1234
    assert machine.read(0x08003004, 2) == b'\x34\x12'
    assert machine.read(0x08003AAA, 2) == b'\xFF\xFF'
    assert machine.read(0x08003554, 2) == b'\xFF\xFF'
    assert path.read_bytes() == original == machine.firmware.data
    assert machine.flash.programmed_halfwords == 1


def test_stop_on_data_store_boundary_commits_data_but_restores_command_cycles(tmp_path):
    machine, _, _ = make_program_machine(tmp_path)
    assert machine.run(1, quantum=12) == 'budget_exhausted'
    assert machine.read(0x08003004, 2) == b'\x34\x12'
    assert machine.read(0x08003AAA, 2) == b'\xFF\xFF'


def test_unsupported_zero_to_one_program_stops_without_corrupting_array(tmp_path):
    machine, path, original = make_program_machine(tmp_path, data=0xFFFF, initial=0)
    with pytest.raises(Trap, match='zero-to-one'):
        machine.run(1, quantum=13)
    assert machine.read(0x08003004, 2) == b'\0\0'
    assert machine.flash.program_requests == 1 and machine.flash.programmed_halfwords == 0
    assert path.read_bytes() == original


@pytest.mark.parametrize('enabled', [False, True])
@pytest.mark.parametrize('offset,opcode', [(0x3FFF, 0xE1C010B0), (0x3FFE, 0xE5801000)])
def test_crossing_rejected_store_restores_mapped_prefix_at_failure_boundary(tmp_path, enabled, offset, opcode):
    image = bytearray(b'\xFF' * 0x4000)
    struct.pack_into('<5I', image, 0x1000, 0xE59F0008, 0xE3A010AA,
                     opcode, 0xEAFFFFFE, 0x08000000 + offset)
    path = tmp_path / 'crossing.img'
    path.write_bytes(image)
    machine = OT208Machine(path, OT208Profile(entry=0x08001000, remap=False))
    machine.flash_bus.enabled = enabled
    with pytest.raises(Trap):
        machine.run(1, quantum=3)
    assert machine.read(0x08000000, len(image)) == bytes(image)
    assert machine.flash_bus.pending == []
    assert path.read_bytes() == machine.firmware.data == bytes(image)
