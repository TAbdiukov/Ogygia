"""Opt-in work epochs: original import/IRQ/poll paths in controlled fixtures."""
from dataclasses import replace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.profile import OT756Profile, load_runtime_profile
from ot756.machine import MAX_ZERO_WORK_YIELDS
from ot756 import state
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library, architectural_state  # noqa:F401
from test_ot756_rom_memory_general import abi, RETURN
from test_ot756_frame_clock import seed
from test_ot756_frame_poll_yield import fixed_point
from test_ot756_flash_execute import enter as enter_flash, TARGET, raw_pages
from test_ot756_run_clock import clocks


def select(m, grid='legacy1024'):
    m.profile = replace(m.profile, virtual_epoch_policy='instruction-budget',
                        virtual_frame_timebase=grid, counter_ticks_per_opportunity=32)
    return m


@pytest.mark.parametrize('invalid', (None, True, 0, 1.0, '', 'instructions'))
def test_unknown_epoch_policy_fails_before_construction(invalid):
    with pytest.raises(ValueError, match='epoch policy'):
        OT756Profile(virtual_epoch_policy=invalid)


def test_default_keeps_legacy_profile_identity_and_explicit_selection_is_saved():
    old = OT756Profile()
    assert old.virtual_epoch_policy == 'legacy-yields'
    assert load_runtime_profile().virtual_epoch_policy == 'instruction-budget'
    assert 'virtual_epoch_policy' not in old.snapshot()
    candidate = replace(old, virtual_epoch_policy='instruction-budget')
    assert candidate.snapshot() == dict(old.snapshot(), virtual_epoch_policy='instruction-budget')


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
@pytest.mark.parametrize('quantum', (1, 17, 1000))
def test_original_import_and_native_successor_share_one_work_epoch(controlled_library, grid, quantum):
    m = select(controlled_library, grid)
    abi(m, count=5, source=0x7F)
    # An explicitly synthetic caller returns from the unchanged original import
    # to a mapped Thumb NOP/self-branch. No task/boot claim is made.
    m.memory.write_code(RETURN, bytes.fromhex('c046fee7'))
    before = m.instruction_entries
    assert m.run(1, quantum=quantum) == 'budget_exhausted'
    assert m.pending is None and m.rom_library.calls == 1
    assert m.read(0x50000, 5) == b'\x7f'*5
    assert m.instruction_entries-before == quantum
    assert m.cpu.reg(15) == RETURN+2
    assert clocks(m) == (32,)*7
    assert m.quanta == m.board.timers.epochs == 1


def test_legacy_import_still_ends_its_own_epoch(controlled_library):
    m = controlled_library
    m.profile = replace(m.profile, counter_ticks_per_opportunity=32)
    abi(m, count=5, source=0x7F)
    m.memory.write_code(RETURN, bytes.fromhex('c046fee7'))
    assert m.run(1, quantum=17) == 'budget_exhausted'
    assert m.cpu.reg(15) == RETURN and m.instruction_entries == 0
    assert clocks(m) == (32,)*7
    assert m.run(1, quantum=17) == 'budget_exhausted'
    assert m.cpu.reg(15) == RETURN+2 and m.instruction_entries == 17
    assert clocks(m) == (64,)*7


def test_existing_irq_cause_enters_real_vector_before_charging_an_epoch(controlled_library):
    m = select(controlled_library)
    m.memory.write_code(0x50300, bytes.fromhex('c046fee7'))
    m.cpu.branch(0x50301)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    irq = m.board.interrupts
    irq.register_source(21, 'controlled-epoch-irq')
    irq.set_source(21, True, owner='controlled-epoch-irq')
    irq.mask &= ~(1 << 21)
    irq.depth = 0
    seen = []
    def vector(uc, pc, width, data):
        seen.append((m.quanta, m.board.timers.elapsed_ticks, m.cpu.cpsr & 31))
        m.pending = ('stop', 'CONTROLLED_ORIGINAL_IRQ_VECTOR')
        uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, vector, begin=0x18, end=0x18)
    try:
        assert m.run(1, quantum=17) == 'CONTROLLED_ORIGINAL_IRQ_VECTOR'
    finally:
        m.uc.hook_del(hook)
    assert seen == [(0, 0, 0x12)]
    assert m.irq_entries == 1 and m.cpu.reg(15) == 0x18
    assert clocks(m) == (32,)*7
    assert irq.causes & (1 << 21)


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
def test_original_busy_poll_still_yields_for_positive_epoch_ack(controlled_library, grid):
    m = select(controlled_library, grid)
    seed(m)
    fixed_point(m)
    ticks, epochs, entries = m.board.timers.elapsed_ticks, m.board.timers.epochs, m.instruction_entries
    assert m.run(1, quantum=9) == 'budget_exhausted'
    assert m.board.frame_clock.phase == 'ack-ready'
    assert m.board.timers.elapsed_ticks == ticks+32
    assert m.board.timers.epochs == epochs+1
    assert m.instruction_entries == entries  # Exact existing complete-loop yield.
    assert m._frame_poll_run is None
    m.board.frame_clock.validate_state()


def test_nor_restore_retry_does_not_spend_an_additional_device_epoch(controlled_library):
    m = select(controlled_library)
    # Original bus-owned FF store followed by a real RAM successor causes the
    # protected backing's restoration/retry hook before that successor executes.
    enter_flash(m, bytes.fromhex('0880a524fee7'), ((0, 0xFF), (1, TARGET)))
    before = raw_pages(m)
    assert m.run(1, quantum=7) == 'budget_exhausted'
    assert m.cpu.reg(4) == 0xA5 and m.instruction_entries == 7
    assert clocks(m) == (32,)*7
    assert raw_pages(m) == before and m.device_transaction is None
    m.flash_execute.assert_clean()


def test_partial_epoch_cannot_be_saved_or_reentered_from_import_callback(controlled_library, tmp_path, monkeypatch):
    m = select(controlled_library)
    abi(m, count=5, source=0x7F)
    m.memory.write_code(RETURN, bytes.fromhex('c046fee7'))
    apply = m.rom_library.apply
    attempted = []
    def guarded(prepared):
        with pytest.raises(ValueError, match='active native frame poll budget'):
            save_state(m, tmp_path/'partial.ppst')
        with pytest.raises(Trap, match='active frame poll budget'):
            m.run(1)
        attempted.append(True)
        return apply(prepared)
    monkeypatch.setattr(m.rom_library, 'apply', guarded)
    assert m.run(1, quantum=17) == 'budget_exhausted'
    assert attempted == [True] and m._frame_poll_run is None
    assert not (tmp_path/'partial.ppst').exists()


def test_zero_length_original_import_returning_to_itself_has_bounded_diagnostic(controlled_library):
    m = select(controlled_library)
    site = abi(m, count=0)
    # The existing general ABI permits a mapped return at the imported entry.
    # No instruction can execute between these real prepare/apply cycles.
    m.cpu.set_reg(14, site|1)
    with pytest.raises(Trap, match='no native progress across 32 internal yields'):
        m.run(1, quantum=1000)
    assert m.cpu.reg(15) == site and m.pending[0] == 'rom_hle'
    assert m.rom_library.calls == MAX_ZERO_WORK_YIELDS
    assert m.instruction_entries == m.quanta == m.board.timers.elapsed_ticks == 0
    assert m._frame_poll_run is None and m.halted is not None
    assert m.device_transaction is None


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
def test_candidate_epoch_identity_roundtrips_without_retiming_legacy(controlled_library, tmp_path, grid):
    m = select(controlled_library, grid)
    abi(m, count=5, source=0x7F)
    m.memory.write_code(RETURN, bytes.fromhex('c046fee7'))
    assert m.run(1, quantum=17) == 'budget_exhausted'
    path = tmp_path/'controlled-work-epoch.ppst'
    save_state(m, path)
    before = architectural_state(m), clocks(m), m.instruction_entries
    n = load_state(m, path)
    try:
        assert (architectural_state(n), clocks(n), n.instruction_entries) == before
        assert n.profile == m.profile
        assert n.run(1, quantum=17) == 'budget_exhausted'
        assert clocks(n) == (64,)*7
    finally:
        state.dispose(n)
    m.profile = replace(m.profile, virtual_epoch_policy='legacy-yields')
    with pytest.raises(ValueError):
        load_state(m, path)
    assert (architectural_state(m), clocks(m), m.instruction_entries) == before
