"""The third native power request has its own output record and no reply."""
import copy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_analog_queued_zero_machine import captured_queued_zero_machine


PORT, STORE_PC = 0x80500208, 0x080D8EAA


@pytest.fixture(scope='module')
def third_ff_board_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_THIRD_QUEUED_ANALOG_FF_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and complete third native power request are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return root, load_unlocked(firmware)[0].data


def captured_third_ff_machine(create_machine, evidence, monkeypatch):
    m = captured_queued_zero_machine(create_machine, evidence, monkeypatch, expected_value=0xFF)
    root, _ = evidence
    state = json.loads((root / 'queued-analog-zero-snapshot.json').read_text())
    m.analog_queued_zero_request._request = copy.deepcopy(state['captured_request'])
    assert m.analog_queued_zero_request.snapshot() == state
    assert m.board.afe.backing[PORT] == 0
    return m


def test_constructor_keeps_the_third_output_separate_from_first_and_zero(create_machine):
    m = create_machine()
    owner = m.analog_third_queued_ff_request
    before = owner.snapshot(), m.analog_queued_zero_request.snapshot()
    assert not owner.write_override(PORT, 2, 0xFF, pc=STORE_PC, sp=0)
    assert before == (owner.snapshot(), m.analog_queued_zero_request.snapshot())


def test_actual_one_ff_output_preserves_all_older_commands_and_keytone_input_budget(
        create_machine, third_ff_board_evidence, monkeypatch):
    m = captured_third_ff_machine(create_machine, third_ff_board_evidence, monkeypatch)
    analog_before = copy.deepcopy(m.analog_audio_power_request.snapshot())
    parents = (m.analog_queued_zero_request, m.virtual_keytone_start, m.virtual_wt_stop_service,
               m.afe_pending_audio_start, m.vbi_second_audio_notification, m.interrupts)
    before = [copy.deepcopy(p.snapshot()) for p in parents]
    memory = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    with pytest.raises(Trap): m.analog_queued_zero_request.write_override(PORT, 2, 0xFF, pc=STORE_PC, sp=m.cpu.reg(13))
    def stop(uc, pc, width, user):
        if m.pending is None:
            m.pending = ('stop', 'captured_third_power_output_complete')
        uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=STORE_PC + 2, end=STORE_PC + 2)
    try:
        assert CoreMachine.run(m, 1, quantum=100) == 'captured_third_power_output_complete'
    finally:
        m.uc.hook_del(hook)
    assert [(r['address'], r['direction'], r['width'], r['value'], r['pc']) for r in m.board.accesses] == [
        (PORT, 'write', 2, 0xFF, STORE_PC)]
    assert m.board.afe.backing[PORT] == 0xFF
    analog = m.analog_audio_power_request.snapshot()
    for key in ('captured_request', 'captured_partial_low2_clear', 'captured_second_queued_zero'):
        assert analog[key] == analog_before[key]
    assert analog['mcu_power_requests'] == analog['mcu_second_queued_zero_requests'] == 1
    assert analog['partial_control_word'] == dict(representative=0x1F, known_mask=0x1F, unknown_mask=0xFFE0)
    assert before == [p.snapshot() for p in parents]
    assert memory == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    assert m.virtual_keytone_start.snapshot()['issued_start_replies'] == 0
    assert m.virtual_keytone_start.snapshot()['native_sleep_return'] is None
    state = m.analog_third_queued_ff_request.snapshot()
    m.analog_third_queued_ff_request.enabled = False
    with pytest.raises(Trap): m.board.read(PORT, 2)
    m.cpu.branch(STORE_PC | 1)
    with pytest.raises(Trap): m.board.write(PORT, 2, 0xFF)
    assert m.analog_third_queued_ff_request.snapshot() == dict(state, enabled=False)
    m.analog_third_queued_ff_request = None
    with pytest.raises(Trap): m.board.read(PORT, 2)


@pytest.mark.parametrize('wrong', ['width', 'value'])
def test_rejected_third_output_cannot_change_old_power_or_keytone_state(
        create_machine, third_ff_board_evidence, monkeypatch, wrong):
    m = captured_third_ff_machine(create_machine, third_ff_board_evidence, monkeypatch)
    before = (m.analog_third_queued_ff_request.snapshot(), m.analog_audio_power_request.snapshot(),
              m.virtual_keytone_start.snapshot(), m.analog_queued_zero_request.snapshot(), m.board.afe.backing.copy())
    with pytest.raises(Trap): m.board.write(PORT, 4 if wrong == 'width' else 2, 0xFF if wrong == 'width' else 0)
    assert before == (m.analog_third_queued_ff_request.snapshot(), m.analog_audio_power_request.snapshot(),
                      m.virtual_keytone_start.snapshot(), m.analog_queued_zero_request.snapshot(), m.board.afe.backing)
