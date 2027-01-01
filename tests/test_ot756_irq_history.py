"""Fresh native timer validation agrees with the retained Python diagnostics.

Native fragments and explicit protocol prerequisites come from the existing
controlled fixtures. These are scalar/IRQ checks, not whole-phone boot claims.
"""
from copy import deepcopy
from dataclasses import replace

import pytest

from ot756 import irq_history as native, clock_history
from ot756.scalar_checks import u16_tuple
from ot756.time_grid import frames_since, ticks_for_frame
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_deadline18_active import program, protected
from test_ot756_deadline_nested import collect
from test_ot756_source0_timer import seed_due, protocol_inputs, STATUS
from test_ot756_queued_timer_active import advance_active
from test_ot756_source0_nested import build_nested_source0
from test_ot756_mailbox_source0_generic import finish
from test_ot756_dsp_mailbox_rx import prefix, complete


@pytest.fixture
def validator():
    v = native.get_validator()
    if v is None or v.deadline_history is None or v.source0_history is None or v.u16_tuple is None:
        pytest.skip('Optional fresh timer/word scanner unavailable')
    return v


@pytest.fixture
def deadline(controlled_library, validator):
    program(controlled_library)
    return controlled_library


@pytest.fixture
def source0(controlled_library, validator):
    m = seed_due(controlled_library)
    protocol_inputs(m)
    advance_active(m, 1)
    assert m.board.read(STATUS, 2) == 0x8000
    return m


def outcome(component, monkeypatch, enabled):
    with monkeypatch.context() as patch:
        if not enabled:
            patch.setattr(native, 'get_validator', lambda: None)
        try:
            component._structure()
        except (Trap, ValueError, KeyError, TypeError) as error:
            return type(error), str(error)
    return None


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
def test_deadline_active_program_and_each_grid_match_python(deadline, monkeypatch, grid):
    m = deadline
    d, c = m.board.deadline_timer, m.board.frame_clock
    if grid == 'counter32768':
        m.profile = replace(m.profile, virtual_frame_timebase=grid)
        r = d.history[-1]; p = r['program']
        p['commit_frame'] = frames_since(c, p['commit_ticks'], p['arm_ticks'])
        p['absolute_fn'] = p['commit_frame'] + p['loaded'] + p['decrement']
        p['native_frame'] = p['commit_frame']
        p['due_frame'] = p['absolute_fn']
        p['due_ticks'] = ticks_for_frame(c, p['due_frame'], p['arm_ticks'])
        d.completed = deepcopy(r); d.active = deepcopy(p)
    before = protected(m)
    assert native.deadline_accepts(d, c)
    assert outcome(d, monkeypatch, True) == outcome(d, monkeypatch, False) is None
    assert protected(m) == before


@pytest.mark.parametrize('future', (False, True))
def test_mixed_flat_and_nested_disabled_or_active_collector(controlled_library, validator, monkeypatch, future):
    m = collect(controlled_library, future=future)
    d, c = m.board.deadline_timer, m.board.frame_clock
    before = protected(m)
    assert native.deadline_accepts(d, c)
    assert outcome(d, monkeypatch, True) == outcome(d, monkeypatch, False) is None
    assert protected(m) == before


@pytest.mark.parametrize('target', ('record', 'program'))
@pytest.mark.parametrize('value', (False, -1, 1 << 100, 1.5))
def test_each_deadline_scalar_is_fresh_with_identical_rejection(deadline, monkeypatch, target, value):
    d, c = deadline.board.deadline_timer, deadline.board.frame_clock
    row = d.history[-1] if target == 'record' else d.history[-1]['program']
    assert native.deadline_accepts(d, c)
    for key in tuple(row):
        if type(row[key]) is not int:
            continue
        original = row[key]; row[key] = value
        assert not native.deadline_accepts(d, c), key
        assert outcome(d, monkeypatch, True) == outcome(d, monkeypatch, False), key
        row[key] = original
        assert native.deadline_accepts(d, c), key


def test_full_deadline_journal_rechecks_chronology_and_large_clock_fallback(deadline, monkeypatch):
    d, c = deadline.board.deadline_timer, deadline.board.frame_clock
    r = d.history[-1]
    # Detached scalar-journal fixture; no physical stores or time are supplied.
    r['first_ticks'] = r['retired_ticks']; r['first_epoch'] = r['retired_epoch']
    d.history.clear()
    for sequence in range(1, 33):
        row = deepcopy(r); row['sequence'] = row['program']['generation'] = sequence
        d.history.append(row)
    d.writes = 32; d.completed = deepcopy(d.history[-1]); d.active = deepcopy(d.completed['program'])
    assert native.deadline_accepts(d, c)
    assert outcome(d, monkeypatch, True) == outcome(d, monkeypatch, False) is None
    d.history[1]['first_ticks'] -= 1
    assert not native.deadline_accepts(d, c)
    assert outcome(d, monkeypatch, True) == outcome(d, monkeypatch, False)
    d.history[1]['first_ticks'] += 1
    c.last_ticks = 1 << 100
    assert not native.deadline_accepts(d, c)
    assert outcome(d, monkeypatch, True) == outcome(d, monkeypatch, False) is None


@pytest.mark.parametrize('target,key,value', (
    ('record', 'sequence', 2), ('record', 'low', 0x10000),
    ('record', 'gate', 2), ('record', 'tcb', 0x1A3D),
    ('record', 'first_ticks', 0), ('record', 'retired_epoch', 0),
    ('record', 'irq_depth', 1), ('record', 'handler_sp', 0x3C294),
    ('record', 'unknown', 0), ('program', 'origin', 'foreign'),
    ('program', 'loaded', 0x40000), ('program', 'absolute_fn', 0x297000),
    ('program', 'decrement', 2), ('program', 'kind', 2),
    ('program', 'due_ticks', 0), ('program', 'index', 0x30),
    ('program', 'node', 0), ('program', 'arm_epoch', 0),
    ('program', 'source1_generation', 0), ('program', 'unknown', 0)))
def test_deadline_schema_grid_and_program_joins_decline(deadline, monkeypatch, target, key, value):
    d, c = deadline.board.deadline_timer, deadline.board.frame_clock
    row = d.history[-1] if target == 'record' else d.history[-1]['program']
    row[key] = value
    assert not native.deadline_accepts(d, c)
    assert outcome(d, monkeypatch, True) == outcome(d, monkeypatch, False)


@pytest.mark.parametrize('depth,sp,valid', ((2, 0x3C25C, True), (3, 0x3C228, True),
    (1, 0x3C25C, False), (256, 0x3C25C, False), (2, 0x3C25D, False),
    (2, 0x3BE00, False), (2, 0x3C2C8, False), (True, 0x3C25C, False)))
def test_source1_retired_sibling_geometry(deadline, monkeypatch, depth, sp, valid):
    d, c = deadline.board.deadline_timer, deadline.board.frame_clock
    r = d.history[-1]
    r.update(irq_depth=depth, sp=sp); r['program'].update(irq_depth=depth, sp=sp)
    d.completed = deepcopy(r); d.active = deepcopy(r['program'])
    assert native.deadline_accepts(d, c) is valid
    slow = outcome(d, monkeypatch, False)
    assert outcome(d, monkeypatch, True) == slow
    assert (slow is None) is valid


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
def test_source0_retired_history_is_pure_and_matches_python(source0, monkeypatch, grid):
    m = source0; s, c = m.board.source0_timer, m.board.frame_clock
    m.profile = replace(m.profile, virtual_frame_timebase=grid)
    c.frames = frames_since(c, c.last_ticks, c.arm['ticks'])
    for r in s.history:
        r['frame_count'] = frames_since(c, r['first_ticks'], c.arm['ticks'])
        r['frame_number'] = r['frame_count'] % 0x297000
    before = protected(m)
    assert native.source0_accepts(s)
    assert outcome(s, monkeypatch, True) == outcome(s, monkeypatch, False) is None
    assert protected(m) == before


@pytest.mark.parametrize('value', (False, -1, 1 << 100, 1.5))
def test_each_source0_scalar_is_fresh_with_identical_rejection(source0, monkeypatch, value):
    s = source0.board.source0_timer; row = s.history[-1]
    assert native.source0_accepts(s)
    for key in tuple(row):
        if type(row[key]) is not int:
            continue
        original = row[key]; row[key] = value
        assert not native.source0_accepts(s), key
        assert outcome(s, monkeypatch, True) == outcome(s, monkeypatch, False), key
        row[key] = original
        assert native.source0_accepts(s), key


@pytest.mark.parametrize('kind', ('nested-tx', 'rx'))
def test_native_mailbox_retirements_match_python(controlled_library, validator, monkeypatch, kind):
    m = controlled_library
    if kind == 'nested-tx':
        build_nested_source0(m); finish(m)
    else:
        prefix(m); complete(m)
    s = m.board.source0_timer
    assert native.source0_accepts(s)
    assert outcome(s, monkeypatch, True) == outcome(s, monkeypatch, False) is None
    before = deepcopy(s.history[-1])
    s.history.append(deepcopy(before))
    assert not native.source0_accepts(s)  # Same-kind generation must advance.
    assert outcome(s, monkeypatch, True) == outcome(s, monkeypatch, False)


@pytest.mark.parametrize('key,value', (('kind', 'foreign'), ('deadline_generation', 1),
    ('generation', 0), ('tcb', 0x1A3D), ('frame_number', 0x297000),
    ('first_ticks', 0), ('retired_epoch', 0), ('status_first', 1),
    ('status_final', 0), ('irq_depth', 2), ('unknown', 0)))
def test_source0_schema_status_chronology_and_geometry_decline(source0, monkeypatch, key, value):
    s = source0.board.source0_timer; s.history[-1][key] = value
    assert not native.source0_accepts(s)
    assert outcome(s, monkeypatch, True) == outcome(s, monkeypatch, False)


@pytest.mark.parametrize('owner,method', (('deadline_timer', '_program'),
    ('deadline_timer', '_geometry'), ('source0_timer', '_kind_generation'),
    ('source0_timer', '_frame_sp'), ('frame_clock', '_frame_sp')))
def test_changed_methods_preserve_python_path(deadline, monkeypatch, owner, method):
    m = deadline; component = getattr(m.board, owner); original = getattr(component, method)
    monkeypatch.setattr(component, method, lambda *a, **kw: original(*a, **kw))
    if owner == 'source0_timer' and method == '_kind_generation':
        assert not native.source0_accepts(component)
    else:
        assert not native.deadline_accepts(m.board.deadline_timer, m.board.frame_clock)


@pytest.mark.parametrize('custom', ('clock-access', 'clock-property', 'grid'))
def test_custom_bound_access_keeps_original_call_order(deadline, monkeypatch, custom):
    from ot756 import time_grid
    d, c = deadline.board.deadline_timer, deadline.board.frame_clock
    calls = []
    if custom == 'clock-access':
        def access(self, name):
            if name == 'last_ticks': calls.append(name)
            return object.__getattribute__(self, name)
        monkeypatch.setattr(type(c), '__getattribute__', access)
    elif custom == 'clock-property':
        def bound(self):
            calls.append('last_ticks')
            return self.__dict__['last_ticks']
        monkeypatch.setattr(type(c), 'last_ticks', property(bound), raising=False)
    else:
        original = time_grid.corrected
        def grid(profile):
            calls.append('grid')
            return original(profile)
        monkeypatch.setattr(time_grid, 'corrected', grid)
    assert not native.deadline_accepts(d, c)
    calls.clear()
    assert outcome(d, monkeypatch, False) is None
    expected = list(calls); calls.clear()
    assert outcome(d, monkeypatch, True) is None
    assert calls == expected and calls


@pytest.mark.parametrize('value', (None, False, 'foreign'))
@pytest.mark.parametrize('malformed', (False, True))
def test_invalid_grid_keeps_original_row_diagnostic_order(deadline, monkeypatch, value, malformed):
    m = deadline; d, c = m.board.deadline_timer, m.board.frame_clock
    object.__setattr__(m.profile, 'virtual_frame_timebase', value)
    if malformed:
        d.history[-1]['gate'] = False
    assert not native.deadline_accepts(d, c)
    assert outcome(d, monkeypatch, True) == outcome(d, monkeypatch, False)


@pytest.mark.parametrize('words,valid', (((), True), ((0, 1, 0xFFFF), True),
    ((0,) * 127, True), ((-1,), False), ((0x10000,), False), ((1 << 100,), False),
    ((True,), False), ((1.5,), False), ([0], False), (None, False)))
def test_native_word_scan_and_unavailable_companion_match_python(validator, monkeypatch, words, valid):
    assert bool(validator.u16_tuple(words)) is valid
    assert u16_tuple(words) is valid
    with monkeypatch.context() as patch:
        patch.setattr(clock_history, 'get_validator', lambda: None)
        assert u16_tuple(words) is valid
