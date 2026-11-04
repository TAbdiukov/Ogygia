"""Actual fourth start after program5; mutations are detached proof fixtures."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208 import keytone_epoch_request as owned
from ot208.programming_epoch_request import KEY
from ot208.virtual_keytone_start import ADDRESS, IDLE_PC, FRAME_SP, SLEEP_CALL
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.test_ot208_virtual_keytone_epoch import build_native_fixture
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_INITIAL_EPOCH_STATE')
    if not fw or not value:
        pytest.skip('external firmware and genuine original-order fourth-tone E6 archive required')
    path = Path(value)
    assert sha256(path.read_bytes()).hexdigest() == '99c032d5ff16704914fed36f9da8ad9a931fa270b654051b5019602fe1c317cf'
    profile = OT208Profile(**json.loads((path.parent / 'diagnostic.json').read_text())['settings'])
    return fw, profile, path


@pytest.fixture(scope='module')
def actual(evidence):
    m = load_state(OT208Machine(evidence[0], evidence[1]), evidence[2])
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212043142, 393391099, IDLE_PC)
    return m


@pytest.fixture
def fixture(actual):
    return build_native_fixture(actual)


def idle(f):
    return f.owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP)


def test_actual_owned_packet_and_spent_sources_grant_only_one_idle(fixture):
    f = fixture
    before = deepcopy((f.program, f.shutdown, f.analog, f.stop, f.prior_stops, f.prior_starts, f.initial, f.afe))
    proof = owned.descriptor(f.owner)
    assert proof['handle_address'] == 0x127D8 and proof['med_request_address'] == 0x12820
    assert proof['request_words'][7] >> 16 == 5
    assert idle(f) == 0
    assert f.owner.snapshot()['issued_test_inputs'] == 1 and f.owner._request is None
    assert f.word == (3, 0xFFFF)
    assert (f.program, f.shutdown, f.analog, f.stop, f.prior_stops, f.prior_starts, f.initial, f.afe) == before
    f.owner.validate_state()
    with pytest.raises(Trap):
        idle(f)


@pytest.mark.parametrize('offset', [0, 1, 5, 7, 16, 17, 19, 28, 29, 30, 31, 35])
def test_every_owned_semantic_or_padding_byte_remains_live_exact(fixture, offset):
    f = fixture
    f.low[0x12820 + offset] ^= 1
    with pytest.raises(Trap):
        idle(f)
    assert f.owner._idle is f.owner._request is None


@pytest.mark.parametrize('kind', ['descriptor', 'descriptor-type', 'source', 'registry', 'player',
    'callback', 'frame-player', 'frame-packet', 'frame-ilm', 'null-channel', 'ring', 'asset',
    'prior-target', 'prior-bool-target', 'prior-budget', 'current-target', 'queue', 'word-mask', 'width', 'pc'])
def test_wrong_actual_source_cannot_grant_credit(fixture, kind):
    f = fixture
    if kind == 'descriptor': del f.program['captured_native_request'][KEY]
    elif kind == 'descriptor-type': f.program['captured_native_request'][KEY]['request_words'][0] = True
    elif kind == 'source': f.program['predecessor_history_sha256'] = '0' * 64
    elif kind == 'registry': struct.pack_into('<I', f.low, 0x6B624, 0x12748)
    elif kind == 'player': f.low[0x127D8] = 2
    elif kind == 'callback': f.low[0x127D8 + 0x18] ^= 1
    elif kind == 'frame-player': f.low[FRAME_SP + 0x14] ^= 1
    elif kind == 'frame-packet': f.low[FRAME_SP + 0x94] ^= 1
    elif kind == 'frame-ilm': f.low[FRAME_SP + 0x9C] ^= 1
    elif kind == 'null-channel': f.low[0x1C54C + 0x234] = 1
    elif kind == 'ring': f.low[0x6B578] = 2
    elif kind == 'asset': f.low[0x1C9EC] ^= 1
    elif kind == 'prior-target': f.prior_stops[0]['invalidating_stop_write']['address'] = 0x12749
    elif kind == 'prior-bool-target': f.prior_stops[0]['request']['address'] = True
    elif kind == 'prior-budget': f.prior_starts[1]['issued_test_inputs'] = 0
    elif kind == 'current-target': f.stop['invalidating_stop_write']['address'] = 0x12749
    elif kind == 'queue': f.low[0x45BB4] ^= 1
    elif kind == 'word-mask': f.word = (3, 1)
    with pytest.raises(Trap):
        f.owner.read_override(ADDRESS, 1 if kind == 'width' else 2,
            pc=IDLE_PC + (2 if kind == 'pc' else 0), sp=FRAME_SP)
    assert f.owner._idle is f.owner._request is None


def test_disabled_or_unrelated_reader_is_unmutating(fixture):
    f = fixture
    f.owner.enabled = False
    before = f.owner.snapshot()
    assert idle(f) is None
    assert f.owner.read_override(ADDRESS + 2, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert f.owner.snapshot() == before


def test_retained_validation_uses_owned_descriptor_without_expired_memory(fixture):
    f = fixture
    assert idle(f) == 0
    before = f.owner.snapshot()
    f.owner._read = lambda *args: pytest.fail('retained fourth-start validation read expired native RAM')
    f.owner.validate_state()
    assert f.owner.snapshot() == before
    f.program['captured_native_request'][KEY]['request_words'][7] ^= 0x10000
    with pytest.raises(Trap):
        f.owner.validate_state()


@pytest.mark.parametrize('field,value', [('_parents', None), ('_parents', 'x' * 64),
    ('_frame_hash', None), ('_frame_hash', 'x' * 64)])
def test_retained_admission_cannot_lose_original_seals(fixture, field, value):
    f = fixture
    assert idle(f) == 0
    setattr(f.owner, field, value)
    with pytest.raises(Trap):
        f.owner.validate_state()


def test_normal_machine_executes_idle_fresh_store_poll_and_actual_first_sleep(evidence, tmp_path):
    m = load_state(OT208Machine(evidence[0], evidence[1]), evidence[2])
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    old = deepcopy((m.keypad.snapshot(), m.virtual_sim_card.snapshot(), m.sim_dma.snapshot()))
    old_starts = [{k: v for k, v in f().items() if k not in ('invalidating_native_write',
        'observed_absolute_writes')} for f in m.virtual_keytone_epoch._prior_starts]
    old_budgets = [(f()['issued_notifications'], len(f()['virtual_inputs'])) for f in m.virtual_keytone_epoch._prior_stops]
    def stop(cpu, pc, size, user):
        if m.pending is None:
            m.pending = ('stop', 'actual_fourth_first_sleep')
            cpu.emu_stop()
    h = m.uc.hook_add(UC_HOOK_CODE, stop, begin=SLEEP_CALL, end=SLEEP_CALL)
    try:
        assert m.run(1, quantum=64) == 'actual_fourth_first_sleep'
    finally:
        m.uc.hook_del(h)
    o = m.virtual_keytone_epoch
    assert o._pre is not None and o._accepted_request == o._request and o._request_commit is not None
    assert o._initial_poll is not None and o._sleep_call is not None
    assert o._sleep_return is o._reply is None and o.snapshot()['issued_test_inputs'] == 1
    assert o._request['write_ordinal'] == o._idle['write_baseline'] + 1
    assert old_budgets == [(f()['issued_notifications'], len(f()['virtual_inputs'])) for f in o._prior_stops]
    assert (m.keypad.snapshot(), m.virtual_sim_card.snapshot(), m.sim_dma.snapshot()) == old
    assert [{k: v for k, v in f().items() if k not in ('invalidating_native_write',
        'observed_absolute_writes')} for f in o._prior_starts] == old_starts
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert not m.keypad.pressed and m.diagnostic_memory_read(0x42E38, 2) == b'\x07\x08'
    target = tmp_path / 'actual-fourth-first-sleep.ppst'
    save_state(m, target)
    r = load_state(OT208Machine(evidence[0], evidence[1]), target)
    eq = compare(m, r)
    assert eq['equal'], eq['differences']


def test_legacy_b_idle_retains_its_original_shape_and_fixed_source():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_EPOCH_IDLE_STATE')
    if not fw or not value:
        pytest.skip('external genuine legacy fourth-tone archive required')
    path = Path(value)
    diagnostic = next(p for p in (path.parent / 'diagnostic.json', path.parent / 'boundary-diagnostic.json') if p.exists())
    m = load_state(OT208Machine(fw, OT208Profile(**json.loads(diagnostic.read_text())['settings'])), path)
    f = build_native_fixture(m)
    before_keys = set(f.owner.snapshot())
    assert owned.descriptor(f.owner) is None and idle(f) == 0
    assert set(f.owner.snapshot()) == before_keys and KEY not in f.owner._idle


@pytest.fixture(scope='module')
def early_evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PROGRAMMING_INITIAL_EPOCH_STATE')
    if not fw or not value:
        pytest.skip('external genuine original-order pre-FIR5 archive required')
    p = Path(value)
    assert sha256(p.read_bytes()).hexdigest() == '9c7dedbf619f9d32b1d9676d528ab7d81bd148d7afdf75a5984865cc5d219c23'
    profile = OT208Profile(**json.loads((p.parent/'diagnostic.json').read_text())['settings'])
    return fw, profile, p


@pytest.fixture(scope='module')
def actual_early(early_evidence):
    return load_state(OT208Machine(early_evidence[0], early_evidence[1]), early_evidence[2])


def test_genuine_before_program5_can_wait_unissued_and_roundtrip_without_adopting_a_request(early_evidence, actual_early, tmp_path):
    m = actual_early;owner = m.virtual_keytone_epoch
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212039058, 393240052, 0x080D97C4)
    assert m.native_audio_programming_epoch._request is None and m.native_audio_programming_epoch._fir._writes == []
    before = owner.snapshot()
    assert owned.descriptor(owner) is None and not owner._ready()
    # An isolated provider query has no credit before the actual producer.
    assert owner.read_override(ADDRESS, 2, pc=IDLE_PC, sp=FRAME_SP) is None
    assert owner.snapshot() == before and owner.snapshot()['issued_test_inputs'] == 0
    target = tmp_path/'before-program5-unissued-tone4.ppst'
    save_state(m, target)
    restored = load_state(OT208Machine(early_evidence[0], early_evidence[1]), target)
    eq = compare(m, restored)
    assert eq['equal'], eq['differences']


@pytest.mark.parametrize('kind', ['idle', 'pre', 'request', 'accepted', 'commit', 'poll', 'sleep', 'return',
    'reply', 'invalidated', 'parents', 'frame', 'cursor-type', 'program-request', 'fir', 'fir-type', 'med',
    'operation', 'enqueue', 'notification', 'prefix'])
def test_no_partial_program_or_tone_history_can_use_the_pristine_wait_case(actual_early, kind):
    f = build_native_fixture(actual_early)
    fields = dict(idle='_idle', pre='_pre', request='_request', accepted='_accepted_request', commit='_request_commit',
        poll='_initial_poll', sleep='_sleep_call', **{'return': '_sleep_return'}, reply='_reply',
        invalidated='_invalidated', parents='_parents', frame='_frame_hash')
    if kind in fields: setattr(f.owner, fields[kind], {})
    elif kind == 'cursor-type': f.owner._observed_total = False
    elif kind == 'program-request': f.program['captured_native_request'] = {}
    elif kind == 'fir': f.program['fir']['captured_writes'] = [{}]
    elif kind == 'fir-type': f.program['fir']['captured_halfwords'] = False
    elif kind == 'med': f.program['med']['captured_accesses'] = [{}]
    elif kind == 'operation': f.program['operation']['issued'] = True
    elif kind == 'enqueue': f.program['captured_am_enqueue'] = {}
    elif kind == 'notification': f.program['captured_notification'] = {}
    else: f.program['prefix_stores'] = [{}]
    with pytest.raises(Trap):
        owned.descriptor(f.owner)
