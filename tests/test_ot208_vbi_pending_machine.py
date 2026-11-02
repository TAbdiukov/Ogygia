"""A real native VBI output stays pending through Board routing."""
from collections import deque
import copy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.vbi_pending_audio_notification import VBIPendingAudioNotification
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine


PORT, STORE_PC, NEXT_PC = 0x80320004, 0x08184B86, 0x08184B88


def test_active_constructor_binds_real_provenance_but_rejects_unproved_output(create_machine):
    machine = create_machine()
    owner = machine.vbi_pending_audio_notification
    assert isinstance(owner, VBIPendingAudioNotification) and owner.enabled
    assert owner._read == machine.read
    machine.cpu.branch(STORE_PC | 1)
    before = copy.deepcopy(owner.snapshot())
    with pytest.raises(Trap):
        machine.board.write(PORT, 2, 0x838)
    assert owner.snapshot() == before
    assert PORT not in machine.board.config


def test_strict_or_nonstartup_construction_does_not_accept_vbi_notification():
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not image:
        pytest.skip('external unlocked firmware is not configured')
    for mode, startup in (('strict', True), ('ui-first', False)):
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
            entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False,
            capture_frames=False, mode=mode, startup_config=startup)
        machine = OT208Machine(image, profile)
        assert machine.vbi_pending_audio_notification is None
        machine.cpu.branch(STORE_PC | 1)
        with pytest.raises(Trap):
            machine.board.write(PORT, 2, 0x838)


def test_actual_native_store_records_no_completion_readback_irq_or_ram_change(create_machine):
    capture = os.environ.get('OT208_VBI_CHECKPOINT')
    if not capture:
        pytest.skip('external complete native VBI-output checkpoint is not configured')
    root = Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    machine = create_machine()
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'captured native VBI-output RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'captured native VBI-output SRAM')
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    machine.write(0, low)
    machine.write(0x40000000, sram)

    # Restore the captured MCU output histories. These are prior requests,
    # never new hardware replies, DSP completion or synthesized queue entries.
    afe, captured_afe = machine.afe_pending_audio_start, diagnostic['afe_pending_audio_start']
    afe._start = copy.deepcopy(captured_afe['captured_start'])
    afe._config_read = copy.deepcopy(captured_afe['captured_configuration_read'])
    afe._config_write = copy.deepcopy(captured_afe['captured_configuration_reassert'])
    machine.board.config.update({int(address, 16): value for address, value
        in diagnostic['afe_configuration']['registers'].items()})
    assert afe.snapshot() == captured_afe
    sherif, captured_sherif = machine.board.sherif, diagnostic['known_mcu_sherif']
    words = {int(address, 16): value for address, value
        in json.loads((root / 'sherif-authored-words.json').read_text()).items()}
    sherif._words = dict(words)
    sherif._known_masks = dict.fromkeys(words, 0xFFFF)
    for address, partial in captured_sherif['partial_words'].items():
        address = int(address)
        sherif._words[address], sherif._known_masks[address] = partial['representative'], partial['known_mask']
    sherif.active = captured_sherif['active']
    sherif.counts = copy.deepcopy(captured_sherif['counts'])
    sherif.seed_sources = copy.deepcopy(captured_sherif['seed_sources'])
    sherif.last_readiness = captured_sherif['last_readiness']
    sherif.recent = deque(copy.deepcopy(captured_sherif['recent']), maxlen=64)
    assert json.loads(json.dumps(sherif.snapshot())) == captured_sherif
    assert machine.board.sherif.known_words.get(0x5800041C) != 2
    before_afe, before_sherif = afe.snapshot(), sherif.snapshot()
    before_irq = machine.interrupts.snapshot()
    before_requests = machine.dsp_runtime_request.snapshot()
    registers = diagnostic['registers']['registers']
    assert registers[15] == STORE_PC
    machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in enumerate(registers):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(STORE_PC | 1)

    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_vbi_store_retired')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=NEXT_PC, end=NEXT_PC)
    try:
        assert CoreMachine.run(machine, 1, quantum=100) == 'native_vbi_store_retired'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(15) == NEXT_PC
    assert [(row['pc'], row['address'], row['direction'], row['width'], row['value'])
            for row in machine.board.accesses] == [(STORE_PC, PORT, 'write', 2, 0x838)]
    assert machine.board.config.get(PORT) is None
    assert afe.snapshot() == before_afe and sherif.snapshot() == before_sherif
    assert machine.interrupts.snapshot() == before_irq
    assert machine.dsp_runtime_request.snapshot() == before_requests
    assert machine.read(0, 0x100000) == low and machine.read(0x40000000, 0xA000) == sram
    assert machine.read(0x08000000, len(machine.firmware.data)) == machine.firmware.data
    state = copy.deepcopy(machine.vbi_pending_audio_notification.snapshot())
    # Retirement guards persist when capture is disabled after the output.
    machine.vbi_pending_audio_notification.enabled = False
    for width in (1, 2, 4):
        with pytest.raises(Trap):
            machine.board.read(PORT, width)
        with pytest.raises(Trap):
            machine.board.write(PORT, width, 0x838)
    after = machine.vbi_pending_audio_notification.snapshot()
    assert after == state | dict(enabled=False)
