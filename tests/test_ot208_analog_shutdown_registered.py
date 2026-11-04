"""Actual fourth registered stop source; later synthetic frames are labelled."""
from copy import copy, deepcopy
import json
import os
from pathlib import Path

import pytest

from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_analog_audio_power_read import READ_PC
from tests import test_ot208_analog_shutdown_epoch as legacy


@pytest.fixture(scope='module')
def actual():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANALOG_SHUTDOWN_REGISTERED_STATE')
    if not fw or not value:
        pytest.skip('external image and genuine released-second1 pre-analog archive required')
    path = Path(value)
    profile = OT208Profile(**json.loads((path.parent / 'diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(fw, profile), path)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212028267, 393229261, READ_PC)
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 10
    assert m.virtual_wt_stop_cycle._request['address'] == 0x127D9
    return m


@pytest.fixture
def fixture(actual):
    return legacy.f.__wrapped__(actual)


def test_actual_eight_pc_nonzero_path_preserves_all_ram_and_histories(fixture):
    legacy.test_actual_nonzero_branch_preserves_all_ram_and_histories(fixture)


def test_labelled_synthetic_low2_frame_executes_original_cpu_echo_and_append(fixture):
    legacy.test_synthetic_next_l1audio_fragment_executes_native_low2_echo_with_unknown11(fixture)


@pytest.mark.parametrize('bad', ['legacy-request', 'bool-request', 'unaligned-player', 'legacy-clear',
    'clear-bool', 'player-state', 'source-hash', 'prior', 'ledger', 'outputs', 'word', 'queue'])
def test_actual_registered_source_cannot_be_rebased_or_promoted(fixture, bad):
    f = fixture
    f.owner.enabled = True
    if bad == 'legacy-request': f.stop['request']['address'] = 0x12749
    elif bad == 'bool-request': f.stop['request']['address'] = True
    elif bad == 'unaligned-player': f.stop['request']['address'] += 2
    elif bad == 'legacy-clear': f.stop['captured_native_stop_clear']['address'] = 0x12749
    elif bad == 'clear-bool': f.stop['captured_native_stop_clear']['value'] = False
    elif bad == 'player-state': f.low[0x127D8] = 3
    elif bad == 'source-hash': f.stop['request']['parents']['analog'] = '0' * 64
    elif bad == 'prior': f.prior['low2_clear']['completed'] = False
    elif bad == 'ledger': f.analog._shutdown_cycle_low2 = ()
    elif bad == 'outputs': f.analog._keytone_cycle_outputs = None
    elif bad == 'word': f.backing[legacy.ADDRESS] = 0
    elif bad == 'queue': f.low[0x45B80] ^= 1
    before = deepcopy((f.analog.snapshot(), f.owner.snapshot()))
    with pytest.raises(Trap):
        legacy.issue(f)
    assert (f.analog.snapshot(), f.owner.snapshot()) == before


@pytest.mark.parametrize('bad', ['mixed-restart', 'missing-initial-clear', 'initial-clear-bool',
    'missing-initial-zero', 'missing-initial-ff', 'old-ledger', 'old-output', 'replay', 'future'])
def test_publisher_retains_closed_initial_history_union_and_atomic_refusal(fixture, bad):
    f = fixture
    if bad == 'mixed-restart': f.analog._pending_ff_restart = deepcopy(f.analog._request)
    elif bad == 'missing-initial-clear': f.analog._partial_low2_clear = None
    elif bad == 'initial-clear-bool': f.analog._partial_low2_clear['value'] = True
    elif bad == 'missing-initial-zero': f.analog._second_queued_zero = None
    elif bad == 'missing-initial-ff': f.analog._third_queued_ff = None
    elif bad == 'old-ledger': f.analog._shutdown_cycle_low2[0]['value'] = 0
    elif bad == 'old-output': f.analog._keytone_cycle_outputs[-1]['proof']['zero_request_sha256'] = '0' * 64
    elif bad == 'replay': f.backing[legacy.ADDRESS] = 0x1C
    before = deepcopy(f.analog.snapshot())
    with pytest.raises(Trap):
        f.analog.record_shutdown_cycle_low2(cycle_serial=5 if bad == 'future' else 4)
    assert f.analog.snapshot() == before


def test_nonzero_proof_does_not_read_expired_packet_or_registry(fixture):
    f = fixture
    read = f.owner._read
    def bounded(address, size):
        assert not any(address < a + n and a < address + size for a, n in
            ((0x6B624, 4), (0x12820, 36), (0x28078, 16)))
        return read(address, size)
    f.owner._read = bounded
    f.owner.enabled = True
    assert legacy.issue(f) == 0x1F
    assert f.owner.sequence_pending


def test_unissued_retained_validation_never_consults_live_sources(fixture):
    f = fixture
    def unavailable(*args):
        pytest.fail('unissued validator consulted an unavailable live source')
    f.owner._read = f.owner._regs = f.owner._wt = f.owner._analog = f.owner._stop_queue = unavailable
    f.owner.validate_state()


@pytest.fixture(scope='module')
def completed_actual():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANALOG_SHUTDOWN_REGISTERED_RUN')
    if not fw or not value:
        pytest.skip('external image and genuine completed registered analog archive required')
    root = Path(value)
    profile = OT208Profile(**json.loads((root / 'diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(fw, profile), root / 'before-fifth-fir.ppst')
    assert m.analog_shutdown_epoch._low2_done
    assert m.virtual_wt_stop_cycle._invalid['pc'] == 0x080E8F50
    return m


def owned_snapshot(m):
    from types import SimpleNamespace
    o = copy(m.analog_shutdown_epoch)
    for name, value in vars(o).copy().items():
        if isinstance(value, (dict, list, tuple)) and name != '_previous':
            setattr(o, name, deepcopy(value))
    f = SimpleNamespace(owner=o, stop=deepcopy(m.virtual_wt_stop_cycle.snapshot()),
        analog=deepcopy(m.analog_audio_power_request.snapshot()), queue=bytes(m.virtual_wt_stop_cycle._register_queue_before))
    o._wt, o._analog, o._stop_queue = lambda: f.stop, lambda: f.analog, lambda: f.queue
    def expired(*args):
        pytest.fail('retained analog validator reread expired guest RAM or registers')
    o._read = o._regs = expired
    return f


@pytest.fixture
def owned(completed_actual):
    return owned_snapshot(completed_actual)


def test_real_completed_proof_survives_native_reopen_without_live_memory(owned):
    owned.owner.validate_state()


@pytest.mark.parametrize('bad', ['stop-hash-none', 'stop-hash', 'queue-hash-none', 'queue-hash',
    'queue-baseline', 'source', 'nonzero-proof', 'nonzero-source', 'entry-bool',
    'frame', 'fixed-parent', 'publication', 'old-output', 'mask'])
def test_owned_retained_hashes_and_publications_cannot_be_erased_or_rebased(owned, bad):
    f, o = owned, owned.owner
    if bad == 'stop-hash-none': o._stop_request_hash = None
    elif bad == 'stop-hash': o._stop_request_hash = '0' * 64
    elif bad == 'queue-hash-none': o._source_queue_hash = None
    elif bad == 'queue-hash': o._source_queue_hash = '0' * 64
    elif bad == 'queue-baseline': f.queue = bytes(40)
    elif bad == 'source': o._source_analog = None
    elif bad == 'nonzero-proof': o._nonzero_history = None
    elif bad == 'nonzero-source': o._nonzero_history['source_analog_history_sha256'] = '0' * 64
    elif bad == 'entry-bool':
        values = list(o._entry); values[2] = False; o._entry = tuple(values)
    elif bad == 'frame': o._frame = bytes(len(o._frame))
    elif bad == 'fixed-parent': o._fixed_parents = '0' * 64
    elif bad == 'publication': f.analog['captured_shutdown_cycle_low2'].pop()
    elif bad == 'old-output': f.analog['captured_keytone_cycle_outputs'][0]['proof']['keytone_request_sha256'] = '0' * 64
    elif bad == 'mask': f.analog['partial_control_word']['known_mask'] = 0xFFFF
    with pytest.raises(Trap):
        o.validate_state()


@pytest.fixture(scope='module')
def nonzero_actual(completed_actual):
    root = Path(os.environ['OT208_ANALOG_SHUTDOWN_REGISTERED_RUN'])
    m = completed_actual
    return load_state(OT208Machine(m.firmware.path, m.profile), root / 'after-nonzero.ppst')


def test_actual_nonzero_only_archive_retains_its_clobber_and_predecessor(nonzero_actual):
    owned_snapshot(nonzero_actual).owner.validate_state()


@pytest.mark.parametrize('bad', ['last-pc', 'pending-step', 'predecessor'])
def test_completed_nonzero_only_proof_cannot_import_later_progress(nonzero_actual, bad):
    f = owned_snapshot(nonzero_actual)
    if bad == 'last-pc': f.owner._last_pc = 0x081842C4
    elif bad == 'pending-step': f.owner._step = 0
    else: f.owner._nonzero_history['predecessor_history_sha256'] = '0' * 64
    with pytest.raises(Trap):
        f.owner.validate_state()
