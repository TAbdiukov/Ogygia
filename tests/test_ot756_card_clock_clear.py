"""Controlled native CLOCK8 RMW; no physical frequency or timer-disable claim.

Genuine Aux29/config/reset establish the prior stored bank. Probe038's live
ancestry is an explicit fragment-entry prerequisite; original B42AE8 constructs
the address, reads, shifts17 left/right and stores. Stop before the native POP.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_card_channel_config import enter as enter_config, stop as stop_config, RETURN as CONFIG_RETURN
from test_ot756_card_channel_pulse import architecture, fields
from test_ot756_flash_execute import until


CLOCK8, READ, WRITE, POST = 0x06000008, 0x03B42AEC, 0x03B42AF2, 0x03B42AF4
STACK, SIZE = 0x0314BC28, 0x640
S, LR = STACK + SIZE - 0xE8, 0x03B42B79
FRAME = {0xC: LR, 0x24: 0x03B4335B, 0x44: 0x03B7C835, 0x4C: 0x1B251,
         0x64: 0x1B37B, 0x7C: 0x03B5D6B5, 0x84: 0x03B3D7E3}


def stop(machine, pc):
    until(machine, pc, budget=20, quantum=1000)


def enter(machine):
    enter_config(machine); stop_config(machine, CONFIG_RETURN)
    assert machine.board.card_channel_config.configuration[CLOCK8] == 0x8000
    assert machine.board.aux_serial_config.step == 29 and machine.board.interrupts.depth == 0
    machine.write(S, b'\xA5' * 0x88)
    for offset, value in FRAME.items(): machine.w32(S + offset, value)
    # Captured task/frame prerequisites; the leaf's address and RMW are native.
    for register, value in ((0, 0xBAD00000), (1, 0xBAD00001), (10, STACK), (13, S), (14, LR)):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(0x03B42AE9)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    return machine


def protected(machine):
    return (architecture(machine), machine.read(STACK, SIZE),
            fields(machine.board.card_channel_config), fields(machine.board.aux_serial_config),
            fields(machine.board.power), deepcopy(machine.board.configuration),
            deepcopy(machine.board.interrupts.snapshot()), machine.board.timers.elapsed_ticks,
            machine.board.timers.epochs, machine.board.timers.counter,
            machine.device_transaction, deepcopy(machine.pending))


def test_original_shift_mask_clears_only_stored_bit15_and_preserves_other_owners(controlled_library):
    machine = enter(controlled_library)
    # Explicit extra stored input exercises retained bits; the native reset
    # fixture itself established8000. This is not a measured hardware value.
    machine.board.card_channel_config.configuration[CLOCK8] = 0xD5A5
    bank = fields(machine.board.card_channel_config)
    aux = fields(machine.board.aux_serial_config); board = deepcopy(machine.board.configuration)
    irq = deepcopy(machine.board.interrupts.snapshot()); power = fields(machine.board.power)
    ticks, epoch = machine.board.timers.elapsed_ticks, machine.board.timers.epochs
    stop(machine, READ)
    assert machine.cpu.reg(0) == 0x06000000
    stop(machine, 0x03B42AEE)
    assert machine.cpu.reg(1) == 0xD5A5
    stop(machine, WRITE)
    assert machine.cpu.reg(1) == 0x55A5
    stop(machine, POST)
    bank['configuration'][CLOCK8] = 0x55A5
    assert fields(machine.board.card_channel_config) == bank
    assert fields(machine.board.aux_serial_config) == aux and machine.board.configuration == board
    assert machine.board.interrupts.snapshot() == irq and machine.board.interrupts.depth == 0
    after = fields(machine.board.power)
    assert after.pop('elapsed_ticks') > power.pop('elapsed_ticks')
    assert after.pop('epochs') > power.pop('epochs') and after == power
    assert machine.board.timers.elapsed_ticks > ticks and machine.board.timers.epochs > epoch
    assert (machine.cpu.reg(15), machine.cpu.reg(13), machine.cpu.reg(14)) == (POST, S, LR)


@pytest.mark.parametrize('boundary', (READ, 0x03B42AEE, WRITE, POST))
def test_native_pre_post_read_store_archives_preserve_or_finish_original_rmw(
        controlled_library, tmp_path, boundary):
    machine = enter(controlled_library); stop(machine, boundary)
    if boundary == 0x03B42AEE: assert machine.cpu.reg(1) == 0x8000
    if boundary in (WRITE, POST): assert machine.cpu.reg(1) == 0
    assert machine.board.card_channel_config.configuration[CLOCK8] == (0 if boundary == POST else 0x8000)
    before = protected(machine); path = tmp_path / f'CONTROLLED-clock-clear-{boundary:x}.ppst'
    save_state(machine, path); restored = load_state(machine, path)
    assert restored is not machine and protected(restored) == before
    aux = fields(restored.board.aux_serial_config)
    if boundary != POST:
        stop(restored, POST)  # Continue the real saved PC with no CPU/register repair.
    assert restored.board.card_channel_config.configuration[CLOCK8] == 0
    assert fields(restored.board.aux_serial_config) == aux
    assert (restored.cpu.reg(15), restored.cpu.reg(13), restored.cpu.reg(14)) == (POST, S, LR)
    assert protected(machine) == before


@pytest.mark.parametrize('changed', ('caller', 'source'))
def test_clock_storage_uses_actual_bus_value_without_caller_or_register_catalog(controlled_library, changed):
    machine = enter(controlled_library)
    stop(machine, READ if changed == 'caller' else WRITE)
    if changed == 'caller': machine.cpu.set_reg(14, LR + 2)
    else: machine.cpu.set_reg(1, 1)  # The bus value is independent of this upstream register fixture.
    before = protected(machine)
    if changed == 'caller':assert machine.board.read(CLOCK8,2)==0x8000
    else:machine.board.write(CLOCK8,2,0)
    after=protected(machine)
    assert after[:2]+after[3:]==before[:2]+before[3:]
    assert machine.board.card_channel_config.configuration[CLOCK8]==(0x8000 if changed=='caller' else 0)
