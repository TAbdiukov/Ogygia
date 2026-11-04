"""Actual cycle4 queued power outputs; synthetic mutations stay detached."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.keytone_power_output_epoch import KeytonePowerOutputEpoch
from ot208.keytone_power_output_cycle import PORT, STORE_PC, FRAME_SP
from ot208.analog_audio_power_request import AnalogAudioPowerRequest
from ot208.programming_epoch_request import KEY
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_POWER_INITIAL_ZERO_STATE')
    if not fw or not value:
        pytest.skip('external firmware and genuine original-order fourth-tone pre-zero state required')
    p = Path(value)
    assert sha256(p.read_bytes()).hexdigest() == '10ad3812d41f389ff9470650d391edc9964d30391ddc9c937935973c6035cec8'
    profile = OT208Profile(**json.loads((p.parent / 'diagnostic.json').read_text())['settings'])
    return fw, profile, p


@pytest.fixture(scope='module')
def actual(evidence):
    m = load_state(OT208Machine(evidence[0], evidence[1]), evidence[2])
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212044685, 393549068, STORE_PC)
    assert m.virtual_keytone_epoch._request['write_ordinal'] == 59539
    return m


@pytest.fixture
def fixture(actual):
    return build_fixture(actual)


def build_fixture(m, *, retained=False):
    f = SimpleNamespace(image=m.firmware.data, low=bytearray(m.diagnostic_memory_read(0, 0x100000)),
        sram=bytearray(m.diagnostic_memory_read(0x40000000, 0xA000)), regs=[m.cpu.reg(n) for n in range(16)],
        clock=m.device_clock(), backing=deepcopy(m.board.afe.backing), keytone=deepcopy(m.virtual_keytone_epoch.snapshot()),
        programming=deepcopy(m.native_audio_programming_epoch.snapshot()), shutdown=deepcopy(m.keytone_power_output_epoch._shutdown()),
        stop=deepcopy(m.virtual_wt_stop_cycle.snapshot()), afe=deepcopy(m.afe_pending_audio_start.snapshot()), gain=0x44)
    def read(a, n):
        if 0x08000000 <= a < 0x08400000:
            return f.image[a-0x08000000:a-0x08000000+n]
        data, offset = (f.sram, a-0x40000000) if a >= 0x40000000 else (f.low, a)
        return bytes(data[offset:offset+n])
    f.authority = AnalogAudioPowerRequest(f.image, f.backing, memory_read=read,
        registers=lambda n: f.regs[n], afe_start_snapshot=lambda: f.afe,
        vbi_snapshot=m.vbi_pending_audio_notification.snapshot, enabled=True)
    for k, v in vars(m.analog_audio_power_request).items():
        if k not in ('backing', '_image') and not callable(v):
            setattr(f.authority, k, deepcopy(v))
    assert f.authority.snapshot() == m.analog_audio_power_request.snapshot()
    f.owner = KeytonePowerOutputEpoch(f.image, cycle_serial=4, memory_read=read, registers=lambda n: f.regs[n],
        keytone_snapshot=lambda: f.keytone, programming_snapshot=lambda: f.programming,
        shutdown_snapshot=lambda: f.shutdown, stop_snapshot=lambda: f.stop,
        analog_power_snapshot=f.authority.snapshot, afe_start_snapshot=lambda: f.afe,
        known_gain_word=lambda: f.gain, record_output=f.authority.record_keytone_cycle_output,
        device_clock=lambda: f.clock, enabled=True)
    if retained:
        for k in ('_zero', '_ff', '_source_analog', '_source_programming', '_source_shutdown',
            '_source_stop', '_source_afe', '_sleep_hash', '_request_hash', '_request_ordinal', '_invalid'):
            setattr(f.owner, k, deepcopy(getattr(m.keytone_power_output_epoch, k)))
    return f


def issue(f, **changes):
    return f.owner.write_override(**(dict(address=PORT, width=2, value=0, pc=STORE_PC, sp=FRAME_SP) | changes))


def test_actual_zero_appends_only_its_same_request_receipt_and_keeps_unknown_upper(fixture):
    f = fixture
    before = deepcopy((f.keytone, f.programming, f.shutdown, f.stop, f.afe, f.authority.snapshot()))
    assert issue(f)
    state = f.authority.snapshot()
    assert state['mcu_keytone_cycle_outputs'] == 3
    assert state['captured_keytone_cycle_outputs'][:2] == before[5]['captured_keytone_cycle_outputs']
    request = f.owner.zero_snapshot()['captured_request']
    assert request['proof']['keytone_request_write_ordinal'] == 59539
    assert request['proof']['kernel_clock'] == 2066 and request['proof']['native_timer_entry'] == 0x2F548
    assert state['partial_control_word'] == dict(representative=0, known_mask=0x1F, unknown_mask=0xFFE0)
    assert (f.keytone, f.programming, f.shutdown, f.stop, f.afe) == before[:5]
    normalized = deepcopy(state)
    normalized.update(authored_configuration_word=0x1C, mcu_keytone_cycle_outputs=2,
        captured_keytone_cycle_outputs=normalized['captured_keytone_cycle_outputs'][:2],
        partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
    assert normalized == before[5]
    with pytest.raises(Trap):
        issue(f)
    with pytest.raises(Trap):
        f.owner.read_override(PORT, 2, pc=0x080D8EE8, sp=FRAME_SP)


@pytest.mark.parametrize('kind', ['descriptor', 'descriptor-byte', 'program-source', 'request', 'pre', 'commit',
    'poll', 'returned', 'reply', 'cursor', 'stop', 'shutdown', 'timer', 'remaining', 'task',
    'queue', 'frame', 'code', 'width', 'value', 'caller', 'source-mask'])
def test_actual_source_wait_and_native_store_cannot_be_reinterpreted(fixture, kind):
    f = fixture
    if kind == 'descriptor': del f.programming['captured_native_request'][KEY]
    elif kind == 'descriptor-byte': f.programming['captured_native_request'][KEY]['request_words'][7] ^= 0x10000
    elif kind == 'program-source': f.programming['predecessor_history_sha256'] = '0' * 64
    elif kind == 'request': f.keytone['request']['write_ordinal'] -= 1
    elif kind == 'pre': f.keytone['native_request_pre'] = None
    elif kind == 'commit': f.keytone['native_request_commit'] = None
    elif kind == 'poll': f.keytone['initial_authored_poll'] = None
    elif kind == 'returned': f.keytone['native_sleep_return'] = {}
    elif kind == 'reply': f.keytone['start_reply'] = {}
    elif kind == 'cursor': f.keytone['observed_absolute_writes'] -= 1
    elif kind == 'stop': f.stop['native_state2_observed'] = False
    elif kind == 'shutdown': f.shutdown['low2_clear']['global_store_observed'] = False
    elif kind == 'timer': struct.pack_into('<I', f.low, 0x280AC+0x84, 1)
    elif kind == 'remaining': struct.pack_into('<I', f.low, 0x280AC+0x7C, 0)
    elif kind == 'task': f.sram[0x6594] ^= 1
    elif kind == 'queue': f.low[0x45B7C] ^= 1
    elif kind == 'frame': f.sram[FRAME_SP-0x40000000+0x10] ^= 1
    elif kind == 'code': f.low[0] ^= 1; f.owner._image = b'\0' * len(f.image)
    elif kind == 'source-mask': f.authority.backing[PORT] = 0
    before = f.authority.snapshot()
    with pytest.raises(Trap):
        issue(f, **({'width': 4} if kind == 'width' else {'value': 0xFF} if kind == 'value'
            else {'pc': STORE_PC+2} if kind == 'caller' else {}))
    assert f.owner._zero is None and f.authority.snapshot() == before


@pytest.mark.parametrize('name', ['_partial_low2_clear', '_third_queued_ff', '_second_queued_zero',
    '_second_shutdown_low2', '_second_keytone_zero', '_second_keytone_ff'])
def test_publisher_requires_every_original_order_history(fixture, name):
    f = fixture
    setattr(f.authority, name, None)
    before = f.authority.snapshot()
    with pytest.raises(Trap):
        issue(f)
    assert f.owner._zero is None and f.authority.snapshot() == before


def test_owned_output_identity_validation_never_rereads_expired_packet(fixture):
    f = fixture
    f.owner._read = lambda *args: pytest.fail('owned output identity read expired MED memory')
    proof = f.owner._initial_descriptor(f.programming, f.stop)
    assert proof['handle_address'] == 0x127D8 and proof['request_words'][7] >> 16 == 5


def test_normal_machine_one_native_strh_zero_and_full_state_keep_prior_records(evidence, tmp_path):
    m = load_state(OT208Machine(evidence[0], evidence[1]), evidence[2])
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    before = deepcopy((m.virtual_keytone_epoch.snapshot(), m.virtual_sim_card.snapshot(), m.sim_dma.snapshot(),
        m.keypad.snapshot(), m.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs']))
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.cpu.reg(15) == STORE_PC + 2 and m.keytone_power_output_epoch._zero is not None
    assert m.keytone_power_output_epoch._ff is None
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert (m.virtual_keytone_epoch.snapshot(), m.virtual_sim_card.snapshot(), m.sim_dma.snapshot(),
        m.keypad.snapshot(), m.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs'][:2]) == before
    p = tmp_path / 'actual-cycle4-zero.ppst'
    save_state(m, p)
    restored = load_state(OT208Machine(evidence[0], evidence[1]), p)
    eq = compare(m, restored)
    assert eq['equal'], eq['differences']


def test_genuine_legacy_b_wait_still_executes_its_original_native_zero():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_EPOCH_WAIT_STATE')
    if not fw or not value:
        pytest.skip('external genuine legacy fourth-tone first-wait archive required')
    path = Path(value)
    assert sha256(path.read_bytes()).hexdigest() == 'a61a7e1d8ef04ad402ed11807ba27269f4b9263a961893484b134744a5664753'
    d = next(p for p in (path.parent/'diagnostic.json', path.parent/'boundary-diagnostic.json') if p.exists())
    m = load_state(OT208Machine(fw, OT208Profile(**json.loads(d.read_text())['settings'])), path)
    assert m.keytone_power_output_epoch._initial_descriptor(m.native_audio_programming_epoch.snapshot(),
        m.virtual_wt_stop_cycle.snapshot()) is None
    def stop(cpu, pc, size, user):
        if m.pending is None:
            m.pending = ('stop', 'legacy_fourth_zero')
            cpu.emu_stop()
    h = m.uc.hook_add(UC_HOOK_CODE, stop, begin=STORE_PC, end=STORE_PC)
    try:
        for _ in range(20):
            result = m.run(1, quantum=1000)
            if result != 'budget_exhausted':
                break
        assert result == 'legacy_fourth_zero'
    finally:
        m.uc.hook_del(h)
    old = deepcopy(m.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs'])
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.analog_audio_power_request.snapshot()['captured_keytone_cycle_outputs'][:2] == old
    row = m.keytone_power_output_epoch._zero
    assert row['proof']['cycle_serial'] == 4 and row['proof']['keytone_request_write_ordinal'] == 65451


@pytest.fixture(scope='module')
def ff_evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_POWER_INITIAL_FF_STATE')
    if not fw or not value:
        pytest.skip('external genuine fourth-tone pre-FF archive required')
    p = Path(value)
    assert sha256(p.read_bytes()).hexdigest() == 'ec1a14b880a393916814c23a4123b7590570dc81798dd4bf80ded86872287a63'
    profile = OT208Profile(**json.loads((p.parent/'diagnostic.json').read_text())['settings'])
    return fw, profile, p


@pytest.fixture(scope='module')
def actual_ff(ff_evidence):
    fw, profile, p = ff_evidence
    m = load_state(OT208Machine(fw, profile), p)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212048926, 393709061, STORE_PC)
    assert m.keytone_power_output_epoch._zero is not None and m.keytone_power_output_epoch._ff is None
    return m


@pytest.fixture
def ff_fixture(actual_ff):
    return build_fixture(actual_ff, retained=True)


def test_actual_ff_joins_zero_and_same_native_wait_without_rewriting_old_rows(ff_fixture):
    f = ff_fixture
    before = deepcopy(f.authority.snapshot())
    assert issue(f, value=0xFF)
    row = f.owner._ff
    assert row['proof']['zero_request_sha256'] == sha256(json.dumps(f.owner._zero,
        sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    assert row['proof']['keytone_request_write_ordinal'] == 59539
    assert row['proof']['native_timer_entry'] == 0x2F548 and row['proof']['kernel_clock'] == 2067
    after = f.authority.snapshot()
    assert after['mcu_keytone_cycle_outputs'] == 4 and after['captured_keytone_cycle_outputs'][:3] == before['captured_keytone_cycle_outputs']
    assert after['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    with pytest.raises(Trap):
        issue(f, value=0xFF)


@pytest.mark.parametrize('kind', ['missing-zero', 'zero-source', 'zero-parent', 'new-request',
    'new-sleep', 'program-descriptor', 'program-cursor', 'gain', 'timer', 'kernel', 'old-output'])
def test_ff_requires_its_captured_zero_request_wait_and_actual_sources(ff_fixture, kind):
    f = ff_fixture
    if kind == 'missing-zero': f.owner._zero = None
    elif kind == 'zero-source': f.owner._source_analog['authored_configuration_word'] = 0
    elif kind == 'zero-parent': f.owner._zero['proof']['predecessor_history_sha256'] = '0' * 64
    elif kind == 'new-request': f.keytone['request']['write_ordinal'] += 1
    elif kind == 'new-sleep': f.keytone['native_sleep_call']['device_tick'] += 1
    elif kind == 'program-descriptor': del f.programming['captured_native_request'][KEY]
    elif kind == 'program-cursor': f.programming['observed_absolute_writes'] += 1
    elif kind == 'gain': f.gain = 0
    elif kind == 'timer': struct.pack_into('<I', f.low, 0x280AC+0x84, 0x2F8A4)
    elif kind == 'kernel': f.sram[0x5ED8] ^= 1
    elif kind == 'old-output': f.authority._keytone_cycle_outputs[0]['proof']['keytone_request_write_ordinal'] += 1
    before = f.authority.snapshot()
    with pytest.raises(Trap):
        issue(f, value=0xFF)
    assert f.owner._ff is None and f.authority.snapshot() == before


def test_normal_machine_native_ff_and_complete_archive_preserve_all_other_owners(ff_evidence, tmp_path):
    fw, profile, p = ff_evidence
    m = load_state(OT208Machine(fw, profile), p)
    before = deepcopy((m.virtual_keytone_epoch.snapshot(), m.keypad.snapshot(), m.virtual_sim_card.snapshot(), m.sim_dma.snapshot()))
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    assert m.run(1, quantum=1) == 'budget_exhausted'
    assert m.keytone_power_output_epoch._ff is not None and m.virtual_keytone_epoch._reply is None
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert (m.virtual_keytone_epoch.snapshot(), m.keypad.snapshot(), m.virtual_sim_card.snapshot(), m.sim_dma.snapshot()) == before
    target = tmp_path/'actual-cycle4-ff.ppst'
    save_state(m, target)
    r = load_state(OT208Machine(fw, profile), target)
    eq = compare(m, r)
    assert eq['equal'], eq['differences']


def test_actual_native_first_return_spends_only_the_single_selected_start_reply(tmp_path):
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_KEYTONE_POWER_INITIAL_RETURN_STATE')
    if not fw or not value:
        pytest.skip('external genuine fourth-tone single-reply archive required')
    p = Path(value)
    assert sha256(p.read_bytes()).hexdigest() == '6d7eeac06fa68c2960cbfec68d4e2507a6aa4b45f574501e6c3a7fb7d95cfae8'
    profile = OT208Profile(**json.loads((p.parent/'diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(fw, profile), p)
    o = m.virtual_keytone_epoch
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212050707, 393710842, 0x08188142)
    assert o.snapshot()['issued_test_inputs'] == 2 and o.snapshot()['issued_start_replies'] == 1
    assert o._request['write_ordinal'] == 59539
    assert o._sleep_call['kernel_clock'] == 2066 and o._sleep_return['kernel_clock'] == 2068
    assert m.keytone_power_output_epoch.snapshot()['completed']
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 10
    assert m.virtual_sim_card.snapshot()['t0_commands'] == m.sim_dma.snapshot()['accepted_starts'] == 139
    target = tmp_path/'actual-cycle4-single-reply.ppst'
    save_state(m, target)
    r = load_state(OT208Machine(fw, profile), target)
    eq = compare(m, r)
    assert eq['equal'], eq['differences']
    assert m.run(1, quantum=64) == r.run(1, quantum=64) == 'budget_exhausted'
    eq = compare(m, r)
    assert eq['equal'], eq['differences']
