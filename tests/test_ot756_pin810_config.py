"""Controlled task1008 RMW; synthetic ancestry is not native boot.

The original B4774E BL and B46582 PUSH/LDRH/mask/set/STRH execute. Fixtures
stop at B46592 before the separate resource lookup/callee. No SIM role claimed.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import pin810_config as config
from phoneemu.errors import Trap
from phoneemu.savestates import export_context, save_state, load_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_flash_execute import until


ADDRESS, READ, WRITE, POST = 0x06000810, 0x03B46586, 0x03B46590, 0x03B46592
STACK, SIZE, ENTRY, SP, TCB = 0x0314C524, 0x3E8, 0x03B476DD, 0x0314C8B4, 0x1EFC


def architecture(machine): return export_context(machine.cpu.save(), machine.cpu)


def protected(machine):
    return (architecture(machine), deepcopy(machine.board.configuration),
            machine.read(SP, 0x50), machine.read(TCB, 0x40),
            machine.board.interrupts.snapshot(), machine.flash.snapshot(),
            machine.board.timers.elapsed_ticks, machine.board.timers.epochs,
            machine.device_transaction)


def seed(machine):
    """Explicit initialized native task1008 profile, with only sparse lineage."""
    for address, value in ((0x660, 0x1A3C), (0x664, 50), (0x668, 0x40), (0x2D30, TCB)):
        machine.w32(address, value)
    machine.write(0x2D35, b'\0'); machine.write(TCB, bytes(0x40))
    machine.w32(TCB+0x18, STACK); machine.w32(TCB+0x1C, SIZE)
    machine.write(STACK, bytes(SIZE)); machine.w32(STACK, ENTRY)
    machine.write(SP, b'\xA5'*0x50); machine.w32(SP+0x4C, 0x03B80EF3)
    machine.board.configuration.pop(ADDRESS, None)
    machine.board.interrupts.depth = 0
    for register, value in ((0, 0xDEADBEEF), (1, 0x80000000), (2, 0x11223344),
            (3, 0x87654321), (4, 0xCAFEBABE), (7, 0x1A2B3C4D),
            (10, STACK), (13, SP+8), (14, 0x50001)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x03B4774F)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    return machine


def before_read(machine):
    seed(machine); until(machine, READ, budget=5, quantum=1000)
    assert machine.u32(SP) == 0x1A2B3C4D  # Original PUSH, not zero padding.
    assert machine.u32(SP+4) == 0x03B47753
    return machine


def test_original_cold0_bit_set_store_and_idempotent_readback(controlled_library):
    machine = before_read(controlled_library)
    before = protected(machine)
    assert machine.board.read(ADDRESS, 2) == 0
    assert protected(machine) == before and ADDRESS not in machine.board.configuration
    until(machine, POST, budget=5, quantum=1000)
    assert machine.board.configuration[ADDRESS] == 1
    assert (machine.cpu.reg(1), machine.cpu.reg(2), machine.cpu.reg(13)) == (1, 0xFFFFFFFE, SP)
    # Re-enter a separate controlled original BL; this preserves the accepted
    # backing, proving the same native bit-set is idempotent rather than a poll.
    machine.cpu.set_reg(13, SP+8); machine.cpu.branch(0x03B4774F)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    until(machine, READ, budget=5, quantum=1000)
    before = protected(machine)
    assert machine.board.read(ADDRESS, 2) == 1 and protected(machine) == before
    until(machine, POST, budget=5, quantum=1000)
    assert machine.board.configuration[ADDRESS] == 1


@pytest.mark.parametrize('boundary', (READ, READ+2, POST))
def test_actual_native_archive_boundaries_reuse_existing_graph(controlled_library, tmp_path, boundary):
    machine = seed(controlled_library); until(machine, boundary, budget=5, quantum=1000)
    before = architecture(machine), deepcopy(machine.board.configuration)
    path = tmp_path/'native0810.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert (architecture(restored), restored.board.configuration) == before
    if boundary != POST: until(restored, POST, budget=5, quantum=1000)
    assert restored.board.configuration[ADDRESS] == 1
    assert (architecture(machine), machine.board.configuration) == before
    # No new component field/class/pending protocol is needed for old archives.
    assert 'pin810' not in vars(restored.board)


@pytest.mark.parametrize('changed', ('caller', 'task-profile', 'gate'))
def test_unrelated_owners_reject_before_configuration_or_architecture_change(controlled_library, changed):
    machine = before_read(controlled_library)
    if changed == 'caller': machine.cpu.set_reg(14, 0x03B47757)
    elif changed == 'task-profile': machine.w32(TCB+0x18, STACK+4)
    else: machine.board.interrupts.depth = 1
    before = protected(machine)
    with pytest.raises(Trap): config.read(machine, ADDRESS, 2)
    assert protected(machine) == before


def test_only_the_original_halfword_width_is_defined(controlled_library):
    machine = before_read(controlled_library); before = protected(machine)
    with pytest.raises(Trap): config.read(machine, ADDRESS, 4)
    assert protected(machine) == before


def test_foreign_store_lease_cannot_modify_configuration(controlled_library):
    machine = before_read(controlled_library); until(machine, WRITE, budget=5, quantum=1000)
    lease = (machine.board.timers, ADDRESS, ADDRESS+2); machine.device_transaction = lease
    before = protected(machine)
    with pytest.raises(Trap): config.write(machine, ADDRESS, 2, 1)
    assert machine.device_transaction is lease and protected(machine) == before


def test_bool_backing_is_not_a_native_configuration_word(controlled_library, tmp_path):
    machine = before_read(controlled_library); machine.board.configuration[ADDRESS] = True
    before = protected(machine)
    with pytest.raises(Trap): config.read(machine, ADDRESS, 2)
    assert protected(machine) == before
    # Generic capture preserves invalid data; adoption must reject it before
    # replacing the live machine rather than coercing bool to the stored1.
    path = tmp_path/'invalid0810.ppst'; save_state(machine, path)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before
