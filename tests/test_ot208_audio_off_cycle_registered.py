"""Real registered fourth-stop clear; malformed histories are synthetic."""
import copy
import json
import os
from pathlib import Path

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_audio_off_control import ADDRESS, READ_PC
from tests import test_ot208_audio_off_cycle as legacy


@pytest.fixture(scope='module')
def actual():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_OFF_REGISTERED_STATE')
    if not fw or not value:
        pytest.skip('external image and actual registered fourth-stop pre-clear state required')
    path = Path(value)
    settings = json.loads((path.parent / 'diagnostic.json').read_text())['settings']
    m = load_state(OT208Machine(fw, OT208Profile(**settings)), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212020626, 393069179, READ_PC)
    assert m.virtual_wt_stop_cycle._request['address'] == 0x127D9
    assert m.keypad.pressed == {11} and m.keypad.snapshot()['edge_count'] == 9
    return m


@pytest.fixture
def fixture(actual):
    return legacy.f.__wrapped__(actual)


@pytest.mark.parametrize('global_first', [False, True])
def test_real_nine_native_instructions_keep_unknown14_and_both_publications(fixture, global_first):
    legacy.test_actual_native_nine_instruction_clear_keeps_unknown14_and_all_previous_epochs(fixture, global_first)


@pytest.mark.parametrize('kind', ['legacy-clear', 'address-bool', 'unaligned-player', 'zero-player',
    'request-source', 'request-width', 'request-time', 'parent-type', 'event',
    'enqueue', 'dequeue', 'known-mask', 'counter', 'missing-request'])
def test_wrong_registered_source_or_partial_publication_stays_diagnostic(fixture, kind):
    f = fixture
    f.owner.enabled = True
    request = f.stop['request']
    if kind == 'legacy-clear': f.stop['captured_native_stop_clear']['address'] = 0x12749
    elif kind == 'address-bool': request['address'] = True
    elif kind == 'unaligned-player': request['address'] += 2
    elif kind == 'zero-player': request['address'] = 0
    elif kind == 'request-source': request['source'] = 'reconstructed'
    elif kind == 'request-width': request['width'] = 2
    elif kind == 'request-time': request['store_device_tick'] = request['commit_device_tick'] + 1
    elif kind == 'parent-type': request['parents']['analog'] = True
    elif kind == 'event': f.stop['virtual_inputs'][-1]['control'] = 2
    elif kind == 'enqueue': f.stop['native_shutdown_enqueue']['request_sha256'] = '0' * 64
    elif kind == 'dequeue': f.stop['native_shutdown_dequeue']['cursor'] = 7
    elif kind == 'known-mask': f.authority._known_masks[ADDRESS] = 0xFFFF
    elif kind == 'counter': f.authority.counts['audio_ctrl2_cycle_clears'] = 1
    elif kind == 'missing-request': f.stop['request'] = None
    before = copy.deepcopy(f.authority.snapshot())
    with pytest.raises(Trap):
        legacy.issue(f)
    assert f.owner._issued is False and f.authority.snapshot() == before


def test_disabled_and_incomplete_phase_do_not_inspect_guest(fixture):
    legacy.test_disabled_and_earlier_phase_do_not_read_guest(fixture)


def test_later_clear_uses_actual_receipt_without_live_player_registry_or_packet(fixture):
    f = fixture
    read = f.owner._read
    def bounded(address, size):
        assert not any(address < a + n and a < address + size for a, n in
            ((0x6B624, 4), (0x127D8, 0x34), (0x12820, 36), (0x28078, 16)))
        return read(address, size)
    f.owner._read = bounded
    f.owner.enabled = True
    assert legacy.issue(f) == 0
    assert f.owner._issued and not f.owner._completed


@pytest.mark.parametrize('changes', [dict(width=4), dict(pc=READ_PC + 2), dict(sp=0x40005C30)])
def test_current_exact_native_access_width_and_frame_remain_required(fixture, changes):
    f = fixture
    f.owner.enabled = True
    with pytest.raises(Trap):
        legacy.issue(f, **changes)
    assert not f.owner._issued
