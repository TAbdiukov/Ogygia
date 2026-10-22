"""Controlled terminal command100; no SIM, reset completion or GUI claim.

Genuine Aux/config/reset and the original CLOCK8 clear precede this fragment.
Probe039's outer frame is explicit setup. Original B44B90 PUSH/BL and BB9532
PUSH/gate/store/delay/release/POP run; stop at B44B96 before the outer POP.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_clock_clear import enter as enter_clock, stop as stop_clock, POST as CLOCK_POST
from test_ot756_card_channel_pulse import architecture, fields
from test_ot756_flash_execute import until


BASE, WRITE, POST, RETURN = 0x06000800, 0x03BB953E, 0x03BB9540, 0x03B44B96
STACK, SIZE = 0x0314BC28, 0x640
S = STACK + SIZE - 0xE8
OUTER_LR = 0x03B42B83
FRAME = {0x24: 0x03B4335B, 0x44: 0x03B7C835, 0x4C: 0x1B251,
         0x64: 0x1B37B, 0x7C: 0x03B5D6B5, 0x84: 0x03B3D7E3}


def stop(machine, pc):
    until(machine, pc, budget=20, quantum=1000)


def enter(machine):
    enter_clock(machine); stop_clock(machine, CLOCK_POST)
    assert machine.board.aux_serial_config.step == 29
    assert machine.board.card_channel_config.configuration[0x06000008] == 0
    assert machine.board.interrupts.depth == 0
    # Separate controlled fragment entry; no claim that a native manager jump
    # connects the prior CLOCK8 snippet to this captured outer frame.
    machine.write(S, b'\xA5' * 0x88)
    for offset, value in FRAME.items(): machine.w32(S + offset, value)
    for register, value in ((4, 0), (7, 0xBAD00007), (10, STACK), (13, S + 0x10), (14, OUTER_LR)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x03B44B91)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    return machine


def protected(machine):
    return (architecture(machine), machine.read(STACK, SIZE),
            fields(machine.board.card_channel_config), fields(machine.board.aux_serial_config),
            fields(machine.board.power), deepcopy(machine.board.configuration),
            deepcopy(machine.board.interrupts.snapshot()), machine.board.timers.elapsed_ticks,
            machine.board.timers.epochs, machine.board.timers.counter,
            machine.device_transaction, deepcopy(machine.pending))


def test_original_terminal_gate_store_delay_release_and_leaf_return_preserve_other_owners(controlled_library):
    machine = enter(controlled_library)
    aux = fields(machine.board.aux_serial_config); bank = fields(machine.board.card_channel_config)
    board = deepcopy(machine.board.configuration); irq = deepcopy(machine.board.interrupts.snapshot())
    power = fields(machine.board.power); ticks, epoch = machine.board.timers.elapsed_ticks, machine.board.timers.epochs
    stop(machine, WRITE)
    assert (machine.cpu.reg(0), machine.cpu.reg(1), machine.cpu.reg(4)) == (0x100, BASE, 0x060028C0)
    assert tuple(machine.u32(S + offset) for offset in (0, 4, 0xC)) == (0, 0x03B44B97, OUTER_LR)
    assert machine.board.interrupts.depth == 1
    stop(machine, RETURN)
    assert (machine.cpu.reg(13), machine.cpu.reg(4), machine.board.interrupts.depth) == (S + 8, 0, 0)
    # The native delay clobbers LR; POP pc restores the saved return, not LR.
    assert machine.cpu.reg(14) == 0x03BB9C01
    assert fields(machine.board.aux_serial_config) == aux and fields(machine.board.card_channel_config) == bank
    assert machine.board.configuration == board and machine.board.interrupts.snapshot() == irq
    after = fields(machine.board.power)
    assert after.pop('elapsed_ticks') > power.pop('elapsed_ticks')
    assert after.pop('epochs') > power.pop('epochs') and after == power
    assert machine.board.timers.elapsed_ticks > ticks and machine.board.timers.epochs > epoch


@pytest.mark.parametrize('boundary', (WRITE, POST))
def test_actual_pre_post_terminal_store_archives_continue_native_returned_replacement(
        controlled_library, tmp_path, boundary):
    machine = enter(controlled_library); stop(machine, boundary)
    assert machine.cpu.reg(13) == S and machine.board.interrupts.depth == 1
    before = protected(machine); path = tmp_path / f'CONTROLLED-terminal-pulse-{boundary:x}.ppst'
    save_state(machine, path); restored = load_state(machine, path)
    assert restored is not machine and protected(restored) == before
    bank = fields(restored.board.card_channel_config); aux = fields(restored.board.aux_serial_config)
    stop(restored, RETURN)
    assert (restored.cpu.reg(13), restored.cpu.reg(4), restored.board.interrupts.depth) == (S + 8, 0, 0)
    assert restored.cpu.reg(14) == 0x03BB9C01
    assert fields(restored.board.card_channel_config) == bank and fields(restored.board.aux_serial_config) == aux
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('caller', 'gate'))
def test_terminal_power_off_ignores_obsolete_caller_and_gate_catalog(controlled_library, changed):
    machine = enter(controlled_library); stop(machine, WRITE)
    if changed == 'caller': machine.cpu.set_reg(14, 0x03B44B99)
    else: machine.board.interrupts.depth = 0
    before = protected(machine)
    machine.board.write(BASE,2,0x100)
    assert protected(machine)==before
    t=machine.board.card_channel_transport
    assert not t.powered and t.pending is None and t.event is None
