"""Actual SIM first1-down third stop; isolated native IRQ timing is labelled."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.savestates import load_state
from phoneemu.errors import Trap
from ot208.virtual_wt_stop_service import STOP_PC, FRAME_SP
from tests import test_ot208_third_wt_stop_service as old


@pytest.fixture(scope='module')
def actual():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    value = os.environ.get('OT208_THIRD_WT_REGISTERED_RUN')
    if not firmware or not value:
        pytest.skip('external unlocked image and actual registered third-stop preproducer required')
    root = Path(value)
    path = root/'pre_third_stop.ppst'
    assert sha256(path.read_bytes()).hexdigest() == '64c32afb0f25e204ffd97a16f33ff02f8d9c23d48709729040d55731f3edb5a8'
    diagnostic = json.loads((root/'diagnostic.json').read_text())
    proof = json.loads((root/'proof.json').read_text())
    assert proof['error'] is None and proof['source_changes'] == []
    machine = load_state(OT208Machine(firmware, OT208Profile(**diagnostic['settings'])), path)
    assert machine.cpu.reg(15) == 0x080E90C4
    assert machine.keypad.pressed == {11} and machine.keypad.snapshot()['edge_count'] == 7
    return machine


@pytest.fixture
def f(actual):
    fixture = old.fixture.__wrapped__(actual)
    # The legacy helper shallow-copies old owners because its own negative
    # cases replace whole snapshots. These new mutations must stay test-local.
    for owner in (fixture.first, fixture.second):
        for name in ('_request', '_pre', '_native_clear'):
            setattr(owner, name, deepcopy(getattr(owner, name)))
    # Execute the actual table dispatch, not a register/PC fixture patch. This
    # isolated one-instruction advance has no memory or MMIO store.
    fixture.cpu.emu_start(0x080E90C5, 0, count=1)
    assert fixture.cpu.reg_read(old.arm.UC_ARM_REG_PC) == STOP_PC
    # Discard only the isolated engine's translated block before attaching the
    # producer observer. No guest instruction/state is changed by this flush.
    fixture.cpu.ctl_remove_cache(0x080E90B4, 0x080E90F6)
    fixture.clock['now'] += 1
    return fixture


def observe(f, monkeypatch):
    # Only the existing test observer's watched ordinary byte changes. Device
    # constants, policy/source guards and all supplied values stay untouched.
    monkeypatch.setattr(old, 'STOP_BYTE', 0x127D9)
    monkeypatch.setattr(old, 'OBJECT', 0x127D8)
    return old.observe_request(f)


def test_native_registered_third_store_seals_fresh_request_only(f, monkeypatch):
    before = deepcopy((f.first.snapshot(), f.second.snapshot(), f.tone1, f.tone2, f.parents))
    assert observe(f, monkeypatch) == [(0x127D9, 1, 1, STOP_PC)]
    expected = bytearray(f.low)
    expected[0x127D9] = 1  # Expected native STRB difference only.
    assert bytes(f.cpu.mem_read(0, len(expected))) == expected
    state = f.owner.snapshot()
    assert state['request']['address'] == 0x127D9 and state['recorded_native_stop_requests'] == 1
    assert state['issued_notifications'] == 0 and not f.pulses
    assert f.first.snapshot()['request'] == before[0]['request']
    assert f.second.snapshot()['request'] == before[1]['request']
    assert (f.tone1, f.tone2, f.parents) == before[2:]


def test_initial_order_policy_names_actual_playing_source_without_claiming_end(f):
    state = f.owner.snapshot()
    assert 'actual second Wood start' in state['policy']
    assert 'End' not in state['policy'] and '*1' not in state['policy']
    assert 'original cleanup order' in state['request_scope']


def test_registered_player_cannot_rebase_a_captured_native_request(f, monkeypatch):
    observe(f, monkeypatch)
    f.cpu.mem_write(0x6B624, struct.pack('<I', 0x12748))  # Negative unit metadata.
    assert f.owner._object_address() == 0x127D8
    with pytest.raises(Trap):
        f.owner._registered()


def test_owned_packet_is_not_re_read_after_second_tone_lifetime(f, monkeypatch):
    f.cpu.mem_write(0x12820, bytes(36))
    assert observe(f, monkeypatch)


def test_incidental_key_text_and_pixels_do_not_authorize_audio_stop(f, monkeypatch):
    # The actual native JSmf_Stop prefix reads the player/state and native call
    # frame, not these UI fields. All request/asset/caller guards remain live.
    f.cpu.mem_write(0x735C, b'X\0\0\0')
    f.cpu.mem_write(0x712C6, bytes(4))
    assert observe(f, monkeypatch)


@pytest.mark.parametrize('bad', ['descriptor', 'second-source', 'old-zero', 'old-ff', 'mask',
    'count', 'second-clear', 'request-ordinal', 'reply', 'registry', 'queue', 'frame',
    'asset', 'channels', 'callback', 'width'])
def test_exact_retained_source_and_native_registered_caller_are_mandatory(f, monkeypatch, bad):
    if bad == 'descriptor':f.tone2['initial_followup_request']['handle_address'] = True
    elif bad == 'second-source':f.second._request['parents']['analog'] = '0'*64
    elif bad == 'old-zero':f.parents['analog_audio_power_request']['captured_second_queued_zero']['value'] = 255
    elif bad == 'old-ff':f.parents['analog_audio_power_request']['captured_third_queued_ff']['pc'] += 2
    elif bad == 'mask':f.parents['analog_audio_power_request']['partial_control_word']['known_mask'] = 0xFFFF
    elif bad == 'count':f.parents['analog_audio_power_request']['mcu_second_keytone_ff_requests'] = 2
    elif bad == 'second-clear':f.second._native_clear['address'] = 0x12749
    elif bad == 'request-ordinal':f.tone2['request']['write_ordinal'] -= 1
    elif bad == 'reply':f.tone2['start_reply']['value'] = 1
    elif bad == 'registry':f.cpu.mem_write(0x6B624, struct.pack('<I', 0x12748))
    elif bad == 'queue':f.cpu.mem_write(0x45B7C, struct.pack('<I', 4))
    elif bad == 'frame':f.cpu.mem_write(FRAME_SP+0x64, bytes(4))
    elif bad == 'asset':f.cpu.mem_write(0x1C9EC, struct.pack('<I', 0x0828AFE4))
    elif bad == 'channels':f.cpu.mem_write(0x1C54C+0x234, b'\x01')
    elif bad == 'callback':f.cpu.mem_write(0x127D8+0x24, bytes(4))
    if bad == 'width':
        f.first.observe_native_instruction(STOP_PC)
        f.second.observe_native_instruction(STOP_PC)
        assert f.owner.observe_native_instruction(STOP_PC)
        with pytest.raises(Trap):
            f.owner.observe_native_store(0x127D9, 2, 1, pc=STOP_PC, sp=FRAME_SP)
    else:
        with pytest.raises(Trap):observe(f, monkeypatch)
    assert f.owner.snapshot()['request'] is None and not f.pulses


def test_same_finite_seven_42_values_execute_original_native_irq_hisr_task(f, monkeypatch):
    monkeypatch.setattr(old, 'STOP_BYTE', 0x127D9)
    monkeypatch.setattr(old, 'OBJECT', 0x127D8)
    old.test_seven_finite_inputs_execute_original_third_irq_hisr_task_and_enqueue_shutdown(f)
