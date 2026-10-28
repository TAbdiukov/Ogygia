"""Original shared widget instructions; controlled inputs are not a boot proof."""
from copy import deepcopy
from dataclasses import replace

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import image_widget as widget
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_flash_execute import until

CONTEXT, DESCRIPTOR, STACK, RETURN = 0x50000, 0x51000, 0x58030, 0x03B5511C


def enter(m, context=CONTEXT, *, descriptor=0, singleton=0x03160B78, mode=0x13):
    m.profile = replace(m.profile, rom_library_hle=True)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0xA0000020 | mode)
    for i in range(13):
        m.cpu.set_reg(i, 0x12340000+i)
    m.write(context, bytes(widget.WIDGET_SIZE))
    m.w32(context, descriptor)
    m.w32(widget.WIDGET_CONTEXT, context)
    m.w32(widget.IMAGE_SINGLETON, singleton)
    m.write(STACK-0x40, b'\xA5'*0x80)
    m.cpu.set_reg(13, STACK)
    m.cpu.set_reg(14, RETURN | 1)
    m.cpu.branch(widget.ENTRY | 1)


def at_guard(m):
    m.cpu.set_reg(4, m.u32(widget.WIDGET_CONTEXT))
    m.cpu.set_reg(0, m.u32(widget.IMAGE_SINGLETON))
    m.cpu.set_reg(13, STACK-24)
    m.uc.reg_write(UC_ARM_REG_CPSR, (m.cpu.cpsr & 0x0FFFFFFF) | 0x20000000)
    m.cpu.branch(widget.SITE | 1)


def protected(m):
    return (architectural_state(m), m.read(0, 0x1000), m.read(CONTEXT, 0x1100),
            m.read(STACK-0x40, 0x80), m.read(widget.IMAGE_SINGLETON, 4),
            deepcopy(m.board.interrupts.snapshot()), m.board.timers.elapsed_ticks,
            m.board.timers.epochs)


@pytest.mark.parametrize('context', (CONTEXT, 0x032C70CC, 0x032C7688))
@pytest.mark.parametrize('mode', (0x13, 0x12, 0x1F))
def test_original_null_image_helper_returns_without_vector_or_ownership_writes(
        controlled_library, context, mode):
    m = controlled_library
    enter(m, context, mode=mode)
    before = architectural_state(m)
    vectors = m.read(0, 0x1000)
    data = m.read(context, widget.WIDGET_SIZE)
    service = m.read(0x03160B78, 0x140), m.read(widget.IMAGE_SINGLETON, 4)
    until(m, RETURN, quantum=50)
    assert m.cpu.reg(0) == 0 and m.cpu.reg(13) == STACK
    assert m.cpu.cpsr & 0x3F == 0x20 | mode
    after = architectural_state(m)
    assert after['cp15'] == before['cp15']
    # The original BL may clobber current LR; every other bank stays exact.
    current_banks = {0x10, 0x1F} if mode in (0x10, 0x1F) else {mode}
    for bank in before['banks']:
        if int(bank) not in current_banks:
            assert after['banks'][bank] == before['banks'][bank]
    assert m.read(0, 0x1000) == vectors
    assert m.read(context, widget.WIDGET_SIZE) == data
    assert (m.read(0x03160B78, 0x140), m.read(widget.IMAGE_SINGLETON, 4)) == service
    assert m.cpu.reg(4) == 0x12340004 and m.cpu.reg(7) == 0x12340007


@pytest.mark.parametrize('descriptor', (DESCRIPTOR, 0x03160B78, 0xDEADBEEF))
def test_nonnull_descriptor_is_not_replaced_or_intercepted(controlled_library, descriptor):
    m = controlled_library
    enter(m, descriptor=descriptor); at_guard(m)
    before = protected(m)
    assert widget.prepare(m, widget.SITE, 2) is None
    assert protected(m) == before


def test_guard_only_changes_pc_and_preserves_all_guest_data_clocks_and_banks(controlled_library):
    m = controlled_library
    enter(m); at_guard(m)
    before = protected(m)
    ticket = widget.prepare(m, widget.SITE, 2)
    assert protected(m) == before
    widget.apply(m, ticket)
    after = protected(m)
    expected = deepcopy(before[0]); expected['pc'] = widget.RESUME
    assert after[0] == expected and after[1:] == before[1:]
    assert m.pending is None and m.device_transaction is None


def test_global_release_after_getter_does_not_disable_null_safety(controlled_library):
    m = controlled_library
    enter(m); at_guard(m)
    m.w32(widget.IMAGE_SINGLETON, 0)  # Declared already-completed native IRQ race.
    before = protected(m)
    widget.apply(m, widget.prepare(m, widget.SITE, 2))
    assert protected(m)[1:] == before[1:]
    assert m.cpu.reg(15) == widget.RESUME


def test_working_row_change_keeps_the_native_captured_context(controlled_library):
    m = controlled_library
    enter(m); at_guard(m)
    m.w32(widget.WIDGET_CONTEXT, CONTEXT+0x100)
    before = protected(m)
    widget.apply(m, widget.prepare(m, widget.SITE, 2))
    assert m.cpu.reg(4) == CONTEXT and m.cpu.reg(15) == widget.RESUME
    assert protected(m)[1:] == before[1:]


def test_native_flagged_widget_remainder_still_takes_its_original_branch(controlled_library):
    m = controlled_library
    enter(m)
    m.write(CONTEXT+8, b'\x01')
    m.write(CONTEXT+6, b'\x12\x00')
    vectors, singleton = m.read(0, 0x1000), m.read(widget.IMAGE_SINGLETON, 4)
    # Stop before the real timer-helper call, without inventing its UI state.
    until(m, 0x03E58922, quantum=50)
    assert m.cpu.reg(0) == 0x12 and m.cpu.reg(13) == STACK-24
    assert m.u32(CONTEXT) == 0 and m.read(CONTEXT+8, 1) == b'\x01'
    assert m.read(0, 0x1000) == vectors and m.read(widget.IMAGE_SINGLETON, 4) == singleton


@pytest.mark.parametrize('change', ('cpu', 'descriptor', 'captured_context', 'code'))
def test_completion_reproof_rejects_changed_inputs_before_any_effect(controlled_library, change):
    m = controlled_library
    enter(m); at_guard(m)
    ticket = widget.prepare(m, widget.SITE, 2)
    if change == 'cpu': m.cpu.set_reg(3, 123)
    elif change == 'descriptor': m.w32(CONTEXT, DESCRIPTOR)
    elif change == 'captured_context': m.cpu.set_reg(4, CONTEXT+4)
    else: m.memory.write_code(widget.SITE, b'\0\0')
    before = protected(m)
    with pytest.raises(Trap): widget.apply(m, ticket)
    assert protected(m) == before


@pytest.mark.parametrize('change', ('null_context', 'unaligned_context', 'code_context',
                                  'unmapped_context', 'bad_stack', 'code_stack', 'wrong_width'))
def test_unsafe_context_is_not_reinterpreted_as_an_absent_image(controlled_library, change):
    m = controlled_library
    enter(m); at_guard(m)
    if change == 'null_context':
        m.w32(widget.WIDGET_CONTEXT, 0); m.cpu.set_reg(4, 0)
    elif change == 'unaligned_context': m.cpu.set_reg(4, CONTEXT+1)
    elif change == 'code_context':
        m.w32(widget.WIDGET_CONTEXT, 0x3200); m.cpu.set_reg(4, 0x3200)
    elif change == 'unmapped_context': m.cpu.set_reg(4, 0x0600F804)
    elif change == 'bad_stack': m.cpu.set_reg(13, STACK-1)
    elif change == 'code_stack': m.cpu.set_reg(13, 0x3200)
    before = protected(m)
    with pytest.raises(Trap): widget.prepare(m, widget.SITE, 4 if change == 'wrong_width' else 2)
    assert protected(m) == before


def test_hle_opt_out_and_other_sites_keep_original_execution(controlled_library):
    m = controlled_library
    enter(m); at_guard(m)
    before = protected(m)
    assert widget.prepare(m, widget.SITE+2, 2) is None
    m.profile = replace(m.profile, rom_library_hle=False)
    assert widget.prepare(m, widget.SITE, 2) is None
    assert protected(m) == before
