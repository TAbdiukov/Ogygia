"""One captured analog configuration read through real Board/opaque lifecycle.

Captured parent metadata is restored for this isolated nine-instruction replay;
it is not a complete timed-device checkpoint or a source-cold boot claim.
"""
import copy
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.opaque_analog_audio_power_read import ADDRESS, READ_PC, PATH, OpaqueAnalogAudioPowerRead
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_receive_policy_machine import create_machine
from tests.test_ot208_opaque_analog_audio_power_read import analog_read_evidence, analog_read_fixture
from tests.test_ot208_virtual_wt_stop_native import restore_captured_wt_state


def test_constructor_binds_real_pending_output_owners_and_delegates_before_stop(create_machine):
    m = create_machine()
    owner = m.opaque_analog_audio_power_read
    assert isinstance(owner, OpaqueAnalogAudioPowerRead) and owner.enabled
    assert owner._read == m.read and owner._analog == m.analog_audio_power_request.snapshot
    assert owner._afe == m.afe_pending_audio_start.snapshot
    assert owner._wt == m.virtual_wt_stop_service.snapshot
    assert owner._word() == m.board.afe.backing.get(ADDRESS)
    before = owner.snapshot()
    assert owner.read_override(ADDRESS, 2, pc=0, sp=0) is None
    assert owner.snapshot() == before and m._active_opaque_control is None


def test_strict_dsp_constructor_has_no_analog_opaque_owner():
    firmware = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not firmware:
        pytest.skip('external unlocked image is required')
    profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
        remap=False, boot_power=False, boot_inputs=False, assert_bootstrap=False)
    assert OT208Machine(firmware, profile).opaque_analog_audio_power_read is None


def captured_machine(create_machine, f):
    m = create_machine()
    m.memory.unmap(0)
    m.map_region(0, 0x100000, 'actual analog-read checkpoint RAM')
    if not any(region.base == 0x40000000 for region in m.memory.descriptors):
        m.map_region(0x40000000, 0xA000, 'actual analog-read checkpoint SRAM')
    m.write(0, bytes(f.low)); m.write(0x40000000, bytes(f.sram))
    m.board.afe.backing.update(f.backing)
    m.analog_audio_power_request._request = copy.deepcopy(f.analog['captured_request'])
    afe = m.afe_pending_audio_start
    afe._start = copy.deepcopy(f.afe['captured_start'])
    afe._config_read = copy.deepcopy(f.afe['captured_configuration_read'])
    afe._config_write = copy.deepcopy(f.afe['captured_configuration_reassert'])
    restore_captured_wt_state(m.virtual_wt_stop_service,
        Path(os.environ['OT208_ANALOG_CONTROL_READ_CHECKPOINT']))
    assert m.analog_audio_power_request.snapshot() == f.analog
    assert afe.snapshot() == f.afe and m.virtual_wt_stop_service.snapshot() == f.wt
    m.uc.reg_write(UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for register, value in enumerate(f.regs): m.cpu.set_reg(register, value)
    m.cpu.branch(READ_PC | 1)
    return m


def test_actual_captured_read_bypasses_retired_full_word_guard_then_retires_safely(create_machine, analog_read_fixture):
    f = analog_read_fixture
    m = captured_machine(create_machine, f)
    owner = m.opaque_analog_audio_power_read
    before = (m.diagnostic_memory_read(0, 0x100000),
        m.diagnostic_memory_read(0x40000000, 0xA000), copy.deepcopy(m.board.afe.backing),
        m.interrupts.snapshot(), m.virtual_wt_stop_service.snapshot())
    events = []
    m.trace = lambda category, event, **fields: events.append(event)
    def stop(uc, pc, size, user):
        m.pending = ('stop', 'actual_analog_control_clobbers_complete'); uc.emu_stop()
    hook = m.uc.hook_add(UC_HOOK_CODE, stop, begin=PATH[-1], end=PATH[-1])
    try:
        assert CoreMachine.run(m, 1, quantum=50) == 'actual_analog_control_clobbers_complete'
    finally:
        m.uc.hook_del(hook)
    assert [(row['pc'], row['address'], row['direction'], row['width'], row['value'])
        for row in m.board.accesses] == [(READ_PC, ADDRESS, 'read', 2, 0x1F)]
    assert owner.snapshot()['completed'] and not owner.sequence_pending
    assert owner.snapshot()['known_mask'] == 0x1F and owner.snapshot()['unknown_mask'] == 0xFFE0
    assert m._active_opaque_control is None and m._opaque_debug_write_hook is None
    assert m.cpu.reg(0) == 1 and m.cpu.reg(1) == 0 and m.cpu.cpsr == 0x60000033
    assert [event for event in events if event.startswith('opaque_analog_power_')] == [
        'opaque_analog_power_read', 'opaque_analog_power_discarded']
    assert before == (m.diagnostic_memory_read(0, 0x100000),
        m.diagnostic_memory_read(0x40000000, 0xA000), m.board.afe.backing,
        m.interrupts.snapshot(), m.virtual_wt_stop_service.snapshot())
    assert m.board.afe.backing[ADDRESS] == 0xFF
    with pytest.raises(Trap, match='Unsupported OT208'):
        m.board.read(ADDRESS, 2)
    assert not m.opaque_analog_audio_power_low2_clear.snapshot()['issued']


def test_wrong_width_leaves_parent_backing_and_exclusive_gate_untouched(create_machine, analog_read_fixture):
    m = captured_machine(create_machine, analog_read_fixture)
    before = copy.deepcopy(m.board.afe.backing), m.opaque_analog_audio_power_read.snapshot()
    with pytest.raises(Trap): m.board.read(ADDRESS, 4)
    assert before == (m.board.afe.backing, m.opaque_analog_audio_power_read.snapshot())
    assert m._active_opaque_control is None and m._opaque_debug_write_hook is None
