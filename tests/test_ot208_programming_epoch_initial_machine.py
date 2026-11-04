"""Actual fifth native programming job, owned identity and complete archives."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.programming_epoch_request import KEY
from ot208.virtual_wt_stop_service import _digest
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_PROGRAMMING_INITIAL_EPOCH_RUN')
    if not fw or not value:
        pytest.skip('external image and genuine original-order fifth-programming capture required')
    root = Path(value)
    profile = OT208Profile(**json.loads((root / 'diagnostic.json').read_text())['settings'])
    return fw, profile, root


def test_native_fir16_med4_preserves_packet_ram_and_full_state(evidence, tmp_path):
    p = Path(os.environ['OT208_PROGRAMMING_INITIAL_EPOCH_STATE'])
    m = load_state(OT208Machine(evidence[0], evidence[1]), p)
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    before = deepcopy((m.virtual_wt_stop_cycle.snapshot(), m.analog_audio_power_request.snapshot(),
        m.keypad.snapshot(), m.sim_dma.snapshot(), m.virtual_sim_card.snapshot()))
    def stop(cpu, pc, size, user):
        if m.pending is None:
            m.pending = ('stop', 'actual_owned_fifth_med4')
            cpu.emu_stop()
    h = m.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080D97D2, end=0x080D97D2)
    try:
        assert m.run(1, quantum=256) == 'actual_owned_fifth_med4'
    finally:
        m.uc.hook_del(h)
    o = m.native_audio_programming_epoch
    assert len(o._fir._writes) == 16 and len(o._med_records) == 4 and o._phase == 'await-enqueue'
    assert [row['value'] for row in o._med_records] == [0x900, 0x100, 0x100, 0x900]
    assert o._request[KEY]['request_words'][7] >> 16 == 5
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    assert (m.virtual_wt_stop_cycle.snapshot(), m.analog_audio_power_request.snapshot(),
        m.keypad.snapshot(), m.sim_dma.snapshot(), m.virtual_sim_card.snapshot()) == before
    target = tmp_path / 'native-owned-med4.ppst'
    save_state(m, target)
    r = load_state(OT208Machine(evidence[0], evidence[1]), target)
    result = compare(m, r)
    assert result['equal'], result['differences']


@pytest.fixture(scope='module')
def complete(evidence):
    p = evidence[2] / 'before-fourth-tone.ppst'
    assert sha256(p.read_bytes()).hexdigest() == '99c032d5ff16704914fed36f9da8ad9a931fa270b654051b5019602fe1c317cf'
    m = load_state(OT208Machine(evidence[0], evidence[1]), p)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212043142, 393391099, 0x081880E6)
    return m


def test_actual_wrapped_queue_op_and_838_keep_owned_packet_after_med_lifetime(evidence, complete, tmp_path):
    m, o = complete, complete.native_audio_programming_epoch
    assert o._phase == 'complete' and o._operation._completed and len(o._prefix_records) == 9
    assert o._enqueue['producer_before'] == 8 and o._enqueue['producer_after'] == 9
    assert o._dequeue['consumer_after'] == 9
    assert o._notification['value'] == 0x838
    assert o._notification['proof']['request_sha256'] == _digest(o._request)
    assert m.virtual_keytone_epoch._idle is None and m.virtual_keytone_epoch._reply is None
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 10
    assert m.diagnostic_memory_read(0x42E38, 2) == b'\x07\x08'
    assert m.diagnostic_memory_read(0x735C, 4) == b'1\0\0\0'
    assert m.sim_dma.snapshot()['accepted_starts'] == m.virtual_sim_card.snapshot()['t0_commands'] == 139
    p = tmp_path / 'complete-owned-program5.ppst'
    save_state(m, p)
    r = load_state(OT208Machine(evidence[0], evidence[1]), p)
    result = compare(m, r)
    assert result['equal'], result['differences']
    assert r.native_audio_programming_epoch._wt.__self__ is r.virtual_wt_stop_cycle


@pytest.mark.parametrize('bad', ['missing-descriptor', 'queue-baseline', 'owned-identifier'])
def test_current_complete_archive_cannot_drop_or_reinterpret_actual_owned_request(evidence, complete, tmp_path, bad):
    p = evidence[2] / 'before-fourth-tone.ppst'
    m = load_state(OT208Machine(evidence[0], evidence[1]), p)
    o = m.native_audio_programming_epoch
    if bad == 'missing-descriptor':
        del o._request[KEY]
    elif bad == 'queue-baseline':
        o._native_am_before = None
    else:
        proof = o._request[KEY]
        proof['request_words'][7] ^= 0x10000
        proof['evidence_sha256'] = _digest({k: v for k, v in proof.items() if k != 'evidence_sha256'})
    target = tmp_path / (bad + '.ppst')
    try:
        save_state(m, target)
    except (ValueError, Trap):
        return
    with pytest.raises(ValueError):
        load_state(OT208Machine(evidence[0], evidence[1]), target)
