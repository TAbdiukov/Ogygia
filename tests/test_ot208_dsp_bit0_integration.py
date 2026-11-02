"""The real native echo records one known bit through both Machine observers."""
from dataclasses import replace
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.machine import OT208Machine
from ot208.profile import load_profile
from ot208.opaque_dsp_bit0_control import OpaqueDSPBit0ControlEcho, ADDRESS, READ_PC, GATE_PC
from phoneemu.errors import Trap
from test_ot208_opaque_dsp_bit0_control import context, SP


@pytest.fixture
def native_fragment():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')
    def create(*, selected=True):
        profile = load_profile(Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml')
        profile = replace(profile, entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False, capture_frames=False)
        machine = OT208Machine(path, profile)
        c = context(machine.firmware.data)
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent native bit0 echo frame')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'independent native bit0 echo SRAM')
        machine.write(0, bytes(c['low']))
        machine.write(0x40000000, bytes(c['sram']))
        machine.board.sherif = c['owner']
        machine.opaque_dsp_bit0_control = (OpaqueDSPBit0ControlEcho(machine.firmware.data,
            memory_read=machine.read, registers=machine.cpu.reg,
            sherif_snapshot=c['owner'].snapshot, word_known_mask=c['owner'].word_known_mask,
            record_partial=c['owner'].record_bit0_control_update, enabled=True) if selected else None)
        for n, value in enumerate(c['regs']):
            machine.cpu.set_reg(n, value)
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
        machine.cpu.branch(READ_PC | 1)
        return machine, c
    return create


def test_native_echo_preserves_unknown_high_bits_through_actual_store_and_clobber(native_fragment):
    machine, c = native_fragment()
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'isolated_bit0_echo_gate')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=GATE_PC, end=GATE_PC)
    try:
        assert machine.run(1, quantum=30) == 'isolated_bit0_echo_gate'
    finally:
        machine.uc.hook_del(hook)
    state = machine.opaque_dsp_bit0_control.snapshot()
    assert state['completed'] and state['board_store_validated'] and state['global_store_observed']
    assert state['known_mask'] == 1 and state['unknown_mask'] == 0xFFFE
    assert c['owner'].word_known_mask(ADDRESS) == 1 and ADDRESS not in c['owner'].known_words
    assert machine.cpu.reg(0) == 1 and machine.cpu.reg(1) == 0x6B244
    assert machine.cpu.reg(13) == SP and machine.cpu.cpsr == 0x80000033
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    with pytest.raises(Trap, match='consume unknown bits'):
        c['owner'].read_override(ADDRESS, 2)
    assert machine.read(0x08000000, 0x400000) == machine.firmware.data
    assert machine.diagnostic('native fragment')['opaque_dsp_bit0_control'] == state


def test_missing_guard_keeps_unknown_word_diagnostic(native_fragment):
    machine, c = native_fragment(selected=False)
    with pytest.raises(Trap, match='no prior MCU-authored'):
        machine.run(1, quantum=3)
    assert c['owner'].word_known_mask(ADDRESS) == 0


def test_pending_echo_rejects_before_another_device_can_mutate(native_fragment):
    machine, c = native_fragment()
    assert machine.board.read(ADDRESS, 2) == 0
    calls = []
    machine.board.slow_clock = SimpleNamespace(write_override=lambda *a, **kw: calls.append(a) or True)
    with pytest.raises(Trap):
        machine.board.write(0x80200220, 2, 0)
    assert calls == [] and c['owner'].word_known_mask(ADDRESS) == 0
