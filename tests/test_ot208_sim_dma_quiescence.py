"""Read-only metadata proof; constructed receipts are not runtime admission."""
from copy import deepcopy
import gzip
import json
import os
from pathlib import Path

import pytest

from ot208 import sim_dma_quiescence as proof
from phoneemu.errors import Trap


@pytest.fixture(scope='module')
def evidence():
    supplied = os.environ.get('OT208_SIM_IDLE_FENCE_RUN')
    if not supplied:
        pytest.skip('external genuine pre-EMI-fence capture required')
    root = Path(supplied)
    d = json.loads((root / 'diagnostic.json').read_text())
    assert (d['instruction_admissions'], d['device_clock_ticks'], d['registers']['registers'][15]) == (
        102033962, 113559044, proof.FENCE_PC)
    run = json.loads((root / 'proof.json').read_text())
    assert run['source_changes'] == [] and run['guard_detach'] is False
    return root, dict(dma=d['dma_idle'], sim_dma=d['sim_dma'], card=d['virtual_sim_card'])


@pytest.fixture
def s(evidence):
    return deepcopy(evidence[1])


def status(s, **changed):
    # Synthetic receipt metadata, copied from the independently recorded real
    # W32 access. Production integration must seal it AFTER the native read;
    # a paused ED0 state cannot be made eligible by calling this test helper.
    values = dict(address=proof.STATUS_ADDRESS, width=4, value=0, pc=proof.STATUS_PC,
        instruction_clock=102033936, device_tick=113559018, ordinal=1)
    values.update(changed)
    return proof.capture_status_read(**s, **values)


def fence(s, receipt, **changed):
    # Board read callbacks run after the instruction admission; the clean
    # code-hook checkpoint is one admission earlier.
    values = dict(pc=proof.FENCE_PC, instruction_clock=102033963, device_tick=113559045)
    values.update(changed)
    return proof.fence_proof(receipt, **s, **values)


def test_actual_trace_contains_the_existing_native_word_read_and_exact_26_admission_join(evidence):
    root, s = evidence
    reads = []
    with gzip.open(root / 'trace.jsonl.gz', 'rt') as stream:
        for line in stream:
            row = json.loads(line); item = row.get('data', {})
            if row.get('category') == 'mmio' and item.get('address') == proof.STATUS_ADDRESS:
                reads.append(row)
    last = reads[-1]
    assert last['data'] == dict(address=proof.STATUS_ADDRESS, width=4, direction='read', value=0,
        pc=proof.STATUS_PC, task='bootstrap')
    assert (last['cpu'], last['device']) == (102033936, 113559018)
    assert s['dma']['accepted_dma_starts'] == len(s['sim_dma']['completed_transfers']) == 73
    assert s['card']['t0_commands'] == 72
    assert s['sim_dma']['completed_transfers'][-1]['completion_tick'] == 113540807
    assert 'stop_pc' not in s['sim_dma']['completed_transfers'][-1]


def test_constructed_receipt_matches_actual_fence_sources_without_claiming_stopped_dma(s):
    before = deepcopy(s)
    receipt = status(s)
    result = fence(s, receipt)
    assert result['tag'] == proof.TAG and result['completed_payload_transfers'] == 73
    assert result['native_cleaned_transfers'] == 72 and result['retained_start_word'] == 0x8000
    assert result['pending_card_response_deadline'] == 113588423
    assert result['native_status_read_ordinal'] == 1
    assert s == before
    assert s['dma']['global_status'] is None and s['dma']['known_quiet'] is False
    assert s['sim_dma']['registers']['0x80030518'] == 0x8000
    assert s['card']['pending_kind'] == 't0' and s['card']['next_deadline'] > 113559044


@pytest.mark.parametrize('change', [dict(address=0x80030004), dict(width=2), dict(width=True),
    dict(value=0x100), dict(value=False), dict(pc=proof.STATUS_PC+2), dict(ordinal=0),
    dict(ordinal=True), dict(instruction_clock=0), dict(device_tick=True)])
def test_only_exact_existing_status_read_metadata_can_be_sealed(s, change):
    before = deepcopy(s)
    with pytest.raises(Trap): status(s, **change)
    assert s == before


@pytest.mark.parametrize('bad', ['active', 'deadline', 'starts', 'old-idle', 'quiet-pending',
    'unfinished-quiet', 'lost-transfer', 'lost-configuration', 'completion', 'regress-clock',
    'prior-stop', 'prior-ack', 'last-stop', 'last-ack', 'last-start-word', 'control',
    'count', 'source', 'native-write-width', 'native-write-pc', 'setup-pair',
    'previous-hash', 'run-hash', 'last-payload', 'last-token', 'last-token-count',
    'old-token', 'recent-start', 'recent-request', 'recent-config-count',
    'card-command-count', 'card-irq', 'card-rx', 'card-wire', 'card-pending',
    'card-deadline', 'backend-only-count', 'first-payload', 'first-request',
    'second-payload', 'second-request', 'transfer-frame', 'card-tx-bool'])
def test_incomplete_changed_or_replayed_transfer_history_cannot_be_called_quiescent(s, bad):
    dma, engine, card = s['dma'], s['sim_dma'], s['card']
    rows = engine['completed_transfers']; writes = engine['captured_writes']
    tokens = card['dma_request']['later_requests']
    if bad == 'active': engine['active_transfer'] = deepcopy(rows[-1])
    elif bad == 'deadline': engine['next_deadline'] = 113559045
    elif bad == 'starts': dma['accepted_dma_starts'] -= 1
    elif bad == 'old-idle': dma.update(known_quiet=True, global_status=0)
    elif bad == 'quiet-pending': dma['quiet_stop_pending'] = True
    elif bad == 'unfinished-quiet': dma['quiet_ack_writes'] -= 1
    elif bad == 'lost-transfer': rows.pop(2)
    elif bad == 'lost-configuration': writes.pop(2)
    elif bad == 'completion': rows[-1]['completion_tick'] = rows[-1]['start_tick']
    elif bad == 'regress-clock': rows[-1]['start_tick'] = rows[-2]['completion_tick']-1
    elif bad == 'prior-stop': rows[0].pop('stop_pc')
    elif bad == 'prior-ack': rows[-2]['ack_pc'] += 2
    elif bad == 'last-stop': rows[-1]['stop_pc'] = proof.STOP_PC
    elif bad == 'last-ack': rows[-1]['ack_pc'] = proof.ACK_PC
    elif bad == 'last-start-word': engine['registers']['0x80030518'] = 0
    elif bad == 'control': rows[-1]['control'] |= 0x8000
    elif bad == 'count': engine['registers']['0x80030510'] = 3
    elif bad == 'source': writes[-3]['value'] += 1
    elif bad == 'native-write-width': writes[-1]['width'] = 2
    elif bad == 'native-write-pc': writes[-1]['pc'] += 2
    elif bad == 'setup-pair': rows[-2]['next_command_setup'].pop('configure_ack_pc')
    elif bad == 'previous-hash': rows[-2]['next_command_setup']['previous_transfer_sha256'] = '0'*64
    elif bad == 'run-hash': rows[-2]['next_command_setup']['run_request_sha256'] = '0'*64
    elif bad == 'last-payload': tokens[-1]['transferred_payload'] = '0000'
    elif bad == 'last-token': tokens[-1]['device_tick'] += 1
    elif bad == 'last-token-count': tokens.pop()
    elif bad == 'old-token': tokens[0]['command_serial'] = True
    elif bad == 'recent-start': dma['recent'].pop(-2)
    elif bad == 'recent-request': dma['recent'][-1]['native_request_sha256'] = '0'*64
    elif bad == 'recent-config-count': dma['recent'][-1]['native_configuration_writes'] -= 1
    elif bad == 'card-command-count': card['t0_commands'] += 1
    elif bad == 'card-irq': card['irq_asserted'] = True
    elif bad == 'card-rx': card['rx'] = [0x90]
    elif bad == 'card-wire': card['wire_remaining'] = 2
    elif bad == 'card-pending': card['pending_kind'] = None
    elif bad == 'card-deadline': card['next_deadline'] = 113559018
    elif bad == 'backend-only-count': card['card']['transactions'] += 1
    elif bad == 'first-payload': rows[0]['payload'] = '0000'
    elif bad == 'first-request': card['dma_request']['device_tick'] += 1
    elif bad == 'second-payload': rows[1]['payload'] = '00'*22
    elif bad == 'second-request': card['dma_request']['receive_request']['device_tick'] += 1
    elif bad == 'transfer-frame': rows[-1]['frame_sp'] = True
    elif bad == 'card-tx-bool': card['tx'][2] = False
    before = deepcopy(s)
    with pytest.raises(Trap): status(s)
    assert s == before


@pytest.mark.parametrize('bad', ['early', 'late', 'device-tick', 'wrong-pc', 'same-ordinal',
    'bool-ordinal', 'missing-source', 'extra-field', 'bool-source-count',
    'changed-history', 'card-future-event', 'cleared-start'])
def test_native_fence_join_requires_fresh_exact_receipt_and_unchanged_whole_sources(s, bad):
    receipt = status(s); changes = {}
    if bad == 'early': changes['instruction_clock'] = 102033962
    elif bad == 'late': changes['instruction_clock'] = 102033964
    elif bad == 'device-tick': changes['device_tick'] = 113559046
    elif bad == 'wrong-pc': changes['pc'] = proof.FENCE_PC+2
    elif bad == 'same-ordinal': changes['previous_ordinal'] = 1
    elif bad == 'bool-ordinal': receipt['ordinal'] = True
    elif bad == 'missing-source': receipt['source'].pop('card_sha256')
    elif bad == 'extra-field': receipt['guessed_status'] = 0
    elif bad == 'bool-source-count': receipt['source']['completed_payload_transfers'] = True
    elif bad == 'changed-history': s['dma']['global_status_reads'] += 1
    elif bad == 'card-future-event': s['card']['next_deadline'] += 1
    elif bad == 'cleared-start': s['sim_dma']['registers']['0x80030518'] = 0
    before = deepcopy(s), deepcopy(receipt)
    with pytest.raises(Trap): fence(s, receipt, **changes)
    assert (s, receipt) == before


def test_returned_views_are_detached_and_do_not_mint_additional_status_or_transfer_credit(s):
    receipt = status(s); before = deepcopy(s)
    returned = fence(s, receipt)
    returned['command_serial'] = 0
    receipt['source']['command_serial'] = 0
    assert s == before
    assert proof.completed_engine_source(**s, device_tick=113559044)['command_serial'] == 73
    assert s['dma']['accepted_dma_starts'] == s['sim_dma']['accepted_starts'] == 73
