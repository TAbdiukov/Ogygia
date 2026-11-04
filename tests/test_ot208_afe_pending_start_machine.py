"""One actual AFE start request stays pending through its native config tail."""
import copy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.afe_pending_audio_start import AFEPendingAudioStart
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine


OPERATION, CONFIGURATION = 0x80400020, 0x80400024
START_PC, RETURN_PC = 0x081845A2, 0x08184B36


def test_active_constructor_binds_real_owners_without_admitting_unproved_start(create_machine):
    machine = create_machine()
    owner = machine.afe_pending_audio_start
    assert isinstance(owner, AFEPendingAudioStart) and owner.enabled
    assert owner.backing is machine.board.config
    assert owner._read == machine.read
    assert owner._fir == machine.dsp_upsample_fir_copy.snapshot
    machine.cpu.set_reg(13, 0x40005000)
    assert owner._regs(13) == machine.cpu.reg(13) == 0x40005000
    machine.cpu.branch(START_PC | 1)
    before = copy.deepcopy(owner.snapshot())
    with pytest.raises(Trap):
        machine.board.write(OPERATION, 2, 1)
    assert owner.snapshot() == before
    assert machine.board.config[OPERATION] == 0


def test_strict_and_non_startup_constructors_keep_operation_start_diagnostic():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not image:
        pytest.skip('external unlocked firmware is not configured')
    for mode, startup in (('strict', True), ('ui-first', False)):
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
            entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False,
            capture_frames=False, mode=mode, startup_config=startup)
        machine = OT208Machine(image, profile)
        assert machine.afe_pending_audio_start is None
        machine.cpu.branch(START_PC | 1)
        with pytest.raises(Trap):
            machine.board.write(OPERATION, 2, 1)
        assert machine.board.config.get(OPERATION, 0) == 0


def test_actual_start_and_native_configuration_tail_preserve_pending_engine_and_requests(create_machine):
    capture = os.environ.get('OT208_AFE_START_CHECKPOINT')
    if not capture:
        pytest.skip('external complete AFE-start checkpoint is not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    machine = create_machine()
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'captured native AFE-start RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'captured native AFE-start SRAM')
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    machine.write(0, low)
    machine.write(0x40000000, sram)
    # Exact captured predecessor metadata is restored for the FIR guard and
    # invariance checks. No new request, sample, event or acknowledgment is made.
    machine.dsp_upsample_fir_copy._writes = copy.deepcopy(
        diagnostic['dsp_upsample_fir_copy']['captured_writes'])
    afe, captured_afe = machine.board.afe, diagnostic['afe_configuration']
    # Host capability metadata has gained the independently proved tone93C;
    # the older captured guest latch and its operation request are unchanged.
    expected_afe = copy.deepcopy(captured_afe)
    expected_afe['audio_path_configuration']['accepted_words'] = [0, 0x100, 0x900, 0x93C]
    for address, value in captured_afe['registers'].items():
        afe.backing[int(address, 16)] = value
    iir = captured_afe['iir_request']
    afe.iir_request_count, afe.iir_request_clears = iir['requests'], iir['native_zero_overwrites']
    afe.vlb_masked_clears, afe.vlb_masked_sets = iir['opaque_masked_clears'], iir['opaque_masked_sets']
    afe._vlb_unknown_mask, afe._vlb_partial_recorded = iir['unknown_mask'], False
    requests, captured_requests = machine.dsp_runtime_request, diagnostic['dsp_runtime_request']
    requests._requests = copy.deepcopy(captured_requests['requests'])
    requests._sp = captured_requests['frame_sp']
    requests._job_state = copy.deepcopy(captured_requests['identified_job']['last_validated_state'])
    requests.blocked_reads = captured_requests['blocked_reads']
    requests._mode_baseline = tuple(captured_requests['fresh_mode_readback']['baseline'])
    requests._mode_binding_at_request = requests._mode_callbacks
    requests.fresh_mode_reads = captured_requests['fresh_mode_readback']['reads']
    before_requests = requests.snapshot()
    assert before_requests['pending_request_count'] == 2220
    before_fir, before_irq = machine.dsp_upsample_fir_copy.snapshot(), machine.interrupts.snapshot()
    assert before_fir == diagnostic['dsp_upsample_fir_copy'] and afe.snapshot() == expected_afe
    registers = diagnostic['registers']['registers']
    assert registers[15] == START_PC and registers[13] == 0x40005C14
    machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in enumerate(registers):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(START_PC | 1)

    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_afe_start_configuration_return')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=RETURN_PC, end=RETURN_PC)
    try:
        assert CoreMachine.run(machine, 1, quantum=1000) == 'native_afe_start_configuration_return'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(15) == RETURN_PC
    assert [(row['pc'], row['address'], row['direction'], row['width'], row['value'])
            for row in machine.board.accesses] == [
        (START_PC, OPERATION, 'write', 2, 1),
        (0x081845A4, CONFIGURATION, 'read', 2, 0x900),
        (0x081845B0, CONFIGURATION, 'write', 2, 0x900)]
    owner = machine.afe_pending_audio_start
    state = owner.snapshot()
    assert state['mcu_start_requests'] == state['mcu_configuration_reads'] == state['mcu_configuration_reasserts'] == 1
    assert state['pending_engine_request'] and state['shared_operation_bus_word'] == 1
    assert machine.board.config[OPERATION] == 1
    assert machine.board.config[CONFIGURATION] == 0x900
    assert state['dsp_samples_audio_interrupts_mcu_irqs'] == 'unimplemented; none generated'
    assert requests.snapshot() == before_requests
    assert machine.dsp_upsample_fir_copy.snapshot() == before_fir
    assert machine.interrupts.snapshot() == before_irq
    expected_afe['registers']['80400020'] = 1
    assert afe.snapshot() == expected_afe
    assert machine.read(0, 0x100000) == low
    assert machine.read(0x40000000, 0xA000) == sram
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data
    # A retained output request is never exposed as physical operation status,
    # and neither disabling the owner nor the passive AFE model may erase it.
    owner.enabled = False
    for width in (1, 2, 4):
        with pytest.raises(Trap):
            machine.board.read(OPERATION, width)
    for value in (0, 1):
        with pytest.raises(Trap):
            machine.board.write(OPERATION, 2, value)
    assert machine.board.read(CONFIGURATION, 2) == 0x900
    assert machine.board.config[OPERATION] == 1
    assert owner.snapshot()['mcu_start_requests'] == 1
