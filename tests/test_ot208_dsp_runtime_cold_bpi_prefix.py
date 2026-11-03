"""Actual persisted cold prefix; no DSP reply or request-history import."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208 import dsp_runtime_request as runtime
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    firmware, path = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PERSISTENT_COLD_BPI_STATE')
    if not firmware or not path:
        pytest.skip('external exact image and genuine persisted-cold pre-command archive are required')
    path = Path(path)
    assert sha256(path.read_bytes()).hexdigest() == '6a49ac84a09b230b8e9fc2a0c47bfa967cece89fc9162d3a644fba3e9d0afced'
    manifest = json.loads((path.parent/'execution-source-manifest.json').read_text())
    assert manifest['source_changes_during_copy'] == manifest['frozen_source_changes'] == []
    settings = json.loads((path.parent/'diagnostic.json').read_text())['settings']
    profile = OT208Profile(**settings)
    assert profile.audio_cycle_policy == 'strict' and profile.sim_policy == 'virtual-no-atr'
    return firmware, path, profile


@pytest.fixture(scope='module')
def actual(evidence):
    m = savestates.load_state(OT208Machine(evidence[0], evidence[2]), evidence[1])
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (47349346, 94189320, runtime.REQUEST_PC)
    assert m.dsp_runtime_request.snapshot()['request_count'] == 0
    return m


@pytest.fixture
def source(actual):
    """Detached actual V27 pre-store sources for component negative tests only."""
    m, owner = actual, actual.dsp_runtime_request
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), regs=[m.cpu.reg(n) for n in range(16)],
        peer=deepcopy(owner._peer()), bsi=deepcopy(owner._bsi()), bpi=deepcopy(owner._bpi()),
        enables=deepcopy(owner._tdma_enables()), configuration=deepcopy(owner._mode_callbacks[0]()))
    assert f.bpi['immediate_output'] == 0
    def read(address, length):
        for begin, data in ((0, f.low), (0x08000000, f.image), (0x40000000, f.sram)):
            if begin <= address < address+length <= begin+len(data): return bytes(data[address-begin:address-begin+length])
        pytest.fail('cold prefix inspected an MMIO or unbounded source')
    f.model = runtime.DSPRuntimeRequestCapture(f.image, enabled=True, allow_job_batches=True,
        memory_read=read, registers=lambda n: f.regs[n], peer_snapshot=lambda: f.peer,
        bsi_snapshot=lambda: f.bsi, bpi_snapshot=lambda: f.bpi, tdma_enable_snapshot=lambda: f.enables,
        configuration_snapshot=lambda: f.configuration,
        fresh_mode_readback=lambda *a, **k: pytest.fail('command capture supplied a mode word or DSP result'))
    return f


def issue(f):
    return f.model.write_override(0x5000008A, 2, 3, pc=runtime.REQUEST_PC, sp=0x40005BAC)


def test_actual_complete_first_prefix_seals_absolute_history_without_rebasing(source):
    f = source
    before = deepcopy((f.bpi, f.bsi, f.peer, f.configuration)), bytes(f.low), bytes(f.sram)
    assert issue(f)
    state = f.model.snapshot()
    assert state['request_count'] == state['pending_request_count'] == 1
    proof = state['requests'][0]['bpi_prefix_proof']
    assert (proof['previous_data_writes'], proof['data_writes']) == (4, 9)
    assert proof['logical_serial'] == 1 and proof['receive_prefix_data_writes'] == 5
    assert proof['accounted_intervening_data_writes'] == proof['gap_after_logical_serial'] == 0
    assert (proof['initial_control_writes'], proof['initial_event_enable_writes'], proof['initial_opaque_enable_writes']) == (9, 21, 7)
    assert proof['native_initial_history_sha256'] == sha256(json.dumps(f.bpi['recent_writes'], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    assert all(type(value) in (str, int) for value in proof.values())
    assert (f.bpi, f.bsi, f.peer, f.configuration) == before[0] and (bytes(f.low), bytes(f.sram)) == before[1:]
    state['requests'][0]['bpi_prefix_proof']['initial_setup_data_writes'] = 0
    assert f.model.snapshot()['requests'][0]['bpi_prefix_proof']['initial_setup_data_writes'] == 4
    with pytest.raises(Trap, match='pending without an implemented DSP response'):
        f.model.read_override(0x500000B0, 2)


@pytest.mark.parametrize('kind', ['missing-prefix', 'missing-startup', 'extra-row', 'reordered', 'wrong-width', 'wrong-value',
    'bool-value', 'data-count', 'control-count', 'enable-count', 'opaque-count', 'active-bank', 'active-data',
    'immediate', 'job', 'job-credit', 'bsi-prefix', 'code'])
def test_missing_changed_or_extra_history_cannot_create_the_first_request(source, kind):
    f = source
    if kind == 'missing-prefix': f.bpi['recent_writes'].pop()
    elif kind == 'missing-startup': f.bpi['recent_writes'].pop(0)
    elif kind == 'extra-row': f.bpi['recent_writes'].insert(0, deepcopy(f.bpi['recent_writes'][0]))
    elif kind == 'reordered': f.bpi['recent_writes'][0], f.bpi['recent_writes'][1] = f.bpi['recent_writes'][1], f.bpi['recent_writes'][0]
    elif kind == 'wrong-width': f.bpi['recent_writes'][-1]['width'] = 4
    elif kind == 'wrong-value': f.bpi['recent_writes'][1]['value'] = 1
    elif kind == 'bool-value': f.bpi['recent_writes'][1]['value'] = False
    elif kind == 'data-count': f.bpi['data_writes'] = 8
    elif kind == 'control-count': f.bpi['control_writes'] += 1
    elif kind == 'enable-count': f.bpi['event_enable_writes'] -= 1
    elif kind == 'opaque-count': f.bpi['opaque_enable_writes'] = True
    elif kind == 'active-bank': f.bpi['petev'] = 1
    elif kind == 'active-data': f.bpi['active_slots'][0] = 0
    elif kind == 'immediate': f.bpi['immediate_output'] = 1
    elif kind == 'job': f.low[runtime.JOB] ^= 1
    elif kind == 'job-credit': f.low[runtime.JOB+0x1C] ^= 1
    elif kind == 'bsi-prefix': f.bsi['passive_timed_slot_configuration']['control_write_count'] = 0
    else: f.image = f.image[:0x1927B6]+b'\0\0'+f.image[0x1927B8:]
    with pytest.raises(Trap): issue(f)
    assert f.model.snapshot()['request_count'] == 0


def test_normal_machine_executes_original_first_command_and_roundtrips_complete_history(actual, evidence, tmp_path):
    m = savestates.load_state(OT208Machine(evidence[0], evidence[2]), evidence[1])
    before = deepcopy(m.bpi.snapshot())
    storage = deepcopy(m.security.nvram_codec.snapshot())
    assert m.run(1, quantum=1) == 'budget_exhausted'
    state = m.dsp_runtime_request.snapshot()
    assert state['request_count'] == 1 and state['requests'][0]['bpi_prefix_proof']['data_writes'] == 9
    assert m.bpi.snapshot() == before and m.security.nvram_codec.snapshot() == storage
    assert m.cpu.reg(15) == runtime.REQUEST_PC+2
    assert m.virtual_receive_underflow.snapshot()['issued_test_words'] == 0
    archive = tmp_path/'actual-first-persistent-command.ppst'
    savestates.save_state(m, archive)
    restored = savestates.load_state(OT208Machine(evidence[0], evidence[2]), archive)
    assert compare(m, restored)['equal']
    assert restored.dsp_runtime_request.snapshot() == state


def synthetic_prefix(source, serial, *, gap=False, accounted=0, previous_gap=0):
    """Pure future predicate fixture; never passed to native request admission."""
    f = source
    assert issue(f)
    first = deepcopy(f.model._requests[0])
    last = deepcopy(first)
    last.update(sequence=serial, logical_serial=serial, batch=serial//4, slot=3, queue_ring_index=3,
        address=runtime.COMMAND_SLOTS[3], queue_producer=serial, queue_consumer=serial)
    last['native_job'].update(issued=serial, consumed=serial, issue_limit=serial, issue_index=0, consume_index=0)
    last['bpi_data_words'] = {0x80230004+4*n: 0 for n in (12, 13, 14, 15, 38)}
    last['bpi_prefix_proof'].update(logical_serial=serial, data_writes=4+5*serial+accounted,
        accounted_intervening_data_writes=accounted, gap_after_logical_serial=previous_gap)
    f.model._requests = [first]+[None]*(serial-2)+[last]
    state, words = deepcopy(f.bpi), {0x80230004+4*n: 0 for n in (0, 1, 2, 3, 35)}
    total_accounted = accounted+int(gap)
    state.update(data_writes=last['bpi_prefix_proof']['data_writes']+5+int(gap), control_writes=9+3*total_accounted,
        event_enable_writes=21+6*total_accounted, opaque_enable_writes=7+2*total_accounted)
    state['recent_writes'] = f.model._bpi_store_rows(words)
    if gap:
        state['recent_writes'] = f.model._bpi_store_rows(last['bpi_data_words'])+[
            dict(address=a, width=w, value=v) for a,w,v in runtime.BPI_CREDIT_GAP]+state['recent_writes']
    job = dict(address=runtime.JOB, issued=serial+4, consumed=serial, issue_limit=serial+runtime.JOB_WRAP,
        issue_index=4, consume_index=0)
    return f.model, state, words, job


def test_next_prefix_requires_five_fresh_outputs_from_the_retained_actual_first_anchor(source):
    f = source
    assert issue(f)
    words = {0x80230004+4*n: 0 for n in (4, 5, 6, 7, 36)}
    current = deepcopy(f.bpi)
    current.update(data_writes=14, recent_writes=f.model._bpi_store_rows(words))
    proof = f.model._bpi_prefix_proof(current, words, 1, None)
    assert (proof['previous_data_writes'], proof['data_writes'], proof['logical_serial']) == (9, 14, 2)
    assert proof['native_initial_history_sha256'] == f.model._requests[0]['bpi_prefix_proof']['native_initial_history_sha256']
    current['data_writes'] += 1
    with pytest.raises(Trap): f.model._bpi_prefix_proof(current, words, 1, None)


@pytest.mark.parametrize('serial,accounted,previous_gap', [(548, 0, 0), (1096, 1, 548), (1644, 2, 1096), (2192, 3, 1644)])
def test_exact_existing_credit_gap_uses_the_sealed_absolute_initial_counts_synthetic_only(source, serial, accounted, previous_gap):
    model, state, words, job = synthetic_prefix(source, serial, gap=True, accounted=accounted, previous_gap=previous_gap)
    proof = model._bpi_prefix_proof(state, words, serial, job)
    assert proof['data_writes'] == proof['previous_data_writes']+6
    assert proof['initial_setup_data_writes'] == 4 and proof['accounted_intervening_data_writes'] == accounted+1
    assert proof['gap_after_logical_serial'] == serial


@pytest.mark.parametrize('kind', ['lost-first', 'changed-first', 'first-job', 'changed-cursor', 'lost-cursor',
    'counter-gap', 'control-gap', 'changed-gap', 'new-job', 'terminal'])
def test_missing_replaced_baseline_or_unproved_output_gap_stays_diagnostic(source, kind):
    serial = 2740 if kind == 'terminal' else 548
    model, state, words, job = synthetic_prefix(source, serial, gap=True)
    if kind == 'lost-first': model._requests[0]['bpi_prefix_proof'].clear()
    elif kind == 'changed-first': model._requests[0]['bpi_prefix_proof']['initial_setup_data_writes'] = 3
    elif kind == 'first-job': model._requests[0]['native_job']['issued'] = 8
    elif kind == 'changed-cursor': model._requests[-1]['bpi_prefix_proof']['native_initial_history_sha256'] = '0'*64
    elif kind == 'lost-cursor': model._requests[-1].pop('bpi_prefix_proof')
    elif kind == 'counter-gap': state['data_writes'] += 1
    elif kind == 'control-gap': state['control_writes'] -= 1
    elif kind == 'changed-gap': state['recent_writes'][-10]['value'] ^= 1
    elif kind == 'new-job': job['address'] += 4
    with pytest.raises(Trap): model._bpi_prefix_proof(state, words, serial, job)
