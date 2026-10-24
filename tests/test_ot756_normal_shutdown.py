"""Original normal-caller BL and complete power leaf, controlled prerequisites.

The preceding B39D7C cleanup is declared complete. No physical power-key,
whole cleanup, storage flush, warm shutdown, or reset-to-Home is claimed.
"""
from copy import deepcopy

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.power import BASE, ENTRY_LR, NORMAL_ENTRY_LR, PREPARE_PC
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_flash_execute import until


CALL, ENTRY_SP = 0x03B39E2E, 0x2A80


def enter(m):
    # Declared post-cleanup state: original B39D80 already acquired one gate.
    # The actual B42794 LDRH acquires another; B427A4 releases only its own.
    m.board.configuration[BASE] = 0x14
    m.board.interrupts.depth = 1
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    m.cpu.set_reg(13, ENTRY_SP)
    m.cpu.set_reg(7, 0x12345678)
    m.cpu.branch(CALL | 1)
    until(m, PREPARE_PC, budget=200, quantum=64)
    assert m.cpu.reg(13) == ENTRY_SP - 16
    assert m.cpu.reg(14) == m.u32(ENTRY_SP - 4) == NORMAL_ENTRY_LR
    assert m.board.interrupts.depth == 2


def finish(m):
    assert m.run(200, quantum=64) == 'POWER_OFF'
    assert m.cpu.reg(15) == 0x03B427B0 and m.board.power.phase == 'off'
    assert m.cpu.reg(13) == ENTRY_SP - 16
    assert m.u32(ENTRY_SP - 4) == NORMAL_ENTRY_LR
    assert m.board.interrupts.depth == 1
    assert m.board.power.prepared_ticks == m.board.power.started_ticks + 2
    assert m.board.power.ready_observed and m.board.power.pending is None
    m.board.power.validate_state()


def protected(m):
    return (architectural_state(m), m.read(ENTRY_SP - 128, 160),
            deepcopy(m.board.power.summary()), deepcopy(m.board.configuration),
            m.flash.snapshot(), m.board.interrupts.depth, m.board.interrupts.causes,
            m.board.timers.elapsed_ticks, m.board.timers.epochs, m.device_transaction)


@pytest.mark.parametrize('read_only', (False, True))
def test_original_normal_call_and_full_power_sequence_keep_nor_storage(controlled_library, read_only):
    m = controlled_library
    m.flash.read_only = read_only
    enter(m)
    flash = deepcopy(m.flash.snapshot())
    elapsed = m.board.timers.elapsed_ticks
    file_before = m.flash.path.read_bytes() if m.flash.path.exists() else None
    finish(m)
    flash['elapsed_ticks'] += m.board.timers.elapsed_ticks - elapsed
    assert m.flash.snapshot() == flash and m.flash.read_only is read_only
    assert (m.flash.path.read_bytes() if m.flash.path.exists() else None) == file_before
    before = protected(m)
    assert m.run(3) == 'POWER_OFF' and protected(m) == before


@pytest.mark.parametrize('boundary', ('after-prepare', 'before-off', 'off'))
def test_actual_normal_power_boundaries_resave_and_continue_replacement(controlled_library, tmp_path, boundary):
    m = controlled_library
    enter(m)
    if boundary == 'after-prepare':
        until(m, PREPARE_PC + 2, budget=200, quantum=64)
        assert m.board.power.phase == 'preparing'
    elif boundary == 'before-off':
        until(m, 0x03B427AC, budget=200, quantum=64)
        assert m.board.power.phase == 'prepared' and m.board.power.ready_observed
    else:
        finish(m)
    path = tmp_path / ('normal-' + boundary + '.ppst')
    before = protected(m)
    save_state(m, path)
    clone = load_state(m, path)
    assert clone is not m and protected(clone) == before == protected(m)
    assert clone.board.power.machine is clone and clone.flash.read_only is m.flash.read_only
    assert set(clone.board.power.owner) == {'sp', 'entry_gate_depth'}
    resaved = tmp_path / ('resaved-' + boundary + '.ppst')
    save_state(clone, resaved)
    resumed = load_state(clone, resaved)
    assert protected(resumed) == protected(clone) == before
    finish(resumed)
    assert protected(m) == before


@pytest.mark.parametrize('change', ('entry-lr', 'saved-lr', 'mixed-callers',
                                  'call-code', 'caller-code', 'flags-literal', 'reason-literal'))
def test_normal_caller_provenance_refusals_are_atomic(controlled_library, change):
    m = controlled_library
    enter(m)
    if change == 'entry-lr':
        m.cpu.set_reg(14, NORMAL_ENTRY_LR + 2)
    elif change == 'saved-lr':
        m.w32(ENTRY_SP - 4, NORMAL_ENTRY_LR + 2)
    elif change == 'mixed-callers':
        m.cpu.set_reg(14, ENTRY_LR)
    else:
        address = {'call-code': CALL, 'caller-code': 0x03B39D7C,
                   'flags-literal': 0x03B39EA0, 'reason-literal': 0x03B39EAC}[change]
        m.memory.write_code(address, bytes(2))
    before = protected(m)
    with pytest.raises(Trap):
        m.board.power.write(BASE, 2, 0x10)
    assert protected(m) == before


@pytest.mark.parametrize('change', ('saved-lr', 'normal-code'))
def test_active_normal_power_state_rejects_changed_provenance(controlled_library, change):
    m = controlled_library
    enter(m)
    until(m, PREPARE_PC + 2, budget=200, quantum=64)
    if change == 'saved-lr':
        m.w32(ENTRY_SP - 4, NORMAL_ENTRY_LR + 2)
    else:
        m.memory.write_code(CALL, bytes(2))
    before = protected(m)
    with pytest.raises(ValueError, match='cold power'):
        m.board.power.validate_state()
    assert protected(m) == before
