"""WT5 from owned program5/Tone4; no reused MED packet admission."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.virtual_wt_stop_cycle import VirtualWTStopCycle
from ot208.virtual_wt_stop_service import STOP_PC, STOP_COMMIT_PC
from ot208.programming_epoch_request import KEY
from ot208 import wt_cycle_object
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests import test_ot208_virtual_wt_stop_cycle as legacy
from tests.test_ot208_wt_cycle_registered import request
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_WT_STOP_OWNED_FOLLOWUP_STATE')
    if not fw or not value:
        pytest.skip('external image and genuine released-digit2 pre-WT5 archive required')
    p = Path(value)
    assert sha256(p.read_bytes()).hexdigest() == 'c128a16ecf19497cbc89468b008c01766489e7461cf4080031cbbeec64795611'
    return fw, OT208Profile(**json.loads((p.parent/'diagnostic.json').read_text())['settings']), p


@pytest.fixture(scope='module')
def actual(evidence):
    m = load_state(OT208Machine(evidence[0], evidence[1]), evidence[2])
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212424808, 397299867, 0x080E90C4)
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 12
    return m


@pytest.fixture
def fixture(actual):
    f = legacy.fixture.__wrapped__(actual)
    f.stops.append(deepcopy(actual.virtual_wt_stop_cycle.snapshot()))
    f.starts.append(deepcopy(actual.virtual_keytone_epoch.snapshot()))
    f.sources['native_audio_programming_cycle'] = deepcopy(actual.native_audio_programming_epoch.snapshot())
    f.kwargs.update(completed_stop_snapshots=tuple(lambda n=n: f.stops[n] for n in range(4)),
        completed_start_snapshots=tuple(lambda n=n: f.starts[n] for n in range(4)))
    f.owner = VirtualWTStopCycle(f.image, **f.kwargs)
    f.cpu.emu_start(0x080E90C5, STOP_PC, count=8)
    assert f.cpu.reg_read(legacy.REGS[15]) == STOP_PC
    return f


def test_actual_native_stop_owns_program5_and_preserves_all_previous_budgets(fixture):
    f = fixture
    before = deepcopy((f.stops, f.starts, f.sources))
    proof = wt_cycle_object.descriptor(f.owner)
    assert proof['request_words'][7] >> 16 == 5
    # The currently owned next MED request already contains ordinary UID6.
    assert int.from_bytes(f.cpu.mem_read(0x1283E, 2), 'little') == 6
    request(f)
    state = f.owner.snapshot()
    assert state['cycle_serial'] == 5 and state['request']['cycle_serial'] == 5
    assert state['request']['address'] == 0x127D9 and state['am_cursor_before'] == 9
    assert state['shutdown_slot'] == 0x45BC4 and state['issued_notifications'] == 0
    assert not f.owner.enabled and not f.owner.advance() and f.pulses == []
    assert (f.stops, f.starts, f.sources) == before
    expected = bytearray(f.low); expected[0x127D9] = 1
    assert bytes(f.cpu.mem_read(0, len(expected))) == expected
    assert bytes(f.cpu.mem_read(0x40000000, len(f.sram))) == f.sram


@pytest.mark.parametrize('kind', ['descriptor', 'descriptor-byte', 'descriptor-type', 'descriptor-hash',
    'dual-descriptor', 'program-source', 'program-serial', 'stop-parent', 'start-budget', 'start-accepted',
    'start-wait', 'start-order', 'start-cursor', 'old-budget', 'old-clear', 'old-clear-type'])
def test_missing_or_changed_owned_predecessor_cannot_mint_a_new_request(fixture, kind):
    f = fixture;program = f.sources['native_audio_programming_cycle'];proof = program['captured_native_request'][KEY]
    if kind == 'descriptor': del program['captured_native_request'][KEY]
    elif kind == 'descriptor-byte': proof['request_words'][7] ^= 0x10000
    elif kind == 'descriptor-type': proof['frame_words'][0] = True
    elif kind == 'descriptor-hash': proof['evidence_sha256'] = '0' * 64
    elif kind == 'dual-descriptor': program['captured_native_request']['initial_followup_request'] = deepcopy(proof)
    elif kind == 'program-source': program['predecessor_history_sha256'] = '0' * 64
    elif kind == 'program-serial': program['cycle_serial'] = 4
    elif kind == 'stop-parent': f.stops[-1]['request']['parents']['programming'] = '0' * 64
    elif kind == 'start-budget': f.starts[-1]['issued_start_replies'] = 0
    elif kind == 'start-accepted': f.starts[-1]['accepted_native_store'] = None
    elif kind == 'start-wait': f.starts[-1]['native_sleep_return']['kernel_clock'] -= 1
    elif kind == 'start-order': f.starts[-1]['request']['write_ordinal'] = f.starts[-2]['request']['write_ordinal']
    elif kind == 'start-cursor': f.starts[-1]['observed_absolute_writes'] -= 1
    elif kind == 'old-budget': f.stops[0]['issued_notifications'] = 6
    elif kind == 'old-clear': f.stops[1]['captured_native_stop_clear']['address'] = 0x12749
    else: f.stops[1]['captured_native_stop_clear']['value'] = False
    if kind == 'old-budget':
        assert not f.owner.observe_native_instruction(STOP_PC)
    else:
        with pytest.raises(Trap):
            f.owner.observe_native_instruction(STOP_PC)
    assert f.owner._request is None and f.pulses == []


@pytest.mark.parametrize('address', [0x6B624, 0x127D8+0x14, 0x127D8+0x18, 0x1C9EC,
    0x1C54C+0x234, 0x6B63C, 0x6B578, 0x27FE4+0x24, 0x27FE4+0x64, 0x45B7C, 0x45BB4, STOP_PC])
def test_native_context_and_original_code_still_guard_the_actual_request(fixture, address):
    f = fixture
    old = bytes(f.cpu.mem_read(address, 1)); f.cpu.mem_write(address, bytes([old[0] ^ 1]))
    with pytest.raises(Trap):
        f.owner.observe_native_instruction(STOP_PC)
    assert f.owner._request is None and f.pulses == []


def test_reused_current_packet_and_ilm_are_never_read_as_old_owned_request(fixture):
    f = fixture;read = f.owner._read
    def bounded(a, n):
        assert not any(a < b + w and b < a + n for b, w in ((0x12820, 36), (0x28078, 16)))
        return read(a, n)
    f.owner._read = bounded
    request(f)
    assert f.owner._request['address'] == 0x127D9
    f.owner._read = lambda *args: pytest.fail('retained WT5 validation reread expired ordinary memory')
    f.owner.validate_state()


@pytest.mark.parametrize('kind', ['pre', 'address', 'type', 'parents', 'slot', 'queue'])
def test_retained_request_cannot_drop_or_rebase_its_actual_source(fixture, kind):
    f = fixture;request(f)
    if kind == 'pre': f.owner._pre = None
    elif kind == 'address': f.owner._request['address'] = 0x12749
    elif kind == 'type': f.owner._request['cycle_serial'] = True
    elif kind == 'parents': f.owner._request['parents'] = {}
    elif kind == 'slot': f.owner._am_slot += 8
    else: f.owner._register_queue_before = bytes(40)
    with pytest.raises(Trap):
        f.owner.validate_state()


@pytest.fixture(scope='module')
def settled(evidence, tmp_path_factory):
    fw, profile, path = evidence
    m = load_state(OT208Machine(fw, profile), path)
    prefix = deepcopy([(row.stop.snapshot()['request'], row.stop.snapshot()['virtual_inputs'],
        row.tone.snapshot()['request'], row.tone.snapshot()['native_sleep_return'],
        row.tone.snapshot()['start_reply']) for row in m.audio_runtime_epochs.epochs])
    def stop(cpu, pc, size, user):
        if m.pending is None:
            m.pending = ('stop', 'owned_fifth_before_opaque_clear'); cpu.emu_stop()
    h = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080D9856, end=0x080D9856)
    try:
        for _ in range(60):
            reason = m.run(1, quantum=10000)
            if reason != 'budget_exhausted': break
        assert reason == 'owned_fifth_before_opaque_clear'
    finally:
        m.uc.hook_del(h)
    assert len(m.audio_runtime_epochs.epochs) == 2 and m.audio_runtime_epochs.active.serial == 5
    assert [(row.stop.snapshot()['request'], row.stop.snapshot()['virtual_inputs'],
        row.tone.snapshot()['request'], row.tone.snapshot()['native_sleep_return'],
        row.tone.snapshot()['start_reply']) for row in m.audio_runtime_epochs.epochs[:-1]] == prefix
    p = tmp_path_factory.mktemp('actual-owned-WT5')/'before-clear.ppst'
    save_state(m, p)
    return m, p


def test_installed_fresh_seven_notifications_and_actual_native_839_keep_old_rows(settled):
    m, p = settled;stop = m.virtual_wt_stop_cycle
    assert stop.cycle_serial == 5 and stop._request['address'] == 0x127D9
    assert stop._event == stop._completed == stop._stage == 7 and len(stop._inputs) == 7
    assert stop._shutdown_enqueue['cursor_before'] == 9 and stop._shutdown_dequeue['cursor'] == 10
    assert stop._vbi_stop == dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    assert not stop._native_state2 and not m.opaque_audio_off_cycle._issued
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 12
    assert m.virtual_sim_card.snapshot()['t0_commands'] == m.sim_dma.snapshot()['accepted_starts'] == 139


def test_installed_complete_state_rebinds_actual_active_and_retired_watches(evidence, settled):
    m, p = settled
    r = load_state(OT208Machine(evidence[0], evidence[1]), p)
    eq = compare(m, r)
    assert eq['equal'], eq['differences']
    assert r._wt_stop_cycle_stop_hook[0] == 0x127D9
    assert r.virtual_wt_stop_cycle is r.audio_runtime_epochs.active.stop
    previous = r._wt_stop_cycle_stop_hook
    r.rebind_wt_stop_cycle_write_hook()
    assert r._wt_stop_cycle_stop_hook == previous
