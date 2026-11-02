"""The native MED coefficient copy uses Board without a DSP response."""
import copy
import hashlib
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.dsp_upsample_fir_copy import DSPUpsampleFIRCopy
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine


DESTINATION, SOURCE, STORE_PC, COPY_EXIT = 0x681073B4, 0x0823707E, 0x080D97C4, 0x080D97CC
TABLE_SHA256 = '2c552fa7a176dc22c785084a13fdc865d2de948429de40cff3794b9b3c194548'


@pytest.fixture
def checkpoint():
    path = os.environ.get('OT208_UPSAMPLE_FIR_CHECKPOINT')
    if not path:
        pytest.skip('external native upsample FIR checkpoint is not configured')
    root = Path(path)
    return root, json.loads((root / 'diagnostic.json').read_text())


def test_active_constructor_binds_actual_memory_and_registers_but_needs_native_context(create_machine):
    machine = create_machine()
    owner = machine.dsp_upsample_fir_copy
    assert isinstance(owner, DSPUpsampleFIRCopy) and owner.enabled
    assert owner._read == machine.read
    machine.cpu.set_reg(13, 0x1000)
    assert owner._regs(13) == machine.cpu.reg(13) == 0x1000
    machine.cpu.branch(STORE_PC | 1)
    before = copy.deepcopy(owner.snapshot())
    with pytest.raises(Trap):
        machine.board.write(DESTINATION, 2, 0x88)
    assert owner.snapshot() == before


def test_strict_and_non_startup_constructors_leave_the_copy_unowned():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not image:
        pytest.skip('external unlocked firmware is not configured')
    for mode, startup in (('strict', True), ('ui-first', False)):
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
            entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False,
            capture_frames=False, mode=mode, startup_config=startup)
        machine = OT208Machine(image, profile)
        assert machine.dsp_upsample_fir_copy is None
        machine.cpu.branch(STORE_PC | 1)
        with pytest.raises(Trap, match='Unknown essential MMIO write'):
            machine.board.write(DESTINATION, 2, 0x88)


def test_actual_native_sixteen_store_loop_uses_board_without_advancing_audio(
        create_machine, checkpoint):
    root, diagnostic = checkpoint
    machine = create_machine()
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'captured native MED upsample FIR RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'captured native MED upsample FIR SRAM')
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    machine.write(0, low)
    machine.write(0x40000000, sram)
    owner = machine.dsp_upsample_fir_copy
    table = machine.read(SOURCE, 32)
    assert hashlib.sha256(table).hexdigest() == TABLE_SHA256
    # Restore only this checkpoint's actual pending MCU-output history as an
    # explicit predecessor fixture; do not manufacture requests or DSP results.
    captured_requests = diagnostic['dsp_runtime_request']
    pending = machine.dsp_runtime_request
    pending._requests = copy.deepcopy(captured_requests['requests'])
    pending._sp = captured_requests['frame_sp']
    pending._job_state = copy.deepcopy(captured_requests['identified_job']['last_validated_state'])
    pending.blocked_reads = captured_requests['blocked_reads']
    assert len(pending._requests) == captured_requests['pending_request_count'] > 0
    # Other owners remain the real constructor objects. Their unchanged state
    # below checks that capturing this output cannot advance requests or replies.
    previous_owners = {
        name: copy.deepcopy(getattr(machine, name).snapshot())
        for name in ('dsp_runtime_request', 'virtual_receive_job_underflow',
                     'virtual_frame_marker') if getattr(machine, name, None) is not None}
    previous_irq = copy.deepcopy(machine.interrupts.snapshot())
    machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    registers = diagnostic['registers']['registers']
    assert registers[15] == STORE_PC and registers[13] == 0x27F94
    for register, value in enumerate(registers):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(STORE_PC | 1)

    def stop(uc, pc, width, user):
        if pc == COPY_EXIT:
            machine.pending = ('stop', 'native_upsample_fir_copy_exit')
            uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=COPY_EXIT, end=COPY_EXIT)
    try:
        # Execute only the captured copy. The channel setup and DSP command
        # following 080D97CC are neither executed nor replaced with completion.
        assert CoreMachine.run(machine, 1, quantum=1000) == 'native_upsample_fir_copy_exit'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(15) == COPY_EXIT
    expected = [(STORE_PC, DESTINATION + 2 * index, 2,
                 int.from_bytes(table[2 * index:2 * index + 2], 'little'))
                for index in range(16)]
    assert [(row['pc'], row['address'], row['width'], row['value'])
            for row in machine.board.accesses if row['direction'] == 'write'] == expected
    assert not [row for row in machine.board.accesses if row['direction'] == 'read']
    state = owner.snapshot()
    assert state['mcu_copy_stores_complete'] and state['captured_halfwords'] == 16
    assert owner.sequence_pending is False
    assert machine.device_transaction is None and machine._active_opaque_control is None
    assert machine.read(0, 0x100000) == low
    assert machine.read(0x40000000, 0xA000) == sram
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data
    assert machine.interrupts.snapshot() == previous_irq
    for name, snapshot in previous_owners.items():
        assert getattr(machine, name).snapshot() == snapshot
    for width in (1, 2, 4):
        with pytest.raises(Trap):
            machine.board.read(DESTINATION, width)
