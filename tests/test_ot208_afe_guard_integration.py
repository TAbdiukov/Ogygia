"""External native EQ read fragments exercise Board/shared-gate integration.

These fixtures establish a reset-helper frame and prior MCU coefficient writes;
they do not claim to execute or replace the complete phone bootstrap.
"""
import os
import struct

import pytest

from ot208.afe_config import COEFFICIENTS, WRITES, EQ_SAVED_RETURN
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR


START = 0x080DA5D0


@pytest.fixture
def native_machine():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    def make(*, dsp_policy='boot-peer', interrupts=False):
        events = []
        profile = OT208Profile(variant='alnl1-unlocked', mode='ui-first', ram_size=0xA000,
            dsp_policy=dsp_policy, entry=START, reset_cpsr=0xF3, remap=False,
            nor_identification=False, assert_bootstrap=False, timers=False,
            interrupts=interrupts, boot_power=False, boot_inputs=False,
            security_engine=False, seed_completion=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        machine.map_region(0x40000000, 0xA000, 'independent native EQ-fragment stack')
        machine.write(0x40001000, struct.pack('<4I', 0, 0, 0, EQ_SAVED_RETURN))
        machine.cpu.set_reg(13, 0x40001000)
        machine.cpu.set_reg(5, 0x80400040)
        for address in COEFFICIENTS:
            machine.board.write(address, 2, WRITES[address][0])
        return machine, events
    return make


def test_native45_read_fragment_rearms_shared_guard_and_never_releases_physical_readback(native_machine):
    machine, events = native_machine()
    def stop(cpu, address, width, user):
        machine.pending = ('stop', 'native_eq_fragment_complete')
        cpu.emu_stop()
    machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080D905A, end=0x080D905A)
    assert machine.run(1, quantum=400) == 'native_eq_fragment_complete'
    guard = machine.opaque_afe_coefficients
    assert guard.reads == guard.discarded_reads == 45 and not guard.sequence_pending
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    assert len([event for _, event, state in events if event == 'nonessential_opaque_dsp_control']) == 45
    assert len([event for _, event, state in events if event == 'opaque_control_register_discarded']) == 45
    assert not machine.opaque_debug_control.snapshot()['issued']
    assert not machine.opaque_audio_control.snapshot()['issued']
    with pytest.raises(Trap, match='write-only'):
        machine.board.read(0x80400040, 2)


def test_internal_deadline_fence_cannot_consume_budget_or_detach_live_coefficient_guard(native_machine):
    machine, _ = native_machine()
    assert machine.run(1, quantum=4) == 'budget_exhausted'
    guard = machine.opaque_afe_coefficients
    assert machine.instruction_clock() == 4 and guard.reads == 1 and guard.sequence_pending
    assert machine._active_opaque_control is guard
    machine.request_deadline_reschedule()
    assert machine.run(1, quantum=5) == 'budget_exhausted'
    assert machine.instruction_clock() == 9
    assert guard.discarded_reads == 1 and not guard.sequence_pending
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.cpu.reg(1) == 0x80400044 and machine.device_transaction is None


def test_real_irq_before_coefficient_clobber_stops_before_any_handler_instruction(native_machine):
    machine, events = native_machine(interrupts=True)
    machine.run(1, quantum=4)
    machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr & ~0x80)
    machine.interrupts.write(0x80020020, 4, 1)
    machine.interrupts.request(0)
    before = machine.instruction_clock()
    with pytest.raises(Trap, match='loop diverged'):
        machine.run(1, quantum=10)
    assert machine.instruction_clock() == before and machine.cpu.reg(15) == 0x18
    assert machine.opaque_afe_coefficients.sequence_pending
    assert machine.opaque_afe_coefficients.discarded_reads == 0
    assert len([event for _, event, _ in events if event == 'native_irq_entry']) == 1


def test_live_code_change_before_clobber_is_trapped_before_instruction_executes(native_machine):
    machine, _ = native_machine()
    machine.run(1, quantum=4)
    machine.write(0x080DA5D8, b'\x00\x20')  # Independent MOVS r0,#0 mutation.
    before = machine.instruction_clock()
    with pytest.raises(Trap, match='code changed'):
        machine.run(1, quantum=1)
    assert machine.instruction_clock() == before
    assert machine.cpu.reg(0) == 0 and machine.opaque_afe_coefficients.discarded_reads == 0


def test_unsupported_coefficient_read_width_never_arms_guard_or_uses_old_afe_shadow(native_machine):
    machine, _ = native_machine()
    machine.cpu.set_reg(15, 0x080DA5D6)
    machine.cpu.set_reg(0, 0)
    for width in (1, 4):
        with pytest.raises(Trap, match='halfword workaround'):
            machine.board.read(0x80400040, width)
    assert machine.opaque_afe_coefficients.reads == 0
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None


def test_strict_dsp_profile_keeps_ordinary_write_only_read_diagnostic(native_machine):
    machine, _ = native_machine(dsp_policy='strict')
    assert machine.opaque_afe_coefficients is None
    with pytest.raises(Trap, match='write-only'):
        machine.run(1, quantum=10)
    assert machine._active_opaque_control is None and machine.device_transaction is None
