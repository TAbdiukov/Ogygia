"""Replay the captured outgoing zero; no full readback or audio reply follows."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE

from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_second_vbi_machine import captured_second_vbi_machine


PORT, STORE_PC = 0x80500208, 0x080D8EAA


@pytest.fixture(scope='module')
def queued_zero_board_evidence():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_ANALOG_QUEUED_ZERO_CHECKPOINT')
    if not firmware or not capture:
        pytest.skip('external unlocked image and complete native queued-zero checkpoint are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return root, load_unlocked(firmware)[0].data


def captured_queued_zero_machine(create_machine, evidence, monkeypatch, *, expected_value=0):
    root, image = evidence
    monkeypatch.setenv('OT208_SECOND_VBI_CHECKPOINT', str(root))
    def data(name):
        return json.loads((root / name).read_text())
    d = data('diagnostic.json')
    f = SimpleNamespace(image=image, diagnostic=d, low=bytearray((root / 'low-ram.bin').read_bytes()),
        sram=bytearray((root / 'sram.bin').read_bytes()), operation=data('second-operation-echo-snapshot.json'),
        second=data('second-native-fir-snapshot.json'), cycle=data('second-med-cycle-snapshot.json'),
        afe=copy.deepcopy(d['afe_pending_audio_start']), first=copy.deepcopy(d['vbi_pending_audio_notification']),
        wt=copy.deepcopy(d['virtual_wt_stop_service']), sherif=copy.deepcopy(d['known_mcu_sherif']),
        words={int(k, 16): v for k, v in data('sherif-authored-words.json').items()},
        regs=d['registers']['registers'][:])
    m = captured_second_vbi_machine(create_machine, f, monkeypatch, expected_control=1)
    second = data('second-vbi-output-snapshot.json')
    m.vbi_second_audio_notification._request = copy.deepcopy(second['captured_request'])
    assert m.vbi_second_audio_notification.snapshot() == second
    # This genuine request/input/wait history is restored only for the short
    # CoreMachine output replay. No full timed checkpoint or new input is made.
    keytone = m.virtual_keytone_start
    for name, value in data('keytone-observer-state.json').items():
        setattr(keytone, name, copy.deepcopy(value))
    if getattr(keytone, '_queued_zero', None) is None:
        keytone.configure_queued_zero_snapshot(m.analog_queued_zero_request.snapshot)
    assert keytone._queued_zero == m.analog_queued_zero_request.snapshot
    assert json.loads(json.dumps(keytone.snapshot())) == data('keytone-start-snapshot.json')
    m.cpu.branch(STORE_PC | 1)
    assert m.cpu.reg(13) == 0x40005C14 and m.cpu.reg(0) == expected_value
    return m


def test_constructor_binds_original_analog_authority_and_fresh_keytone_request(create_machine):
    m = create_machine()
    owner = m.analog_queued_zero_request
    assert owner is not None
    before = owner.snapshot()
    assert not owner.write_override(PORT, 2, 0, pc=STORE_PC, sp=0)
    assert owner.snapshot() == before


def test_actual_single_zero_output_preserves_old_requests_and_does_not_finish_keytone_wait(
        create_machine, queued_zero_board_evidence, monkeypatch):
    m = captured_queued_zero_machine(create_machine, queued_zero_board_evidence, monkeypatch)
    analog_before = copy.deepcopy(m.analog_audio_power_request.snapshot())
    parents = (m.virtual_keytone_start, m.virtual_wt_stop_service, m.afe_pending_audio_start,
               m.vbi_second_audio_notification, m.opaque_analog_audio_power_low2_clear, m.interrupts)
    before = [copy.deepcopy(p.snapshot()) for p in parents]
    memory = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    with pytest.raises(Trap):
        m.analog_audio_power_request.write_override(PORT, 2, 0, pc=STORE_PC, sp=m.cpu.reg(13))
    def stop(uc, address, width, user):
        if m.pending is None:
            m.pending = ('stop', 'captured_analog_zero_output_complete')
        uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=STORE_PC + 2, end=STORE_PC + 2)
    try:
        assert CoreMachine.run(m, 1, quantum=100) == 'captured_analog_zero_output_complete'
    finally:
        m.uc.hook_del(hook)
    assert [(r['address'], r['direction'], r['width'], r['value'], r['pc']) for r in m.board.accesses] == [
        (PORT, 'write', 2, 0, STORE_PC)]
    assert m.board.afe.backing[PORT] == 0
    current = m.analog_audio_power_request.snapshot()
    assert current['captured_request'] == analog_before['captured_request']
    assert current['captured_partial_low2_clear'] == analog_before['captured_partial_low2_clear']
    assert current['mcu_power_requests'] == 1
    assert before == [p.snapshot() for p in parents]
    assert memory == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    keytone = m.virtual_keytone_start.snapshot()
    assert keytone['issued_idle_inputs'] == keytone['recorded_native_requests'] == 1
    assert keytone['issued_start_replies'] == 0 and keytone['native_sleep_return'] is None
    state = m.analog_queued_zero_request.snapshot()
    m.analog_queued_zero_request.enabled = False
    with pytest.raises(Trap): m.board.read(PORT, 2)
    m.cpu.branch(STORE_PC | 1)
    with pytest.raises(Trap): m.board.write(PORT, 2, 0)
    assert m.analog_queued_zero_request.snapshot() == dict(state, enabled=False)
    # Even removing the late owner cannot expose the generic AFE zero backing.
    m.analog_queued_zero_request = None
    with pytest.raises(Trap): m.board.read(PORT, 2)


@pytest.mark.parametrize('wrong', ['width', 'value'])
def test_bad_zero_output_cannot_spend_or_rebase_keytone_history(
        create_machine, queued_zero_board_evidence, monkeypatch, wrong):
    m = captured_queued_zero_machine(create_machine, queued_zero_board_evidence, monkeypatch)
    before = (m.analog_queued_zero_request.snapshot(), m.analog_audio_power_request.snapshot(),
              m.virtual_keytone_start.snapshot(), m.board.afe.backing.copy())
    with pytest.raises(Trap): m.board.write(PORT, 4 if wrong == 'width' else 2, 0 if wrong == 'width' else 1)
    assert before == (m.analog_queued_zero_request.snapshot(), m.analog_audio_power_request.snapshot(),
                      m.virtual_keytone_start.snapshot(), m.board.afe.backing)
