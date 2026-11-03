"""Full-machine original fourth stop, from a genuine external pre-store state."""
from dataclasses import replace
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu.savestates import load_state, save_state
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def actual():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    archive = os.environ.get('OT208_FRESH_WT_SELECTED_STATE')
    if not firmware or not archive:
        pytest.skip('external unlocked firmware and prospectively selected fourth pre-stop state required')
    profile = replace(load_profile('profiles/ot208-unlocked.toml'), audio_cycle_policy='virtual-request-cycles')
    machine = load_state(OT208Machine(firmware, profile), archive)
    assert machine.cpu.reg(15) == 0x080E90CE
    assert machine.virtual_wt_stop_cycle._request is None
    return machine


def test_full_original_stop_retains_budgets_and_reaches_unknown_control_without_reading_it(actual, tmp_path):
    m = actual
    def boundary(cpu, pc, size, user):
        m.pending = ('stop', 'before_unknown_audio_control')
        cpu.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, boundary, begin=0x080D9856, end=0x080D9856)
    try:
        for _ in range(100):
            reason = m.run(1, quantum=100000)
            if reason != 'budget_exhausted':
                break
    finally:
        m.uc.hook_del(hook)
    assert reason == 'before_unknown_audio_control'
    stop = m.virtual_wt_stop_cycle.snapshot()
    assert stop['cycle_serial'] == 4 and stop['issued_notifications'] == 7
    assert stop['completed_native_tick_events'] == 7 and stop['event_stage'] == 7
    assert stop['native_state2_observed'] is False
    assert stop['native_shutdown_enqueue']['cursor_before'] == 7
    assert stop['native_shutdown_enqueue']['cursor_after'] == 8
    assert stop['native_shutdown_enqueue']['slot'] == 0x45BF4
    assert stop['native_shutdown_dequeue']['cursor'] == 8
    assert stop['captured_pending_vbi839'] == dict(address=0x80320004, width=2, value=0x839, pc=0x080D9844)
    assert m.diagnostic_memory_read(0x45BAC, 16) == struct.pack('<4I', 0, 0, 8, 8)
    assert m.board.sherif.word_known_mask(0x5800037E) == 3
    assert m.diagnostic_memory_read(0x12748, 2) == b'\x05\0'
    assert [getattr(m, n).snapshot()['issued_notifications'] for n in (
        'virtual_wt_stop_service', 'virtual_second_wt_stop_service', 'virtual_third_wt_stop_service')] == [7, 7, 7]
    assert [getattr(m, n).snapshot()['issued_test_inputs'] for n in (
        'virtual_keytone_start', 'virtual_second_keytone_start', 'virtual_keytone_cycle')] == [2, 2, 2]
    saved = tmp_path/'native-boundary.ppst'
    save_state(m, saved)
    restored = load_state(OT208Machine(m.firmware.path, m.profile), saved)
    assert compare(m, restored)['equal']


def test_new_cycle_input_is_explicit_and_requires_previous_unlocked_profile():
    from ot208.profile import OT208Profile
    assert OT208Profile().audio_cycle_policy == 'strict'
    with pytest.raises(ValueError, match='requires'):
        OT208Profile(audio_cycle_policy='virtual-request-cycles')
    with pytest.raises(ValueError, match='audio_cycle_policy'):
        OT208Profile(audio_cycle_policy='success')
