"""Real external BFE-save fragment plus persistent architectural RAM guards.

The callback frame and known configuration are independent integration setup,
not a claim that this fixture executes the full calibration/bootstrap path.
"""
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208 import opaque_bfe_backup as opaque
from phoneemu.errors import Trap
from test_ot208_afe_guard_integration import native_machine


CODE = 0x40008000
CONTROL, MISC, ADC = 0x1249, 0x0F00, 0x92345678


@pytest.fixture
def saved_machine(native_machine):
    machine, events = native_machine()
    # Replace the reset-visible alias with explicitly seeded test RAM.
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'independent native BFE-fragment RAM')
    machine.write(opaque.CALLER, machine.firmware.data[
        opaque.CALLER_SOURCE - 0x08000000:opaque.CALLER_SOURCE - 0x08000000 + opaque.CALLER_SIZE])
    machine.write(0x40001044, struct.pack('<I', opaque.SAVED_RETURN))
    machine.write(0x4000106C, struct.pack('<I', opaque.OUTER_RETURN))
    machine.write(0x459EC, b'\0\0')
    machine.write(0xE0000, b'\x9c\0')
    machine.write(0x45A00, struct.pack('<I', ADC))
    machine.board.bfe.write_override(opaque.ADDRESS, 2, CONTROL)
    machine.board.bfe.write_override(0x80500408, 2, MISC)
    machine.cpu.set_reg(0, 0x80500400)
    machine.cpu.set_reg(4, 0x459EC)
    machine.cpu.branch(opaque.READ_PC | 1)
    def stop(cpu, address, width, user):
        machine.pending = ('stop', 'native_bfe_fragment_complete')
        cpu.emu_stop()
    stop_hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080EB3CC, end=0x080EB3CC)
    assert machine.run(1, quantum=20) == 'native_bfe_fragment_complete'
    machine.uc.hook_del(stop_hook)
    return machine, events


def execute(machine, opcode, *, address, value=0, destination=0xDEADBEEF):
    machine.write(CODE, struct.pack('<I', opcode))
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    machine.cpu.branch(CODE)
    machine.cpu.set_reg(0, address)
    machine.cpu.set_reg(1, value if opcode in (0xE5C01000, 0xE1C010B0) else destination)
    return machine.run(1, quantum=1)


def test_native_save_executes_both_stores_and_cleans_shared_gate_without_learning_high3(saved_machine):
    machine, events = saved_machine
    guard = machine.opaque_bfe_backup
    assert not guard.sequence_pending and guard.unknown_byte_mask == 2
    assert guard.snapshot()['unknown_bit_mask'] == 0xE000
    assert guard.snapshot()['initial_stores_observed'] == 2
    assert machine.diagnostic_memory_read(opaque.SHADOW, 4) == struct.pack('<HH', CONTROL, MISC)
    assert machine.cpu.reg(0) == ADC and machine.cpu.reg(1) == 0xFFFFFF92
    assert machine.cpu.cpsr & 0xF0000000 == 0x80000000
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    assert len([event for _, event, _ in events if event == 'opaque_control_register_discarded']) == 1


@pytest.mark.parametrize('opcode,address', [(0xE5D01000, opaque.SHADOW + 1),
    (0xE1D010B0, opaque.SHADOW), (0xE5901000, opaque.SHADOW)])
def test_guest_byte_halfword_and_word_reads_stop_before_unknown_lanes_enter_register(saved_machine, opcode, address):
    machine, _ = saved_machine
    with pytest.raises(Trap, match='guest RAM read would consume unknown CALRCOUT'):
        execute(machine, opcode, address=address)
    assert machine.cpu.reg(1) == 0xDEADBEEF
    assert machine.opaque_bfe_backup.unknown_byte_mask == 2


def test_multiple_register_load_cannot_bypass_widened_unknown_shadow_read_hook(saved_machine):
    machine, _ = saved_machine
    address = opaque.SHADOW - 60
    machine.write(address, bytes(range(64)))
    with pytest.raises(Trap, match='guest RAM read would consume unknown CALRCOUT'):
        execute(machine, 0xE890FFFF, address=address)  # Independent LDMIA r0,{r0-r15}.
    assert machine.cpu.reg(0) == address
    assert machine.opaque_bfe_backup.unknown_byte_mask == 2


def test_known_lowbyte_read_and_named_diagnostic_inspection_do_not_release_unknown_lanes(saved_machine):
    machine, _ = saved_machine
    assert machine.read(opaque.SHADOW, 1) == bytes([CONTROL & 0xFF])
    assert execute(machine, 0xE5D01000, address=opaque.SHADOW) == 'budget_exhausted'
    assert machine.cpu.reg(1) == CONTROL & 0xFF
    for address, size in ((opaque.SHADOW + 1, 1), (opaque.SHADOW, 2), (opaque.SHADOW - 1, 4)):
        with pytest.raises(Trap, match='functional device/model read would consume'):
            machine.read(address, size)
    assert machine.diagnostic_memory_read(opaque.SHADOW, 2) == struct.pack('<H', CONTROL)
    assert machine.opaque_bfe_backup.unknown_byte_mask == 2


def test_only_guest_highbyte_overwrite_releases_unknown_lanes(saved_machine):
    machine, _ = saved_machine
    assert execute(machine, 0xE5C01000, address=opaque.SHADOW, value=0xAA) == 'budget_exhausted'
    assert machine.opaque_bfe_backup.unknown_byte_mask == 2
    assert machine.opaque_bfe_backup.known_overwrite_bytes == 0
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        machine.read(opaque.SHADOW, 2)
    assert execute(machine, 0xE5C01000, address=opaque.SHADOW + 1, value=0xBB) == 'budget_exhausted'
    assert machine.opaque_bfe_backup.unknown_byte_mask == 0
    assert machine.opaque_bfe_backup.known_overwrite_bytes == 1
    assert machine.read(opaque.SHADOW, 2) == b'\xAA\xBB'


def test_full_native_halfword_overwrite_releases_uncertainty(saved_machine):
    machine, _ = saved_machine
    assert execute(machine, 0xE1C010B0, address=opaque.SHADOW, value=0xABCD) == 'budget_exhausted'
    assert machine.opaque_bfe_backup.unknown_byte_mask == 0
    assert machine.read(opaque.SHADOW, 2) == b'\xCD\xAB'


def test_host_diagnostic_mutation_does_not_establish_guest_knownness(saved_machine):
    machine, _ = saved_machine
    machine.write(opaque.SHADOW + 1, b'\xAB')
    assert machine.diagnostic_memory_read(opaque.SHADOW + 1, 1) == b'\xAB'
    assert machine.opaque_bfe_backup.unknown_byte_mask == 2
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        machine.read(opaque.SHADOW, 2)


def test_instruction_fetch_cannot_execute_unknown_saved_lanes(saved_machine):
    machine, _ = saved_machine
    # A diagnostic mutation supplies a decodable Thumb instruction only for
    # this fetch test; it deliberately does not make unknown lanes known.
    machine.write(opaque.SHADOW, b'\x00\x20')
    machine.cpu.set_reg(0, 0xDEADBEEF)
    machine.cpu.branch(opaque.SHADOW | 1)
    with pytest.raises(Trap, match='instruction fetch would consume unknown CALRCOUT'):
        machine.run(1, quantum=1)
    assert machine.cpu.reg(0) == 0xDEADBEEF
    assert machine.opaque_bfe_backup.unknown_byte_mask == 2


def test_fourbyte_thumb_fetch_starting_before_shadow_cannot_consume_unknown_second_halfword(saved_machine):
    machine, _ = saved_machine
    machine.write(opaque.SHADOW - 2, struct.pack('<2H', 0xF000, 0xF800))
    machine.cpu.set_reg(14, 0x12345679)
    machine.cpu.branch((opaque.SHADOW - 2) | 1)
    with pytest.raises(Trap, match='instruction fetch would consume unknown CALRCOUT'):
        machine.run(1, quantum=1)
    assert machine.cpu.reg(14) == 0x12345679
    assert machine.opaque_bfe_backup.unknown_byte_mask == 2
