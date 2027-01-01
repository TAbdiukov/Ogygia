"""Native scalar scans match the retained Python timer proof, without caching."""
from copy import deepcopy
from dataclasses import replace

import pytest

from ot756 import timer_history as native
from phoneemu.errors import Trap
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_queued_timer_active import program, read_pair, protected


@pytest.fixture
def retired(controlled_library):
    m = controlled_library
    program(m)
    read_pair(m)
    validator = native.get_validator()
    if validator is None or validator.queued_history is None:
        pytest.skip('Optional queued25 native scanner unavailable')
    assert native.accepts(m.board.queued_timer, m.board.frame_clock)
    return m


def outcome(m, monkeypatch, enabled):
    with monkeypatch.context() as patch:
        if not enabled:
            patch.setattr(native, 'get_validator', lambda: None)
        try:
            m.board.queued_timer._structure()
        except Trap as error:
            return str(error)
    return None


@pytest.mark.parametrize('grid', ('legacy1024', 'counter32768'))
def test_full_fresh_read_and_write_history_matches_python(retired, monkeypatch, grid):
    m = retired
    if grid == 'counter32768':
        # Recreate the virtual frame-grid arithmetic in detached scalar records.
        m.profile = replace(m.profile, virtual_frame_timebase=grid)
        from ot756.time_grid import ticks_for_frame, frames_since
        q, c = m.board.queued_timer, m.board.frame_clock
        for r in q.history:
            p = r['program']
            p['commit_frame'] = frames_since(c, p['commit_ticks'], p['arm_ticks'])
            p['due_frame'] = p['commit_frame'] + p['duration_frames']
            p['due_ticks'] = ticks_for_frame(c, p['due_frame'], p['arm_ticks'])
            if r['operation'] == 'active-read':
                r['sampled_frame'] = frames_since(c, r['first_ticks'], p['arm_ticks'])
                r['sampled_word'] = max(0, p['due_frame']-r['sampled_frame']-1)
                r['low'], r['high'] = r['sampled_word'] & 0xffff, r['sampled_word'] >> 16
        # The controlled fixture's Source1 generation uses its legacy frame.
        # A corrected record needs a generation within the corrected bound.
        for r in q.history:
            r['generation'] = 1
            r['program']['source1_generation'] = 1
        q.completed = deepcopy(q.history[0])
        q.active = deepcopy(q.completed['program'])
    before = protected(m)
    assert native.accepts(m.board.queued_timer, m.board.frame_clock)
    assert outcome(m, monkeypatch, False) == outcome(m, monkeypatch, True) is None
    assert protected(m) == before


@pytest.mark.parametrize('target', ('write', 'read', 'program'))
@pytest.mark.parametrize('value', (False, -1, 1 << 100, 1.5))
def test_each_scalar_is_rechecked_with_identical_failure(retired, monkeypatch, target, value):
    m = retired
    q, c = m.board.queued_timer, m.board.frame_clock
    row = q.history[0 if target == 'write' else -1]
    row = row['program'] if target == 'program' else row
    for key in tuple(row):
        if type(row[key]) is not int:
            continue
        original = row[key]
        row[key] = value
        assert not native.accepts(q, c)
        assert outcome(m, monkeypatch, True) == outcome(m, monkeypatch, False)
        row[key] = original
        assert native.accepts(q, c)


@pytest.mark.parametrize('change', ('extra', 'missing', 'sequence', 'chronology', 'sample', 'program', 'depth'))
def test_schema_joins_and_order_fall_back_to_original_diagnostic(retired, monkeypatch, change):
    m = retired
    q, c = m.board.queued_timer, m.board.frame_clock
    r = q.history[-1]
    if change == 'extra': r['unknown'] = 0
    elif change == 'missing': del r['low']
    elif change == 'sequence': r['sequence'] += 1
    elif change == 'chronology': r['first_ticks'] = 0
    elif change == 'sample': r['sampled_word'] += 1
    elif change == 'program': r['program']['due_ticks'] += 1
    else: r['irq_depth'] = 1
    assert not native.accepts(q, c)
    assert outcome(m, monkeypatch, True) == outcome(m, monkeypatch, False)


def test_changed_owner_method_retains_python_path(retired, monkeypatch):
    q, c = retired.board.queued_timer, retired.board.frame_clock
    original = q._scalar_record
    calls = []
    def observe(*args):
        calls.append(1)
        return original(*args)
    monkeypatch.setattr(q, '_scalar_record', observe)
    assert not native.accepts(q, c)


@pytest.mark.parametrize('depth,sp,valid', ((2, 0x3C264, True), (3, 0x3C230, True),
    (1, 0x3C264, False), (256, 0x3C264, False), (2, 0x3C265, False),
    (2, 0x3BE00, False), (2, 0x3C2D0, False), (True, 0x3C264, False)))
def test_mixed_flat_and_nested_scalar_geometry(retired, monkeypatch, depth, sp, valid):
    q, c = retired.board.queued_timer, retired.board.frame_clock
    q.history[-1].update(irq_depth=depth, sp=sp)
    assert native.accepts(q, c) is valid
    slow = outcome(retired, monkeypatch, False)
    assert outcome(retired, monkeypatch, True) == slow
    assert (slow is None) is valid


def test_every_live_clock_bound_is_observed_again(retired, monkeypatch):
    q, c = retired.board.queued_timer, retired.board.frame_clock
    for key in ('generation', 'last_ticks', 'last_epoch'):
        value = getattr(c, key)
        setattr(c, key, 0)
        assert not native.accepts(q, c)
        assert outcome(retired, monkeypatch, True) == outcome(retired, monkeypatch, False)
        setattr(c, key, value)
        assert native.accepts(q, c)
