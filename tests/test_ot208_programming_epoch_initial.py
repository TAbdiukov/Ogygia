"""Actual fifth Wood request; mutations below are isolated metadata/RAM fixtures."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.dsp_upsample_fir_copy import SOURCE, DESTINATION, STORE_PC, FRAME_SP
from ot208.virtual_wt_stop_service import _digest
from ot208 import programming_epoch_request as owned
from tests import test_ot208_native_audio_programming_epoch as legacy


@pytest.fixture(scope='module')
def actual():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PROGRAMMING_INITIAL_EPOCH_STATE')
    if not fw or not value:
        pytest.skip('external image and genuine original-order fifth pre-FIR archive required')
    path = Path(value)
    assert sha256(path.read_bytes()).hexdigest() == '9c7dedbf619f9d32b1d9676d528ab7d81bd148d7afdf75a5984865cc5d219c23'
    profile = OT208Profile(**json.loads((path.parent / 'diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(fw, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212039058, 393240052, STORE_PC)
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 10
    return m


@pytest.fixture
def fixture(actual):
    return legacy.native_fixture.__wrapped__(actual)


@pytest.mark.parametrize('transport_word', [0x0000157A, 0x0001157A])
def test_med_play_id_is_the_declared_halfword(transport_word):
    header = [0x00412425, transport_word, 0x12820, 0]
    assert owned._play_ilm(header, 0x12820)
    assert not owned._play_ilm(header, 0x12824)
    header[1] ^= 1
    assert not owned._play_ilm(header, 0x12820)


def test_actual_first_native_store_owns_full36_without_changing_source_histories(fixture):
    f = fixture
    before = deepcopy((f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe, f.backing))
    assert legacy.issue_first(f)
    request = f.owner._request
    proof = request[owned.KEY]
    assert proof['tag'] == owned.TAG and proof['cycle_serial'] == 5
    assert proof['handle_address'] == 0x127D8 and proof['med_request_address'] == 0x12820
    assert proof['request_words'] == list(struct.unpack('<9I', bytes(f.low[0x12820:0x12844])))
    assert proof['previous_programming_sha256'] == f.wt['request']['parents']['programming']
    assert f.owner._native_am_cursor == 8 and f.owner._native_am_slot == 0x45BBC
    assert f.owner.snapshot()['native_queue_baseline']['register_queue_words'][:2] == [8, 7]
    assert len(f.owner._fir._writes) == 1
    assert (f.previous, f.wt, f.off, f.shutdown, f.analog, f.afe, f.backing) == before
    f.owner.validate_state()


def test_actual_native_sixteen_fir_and_four_med_accesses_keep_all_guest_ram(fixture):
    legacy.test_original_fifth_fir_and_med_execute_exact_native_16_plus4_accesses(fixture)


@pytest.mark.parametrize('offset', [0, 2, 4, 8, 12, 16, 20, 24, 28, 30, 32, 33, 34])
def test_semantic_native_packet_bytes_cannot_be_changed(fixture, offset):
    f = fixture
    f.low[0x12820 + offset] ^= 1
    with pytest.raises(Trap):
        legacy.issue_first(f)
    assert f.owner._request is None and f.owner._fir._writes == []


@pytest.mark.parametrize('offset', [1, 5, 6, 7, 17, 18, 19, 29, 35])
def test_labelled_synthetic_padding_is_qualified_then_owned_exactly(fixture, offset):
    f = fixture
    f.low[0x12820 + offset] ^= 0x53
    assert legacy.issue_first(f)
    proof = f.owner._request[owned.KEY]
    assert struct.pack('<9I', *proof['request_words']) == bytes(f.low[0x12820:0x12844])
    f.low[0x12820 + offset] ^= 1
    f.regs[0], f.regs[1], f.regs[2] = 14, SOURCE + 4, DESTINATION + 2
    f.regs[3] = int.from_bytes(f.owner._fir._source[2:4], 'little')
    with pytest.raises(Trap):
        f.owner.write_override(DESTINATION + 2, 2, f.regs[3], pc=STORE_PC, sp=FRAME_SP)
    assert len(f.owner._fir._writes) == 1


@pytest.mark.parametrize('bad', ['previous-descriptor', 'previous-word', 'previous-parent', 'stop-address',
    'open-address', 'open-pc', 'parent-hash', 'registry', 'player', 'med-pointer', 'ilm', 'frame', 'width'])
def test_actual_ancestry_frame_and_native_first_store_remain_required(fixture, bad):
    f = fixture
    if bad == 'previous-descriptor': del f.previous['vbi'][-1]['captured_native_request']['initial_followup_request']
    elif bad == 'previous-word': f.previous['vbi'][-1]['captured_native_request']['initial_followup_request']['request_words'][0] ^= 1
    elif bad == 'previous-parent': f.previous['vbi'][-1]['predecessor_history_sha256'] = '0' * 64
    elif bad == 'stop-address': f.wt['request']['address'] = 0x12749
    elif bad == 'open-address': f.wt['invalidating_stop_write']['address'] = 0x12749
    elif bad == 'open-pc': f.wt['invalidating_stop_write']['pc'] += 2
    elif bad == 'parent-hash': f.wt['request']['parents']['programming'] = '0' * 64
    elif bad == 'registry': f.low[0x6B624] ^= 4
    elif bad == 'player': f.low[0x127D8 + 0x18] ^= 1
    elif bad == 'med-pointer': f.low[FRAME_SP + 0xA4] ^= 4
    elif bad == 'ilm': f.low[0x28078] ^= 1
    elif bad == 'frame': f.low[FRAME_SP + 0xB4] ^= 1
    with pytest.raises(Trap):
        f.owner.write_override(DESTINATION, 4 if bad == 'width' else 2, 0x88, pc=STORE_PC, sp=FRAME_SP)
    assert f.owner._request is None and f.owner._fir._writes == []


@pytest.mark.parametrize('bad', ['missing', 'padding', 'bool', 'source', 'request-parent', 'history-drop'])
def test_retained_owned_request_cannot_be_dropped_or_reinterpreted(fixture, bad):
    f = fixture
    assert legacy.issue_first(f)
    proof = f.owner._request[owned.KEY]
    if bad == 'missing': del f.owner._request[owned.KEY]
    elif bad == 'padding': proof['request_words'][0] ^= 0x100
    elif bad == 'bool':
        proof['request_words'][5] = False
        proof['evidence_sha256'] = _digest({k: v for k, v in proof.items() if k != 'evidence_sha256'})
    elif bad == 'source': proof['source_stop_request_sha256'] = '0' * 64
    elif bad == 'request-parent': f.owner._request['predecessor_history_sha256'] = '0' * 64
    elif bad == 'history-drop': f.owner._fir._writes = []
    with pytest.raises(Trap):
        f.owner.validate_state()


def test_retained_proof_never_rereads_expired_med_packet_or_ilm(fixture):
    f = fixture
    assert legacy.issue_first(f)
    def expired(*args):
        pytest.fail('retained validator reread guest RAM or registers')
    f.owner._fir._read = f.owner._regs = expired
    f.owner.validate_state()


@pytest.mark.parametrize('packet_id,context_id', [(5,4),(0x105,5),(5,0x105)])
def test_native_u16_identifier_mismatch_or_stale_context_is_not_truncated(fixture, packet_id, context_id):
    f = fixture
    context=struct.unpack_from('<I',f.low,0x8330)[0]
    struct.pack_into('<H',f.low,0x12820+0x1E,packet_id)
    struct.pack_into('<H',f.low,context+0x18,context_id)
    with pytest.raises(Trap):
        legacy.issue_first(f)
    assert f.owner._request is None and f.owner._fir._writes == []


def test_labelled_synthetic_identifier_is_owned_data_not_a_magic_uid_allowlist(fixture):
    f = fixture
    context=struct.unpack_from('<I',f.low,0x8330)[0]
    # Isolated data-decoder fixture for this same request; not a future native
    # job, hardware reply, callback dispatch or runtime acceptance claim.
    struct.pack_into('<H',f.low,0x12820+0x1E,0x105)
    struct.pack_into('<H',f.low,context+0x18,0x105)
    reads=[]
    original=f.owner._fir._read
    def read(a,n):
        reads.append((a,n))
        return original(a,n)
    f.owner._fir._read=read
    assert legacy.issue_first(f)
    assert f.owner._request[owned.KEY]['request_words'][7]>>16 == 0x105
    assert (context+0x18,2) in reads and (context+0x18,1) not in reads


@pytest.fixture(scope='module')
def legacy_actual():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_PROGRAMMING_EPOCH_STATE')
    if not fw or not value:
        pytest.skip('external historical B fifth-programming archive required')
    path = Path(value)
    profile = OT208Profile(**json.loads((path.parent / 'diagnostic.json').read_text())['settings'])
    return load_state(OT208Machine(fw, profile), path)


@pytest.mark.parametrize('phase', ['first-store', 'native16-med4'])
def test_real_legacy_b_source_keeps_old_baseline_labels_and_record_shape(legacy_actual, phase):
    f = legacy.native_fixture.__wrapped__(legacy_actual)
    if phase == 'first-store':
        legacy.test_actual_wrapped_baseline_is_captured_only_by_the_fresh_native_first_store(f)
        assert owned.KEY not in f.owner._request
    else:
        legacy.test_original_fifth_fir_and_med_execute_exact_native_16_plus4_accesses(f)
