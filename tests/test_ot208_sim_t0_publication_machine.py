"""Prospective native publications, IRQ discard, and complete archive ownership."""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare
from tests.test_ot208_audio_epoch_states import rewrite
from tests.test_ot208_pending_sim_dma_irq_fence_machine import retained, source_from


@pytest.fixture(scope='module')
def source():
    return source_from('OT208_SIM_PUBLICATION_SOURCE')


def phone(source, trace=None):
    return load_state(OT208Machine(source[0], source[2], trace=trace), source[1])


def gate(m, pc, reason, ready=lambda: True, budget=30000):
    def stop(cpu, address, width, user):
        if m.pending is None and ready():
            m.pending = ('stop', reason); cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=pc, end=pc)
    try:
        limit = m.instruction_clock()+budget
        while m.instruction_clock() < limit:
            result = m.run(1, quantum=min(budget, limit-m.instruction_clock()))
            if result != 'budget_exhausted':
                break
        assert result == reason
    finally:
        m.uc.hook_del(hook)


def test_exact46_addition_is_unissued_and_callbacks_point_to_real_fresh_owners(source):
    m = phone(source); o = m.sim_t0_publication_receipt
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (102351256, 114028232, 0x40000F82)
    assert o._observed == o._completed == 0 and o._records == [] and o._pending is None
    assert o._dma.__self__ is m.board.dma and o._sim.__self__ is m.sim_dma and o._card.__self__ is m.virtual_sim_card
    assert m.virtual_sim_card._publication_observer.__self__ is o
    assert m.opaque_published_sim_dma_irq_fence._publication.__self__ is o
    assert m.opaque_pending_sim_dma_irq_fence.completed_discards == 1


@pytest.fixture(scope='module')
def before77(source, tmp_path_factory):
    m = phone(source)
    gate(m, 0x40000F7E, 'actual_prospective_sim77_irq')
    assert (m.instruction_clock(), m.device_clock()) == (102363449, 114182103)
    o = m.sim_t0_publication_receipt
    assert [row['command_serial'] for row in o._records] == [76, 77]
    assert o._observed == o._completed == 2 and o.snapshot()['unavailable_reason'] is None
    assert m.opaque_published_sim_dma_irq_fence.admitted_reads == 0
    target = tmp_path_factory.mktemp('prospective-pub') / 'before-irq.ppst'
    save_state(m, target)
    return m, target


def test_actual_publications_preserve_old_unobserved_capture_cpu_memory_and_every_old_owner(source, before77):
    m, _ = before77
    supplied = os.environ.get('OT208_SIM_PUBLISHED_OLD_STATE')
    if not supplied:
        pytest.skip('genuine pre-observer SIM77 state required')
    root = Path(supplied); d = json.loads((root / 'next-boundary-diagnostic.json').read_text())
    old = load_state(OT208Machine(source[0], OT208Profile(**d['settings'])), root / 'next-boundary.ppst')
    assert old.sim_t0_publication_receipt._records == [] and old.sim_t0_publication_receipt._observed == 0
    assert retained(m) == retained(old)
    assert tuple(m.cpu.reg(n) for n in range(16)) == tuple(old.cpu.reg(n) for n in range(16))
    assert m.cpu.cpsr == old.cpu.cpsr
    assert (m.instruction_clock(), m.device_clock()) == (old.instruction_clock(), old.device_clock())
    for address, size in ((0, 0x100000), (0x40000000, 0xA000)):
        assert m.diagnostic_memory_read(address, size) == old.diagnostic_memory_read(address, size)
    # No late bootstrap: normal old77 loading adds a genuinely unissued owner.
    with pytest.raises(Trap, match='prospective publication'):
        old.run(1, quantum=1)
    assert old.opaque_published_sim_dma_irq_fence.admitted_reads == 0


def test_prospective_pre_read_archive_restores_both_receipts_full_graph_and_host_bindings(source, before77):
    m, path = before77
    r = load_state(OT208Machine(source[0], source[2]), path)
    result = compare(m, r); assert result['equal'], result['differences']
    assert r.virtual_sim_card._publication_observer.__self__ is r.sim_t0_publication_receipt
    assert r.opaque_published_sim_dma_irq_fence._publication.__self__ is r.sim_t0_publication_receipt
    assert r.sim_t0_publication_receipt._records == m.sim_t0_publication_receipt._records


@pytest.fixture(scope='module')
def finished(source, before77, tmp_path_factory):
    events = []
    m = load_state(OT208Machine(source[0], source[2], trace=lambda c, e, **d: events.append((c, e, d))), before77[1])
    before = retained(m)
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    gate(m, 0x40000F82, 'actual_published_sim77_clobber', lambda: m.opaque_published_sim_dma_irq_fence.completed_discards == 1, 100)
    assert (m.instruction_clock(), m.device_clock()) == (102363451, 114182105)
    assert m.cpu.reg(0) == 3 and m.cpu.cpsr == 0xB2 and retained(m) == before
    assert m.diagnostic_memory_read(0, 0x100000) == low and m.diagnostic_memory_read(0x40000000, 0xA000) == sram
    target = tmp_path_factory.mktemp('published-irq') / 'complete.ppst'; save_state(m, target)
    return m, target, before, events


def test_native_whole_machine_discard_preserves_receipts_card_dma_and_old73_pending76_owners(finished):
    m, _, before, events = finished
    assert retained(m) == before and m.opaque_published_sim_dma_irq_fence.completed_discards == 1
    assert m.opaque_completed_sim_dma_irq_fence.completed_discards == 1
    assert m.opaque_pending_sim_dma_irq_fence.completed_discards == 1
    assert len(m.sim_t0_publication_receipt._records) == 2
    relevant = [(e, d) for _, e, d in events if e.startswith('opaque_published_sim_dma_irq_')]
    assert [e for e, d in relevant] == ['opaque_published_sim_dma_irq_read', 'opaque_published_sim_dma_irq_discarded']
    assert all('records' not in d for e, d in relevant)
    json.dumps(m.diagnostic('published77_complete'))


def test_complete_current_archive_is_strict_full_graph_roundtrip(source, finished):
    m, path, before, _ = finished
    r = load_state(OT208Machine(source[0], source[2]), path)
    result = compare(m, r); assert result['equal'], result['differences']
    assert retained(r) == before and r.opaque_published_sim_dma_irq_fence._records == m.opaque_published_sim_dma_irq_fence._records


@pytest.mark.parametrize('bad', ['observer-root', 'fence-root', 'observer-field', 'missing-old-row', 'fence-field', 'callback-field'])
def test_current47_requires_whole_publication_and_discard_history_and_rejects_host_resources(source, finished, tmp_path, bad):
    def change(manifest):
        nodes = manifest['graph']['nodes']; root = nodes[manifest['graph']['root']['ref']]['attrs']
        if bad == 'observer-root': del root['sim_t0_publication_receipt']; return
        if bad == 'fence-root': del root['opaque_published_sim_dma_irq_fence']; return
        o = nodes[root['sim_t0_publication_receipt']['ref']]['attrs']
        f = nodes[root['opaque_published_sim_dma_irq_fence']['ref']]['attrs']
        if bad == 'observer-field': del o['_pending']
        elif bad == 'missing-old-row':
            nodes[o['_records']['ref']]['items'].pop(0); o['_completed'] = 1
        elif bad == 'fence-field': del f['_records']
        else:
            card = nodes[root['virtual_sim_card']['ref']]['attrs']; card['_publication_observer'] = None
    target = tmp_path / (bad+'.ppst'); rewrite(finished[1], target, change)
    with pytest.raises(ValueError): load_state(OT208Machine(source[0], source[2]), target)


def test_partial_discard_cannot_be_archived(source, before77, tmp_path):
    m = load_state(OT208Machine(source[0], source[2]), before77[1])
    assert m.run(1, quantum=1) == 'budget_exhausted' and m.opaque_published_sim_dma_irq_fence.sequence_pending
    with pytest.raises(ValueError, match='exclusive opaque sequence'): save_state(m, tmp_path/'partial.ppst')


def test_no_card_power_off_archive_keeps_new_roots_none_and_all_off_histories():
    s = source_from('OT208_POWER_OFF_RUN', 'powered-off.ppst', 'diagnostic.json')
    m = phone(s)
    assert m.sim_t0_publication_receipt is None and m.opaque_published_sim_dma_irq_fence is None and m.powered_off
    assert m.virtual_rtc_power_off.snapshot() == s[3]['virtual_rtc_power_off']
    assert m.analog_audio_power_request.snapshot() == s[3]['analog_audio_power_request']
