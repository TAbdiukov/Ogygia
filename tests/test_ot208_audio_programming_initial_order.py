"""Actual fourth programming request, including nine owned ABI padding bytes."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from ot208 import programming_cycle_request as request
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.shared_window import UNLOCKED_CONTACTS
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests import test_ot208_audio_programming_cycle as old


@pytest.fixture(scope='module')
def actual_boundary():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_PROGRAMMING_INITIAL_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine original-order fourth-FIR archive required')
    root = Path(value)
    archive = root/'before_fourth_fir.ppst'
    assert sha256(archive.read_bytes()).hexdigest() == '841b123cf1ddd4290d5b2f5fed0b1a6d197c50fae315db490c1e0704d54b543d'
    d = json.loads((root/'diagnostic.json').read_text())
    p = json.loads((root/'proof.json').read_text())
    assert p['error'] is None and p['source_changes'] == []
    m = load_state(OT208Machine(firmware, OT208Profile(**d['settings'])), archive)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (210799210,388120052,old.STORE_PC)
    return m


@pytest.fixture
def f(actual_boundary):
    return old.build_fixture(actual_boundary)


def test_actual_first_store_seals_all36_bytes_and_preserves_all_predecessors(f):
    old.test_first_actual_store_records_fresh_source_and_preserves_all_older_records(f)
    proof = f.owner._request['initial_followup_request']
    assert proof['tag'] == request.TAG and proof['cycle_serial'] == 4
    assert proof['handle_address'] == 0x127D8 and proof['med_request_address'] == 0x12820
    assert proof['ilm_address'] == 0x28078
    assert proof['request_words'][1] == 0xBD00 and proof['request_words'][7] == 0x0004FF02
    assert proof['source_stop_request_sha256'] == old._digest(f.wt['request'])
    assert request.from_request(f.owner) == (0x12820,proof)
    request.validate_retained(f.owner)


def test_original_native16_and_med4_preserve_ram_and_all_previous_receipts(f):
    old.test_native_fourth_fir_and_med_leaf_execute_exact_16_plus4_outputs(f)


@pytest.mark.parametrize('offset',[n for n in range(36) if n not in (1,5,6,7,17,18,19,29,35)])
def test_changed_semantic_byte_cannot_create_any_receipt(f,offset):
    f.low[0x12820+offset] ^= 1
    with pytest.raises(Trap): old.issue_first(f)
    assert f.owner._request is None and f.owner._fir._writes == []


@pytest.mark.parametrize('offset',[1,5,6,7,17,18,19,29,35])
def test_preallocation_padding_is_owned_exactly_without_assuming_zero(f,offset):
    f.low[0x12820+offset] ^= 0x5A
    assert old.issue_first(f)
    proof = f.owner._request['initial_followup_request']
    assert request.request_matches(f.owner,0x12820,proof)
    f.low[0x12820+offset] ^= 1
    with pytest.raises(Trap): f.owner._med_context()


@pytest.mark.parametrize('padding', [b'\0\0', b'\xA5\x5A'])
def test_ilm_alignment_padding_is_captured_verbatim_and_stays_owned(f, padding):
    f.low[0x2807E:0x28080] = padding
    assert old.issue_first(f)
    proof = f.owner._request['initial_followup_request']
    assert proof['ilm_words'][1].to_bytes(4, 'little') == b'\x7A\x15' + padding
    request.validate_retained(f.owner)
    f.low[0x2807E] ^= 1
    with pytest.raises(Trap, match='complete cycle4 packet/ILM'):
        f.owner._med_context()
    request.validate_retained(f.owner)


@pytest.mark.parametrize('bad',['queue','registry','handle','request-pointer','ilm-pointer','ilm-body',
    'ilm-message-id','ilm-parameter','ilm-peer',
    'open','third-request','previous-descriptor','source','frame','width','boolean'])
def test_live_actual_frame_and_native_ancestry_are_required_atomically(f,bad):
    args = {}
    if bad == 'queue': f.low[0x45B7C] = 5
    elif bad == 'registry': f.low[0x6B624] ^= 4
    elif bad == 'handle': f.low[0x127D8] = 5
    elif bad == 'request-pointer': f.low[0x27F94+0xA4] ^= 1
    elif bad == 'ilm-pointer': f.low[0x27F94+0xAC] ^= 1
    elif bad == 'ilm-body': f.low[0x28078] ^= 1
    elif bad == 'ilm-message-id': f.low[0x2807C] ^= 1
    elif bad == 'ilm-parameter': f.low[0x28080] ^= 4
    elif bad == 'ilm-peer': f.low[0x28084] ^= 1
    elif bad == 'open': f.wt['invalidating_stop_write']['address'] = 0x12749
    elif bad == 'third-request': f.wt['request']['address'] = 0x12749
    elif bad == 'previous-descriptor': f.previous['fir'][2]['initial_followup_request']['handle_address'] = 0x12748
    elif bad == 'source': f.analog['partial_control_word']['known_mask'] = 0xFFFF
    elif bad == 'frame': f.low[0x27F94+0x24] ^= 4
    elif bad == 'width': args['width'] = 4
    elif bad == 'boolean': f.regs[5] = True
    f.owner.enabled = True
    with pytest.raises(Trap): f.owner.write_override(old.DESTINATION,args.get('width',2),0x88,
        pc=old.STORE_PC,sp=old.FRAME_SP)
    assert f.owner._request is None and f.owner._fir._writes == []


@pytest.mark.parametrize('bad',['missing','null','hash','bool','truncated','producer-hash'])
def test_issued_original_order_cannot_drop_or_reinterpret_owned_proof(f,bad):
    assert old.issue_first(f)
    if bad == 'missing': del f.owner._request['initial_followup_request']
    elif bad == 'null': f.owner._request['initial_followup_request'] = None
    elif bad == 'hash': f.owner._request['initial_followup_request']['evidence_sha256'] = '0'*64
    elif bad == 'bool': f.owner._request['initial_followup_request']['entry_registers'][5] = True
    elif bad == 'truncated': f.owner._fir._writes.clear()
    elif bad == 'producer-hash': f.owner._request['source_analog_history_sha256'] = '0'*64
    with pytest.raises(Trap): request.validate_retained(f.owner)


def test_retained_proof_does_not_reread_freed_med_packet_or_current_analog(f):
    assert old.issue_first(f)
    before = deepcopy(f.owner.snapshot())
    f.low[0x12820:0x12820+36] = bytes(36)
    f.low[0x28078:0x28088] = bytes(16)
    f.analog['authored_configuration_word'] = 0
    request.validate_retained(f.owner)
    assert f.owner.snapshot() == before


def test_unissued_has_no_missing_history_to_reconstruct(f):
    assert request.legacy_without_initial_followup(f.owner)
    request.validate_retained(f.owner)
    f.owner._fir._writes.append(dict(index=0,address=old.DESTINATION,width=2,value=0x88,pc=old.STORE_PC))
    assert not request.legacy_without_initial_followup(f.owner)
    with pytest.raises(Trap): request.validate_retained(f.owner)


def test_later_owner_subclass_cannot_inherit_this_finite_request_scope():
    class LaterEpoch(old.NativeAudioProgrammingCycle):
        pass
    owner=object.__new__(LaterEpoch)
    owner._previous=lambda:pytest.fail('later epoch inspected finite cycle4 ancestry')
    assert request.initial_order(owner) is False


def test_reported_ilm_padding_replays_the_native_phonebook_entry(tmp_path):
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_PROGRAMMING4_PHONEBOOK_STATE')
    if not firmware or not value:
        pytest.skip('external unlocked firmware and the native pre-FIR Phonebook state required')
    archive = Path(value)
    assert sha256(archive.read_bytes()).hexdigest() == (
        '6c110c5b9c2616d11e5e62f8850c59162ee7de5581bab1539af3bbbbd13e3ff2'
    )
    profile = OT208Profile(**json.loads(archive.with_suffix('.json').read_text()))
    machine = load_state(OT208Machine(firmware, profile), archive)
    owner = machine.native_audio_programming_cycle
    assert machine.cpu.reg(15) == old.STORE_PC and owner._request is None
    assert machine.keypad.pressed == {UNLOCKED_CONTACTS['select']}
    assert machine.read(0x28078, 16) == bytes.fromhex('252441007a150100d827010000000000')

    # Reproduce the reported alignment bytes in a disposable replay clone.
    machine.uc.mem_write(0x2807E, b'\0\0')
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    proof = owner._request['initial_followup_request']
    assert proof['ilm_words'] == [0x00412425, 0x157A, 0x127D8, 0]

    def advance(ticks):
        deadline = machine.device_clock() + ticks
        while machine.device_clock() < deadline:
            assert machine.run(1, quantum=8192) == 'budget_exhausted'

    advance(500000)
    machine.set_contact(UNLOCKED_CONTACTS['select'], False)
    advance(3700000)
    assert owner.snapshot()['completed'] and not machine.keypad.pressed
    assert machine.read(0x712C6, 4) == bytes.fromhex('eb03eb03')
    assert sha256(machine.display.last_frame.raw).hexdigest() == (
        '51a6fbeaa021f1711fe9b1d0cfae5ac7d4f7b842d6d0b9c01db0d020b9aa4a1e'
    )

    saved = tmp_path / 'after-phonebook.ppst'
    save_state(machine, saved)
    restored = load_state(OT208Machine(firmware, profile), saved)
    assert restored.native_audio_programming_cycle.snapshot() == owner.snapshot()
    assert restored.display.last_frame.raw == machine.display.last_frame.raw


def _load_actual(env,name,expected):
    firmware,value = os.environ.get('OT208_UNLOCKED_FIRMWARE'),os.environ.get(env)
    if not firmware or not value:
        pytest.skip('external image and genuine original-order programming output archive required')
    root=Path(value);archive=root/(name+'.ppst')
    d=json.loads((root/'diagnostic.json').read_text())
    assert json.loads((root/'proof.json').read_text())['source_changes']==[]
    m=load_state(OT208Machine(firmware,OT208Profile(**d['settings'])),archive)
    assert (m.instruction_clock(),m.device_clock(),m.cpu.reg(15))==expected
    request.validate_retained(m.native_audio_programming_cycle)
    return m


@pytest.fixture(scope='module')
def actual_operation():
    return _load_actual('OT208_PROGRAMMING_INITIAL_PREFIX_RUN','before_operation',
        (210801415,388269220,0x0818459C))


@pytest.fixture
def operation(actual_operation):
    return old.operation_fixture.__wrapped__(actual_operation)


def test_original_native_operation_is_same_word_or1_and_clobbers_unknown_high15(operation):
    old.test_genuine_native_operation_or1_and_configuration_clobber_reuse_exact_leaf(operation)
    request.validate_retained(operation.owner)


@pytest.mark.parametrize('bad',['missing-enqueue','missing-dequeue','changed-store','changed-request',
    'old-queue','pending-zero','flags','frame','operation-word','configuration-word','analog-mask',
    'entry-reg','caller-code'])
def test_operation_still_requires_real_am7_and_all_old_output_proofs(operation,bad):
    if bad == 'pending-zero':
        # This original-order queue is6:5, while the old-order fixture is5:4.
        operation.low[0x45B7C] = 5
        with pytest.raises(Trap): old.issue_operation(operation)
    else:
        old.test_operation_requires_fresh_real_am7_caller_and_all_old_source_records(operation,bad)


@pytest.fixture(scope='module')
def actual_notification():
    return _load_actual('OT208_PROGRAMMING_INITIAL_OPERATION_RUN','before_notification',
        (210801474,388269279,0x08184B86))


@pytest.fixture
def notification(actual_notification):
    return old.notification_fixture.__wrapped__(actual_notification)


def test_original_native838_store_preserves_every_ram_byte_and_input(notification):
    old.test_original_native_fourth838_instruction_executes_without_memory_or_input_changes(notification)
    request.validate_retained(notification.owner)


@pytest.mark.parametrize('changes',[dict(width=4),dict(width=True),dict(value=0x839),dict(pc=0x08184B88)])
def test_native838_width_value_and_caller_stay_exact(notification,changes):
    old.test_fourth838_requires_exact_native_h16_store(notification,changes)


def test_am_callback_never_reacquires_freed_med_packet_or_ilm(operation):
    operation.low[0x12820:0x12844]=bytes(36)
    operation.low[0x28078:0x28088]=bytes(16)
    operation.owner._callback_context()
    request.validate_retained(operation.owner)
