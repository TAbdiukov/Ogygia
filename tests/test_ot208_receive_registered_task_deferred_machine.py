"""Normal deferred triplet execution and complete archives from actual NVRAM context."""
from copy import deepcopy
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def source():
    firmware, archive = (os.environ.get(k) for k in ('OT208_UNLOCKED_FIRMWARE', 'OT208_REGISTERED_DEFERRED_STATE'))
    if not firmware or not archive:
        pytest.skip('external image and genuine registered deferred pre-read state required')
    path = Path(archive)
    settings = json.loads(path.with_name('next-boundary-diagnostic.json').read_text())['settings']
    return firmware, path, OT208Profile(**settings)


def phone(source): return load_state(OT208Machine(source[0], source[2]), source[1])


def retained(m):
    return deepcopy(dict(initial=m.virtual_receive_underflow.snapshot(), requests=m.dsp_runtime_request.snapshot(),
        card=m.virtual_sim_card.snapshot(), fm=m.virtual_fm_no_ack.snapshot(), irq=m.fm_irq_spill.snapshot()))


@pytest.fixture(scope='module')
def partial(source, tmp_path_factory):
    m = phone(source); before = retained(m)
    assert (m.instruction_clock(), m.cpu.reg(15)) == (101223566, 0x0818365E)
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.virtual_deferred_receive_underflow._next == 1 and m.cpu.reg(15) == 0x08183660
    assert retained(m) == before
    path = tmp_path_factory.mktemp('registered-deferred-partial') / 'one-word.ppst'
    save_state(m, path)
    return m, path, before


def test_actual_one_deferred_word_and_complete_partial_graph_roundtrip(source, partial):
    m, path, before = partial
    r = load_state(OT208Machine(source[0], source[2]), path)
    proof = compare(m, r); assert proof['equal'], proof['differences']
    assert retained(r) == before
    assert r.virtual_deferred_receive_underflow._request.__self__ is r.dsp_runtime_request
    assert r.virtual_deferred_receive_underflow._initial.__self__ is r.virtual_receive_underflow
    assert r.virtual_deferred_receive_underflow._marker.__self__ is r.virtual_frame_marker


@pytest.fixture(scope='module')
def finished(source, partial, tmp_path_factory):
    _, path, before = partial
    m = load_state(OT208Machine(source[0], source[2]), path)
    def stop(cpu, pc, width, user):
        if m.virtual_deferred_receive_underflow._next == 3 and m.pending is None:
            m.pending = ('stop', 'native_registered_deferred_return'); cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x400018D0, end=0x400018D0)
    try:
        for _ in range(10):
            result = m.run(1, quantum=2000)
            if result != 'budget_exhausted': break
        assert result == 'native_registered_deferred_return'
    finally: m.uc.hook_del(hook)
    assert retained(m) == before
    target = tmp_path_factory.mktemp('registered-deferred-finished') / 'native-three.ppst'
    save_state(m, target)
    return m, target, before


def test_native_three_words_update_only_the_deferred_result_and_channel3_filter(finished):
    m, _, before = finished
    state = m.virtual_deferred_receive_underflow.snapshot()
    assert state['issued_test_words'] == 3
    assert state['first_read_sp'] == 0x40005C38 and state['companion_sp'] == 0x40005C24
    assert m.diagnostic_memory_read(0x458AC, 8) == struct.pack('<2I', 4, 3)
    assert m.diagnostic_memory_read(0x458B4, 24) == struct.pack('<3H', 0, 0, 2) * 4
    assert m.diagnostic_memory_read(0xBAA2C, 8) == struct.pack('<4h', -887, -887, -887, -887)
    assert retained(m) == before
    assert m.virtual_receive_underflow._next == 9
    assert m.virtual_receive_job_underflow.snapshot()['issued_test_words'] == 0
    assert m.dsp_runtime_request.snapshot()['pending_request_count'] == 8
    assert m.native_key_event_count == 0 and m.display.frame_count == 1


def test_completed_deferred_archive_preserves_full_state_budgets_and_callbacks(source, finished):
    m, path, before = finished
    r = load_state(OT208Machine(source[0], source[2]), path)
    proof = compare(m, r); assert proof['equal'], proof['differences']
    assert retained(r) == before
    assert r.virtual_deferred_receive_underflow._next == 3
    assert r.virtual_receive_underflow._next == 9


def test_two_normal_restores_reach_the_same_next_existing_whole_job_input(source, finished):
    _, path, _ = finished
    left = load_state(OT208Machine(source[0], source[2]), path)
    right = load_state(OT208Machine(source[0], source[2]), path)
    assert left.run(1, quantum=100) == right.run(1, quantum=100) == 'budget_exhausted'
    proof = compare(left, right); assert proof['equal'], proof['differences']
    assert left.virtual_deferred_receive_underflow._next == right.virtual_deferred_receive_underflow._next == 3
    assert left.virtual_receive_underflow._next == right.virtual_receive_underflow._next == 9
