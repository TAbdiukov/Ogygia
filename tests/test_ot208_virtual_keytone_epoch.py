"""Strict default/descriptor checks for fresh native keytone epochs."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ot208.virtual_keytone_epoch import VirtualKeytoneEpoch
from ot208.keytone_power_output_epoch import KeytonePowerOutputEpoch
from ot208.variant import load_unlocked
from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu import savestates
from phoneemu.errors import Trap
from tests.ot208_state_comparison import compare


def epoch_profile():
    return replace(load_profile(Path(__file__).resolve().parents[1]/'profiles/ot208-unlocked.toml'),
        audio_cycle_policy='virtual-request-cycles')


def load_actual(variable):
    firmware, path = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get(variable)
    if not firmware or not path: pytest.skip('external exact image and genuine '+variable+' complete archive are required')
    expected = {
        'OT208_KEYTONE_EPOCH_IDLE_STATE': '1902fa05447d635075590e9d191756e4c26617061ea6580d917ed766b5ea2094',
        'OT208_KEYTONE_EPOCH_WAIT_STATE': 'a61a7e1d8ef04ad402ed11807ba27269f4b9263a961893484b134744a5664753',
        'OT208_KEYTONE_EPOCH_RETURN_STATE': '7a4f805565b03817a2a6c7258795c4b2e4f0ae294a41d05a90dcea2140f9c022',
        'OT208_KEYTONE_EPOCH_SUCCESS_STATE': '24ab12b9d4dda1759a1fa7a6e120deaed969fb63b1a23c40d7a83e3ee32de32e',
    }[variable]
    archive = Path(path)
    assert sha256(archive.read_bytes()).hexdigest() == expected
    assert json.loads((archive.parent/'execution-source-manifest.json').read_text())['source_changes'] == []
    return savestates.load_state(OT208Machine(firmware, epoch_profile()), path)


@pytest.fixture(scope='module')
def actual_idle():
    m = load_actual('OT208_KEYTONE_EPOCH_IDLE_STATE')
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (200776756, 436431099, 0x081880E6)
    assert m.virtual_keytone_epoch.snapshot()['issued_test_inputs'] == 0
    return m


@pytest.fixture
def idle_fixture(actual_idle):
    return build_native_fixture(actual_idle)


def build_native_fixture(m, *, retained=False):
    """Detached actual sources for negative/component guards, never runtime state."""
    source = m.virtual_keytone_epoch
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), regs=[m.cpu.reg(n) for n in range(16)],
        program=deepcopy(source._program()), shutdown=deepcopy(source._shutdown()), analog=deepcopy(source._analog()),
        stop=deepcopy(source._wt()), prior_stops=[deepcopy(fn()) for fn in source._prior_stops],
        prior_starts=[deepcopy(fn()) for fn in source._prior_starts], initial=deepcopy(source._initial()),
        afe=deepcopy(source._afe()), sherif=deepcopy(source._sherif()), word=source._word(), clock=m.device_clock(),
        zero=deepcopy(source._queued_zero()), ff=deepcopy(source._queued_ff()))
    def read(address, width):
        if 0x08000000 <= address < 0x08400000:
            return f.image[address-0x08000000:address-0x08000000+width]
        data, offset = (f.sram, address-0x40000000) if address >= 0x40000000 else (f.low, address)
        return bytes(data[offset:offset+width])
    f.owner = VirtualKeytoneEpoch(f.image, cycle_serial=4, memory_read=read, registers=lambda n: f.regs[n],
        authored_word=lambda: f.word, sherif_snapshot=lambda: f.sherif,
        programming_snapshot=lambda: f.program, shutdown_snapshot=lambda: f.shutdown,
        analog_power_snapshot=lambda: f.analog, stop_snapshot=lambda: f.stop,
        prior_stop_snapshots=tuple((lambda n=n: f.prior_stops[n]) for n in range(3)),
        prior_start_snapshots=tuple((lambda n=n: f.prior_starts[n]) for n in range(3)),
        initial_ack_snapshot=lambda: f.initial, afe_start_snapshot=lambda: f.afe,
        device_clock=lambda: f.clock, sherif_write_count=lambda: f.sherif['counts']['writes'],
        queued_zero_snapshot=lambda: f.zero, queued_ff_snapshot=lambda: f.ff, enabled=True)
    if retained:
        for field in ('_idle', '_request', '_initial_poll', '_reply', '_sleep_call', '_sleep_return', '_invalidated',
            '_observed_total', '_parents', '_frame_hash', '_pre', '_accepted_request', '_request_commit'):
            setattr(f.owner, field, deepcopy(getattr(source, field)))
    return f


@pytest.fixture(scope='module')
def actual_wait():
    m = load_actual('OT208_KEYTONE_EPOCH_WAIT_STATE')
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (200776771, 436431114, 0x08188136)
    assert m.virtual_keytone_epoch.snapshot()['native_sleep_call']['kernel_clock'] == 2335
    return m


@pytest.fixture(scope='module')
def actual_return():
    m = load_actual('OT208_KEYTONE_EPOCH_RETURN_STATE')
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (200784312, 436750833, 0x0818813A)
    assert m.virtual_keytone_epoch.snapshot()['native_sleep_return']['kernel_clock'] == 2337
    return m


@pytest.fixture(scope='module')
def actual_success():
    m = load_actual('OT208_KEYTONE_EPOCH_SUCCESS_STATE')
    assert (m.instruction_clock(), m.cpu.reg(15)) == (200784321, 0x08188142)
    return m


@pytest.fixture
def return_fixture(actual_return):
    return build_native_fixture(actual_return, retained=True)


@pytest.fixture(scope='module')
def image():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware: pytest.skip('external exact unlocked image is required')
    return load_unlocked(firmware)[0].data


@pytest.fixture
def callbacks():
    empty = lambda: {}
    return dict(memory_read=lambda *a: pytest.fail('source-cold epoch inspected native memory'),
        registers=lambda n: pytest.fail('source-cold epoch inspected native registers'), authored_word=lambda: (1, 0xFFFF),
        sherif_snapshot=empty, programming_snapshot=empty, shutdown_snapshot=empty, analog_power_snapshot=empty,
        stop_snapshot=empty, prior_stop_snapshots=(empty,)*3, prior_start_snapshots=(empty,)*3,
        initial_ack_snapshot=empty, afe_start_snapshot=empty, device_clock=lambda: 0, sherif_write_count=lambda: 1)


def test_new_start_epoch_keeps_all_fields_empty_and_no_credit_from_source_cold_word(image, callbacks):
    owner = VirtualKeytoneEpoch(image, cycle_serial=4, **callbacks)
    state = owner.snapshot()
    assert not state['enabled'] and state['cycle_serial'] == 4
    assert state['issued_test_inputs'] == state['recorded_native_requests'] == 0
    for field in ('idle_input', 'request', 'native_request_pre', 'accepted_native_store',
        'native_request_commit', 'native_sleep_call', 'native_sleep_return', 'start_reply'):
        assert state[field] is None
    assert owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) is None
    owner.enabled = True
    assert owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) is None


@pytest.mark.parametrize('serial', [None, True, 0, 3, 4.0])
def test_start_requires_a_new_integer_descriptor(image, callbacks, serial):
    with pytest.raises(ValueError): VirtualKeytoneEpoch(image, cycle_serial=serial, **callbacks)


@pytest.mark.parametrize('field', ['memory_read', 'registers', 'authored_word', 'sherif_snapshot',
    'programming_snapshot', 'shutdown_snapshot', 'analog_power_snapshot', 'stop_snapshot',
    'prior_stop_snapshots', 'prior_start_snapshots', 'initial_ack_snapshot', 'afe_start_snapshot', 'device_clock'])
def test_fresh_start_requires_all_actual_history_callbacks(image, callbacks, field):
    with pytest.raises(ValueError): VirtualKeytoneEpoch(image, cycle_serial=4, **(callbacks | {field: None}))


def test_power_epoch_has_independent_two_output_views_and_no_pending_wait_adoption(image):
    empty = lambda: {}
    owner = KeytonePowerOutputEpoch(image, cycle_serial=4,
        memory_read=lambda *a: pytest.fail('source-cold output inspected memory'),
        registers=lambda n: pytest.fail('source-cold output inspected registers'), keytone_snapshot=empty,
        programming_snapshot=empty, shutdown_snapshot=empty, stop_snapshot=empty, analog_power_snapshot=empty,
        afe_start_snapshot=empty, known_gain_word=lambda: None,
        record_output=lambda **k: pytest.fail('source-cold output published a word'), device_clock=lambda: 0)
    state = owner.snapshot()
    assert not state['enabled'] and state['cycle_serial'] == 4 and state['phase'] == 'unissued'
    assert state['zero']['mcu_zero_requests'] == state['ff']['mcu_ff_requests'] == 0
    assert state['zero']['captured_request'] is state['ff']['captured_request'] is None
    owner.enabled = True
    assert not owner.write_override(0x80500208, 2, 0, pc=0x080D8EAA, sp=0x40005C14)
    assert owner.read_override(0x5800041C, 2, pc=0x08188112, sp=0x27FA4) is None


def test_actual_idle_requires_the_new_completed_program_and_preserves_prior_budgets(idle_fixture):
    f = idle_fixture
    old = deepcopy((f.program, f.shutdown, f.analog, f.stop, f.prior_stops, f.prior_starts, f.initial, f.afe))
    assert f.owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) == 0
    state = f.owner.snapshot()
    assert state['cycle_serial'] == 4 and state['issued_idle_inputs'] == state['issued_test_inputs'] == 1
    assert state['request'] is state['native_request_pre'] is state['native_sleep_call'] is None
    assert f.word == (3, 0xFFFF)
    assert (f.program, f.shutdown, f.analog, f.stop, f.prior_stops, f.prior_starts, f.initial, f.afe) == old
    with pytest.raises(Trap): f.owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4)


@pytest.mark.parametrize('kind', ['missing-program', 'old-program', 'request-hash', 'enqueue-hash', 'dequeue-hash',
    'fir', 'med', 'operation-mask', 'prefix', 'queue-baseline', 'queue-counter', 'queue-slot', 'prior-stop',
    'prior-start', 'prior-order', 'shutdown', 'analog', 'authority-ledger', 'word', 'partial-word', 'frame', 'asset', 'code'])
def test_changed_prior_or_current_actual_source_never_grants_idle_credit(idle_fixture, kind):
    f = idle_fixture
    if kind == 'missing-program': f.program['completed'] = False
    elif kind == 'old-program': f.program['cycle_serial'] = 4
    elif kind in ('request-hash', 'enqueue-hash', 'dequeue-hash'):
        f.program['captured_notification']['proof'][kind.split('-')[0]+'_sha256'] = '0'*64
    elif kind == 'fir': f.program['fir']['captured_writes'][0]['value'] ^= 1
    elif kind == 'med': f.program['med']['captured_accesses'][0]['value'] ^= 1
    elif kind == 'operation-mask': f.program['operation']['unknown_mask'] = 0
    elif kind == 'prefix': f.program['captured_notification']['proof']['native_parameter_prefix'][0]['value'] ^= 1
    elif kind == 'queue-baseline': f.program['native_queue_baseline']['am_cursor'] = 7
    elif kind == 'queue-counter': f.low[0x45BB4] = 8
    elif kind == 'queue-slot': f.low[0x45BBC] ^= 1
    elif kind == 'prior-stop': f.prior_stops[2]['virtual_inputs'][6]['control'] = 2
    elif kind == 'prior-start': f.prior_starts[2]['issued_start_replies'] = 0
    elif kind == 'prior-order': f.prior_starts.reverse()
    elif kind == 'shutdown': f.shutdown['low2_clear']['global_store_observed'] = False
    elif kind == 'analog': f.analog['partial_control_word']['known_mask'] = 0xFFFF
    elif kind == 'authority-ledger': f.analog['captured_keytone_cycle_outputs'].reverse()
    elif kind == 'word': f.word = (1, 0xFFFF)
    elif kind == 'partial-word': f.word = (3, 1)
    elif kind == 'frame': f.low[0x27FA4+0xC] ^= 1
    elif kind == 'asset': f.low[0x127E0] ^= 1
    else: f.image = f.image[:0x1880E6]+bytes([f.image[0x1880E6]^1])+f.image[0x1880E7:]
    if kind in ('missing-program', 'old-program'):
        assert f.owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4) is None
    else:
        with pytest.raises(Trap): f.owner.read_override(0x5800041C, 2, pc=0x081880E6, sp=0x27FA4)
    assert f.owner.snapshot()['issued_test_inputs'] == 0


def test_normal_native_idle_pre_store_commit_and_authored_poll_do_not_spend_reply2(actual_idle, tmp_path):
    m = load_actual('OT208_KEYTONE_EPOCH_IDLE_STATE')
    previous = [deepcopy(fn()) for fn in m.virtual_keytone_epoch._prior_starts]
    assert m.run(1, quantum=16) == 'budget_exhausted'
    state = m.virtual_keytone_epoch.snapshot()
    assert state['issued_idle_inputs'] == state['issued_test_inputs'] == 1
    assert state['recorded_native_requests'] == 1 and state['issued_start_replies'] == 0
    assert state['request']['cycle_serial'] == 4 and state['request']['write_ordinal'] == 65451
    assert state['accepted_native_store'] == state['request']
    assert state['native_request_pre']['pc'] == 0x08188108 and state['native_request_commit']['pc'] == 0x0818810A
    assert state['initial_authored_poll']['value'] == 1
    assert state['native_sleep_return'] is state['start_reply'] is None
    assert m.board.sherif.known_words[0x5800041C] == 1
    current = [fn() for fn in m.virtual_keytone_epoch._prior_starts]
    for before, after in zip(previous, current):
        for field in ('idle_input', 'request', 'initial_authored_poll', 'native_sleep_call', 'native_sleep_return', 'start_reply'):
            assert before[field] == after[field]
        assert after['issued_test_inputs'] == 2
    target = tmp_path/'actual-tone4-request.ppst'
    savestates.save_state(m, target)
    restored = savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], epoch_profile()), target)
    assert compare(m, restored)['equal']
    assert restored.virtual_keytone_epoch.snapshot() == state


def test_genuine_first_return_joins_current_zero_ff_timer_and_append_only_authority(actual_return, return_fixture):
    m, f = actual_return, return_fixture
    from ot208.virtual_keytone_start import _digest
    power, tone = m.keytone_power_output_epoch.snapshot(), m.virtual_keytone_epoch.snapshot()
    assert power['cycle_serial'] == 4 and power['completed'] and power['phase'] == 'complete'
    zero, ff = (power[k]['captured_request'] for k in ('zero', 'ff'))
    assert [zero['value'], ff['value']] == [0, 0xFF]
    for record, kernel, observed, tick in ((zero, 2335, 65451, 436589069), (ff, 2336, 65478, 436749062)):
        proof = record['proof']
        assert proof['cycle_serial'] == 4 and proof['native_timer_entry'] == 0x2F8A4
        assert proof['keytone_request_sha256'] == _digest(tone['request'])
        assert proof['keytone_sleep_call_sha256'] == _digest(tone['native_sleep_call'])
        assert (proof['kernel_clock'], proof['keytone_observed_write_count'], proof['device_tick']) == (kernel, observed, tick)
        assert proof['keytone_request_write_ordinal'] == 65451
    assert ff['proof']['zero_request_sha256'] == _digest(zero) and ff['proof']['known_gain_word'] == 0x44
    analog = m.analog_audio_power_request.snapshot()
    assert analog['mcu_keytone_cycle_outputs'] == 4 and analog['captured_keytone_cycle_outputs'][-2:] == [zero, ff]
    assert analog['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert m.diagnostic_memory_read(0x45B7C, 8) == (8).to_bytes(4, 'little')*2
    assert f.owner._analog_phase()[0] == 'queued-ff'
    assert f.owner._predecessors(after_request=True) == f.owner._parents
    assert tone['issued_test_inputs'] == 1 and tone['start_reply'] is None


@pytest.mark.parametrize('kind', ['zero-missing', 'ff-missing', 'zero-request', 'zero-sleep', 'zero-ordinal',
    'zero-timer', 'zero-source', 'zero-parents', 'ff-zero', 'ff-gain', 'ff-timer', 'ff-program', 'ff-counter',
    'ff-parents', 'ff-knownmask', 'authority-reorder', 'authority-drop', 'request', 'sleep', 'cursor'])
def test_first_return_cannot_adopt_changed_missing_or_transposed_output_proofs(return_fixture, kind):
    f = return_fixture
    if kind == 'zero-missing': f.zero = None
    elif kind == 'ff-missing': f.ff = None
    elif kind.startswith('zero-'):
        key = {'request': 'keytone_request_sha256', 'sleep': 'keytone_sleep_call_sha256',
            'ordinal': 'keytone_request_write_ordinal', 'timer': 'native_timer_entry',
            'source': 'source_analog_history_sha256', 'parents': 'predecessor_history_sha256'}[kind[5:]]
        f.zero['captured_request']['proof'][key] = 0 if type(f.zero['captured_request']['proof'][key]) is int else '0'*64
    elif kind in ('ff-zero', 'ff-gain', 'ff-timer', 'ff-program', 'ff-counter', 'ff-parents'):
        key = {'zero': 'zero_request_sha256', 'gain': 'known_gain_word', 'timer': 'native_timer_entry',
            'program': 'programming_history_sha256', 'counter': 'keytone_observed_write_count',
            'parents': 'predecessor_history_sha256'}[kind[3:]]
        f.ff['captured_request']['proof'][key] = 0 if type(f.ff['captured_request']['proof'][key]) is int else '0'*64
    elif kind == 'ff-knownmask': f.ff['known_mask'] = 0xFFFF
    elif kind == 'authority-reorder': f.analog['captured_keytone_cycle_outputs'].reverse()
    elif kind == 'authority-drop': f.analog['captured_keytone_cycle_outputs'].pop(0)
    elif kind == 'request': f.owner._request['write_ordinal'] += 1
    elif kind == 'sleep': f.owner._sleep_call['kernel_clock'] -= 1
    else: f.owner._observed_total -= 1
    with pytest.raises(Trap):
        f.owner._predecessors(after_request=True)
        f.owner._history(1)
    assert f.owner.snapshot()['issued_start_replies'] == 0


def test_normal_first_native_wait_executes_both_cpu_outputs_then_single_reply2(actual_wait, actual_success, tmp_path):
    m = load_actual('OT208_KEYTONE_EPOCH_WAIT_STATE')
    source = m.virtual_keytone_epoch.snapshot()
    old_power_rows = deepcopy(m.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs'])
    target = actual_success.instruction_clock()
    while m.instruction_clock() < target:
        assert m.run(1, quantum=target-m.instruction_clock()) == 'budget_exhausted'
    tone, power = m.virtual_keytone_epoch.snapshot(), m.keytone_power_output_epoch.snapshot()
    assert tone == actual_success.virtual_keytone_epoch.snapshot()
    assert power == actual_success.keytone_power_output_epoch.snapshot()
    assert tone['issued_test_inputs'] == 2 and tone['issued_start_replies'] == 1
    for field in ('idle_input', 'native_request_pre', 'request', 'accepted_native_store', 'native_request_commit',
        'initial_authored_poll', 'native_sleep_call'):
        assert tone[field] == source[field]
    assert tone['native_sleep_return']['device_tick'] == 436750833
    assert tone['start_reply']['device_tick'] == 436750840
    assert m.board.sherif.known_words[0x5800041C] == 1
    analog = m.analog_audio_power_request.snapshot()
    assert analog['captured_keytone_cycle_outputs'][:2] == old_power_rows
    assert len(analog['captured_keytone_cycle_outputs']) == 4
    assert all(fn()['issued_notifications'] == 7 for fn in m.virtual_keytone_epoch._prior_stops)
    assert all(fn()['issued_test_inputs'] == 2 for fn in m.virtual_keytone_epoch._prior_starts)
    saved = tmp_path/'actual-tone4-success.ppst'
    savestates.save_state(m, saved)
    restored = savestates.load_state(OT208Machine(os.environ['OT208_UNLOCKED_FIRMWARE'], epoch_profile()), saved)
    assert compare(m, restored)['equal']
    assert restored.virtual_keytone_epoch.snapshot() == tone and restored.keytone_power_output_epoch.snapshot() == power
    assert restored.native_audio_programming_epoch.backing is restored.board.afe.backing


def test_spent_epoch_cannot_supply_a_third_reply_or_full_power_word(actual_success):
    m = load_actual('OT208_KEYTONE_EPOCH_SUCCESS_STATE')
    tone, power = m.virtual_keytone_epoch, m.keytone_power_output_epoch
    before = deepcopy((tone.snapshot(), power.snapshot()))
    with pytest.raises(Trap): tone.read_override(0x5800041C, 2, pc=0x08188112, sp=0x27FA4)
    with pytest.raises(Trap): power.read_override(0x80500208, 2, pc=0x080D8EE8, sp=0x40005C14)
    assert (tone.snapshot(), power.snapshot()) == before
