"""Passive metadata fixtures and actual controller protocol fragments.

The source snapshot is a genuine pending76 archive.  The paired publication
metadata below is explicitly constructed, not a native boot/publication claim.
The separate controller tests execute the existing external-image cold policy.
"""
from copy import deepcopy
import json
import os
from pathlib import Path

import pytest

from ot208 import sim_dma_quiescence as source
from ot208 import sim_t0_publication as pub
from ot208 import virtual_sim_card as sim
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from tests.test_ot208_virtual_sim_card import command, drain_atr, ready
from tests.test_ot208_virtual_sim_no_atr import build_context


@pytest.fixture(scope='module')
def image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware required')
    return load_unlocked(path)[0].data


@pytest.fixture(scope='module')
def evidence():
    supplied = os.environ.get('OT208_SIM_PUBLICATION_SOURCE')
    if not supplied:
        pytest.skip('genuine pending-card source capture required')
    root = Path(supplied)
    d = json.loads((root / 'next-boundary-diagnostic.json').read_text())
    proof = json.loads((root / 'proof.json').read_text())
    assert proof['source_changes'] == []
    assert (d['instruction_admissions'], d['device_clock_ticks']) == (102351256, 114028232)
    assert d['virtual_sim_card']['t0_commands'] == 75
    return dict(dma=d['dma_idle'], engine=d['sim_dma'], card=d['virtual_sim_card'])


@pytest.fixture
def f(image, evidence):
    class Fixture:
        pass
    f = Fixture()
    f.s = deepcopy(evidence)
    # Constructed metadata pair only: no card event, IRQ or firmware is run.
    f.planned = deepcopy(f.s['card']['card'])
    f.planned.update(transactions=76, selected='0x7f10')
    f.event = dict(command_serial=76, deadline=114033007, publication_tick=114033007,
        payload_hex='', status=[0x9F, 22], planned_backend=f.planned)
    f.tick, f.cpu = 114033007, 102351999
    f.args = dict(dma_snapshot=lambda: deepcopy(f.s['dma']),
        sim_dma_snapshot=lambda: deepcopy(f.s['engine']), card_snapshot=lambda: deepcopy(f.s['card']),
        instruction_clock=lambda: f.cpu, device_clock=lambda: f.tick)
    f.owner = pub.NativeSIMT0PublicationReceipt(image, enabled=True, **f.args)
    return f


def after(f):
    f.s['card'].update(card=deepcopy(f.planned), t0_commands=76, next_deadline=None,
        pending_kind=None, tx=[], irq_asserted=True)
    f.s['card']['registers'].update({hex(sim.SW1): 0x9F, hex(sim.SW2): 22, hex(sim.P3): 0})


def begin(f):
    assert f.owner.observe_publication('begin', observation=f.event) is None


def finish(f):
    after(f)
    assert f.owner.observe_publication('finish', observation=f.event) is None


def test_explicit_due_phase_preserves_exact_future_source_hashes(evidence):
    s = deepcopy(evidence); before = deepcopy(s)
    old = source.completed_engine_source(dma=s['dma'], sim_dma=s['engine'], card=s['card'], device_tick=114028232)
    new = source.publication_engine_source(dma=s['dma'], sim_dma=s['engine'], card=s['card'], actual_device_tick=114033007)
    assert new == old and s == before
    with pytest.raises(Trap):
        source.completed_engine_source(dma=s['dma'], sim_dma=s['engine'], card=s['card'], device_tick=114033007)


@pytest.mark.parametrize('bad', ['future', 'bool-tick', 'float-tick', 'no-card', 'deadline-bool',
    'completion-at-deadline', 'completion-after-deadline', 'published', 'wrong-start', 'active'])
def test_due_phase_never_weakens_native_completed_history_or_future_phase(evidence, bad):
    s = deepcopy(evidence); tick = 114033007
    if bad == 'future': tick -= 1
    elif bad == 'bool-tick': tick = True
    elif bad == 'float-tick': tick = float(tick)
    elif bad == 'no-card': s['card'] = None
    elif bad == 'deadline-bool': s['card']['next_deadline'] = True
    elif bad == 'completion-at-deadline': s['engine']['completed_transfers'][-1]['completion_tick'] = tick
    elif bad == 'completion-after-deadline': s['engine']['completed_transfers'][-1]['completion_tick'] = tick+1
    elif bad == 'published': s['card']['pending_kind'] = None
    elif bad == 'wrong-start': s['engine']['registers']['0x80030518'] = 0
    elif bad == 'active': s['engine']['active_transfer'] = {}
    before = deepcopy(s)
    with pytest.raises(Trap):
        source.publication_engine_source(dma=s['dma'], sim_dma=s['engine'], card=s['card'], actual_device_tick=tick)
    assert s == before


def test_disabled_observer_never_consults_sources_or_mints_receipt(f, image):
    def forbidden():
        pytest.fail('disabled passive observer consulted runtime')
    owner = pub.NativeSIMT0PublicationReceipt(image, **dict.fromkeys(f.args, forbidden))
    before = owner.snapshot()
    assert owner.observe_publication('begin', observation={}) is None
    owner.observe_publication('finish', observation={})
    assert owner.snapshot() == before
    owner.validate_state()


def test_constructed_pair_records_only_actual_clock_hashes_and_detached_sources(f):
    original = deepcopy(f.s)
    begin(f)
    assert f.s == original and f.owner.sequence_pending
    assert f.owner.snapshot()['eligible_receipt'] is None
    with pytest.raises(ValueError, match='partial publication'): f.owner.validate_state()
    finish(f)
    state = f.owner.snapshot(); row = state['eligible_receipt']
    assert pub.publication_receipt_valid(row) and row['command_serial'] == 76
    assert row['before_card_sha256'] == pub._hash(original['card'])
    assert row['after_card_sha256'] == pub._hash(f.s['card'])
    assert row['publication_tick'] == f.tick and row['instruction_clock'] == f.cpu
    assert f.s['dma'] == original['dma'] and f.s['engine'] == original['engine']
    assert not f.owner.sequence_pending
    f.owner.validate_state()
    state['records'][0]['command_serial'] = 1
    assert f.owner.snapshot()['records'][0]['command_serial'] == 76
    f.owner.snapshot = lambda: pytest.fail('bounded trace built full saved history')
    assert 'records' not in f.owner.trace_snapshot()
    json.dumps(f.owner.trace_snapshot())


def test_finish_cannot_bootstrap_an_already_published_snapshot(f):
    after(f)
    f.owner.observe_publication('finish', observation=f.event)
    assert f.owner.snapshot()['eligible_receipt'] is None and not f.owner._records
    assert 'no continuously observed' in f.owner.snapshot()['unavailable_reason']
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['serial-bool', 'serial-replay', 'deadline', 'early', 'clock-bool',
    'payload', 'status-bool', 'backend-count', 'foreign-event', 'lost-token', 'missing-stop', 'dma-active'])
def test_unqualified_begin_is_diagnostic_without_changing_sources(f, bad):
    if bad == 'serial-bool': f.event['command_serial'] = True
    elif bad == 'serial-replay': f.event['command_serial'] = 75
    elif bad == 'deadline': f.event['deadline'] -= 1
    elif bad == 'early': f.tick -= 1; f.event['publication_tick'] = f.tick
    elif bad == 'clock-bool': f.cpu = True
    elif bad == 'payload': f.event['payload_hex'] = '00'
    elif bad == 'status-bool': f.event['status'][1] = False
    elif bad == 'backend-count': f.planned['transactions'] -= 1
    elif bad == 'foreign-event': f.event['extra'] = 1
    elif bad == 'lost-token': f.s['card']['dma_request']['later_requests'].pop()
    elif bad == 'missing-stop': f.s['engine']['completed_transfers'][-2].pop('stop_pc')
    elif bad == 'dma-active': f.s['engine']['active_transfer'] = {}
    original = deepcopy(f.s)
    begin(f)
    assert f.s == original and not f.owner.sequence_pending
    assert f.owner.snapshot()['eligible_receipt'] is None and f.owner.snapshot()['unavailable_reason']
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['event', 'tick', 'cpu', 'irq-not-synced', 'backend', 'sw2',
    'pending', 'count', 'tx', 'extra-stable-history', 'dma-changed', 'engine-changed'])
def test_finish_requires_actual_same_event_and_post_irq_transition(f, bad):
    begin(f); after(f)
    if bad == 'event': f.event['status'][1] = 0
    elif bad == 'tick': f.tick += 1
    elif bad == 'cpu': f.cpu += 1
    elif bad == 'irq-not-synced': f.s['card']['irq_asserted'] = False
    elif bad == 'backend': f.s['card']['card']['transactions'] = 75
    elif bad == 'sw2': f.s['card']['registers'][hex(sim.SW2)] = 0
    elif bad == 'pending': f.s['card']['pending_kind'] = 't0'
    elif bad == 'count': f.s['card']['t0_commands'] = True
    elif bad == 'tx': f.s['card']['tx'] = [0]
    elif bad == 'extra-stable-history': f.s['card']['data_reads'] += 1
    elif bad == 'dma-changed': f.s['dma']['global_status_reads'] += 1
    elif bad == 'engine-changed': f.s['engine']['accepted_starts'] += 1
    original = deepcopy(f.s)
    f.owner.observe_publication('finish', observation=f.event)
    assert f.s == original and not f.owner.sequence_pending
    assert not f.owner._records and f.owner.snapshot()['unavailable_reason']
    f.owner.validate_state()


def test_failure_or_new_begin_invalidates_old_eligibility_without_erasing_receipt(f):
    begin(f); finish(f); old = deepcopy(f.owner._records)
    f.owner.observe_publication('unavailable', observation={'reason': 'spy callback failed'})
    assert f.owner._records == old and f.owner.snapshot()['eligible_receipt'] is None
    f.owner.validate_state()
    begin(f)  # The already-published card cannot create a second before receipt.
    assert f.owner._records == old and f.owner.snapshot()['eligible_receipt'] is None
    f.owner.validate_state()


@pytest.mark.parametrize('bad', ['missing-row', 'counter', 'bool-ordinal', 'source-hash',
    'deadline', 'extra', 'eligible', 'latest', 'lost-reason'])
def test_saved_observer_rejects_missing_changed_or_reconstructed_history(f, bad):
    begin(f); finish(f)
    if bad == 'missing-row': f.owner._records.clear()
    elif bad == 'counter': f.owner._completed = True
    elif bad == 'bool-ordinal': f.owner._records[0]['ordinal'] = True
    elif bad == 'source-hash': f.owner._records[0]['completed_engine_source']['card_sha256'] = '0'*64
    elif bad == 'deadline': f.owner._records[0]['deadline'] += 1
    elif bad == 'extra': f.owner._records[0]['extra'] = 1
    elif bad == 'eligible': f.owner._eligible_ordinal = True
    elif bad == 'latest': f.owner._last_observation['command_serial'] += 1
    elif bad == 'lost-reason': f.owner._eligible_ordinal = None
    with pytest.raises(ValueError): f.owner.validate_state()


def controller(image, observer=None):
    c = build_context(image)
    c['model'] = sim.VirtualSIMCard(image, enabled=True, publication_observer=observer, **c['args'])
    ready(c); drain_atr(c)
    return c


def publish(c):
    command(c, bytes.fromhex('a0a4000002'), bytes.fromhex('3f00'))
    c['ticks'][0] = c['model'].next_deadline()
    c['model'].advance()


def test_existing_controller_hook_is_after_irq_sync_and_snapshot_is_identical(image):
    events = []; c = controller(image)
    def observer(phase, *, observation):
        events.append((phase, deepcopy(observation), c['model'].snapshot(), list(c['irq'])))
        observation.clear()  # Hook arguments cannot mutate the scheduled event.
        return 123  # Ignored: this callback is never a status/byte provider.
    c['model']._publication_observer = observer
    plain = controller(image)
    publish(c); publish(plain)
    assert c['model'].snapshot() == plain['model'].snapshot() and c['irq'] == plain['irq']
    assert [row[0] for row in events] == ['begin', 'finish']
    assert events[0][1] == events[1][1]
    assert events[0][2]['pending_kind'] == 't0' and not events[0][2]['irq_asserted']
    assert events[1][2]['pending_kind'] is None and events[1][2]['irq_asserted']
    assert events[1][3][-1] is True
    assert '_publication_observer' not in c['model'].snapshot()


@pytest.mark.parametrize('phase', ['begin', 'finish', 'all'])
def test_broken_optional_callback_never_changes_accepted_response_irq_or_timing(image, phase):
    calls = []
    def broken(current, *, observation):
        calls.append(current)
        if phase == 'all' or phase == current:
            raise RuntimeError('labelled unavailable observer')
    c, plain = controller(image, broken), controller(image)
    publish(c); publish(plain)
    assert c['model'].snapshot() == plain['model'].snapshot()
    assert c['irq'] == plain['irq'] and c['ticks'] == plain['ticks']
    assert 'unavailable' in calls


@pytest.mark.parametrize('callback', [True, 0, {}, [], 'callback'])
def test_noncallable_optional_hook_rejected_before_controller_use(image, callback):
    c = build_context(image)
    with pytest.raises(ValueError, match='publication observer'):
        sim.VirtualSIMCard(image, publication_observer=callback, **c['args'])
