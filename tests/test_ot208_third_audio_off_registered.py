"""Third mask3 echo after actual registered first1 stop, no new DSP inputs."""
from hashlib import sha256
import json
import os
from pathlib import Path
import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state
from phoneemu.errors import Trap
from tests import test_ot208_third_audio_off_control as old


@pytest.fixture(scope='module')
def actual():
    firmware, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_THIRD_OFF_REGISTERED_RUN')
    if not firmware or not value:
        pytest.skip('external image and genuine registered third-stop pre37E required')
    root = Path(value)
    path = root/'pre_third_37e.ppst'
    assert sha256(path.read_bytes()).hexdigest() == 'f494cb59ee787ececc959000adec44962295f3060a71092f420aacd6562149ad'
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    settings = json.loads((root/'diagnostic.json').read_text())['settings']
    machine = load_state(OT208Machine(firmware, OT208Profile(**settings)), path)
    assert machine.cpu.reg(15) == old.original.READ_PC
    return machine


@pytest.fixture
def f(actual):
    return old.fixture.__wrapped__(actual)


@pytest.mark.parametrize('global_first', [False, True])
def test_exact_third_echo_keeps_prior_publications_and_requires_both_stores(f, global_first):
    old.test_third_clear_appends_one_record_without_changing_old_word_knowledge(f, global_first)


def test_original_native_path_preserves_memory_and_unknown_upper14(f):
    old.test_actual_native_third_clear_and_clobber_preserve_ram_and_unknown14(f)


def test_all_16384_upper_patterns_keep_the_same_native_output_and_clobber(f):
    old.test_all_unknown_upper14_representatives_converge_and_only_write_the_same_word(f)


def test_default_or_earlier_service_is_unmutating_delegation(f):
    old.test_default_and_earlier_phase_do_not_inspect_guest_sources(f)


def test_object_comes_from_sealed_request_not_later_registry(f):
    f.low[0x6B624:0x6B628] = (0x12748).to_bytes(4, 'little')
    assert f.owner._object_address() == 0x127D8


@pytest.mark.parametrize('bad', ['address-bool', 'unaligned', 'source', 'clear-address', 'control3',
    'notification', 'event-count', 'event-value', 'parent', 'state', 'queue', 'mask'])
def test_request_identity_and_existing_native_echo_guards_remain_mandatory(f, bad):
    if bad == 'address-bool':f.wt['request']['address'] = True
    elif bad == 'unaligned':f.wt['request']['address'] += 1
    elif bad == 'source':f.wt['request']['source'] = 'retained-flag'
    elif bad == 'clear-address':f.wt['captured_native_stop_clear']['address'] = 0x12749
    elif bad == 'control3':f.wt['captured_native_control3']['value'] = 2
    elif bad == 'notification':f.wt['captured_pending_vbi839']['value'] = 0x838
    elif bad == 'event-count':f.wt['issued_notifications'] = True
    elif bad == 'event-value':f.wt['virtual_inputs'][6]['control'] = 2
    elif bad == 'parent':f.wt['request']['parents']['analog'] = 'not-a-sha'
    elif bad == 'state':f.low[0x127D8] = 2
    elif bad == 'queue':f.low[0x45BB4] = 5
    else:f.authority._known_masks[old.original.ADDRESS] = 0xFFFF
    f.owner.enabled = True
    before = f.owner.snapshot(), f.authority.snapshot()
    if bad == 'event-count':
        assert old.issue(f) is None
    else:
        with pytest.raises(Trap):old.issue(f)
    assert (f.owner.snapshot(), f.authority.snapshot()) == before


@pytest.mark.parametrize('field', ['_parents_hash', '_known_hash', '_frame', '_entry',
    '_sp', '_last_pc', '_board_store', '_global_store', '_completed'])
def test_completed_archival_receipts_cannot_lose_proof_values(f, field):
    old.test_third_clear_appends_one_record_without_changing_old_word_knowledge(f, False)
    f.owner.validate_state()
    setattr(f.owner, field, None)
    with pytest.raises(Trap):f.owner.validate_state()


def test_unissued_validation_is_passive_and_partial_echo_is_not_archivable(f):
    f.owner._read = lambda *a: pytest.fail('state validation re-read guest memory')
    f.owner._third = lambda: pytest.fail('state validation re-hashed current third-stop history')
    f.owner.validate_state()
    f.owner._issued = True
    with pytest.raises(Trap):f.owner.validate_state()
