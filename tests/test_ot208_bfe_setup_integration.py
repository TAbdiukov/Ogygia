"""Real OT208Machine dynamic CALRCOUT stack guards, without a boot shortcut."""
import os
import struct

import pytest
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


SP = 0x40005000
SCRATCH = 0x40008000


def run_to(machine, target, maximum=500):
    for _ in range(maximum):
        if machine.cpu.reg(15) == target:
            return
        assert machine.run(1, quantum=1) == 'budget_exhausted'
    pytest.fail(f'native helper did not reach {target:#x}')


@pytest.fixture
def native_machine():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    events = []
    profile = OT208Profile(variant='alnl1-unlocked', mode='ui-first', dsp_policy='boot-peer',
        entry=0x080EBA8C, reset_cpsr=0xF3, ram_size=0xA000, remap=False,
        nor_identification=False, assert_bootstrap=False, interrupts=False, timers=False,
        boot_power=False, keypad_irq=False, capture_frames=False)
    machine = OT208Machine(path, profile, trace=lambda category, event, **data: events.append((category, event, data)))
    machine.map_region(0x1000, 0xFF000, 'independent native helper low RAM')
    machine.map_region(0x40000000, 0xA000, 'independent native helper stack/code')
    machine.write(0x40001868, machine.firmware.data[0x27DDF8:0x27DEAC])
    machine.write(0x45A04, struct.pack('<I', 0x2E000000))
    machine.write(SP + 0x80, struct.pack('<I', 0x400018D1))
    machine.write(SP + 0xA8, struct.pack('<I', 0x400017B3))
    machine.board.config.update({0x80410064: 1, 0x80500400: 0x2E00, 0x80500404: 6, 0x80500300: 0x1F20})
    for register, value in {0: 5, 1: 0, 2: 0, 3: 0, 4: 0x459EC, 5: 0x080EB305,
                            6: 0xBB544, 7: 0, 13: SP + 60, 14: 0x080EB3FF}.items():
        machine.cpu.set_reg(register, value)
    return machine, machine.opaque_bfe_setup, events


def completed_native_helper(native_machine):
    machine, control, events = native_machine
    run_to(machine, 0x080EBC20)
    assert control.snapshot()['completed_register_windows'] == 3
    assert control.unknown_range == (SP + 8, SP + 10)
    return machine, control, events


def test_each_native_window_installs_rearms_and_cleans_up_the_common_gate(native_machine):
    machine, control, events = native_machine
    assert machine._bfe_setup_memory_hooks is None and control.unknown_range is None
    boundaries = ((0x080EBB36, 'saved'), (0x080EBBAA, 'masked'), (0x080EBBEA, 'complete'))
    for final_pc, phase in boundaries:
        run_to(machine, final_pc)
        assert control.sequence_pending
        assert machine._active_opaque_control is control
        assert machine._opaque_debug_write_hook is not None
        assert machine._bfe_setup_memory_hooks is not None
        machine.run(1, quantum=1)
        assert not control.sequence_pending and control.snapshot()['phase'] == phase
        assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
        assert control.unknown_byte_mask == 2
    armed = [data['phase'] for _, event, data in events if event == 'nonessential_opaque_dsp_control']
    retired = [data['phase'] for _, event, data in events if event == 'opaque_control_register_discarded']
    assert armed == ['initial', 'rmw', 'echo']
    assert retired == ['saved', 'masked', 'complete']
    assert control.snapshot()['read_only_echo_board_validated']
    assert machine.board.bfe.calrcout_control_value() == 0


def test_functional_reads_reject_the_unknown_lane_while_diagnostics_and_low_byte_remain_available(native_machine):
    machine, control, _ = completed_native_helper(native_machine)
    assert machine.read(SP + 8, 1) == b'\0'
    assert machine.diagnostic_memory_read(SP + 8, 4) == b'\0' * 4
    with pytest.raises(Trap, match='functional model read'):
        machine.read(SP + 8, 2)
    with pytest.raises(Trap, match='functional model read'):
        machine.read(SP - 54, 64)
    assert control.unknown_byte_mask == 2


@pytest.mark.parametrize('opcode,start', [
    (0xE5D01000, SP + 9),   # ARM LDRB r1,[r0].
    (0xE1D010B0, SP + 8),   # ARM LDRH r1,[r0].
    (0xE5901000, SP + 6),   # Word starts before the guarded lane.
    (0xE890FFFF, SP - 52),  #64-byte LDM reaches the guarded lane in its last word.
])
def test_real_cpu_unscoped_byte_halfword_word_and_bulk_reads_stop_before_consumption(native_machine, opcode, start):
    machine, control, _ = completed_native_helper(native_machine)
    machine.write(SCRATCH, struct.pack('<I', opcode))
    machine.cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    machine.cpu.set_reg(15, SCRATCH)
    machine.cpu.set_reg(0, start)
    machine.cpu.set_reg(1, 0xDEADBEEF)
    with pytest.raises(Trap, match='opaque BFE setup'):
        machine.run(1, quantum=1)
    assert machine.cpu.reg(15) == SCRATCH
    if opcode != 0xE890FFFF:
        assert machine.cpu.reg(1) == 0xDEADBEEF
    # LDM may already load its earlier known source words before the last
    # word traps; its destination PC must never consume the unknown word.
    assert control.unknown_byte_mask == 2


def test_real_fetch_of_a_guarded_stack_instruction_stops_before_execution(native_machine):
    machine, control, _ = completed_native_helper(native_machine)
    # Diagnostic host writes do not establish guest-produced known data.
    machine.write(SP + 8, struct.pack('<H', 0x2101))  # Thumb MOVS r1,#1.
    machine.cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xF3)
    machine.cpu.set_reg(15, (SP + 8) | 1)
    machine.cpu.set_reg(1, 0xDEADBEEF)
    with pytest.raises(Trap, match='instruction fetch'):
        machine.run(1, quantum=1)
    assert machine.cpu.reg(1) == 0xDEADBEEF and control.unknown_byte_mask == 2


def test_real_byte_overwrites_release_only_the_unknown_high_lane(native_machine):
    machine, control, _ = completed_native_helper(native_machine)
    machine.write(SCRATCH, struct.pack('<2I', 0xE5C01000, 0xE5D02000))  # STRB;LDRB.
    machine.cpu.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
    machine.cpu.set_reg(15, SCRATCH)
    machine.cpu.set_reg(0, SP + 8)
    machine.cpu.set_reg(1, 0xA5)
    machine.run(1, quantum=2)
    assert control.unknown_byte_mask == 2 and machine.cpu.reg(2) == 0xA5
    machine.cpu.set_reg(15, SCRATCH)
    machine.cpu.set_reg(0, SP + 9)
    machine.cpu.set_reg(1, 0x5A)
    machine.run(1, quantum=2)
    assert control.unknown_byte_mask == 0 and control.known_overwrite_bytes == 1
    assert machine.read(SP + 8, 2) == b'\xA5\x5A'


def test_irq_divergence_during_a_short_window_does_not_clean_up_the_unknown_register(native_machine):
    machine, control, _ = native_machine
    run_to(machine, 0x080EBB30)
    assert control.sequence_pending and machine._active_opaque_control is control
    machine.cpu.set_reg(15, 0x18)
    with pytest.raises(Trap, match='interrupted'):
        machine.run(1, quantum=1)
    assert control.sequence_pending and machine._opaque_debug_write_hook is not None
    assert control.unknown_byte_mask == 2
