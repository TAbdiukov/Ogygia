"""One real secondFF output with exact captured metadata, not a timed restore."""
import copy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine


PORT, STORE_PC = 0x80500208, 0x080D8EAA


@pytest.fixture(scope='module')
def restart_board_evidence():
    capture = os.environ.get('OT208_PENDING_FF_RESTART_CHECKPOINT')
    if not os.environ.get('OT208_UNLOCKED_FIRMWARE') or not capture:
        pytest.skip('external unlocked image and complete pending-FF restart output are not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    return root, json.loads((root / 'diagnostic.json').read_text())


def restart_machine(create_machine, evidence):
    root, d = evidence
    m = create_machine()
    m.memory.unmap(0); m.map_region(0, 0x100000, 'captured pendingFF restart RAM')
    if not any(region.base == 0x40000000 for region in m.memory.descriptors):
        m.map_region(0x40000000, 0xA000, 'captured pendingFF restart SRAM')
    m.write(0, (root / 'low-ram.bin').read_bytes())
    m.write(0x40000000, (root / 'sram.bin').read_bytes())
    m.board.config.update({int(k, 16): v for k, v in json.loads((root / 'board-config-authored.json').read_text()).items()})
    m.analog_audio_power_request._request = copy.deepcopy(d['analog_audio_power_request']['captured_request'])
    assert m.analog_audio_power_request.snapshot() == d['analog_audio_power_request']
    owner = m.analog_pending_ff_restart_request
    # Frozen actual provenance supports only this one-store CoreMachine replay.
    # No clocks, native wait or hardware-input eligibility are reconstructed.
    for attr, key in (('_keytone', 'virtual_keytone_start'), ('_afe', 'afe_pending_audio_start'),
                      ('_operation', 'opaque_afe_audio_operation_reassert'), ('_vbi', 'vbi_second_audio_notification')):
        state = copy.deepcopy(d[key])
        setattr(owner, attr, lambda state=state: copy.deepcopy(state))
    m.uc.reg_write(UC_ARM_REG_CPSR, d['registers']['cpsr'])
    for n, value in enumerate(d['registers']['registers']): m.cpu.set_reg(n, value)
    m.cpu.branch(STORE_PC | 1)
    assert m.cpu.reg(0) == 0xFF and m.cpu.reg(13) == 0x40005C14
    return m


def test_constructor_binds_real_analog_authority_and_waiting_keytone(create_machine):
    m = create_machine()
    owner = m.analog_pending_ff_restart_request
    before = owner.snapshot(), m.analog_audio_power_request.snapshot()
    assert not owner.write_override(PORT, 2, 0xFF, pc=STORE_PC, sp=0)
    assert before == (owner.snapshot(), m.analog_audio_power_request.snapshot())


def test_actual_second_ff_store_retains_first_request_without_fabricated_clear_or_zero(
        create_machine, restart_board_evidence):
    m = restart_machine(create_machine, restart_board_evidence)
    owner = m.analog_pending_ff_restart_request
    before = copy.deepcopy(m.analog_audio_power_request.snapshot())
    unchanged = (m.analog_queued_zero_request.snapshot(), m.analog_third_queued_ff_request.snapshot(),
                 m.opaque_analog_audio_power_low2_clear.snapshot(), m.interrupts.snapshot(), owner._keytone())
    memory = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    def stop(uc, pc, width, user):
        if m.pending is None: m.pending = ('stop', 'native_pending_ff_restart_store_complete')
        uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=STORE_PC + 2, end=STORE_PC + 2)
    try:
        assert CoreMachine.run(m, 1, quantum=100) == 'native_pending_ff_restart_store_complete'
    finally:
        m.uc.hook_del(hook)
    assert [(r['address'], r['direction'], r['width'], r['value'], r['pc']) for r in m.board.accesses] == [
        (PORT, 'write', 2, 0xFF, STORE_PC)]
    analog = m.analog_audio_power_request.snapshot()
    assert analog['captured_request'] == before['captured_request']
    assert analog['mcu_power_requests'] == 1 and analog['authored_configuration_word'] == 0xFF
    assert 'captured_partial_low2_clear' not in analog and 'captured_second_queued_zero' not in analog
    assert 'captured_third_queued_ff' not in analog
    assert m.board.afe.backing[PORT] == 0xFF
    assert unchanged == (m.analog_queued_zero_request.snapshot(), m.analog_third_queued_ff_request.snapshot(),
                         m.opaque_analog_audio_power_low2_clear.snapshot(), m.interrupts.snapshot(), owner._keytone())
    assert memory == (m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000))
    state = owner.snapshot()
    owner.enabled = False
    with pytest.raises(Trap): m.board.read(PORT, 2)
    m.cpu.branch(STORE_PC | 1)
    with pytest.raises(Trap): m.board.write(PORT, 2, 0xFF)
    assert owner.snapshot() == dict(state, enabled=False)
    m.analog_pending_ff_restart_request = None
    with pytest.raises(Trap): m.board.read(PORT, 2)


@pytest.mark.parametrize('wrong', ['width', 'value'])
def test_rejected_restart_does_not_change_first_analog_request_or_wait_metadata(
        create_machine, restart_board_evidence, wrong):
    m = restart_machine(create_machine, restart_board_evidence)
    owner = m.analog_pending_ff_restart_request
    before = owner.snapshot(), m.analog_audio_power_request.snapshot(), owner._keytone()
    with pytest.raises(Trap): m.board.write(PORT, 4 if wrong == 'width' else 2, 0xFF if wrong == 'width' else 0)
    assert before == (owner.snapshot(), m.analog_audio_power_request.snapshot(), owner._keytone())
