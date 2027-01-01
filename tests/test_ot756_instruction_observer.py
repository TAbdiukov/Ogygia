"""Native history transport keeps original synchronous observation boundaries.

The loops are synthetic CPU fixtures. Separate external slot3 input checks
exercise the real main menu, without entering guest routines from the host.
"""
from collections import deque
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import instruction_observer as native
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from ot756.state import dispose
from phoneemu.savestates import export_context, save_state, load_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_menu_measurement import archived


@pytest.fixture
def loop(controlled_library):
    m = controlled_library
    if m._instruction_observer is None:
        pytest.skip('Optional native instruction observer unavailable')
    # ARM ADD r0,r0,#1; B to the ADD. Ordinary writable RAM, not firmware.
    m.write(0x50000, bytes.fromhex('010080e2fdffffea'))
    m.cpu.set_reg(0, 0)
    m.cpu.set_reg(13, 0x50080)
    m.cpu.branch(0x50000)
    m.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    return m


def observation(m):
    return (export_context(m.cpu.save(), m.cpu), m.instruction_entries,
            m.last_instruction, deepcopy(list(m.recent_instructions)),
            m.cpu.last_compatibility_event, m.cpu.last_exception, m.pending,
            m.board.interrupts.snapshot(), m.board.timers.elapsed_ticks)


@pytest.mark.parametrize('budget', (1, 2, 31, 32, 33, 257, 2000))
def test_bounded_ring_and_exact_cpu_match_immediate_python(loop, budget):
    m = loop
    cpu = m.cpu.save()
    before = (m.instruction_entries, m.last_instruction, deque(m.recent_instructions, maxlen=32))
    results = []
    for enabled in (False, True):
        m.cpu.restore(cpu)
        m.instruction_entries, m.last_instruction = before[:2]
        m.recent_instructions = deque(before[2], maxlen=32)
        m._instruction_observer.enabled = enabled
        m.cpu.run(budget)
        results.append(observation(m))
        assert m._instruction_observer.state.count == 0
        assert m._instruction_observer.state.active == 0
    assert results[0] == results[1]
    assert m.instruction_entries == before[0]+budget


@pytest.mark.parametrize('stop', (False, True))
def test_every_later_python_code_observer_sees_current_history(loop, stop):
    m = loop
    initial = m.instruction_entries
    reference = deque(m.recent_instructions, maxlen=32)
    rows = []
    def observe(uc, pc, width, data):
        reference.append(dict(address=pc, width=width, state='ARM'))
        rows.append(pc)
        assert m.instruction_entries == initial+len(rows)
        assert m.last_instruction == (pc, width)
        assert list(m.recent_instructions) == list(reference)
        if stop and len(rows) == 13:
            uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        m.cpu.run(65)
    finally:
        m.uc.hook_del(hook)
    assert len(rows) == (13 if stop else 65)
    assert m._instruction_observer.state.count == 0


def test_callback_irq_mutation_is_effective_at_the_next_instruction(loop):
    m = loop
    initial = m.instruction_entries
    calls = []
    def cause(uc, pc, width, data):
        calls.append(pc)
        if len(calls) == 7:
            m.board.interrupts.mask &= ~(1 << 19)
            m.board.interrupts.set_source(19, True, owner='deferred-work')
    hook = m.uc.hook_add(UC_HOOK_CODE, cause)
    try:
        m.cpu.run(100)
    finally:
        m.uc.hook_del(hook)
    assert m.pending == ('irq', None)
    assert m.instruction_entries == initial+7
    assert m.last_instruction == (0x50000, 4)
    assert m.cpu.reg(15) == 0x50004


def test_live_arm_debug_opcode_keeps_original_preinstruction_stop(loop):
    m = loop
    m.write(0x50000, bytes.fromhex('100e01ee'))
    initial = m.instruction_entries, m.last_instruction, list(m.recent_instructions)
    m.cpu.run(1)
    assert m.pending[0] == 'debug_channel'
    assert (m.instruction_entries, m.last_instruction, list(m.recent_instructions)) == initial
    assert m.cpu.reg(15) == 0x50000


@pytest.mark.parametrize('changed', ('code-method', 'register-reader', 'memory-reader', 'history', 'debug-recognizer'))
def test_foreign_observation_methods_decline_native_transport(loop, monkeypatch, changed):
    m = loop
    owner = m._instruction_observer
    if changed == 'code-method':
        original = m._instruction
        monkeypatch.setattr(m, '_instruction', lambda *a: original(*a))
    elif changed == 'register-reader':
        original = m.cpu._read_register
        monkeypatch.setattr(m.cpu, '_read_register', lambda *a: original(*a))
    elif changed == 'memory-reader':
        original = m.read
        monkeypatch.setattr(m, 'read', lambda *a: original(*a))
    elif changed == 'debug-recognizer':
        original = native.debug_channel.recognizes
        monkeypatch.setattr(native.debug_channel, 'recognizes', lambda *a: original(*a))
    else:
        class History(deque): pass
        m.recent_instructions = History(m.recent_instructions, maxlen=32)
    owner.running = True
    try:
        owner.publish()
        assert owner.state.active == 0
    finally:
        owner.running = False


def test_direct_engine_entry_keeps_immediate_python_observation(loop):
    m = loop
    initial = m.instruction_entries
    m.uc.emu_start(0x50000, 1 << 32, count=11)
    assert m.instruction_entries == initial+11
    assert not m._instruction_observer.running
    assert m._instruction_observer.state.count == 0


def test_complete_archive_and_resumed_native_history_match(loop, tmp_path):
    m = loop
    m.cpu.run(99)
    source = tmp_path/'source.ppst'
    save_state(m, source)
    restored = load_state(m, source)
    try:
        assert restored._instruction_observer is not m._instruction_observer
        assert observation(restored) == observation(m)
        m.cpu.run(201)
        restored.cpu.run(201)
        for machine, name in ((m, 'expected'), (restored, 'restored')):
            save_state(machine, tmp_path/(name+'.ppst'))
        assert archived(tmp_path/'expected.ppst') == archived(tmp_path/'restored.ppst')
    finally:
        dispose(restored)


def test_missing_optional_companion_retains_original_hook(firmware, tmp_path, monkeypatch):
    monkeypatch.setattr(native, 'get_validator', lambda: None)
    m = OT756Machine(firmware, OT756Profile(virtual_full_battery=False),
                     output=tmp_path, fresh=True, read_only=True)
    try:
        assert m._instruction_observer is None
        assert m.run(1, quantum=13) == 'budget_exhausted'
        assert m.instruction_entries == 13
    finally:
        dispose(m)
