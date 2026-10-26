"""Original native delay loops, with controlled call arguments, not boot evidence."""
from contextlib import contextmanager
from dataclasses import replace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import free_counter_delay as delay
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401
from test_ot756_frame_poll_yield import guest_state


def entered(m, kind='normal', phase=0):
    m.profile = replace(m.profile, virtual_epoch_policy='instruction-budget')
    start, duration = (100, 20) if kind == 'normal' else (65530, 20)
    m._advance_epoch(start, None)
    m.cpu.set_reg(0, duration)
    m.cpu.set_reg(13, 0x500F0)
    m.cpu.set_reg(14, 0x50001)
    m.cpu.branch(delay.ENTRY | 1)
    if kind == 'wrap-low':
        # Original argument and initial counter capture execute first. Only
        # ordinary positive epochs then take the free counter through wrap.
        m.cpu.run(13)
        m._advance_epoch(10, None)
        cycle = delay.WRAP_LOW
        m.cpu.run(len(cycle) * 2 + phase)
    else:
        cycle = delay.NORMAL if kind == 'normal' else delay.WRAP_HIGH
        m.cpu.run(13 + len(cycle) * 2 + phase)
    assert m.cpu.reg(15) == cycle[phase]
    return m, cycle


@contextmanager
def witness(m, cycle, *, remaining=None):
    length = len(cycle)
    remaining = length * 2 if remaining is None else remaining
    m._frame_poll_run = (length + remaining, m.instruction_entries - length)
    try:
        yield
    finally:
        m._frame_poll_run = None


@pytest.mark.parametrize('kind,phase', [(kind, phase) for kind, length in
    (('normal', 8), ('wrap-low', 6), ('wrap-high', 8)) for phase in range(length)])
def test_all_actual_native_phases_are_readonly_fixed_points(controlled_library, kind, phase):
    m, cycle = entered(controlled_library, kind, phase)
    before = guest_state(m), m.instruction_entries, m.last_instruction
    with witness(m, cycle):
        assert delay.poll_yield_boundary(m, m.cpu.reg(15), 2)
    assert (guest_state(m), m.instruction_entries, m.last_instruction) == before


@pytest.mark.parametrize('kind,phase,q', [('normal', 5, 16000), ('wrap-high', 3, 16000),
    ('wrap-low', 4, 15996), ('normal', 0, 17), ('wrap-low', 0, 19)])
def test_native_budget_and_save_resume_preserve_all_guest_state(controlled_library, tmp_path, monkeypatch, kind, phase, q):
    m, _ = entered(controlled_library, kind, phase)
    path = tmp_path / 'busy-delay.ppst'
    save_state(m, path)
    a, b = load_state(m, path), load_state(m, path)
    assert guest_state(a) == guest_state(b) == guest_state(m)
    with monkeypatch.context() as patch:
        patch.setattr(delay, 'poll_yield_boundary', lambda *args: False)
        assert a.run(1, quantum=q, device_ticks=1) == 'budget_exhausted'
    assert b.run(1, quantum=q, device_ticks=1) == 'budget_exhausted'
    assert guest_state(a) == guest_state(b)
    assert a.instruction_entries > b.instruction_entries
    saved = tmp_path / 'yielded.ppst'
    save_state(b, saved)
    c = load_state(b, saved)
    assert guest_state(a) == guest_state(b) == guest_state(c)
    assert b._frame_poll_run is c._frame_poll_run is None


@pytest.mark.parametrize('change', ['counter', 'r0', 'r1', 'r2', 'r3', 'r4', 'flags',
    'predecessor', 'history', 'width', 'legacy', 'irq', 'fiq', 'gate', 'lease',
    'pending', 'timer-read', 'board-read', 'device-read', 'external-fence', 'sim-fence', 'unretired'])
def test_nonfixed_context_and_instruction_fences_keep_native_execution(controlled_library, change):
    m, cycle = entered(controlled_library)
    width = 2
    if change == 'counter':
        m._advance_epoch(1, None)
    elif change == 'r3': m.cpu.set_reg(3, m.cpu.reg(0) - 1)
    elif change.startswith('r') and change[1:].isdigit():
        index = int(change[1:]); m.cpu.set_reg(index, m.cpu.reg(index) + 1)
    elif change == 'flags': m.uc.reg_write(UC_ARM_REG_CPSR, m.cpu.cpsr ^ 0x40000000)
    elif change == 'predecessor': m.last_instruction = (delay.NORMAL[0], 2)
    elif change == 'history': m.recent_instructions[-2]['address'] += 2
    elif change == 'width': width = 4
    elif change == 'legacy': m.profile = replace(m.profile, virtual_epoch_policy='legacy-yields')
    elif change == 'irq': m.board.interrupts.causes |= 1 << 7; m.board.interrupts.mask &= ~(1 << 7)
    elif change == 'fiq': m.board.interrupts.fiq_selection = 1
    elif change == 'gate': m.board.interrupts.depth = 1
    elif change == 'lease': m.device_transaction = (m.board, 0x0600D000, 0x0600D002)
    elif change == 'pending': m.pending = ('stop', 'controlled')
    elif change == 'timer-read': m.board.timers.read = lambda *args: 100
    elif change == 'board-read': m.board.read = lambda *args: 100
    elif change == 'device-read': m.device_read = lambda *args: 100
    elif change == 'external-fence':
        m.profile = replace(m.profile, virtual_external_port=True)
        from ot756.external_link import ExternalLink
        m.board.external_link = ExternalLink(m)
        m.board.external_link.pending.append({'controlled': True})
    elif change == 'sim-fence': m.board.card_channel_transport.pending = {'controlled': True}
    before = m.cpu.snapshot(), m.instruction_entries, m.board.timers.counter
    with witness(m, cycle):
        if change == 'unretired': m._frame_poll_run = (16, m.instruction_entries)
        assert not delay.poll_yield_boundary(m, m.cpu.reg(15), width)
    assert (m.cpu.snapshot(), m.instruction_entries, m.board.timers.counter) == before


@pytest.mark.parametrize('change', ['code', 'literal'])
def test_actual_code_and_literal_are_reproved(controlled_library, change):
    m, cycle = entered(controlled_library)
    m.memory.write_code(delay.ENTRY if change == 'code' else delay.LITERAL, b'\0\0')
    with witness(m, cycle), pytest.raises(Trap, match='original code identity'):
        delay.poll_yield_boundary(m, m.cpu.reg(15), 2)


@pytest.mark.parametrize('remaining', [0, 1, 7, 9, 15])
def test_noncycle_remainder_is_not_omitted(controlled_library, remaining):
    m, cycle = entered(controlled_library)
    with witness(m, cycle, remaining=remaining):
        assert not delay.poll_yield_boundary(m, m.cpu.reg(15), 2)


def test_direct_cpu_run_and_zero_argument_keep_original_return(controlled_library):
    m, cycle = entered(controlled_library)
    before = m.board.timers.counter, m.board.timers.epochs, m.instruction_entries
    m.cpu.run(160)
    assert m.board.timers.counter == before[0] and m.board.timers.epochs == before[1]
    assert m.instruction_entries == before[2] + 160 and m.cpu.reg(15) == cycle[0]
    m.cpu.set_reg(0, 0); m.cpu.set_reg(13, 0x500F0); m.cpu.set_reg(14, 0x50001)
    m.cpu.branch(delay.ENTRY | 1); m.cpu.run(5)
    assert m.cpu.reg(15) == 0x50000 and m.cpu.reg(0) == 0 and m.cpu.reg(13) == 0x500F0


@pytest.mark.parametrize('kind', ['normal', 'wrap-low', 'wrap-high'])
def test_counter_crossing_deadline_runs_original_exit_and_pop(controlled_library, kind):
    m, _ = entered(controlled_library, kind)
    target = m.cpu.reg(3) + 1
    ticks = (target - m.board.timers.counter) & 0xFFFF
    m._advance_epoch(ticks, None)
    seen = []
    def returned(uc, pc, width, data):
        seen.append(pc); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, returned, begin=0x50000, end=0x50000)
    try:
        m.cpu.run(32)
    finally:
        m.uc.hook_del(hook)
    assert seen == [0x50000] and m.cpu.reg(0) == 0 and m.cpu.reg(13) == 0x500F0


def test_irq_arbitration_precedes_counter_poll_hook(controlled_library, monkeypatch):
    m, cycle = entered(controlled_library)
    m.board.interrupts.causes |= 1 << 7
    m.board.interrupts.mask &= ~(1 << 7)
    def forbidden(*args):
        raise AssertionError('counter poll ran before pending IRQ arbitration')
    monkeypatch.setattr(delay, 'poll_yield_boundary', forbidden)
    with witness(m, cycle):
        m._instruction(m.uc, m.cpu.reg(15), 2, None)
    assert m.pending == ('irq', None)
