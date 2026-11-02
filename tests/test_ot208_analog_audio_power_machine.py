"""The native analog power request records output without hardware completion."""
import copy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.analog_audio_power_request import AnalogAudioPowerRequest
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine


PORT, STORE_PC, NEXT_PC = 0x80500208, 0x080D8EAA, 0x080D8EAC


def test_constructor_binds_authoritative_output_owners_but_rejects_unproved_request(create_machine):
    machine = create_machine()
    owner = machine.analog_audio_power_request
    assert isinstance(owner, AnalogAudioPowerRequest) and owner.enabled
    assert owner.backing is machine.board.afe.backing
    machine.cpu.branch(STORE_PC | 1)
    before = owner.snapshot()
    with pytest.raises(Trap):
        machine.board.write(PORT, 2, 0xFF)
    assert owner.snapshot() == before and machine.board.config[PORT] == 0


def test_strict_or_nonstartup_construction_does_not_accept_analog_power_request():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not image:
        pytest.skip('external unlocked firmware is not configured')
    for mode, startup in (('strict', True), ('ui-first', False)):
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
            entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False,
            capture_frames=False, mode=mode, startup_config=startup)
        machine = OT208Machine(image, profile)
        assert machine.analog_audio_power_request is None
        machine.cpu.branch(STORE_PC | 1)
        with pytest.raises(Trap):
            machine.board.write(PORT, 2, 0xFF)


def test_native_store_records_pending_ff_without_readback_irq_or_dsp_result(create_machine):
    capture = os.environ.get('OT208_ANALOG_AUDIO_POWER_CHECKPOINT')
    if not capture:
        pytest.skip('external complete analog-audio power checkpoint is not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    machine = create_machine()
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'captured native analog-audio power RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'captured native analog-audio power SRAM')
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    machine.write(0, low)
    machine.write(0x40000000, sram)
    afe, state = machine.afe_pending_audio_start, diagnostic['afe_pending_audio_start']
    afe._start = copy.deepcopy(state['captured_start'])
    afe._config_read = copy.deepcopy(state['captured_configuration_read'])
    afe._config_write = copy.deepcopy(state['captured_configuration_reassert'])
    machine.board.config.update({int(address, 16): value for address, value
        in diagnostic['afe_configuration']['registers'].items()})
    machine.vbi_pending_audio_notification._request = copy.deepcopy(
        diagnostic['vbi_pending_audio_notification']['captured_request'])
    assert afe.snapshot() == state
    pending, captured = machine.dsp_runtime_request, diagnostic['dsp_runtime_request']
    pending._requests = copy.deepcopy(captured['requests'])
    pending._sp = captured['frame_sp']
    pending._job_state = copy.deepcopy(captured['identified_job']['last_validated_state'])
    pending.blocked_reads = captured['blocked_reads']
    pending._mode_baseline = tuple(captured['fresh_mode_readback']['baseline'])
    pending._mode_binding_at_request = pending._mode_callbacks
    pending.fresh_mode_reads = captured['fresh_mode_readback']['reads']
    before_requests = pending.snapshot()
    assert before_requests['pending_request_count'] == 2228
    before = (afe.snapshot(), machine.vbi_pending_audio_notification.snapshot(), machine.interrupts.snapshot())
    machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in enumerate(diagnostic['registers']['registers']):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(STORE_PC | 1)

    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_analog_audio_power_store_retired')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=NEXT_PC, end=NEXT_PC)
    try:
        assert CoreMachine.run(machine, 1, quantum=100) == 'native_analog_audio_power_store_retired'
    finally:
        machine.uc.hook_del(hook)
    assert [(row['pc'], row['address'], row['direction'], row['width'], row['value'])
        for row in machine.board.accesses] == [(STORE_PC, PORT, 'write', 2, 0xFF)]
    assert machine.board.config[PORT] == 0xFF
    assert (afe.snapshot(), machine.vbi_pending_audio_notification.snapshot(), machine.interrupts.snapshot()) == before
    assert pending.snapshot() == before_requests
    assert machine.read(0, 0x100000) == low and machine.read(0x40000000, 0xA000) == sram
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data
    machine.analog_audio_power_request.enabled = False
    for width in (1, 2, 4):
        with pytest.raises(Trap):
            machine.board.read(PORT, width)
        with pytest.raises(Trap):
            machine.board.write(PORT, width, 0)
    with pytest.raises(Trap):
        machine.board.afe.write_override(PORT, 2, 0)
    assert machine.board.config[PORT] == 0xFF
