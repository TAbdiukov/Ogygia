"""Native IRQ EMI recovery is distinct from the earlier IDLE drain.

The independent IRQ frame enters the actual external ARM caller. Its native
Thumb helper creates the saved frame, state3, address and flags used by the
opaque-read guard; the fixture supplies no physical reserved-page value.
"""
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_SPSR

from ot208 import opaque_idle_emi_fence as fence
from ot208 import opaque_idle_emi_recovery as recovery
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


FRAME_SP = 0x400053E4
IRQ_SP = FRAME_SP + 0x48


def run_to(machine, start, end, reason, *, thumb=True, quantum=60):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', reason)
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=end, end=end)
    machine.cpu.branch(start | int(thumb))
    try:
        assert machine.run(1, quantum=quantum) == reason
    finally:
        machine.uc.hook_del(hook)


def prepare_irq(machine):
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x92)  # Native masked ARM IRQ bank.
    machine.uc.reg_write(UC_ARM_REG_SPSR, 0x13)  # Interrupted ARM SVC had I clear.
    for index, value in {0: 0x80000100, 1: 0x13, 2: 0, 3: 0x34,
            4: 23, 5: 0x13, 6: 1, 7: 0x4000612C, 10: 0x400079E0,
            11: 0x40007BD4, 12: 0x080D6B31, 13: IRQ_SP, 14: 0x40000E44}.items():
        machine.cpu.set_reg(index, value)
    machine.write(0x40006130, struct.pack('<I', 2))


@pytest.fixture
def native_recovery():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(*, selected=True):
        events = []
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
            dsp_policy='boot-peer', calibration_policy='virtual-failure',
            frame_control_policy='virtual-input' if selected else 'strict',
            entry=recovery.CALLER, reset_cpsr=0x92, remap=False, nor_identification=True,
            assert_bootstrap=False, timers=False, interrupts=False, boot_power=False,
            boot_inputs=False, security_engine=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        machine.map_region(0x40000000, 0xA000, 'independent native IRQ recovery code and frame')
        # Include the native ARM caller's literal at E58, the first IDLE helper
        # and the IRQ helper. Every byte comes from the external runtime input.
        start = recovery.CALLER_SOURCE - 0x08000000
        size = recovery.HELPER + recovery.HELPER_SIZE - recovery.CALLER
        machine.write(recovery.CALLER, machine.firmware.data[start:start + size])
        start = fence.VENEER_SOURCE - 0x08000000
        machine.write(fence.VENEER, machine.firmware.data[start:start + fence.VENEER_SIZE])
        machine.board.write(0x80000118, 2, 0)  # Known native-authored MCU selector fixture.
        run_to(machine, 0x40000E98, 0x40000E9C, 'actual_dma_idle_read')
        assert machine.board.dma.snapshot()['global_status_reads'] == 1
        prepare_irq(machine)
        assert (machine.opaque_idle_emi_recovery is not None) is selected
        return machine, events
    return create


def test_actual_arm_irq_caller_and_thumb_tail_discard_the_reserved_read(native_recovery):
    machine, events = native_recovery()
    run_to(machine, recovery.CALLER, recovery.CLOBBER_PC, 'native_irq_recovery_discarded', thumb=False)
    state = machine.opaque_idle_emi_recovery.snapshot()
    assert state['admitted_reads'] == state['completed_discards'] == 1
    assert state['last_frame_sp'] == FRAME_SP and not state['sequence_pending']
    assert state['discarded_register_and_flags_verified']
    assert state['persistent_unknown_ram'] == 'none; no stores'
    assert state['physical_read_data_cache_alias_and_bus_latency'] == 'UNKNOWN'
    assert machine.read(FRAME_SP + 0x1C, 12) == struct.pack('<3I', 0x40000DAC, 0x40000E44, 0x080D6B31)
    assert machine.read(0x40006130, 4) == struct.pack('<I', 3)  # Actual pre-read helper store.
    assert machine.cpu.reg(0) == 3 and machine.cpu.cpsr == 0xB2
    assert machine.opaque_idle_emi_fence.snapshot()['admitted_reads'] == 0
    assert machine.board.dma.snapshot()['global_status_reads'] == 1  # No invented fresh IRQ-side status read.
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    reads = [fields for category, event, fields in events if category == 'mmio' and event == 'access'
             and fields['address'] == recovery.ADDRESS]
    assert [(item['direction'], item['width'], item['pc']) for item in reads] == [('read', 2, recovery.READ_PC)]
    assert machine.diagnostic('checked')['opaque_idle_emi_recovery']['completed_discards'] == 1


def test_original_idle_fence_still_owns_its_exact_pc_after_recovery(native_recovery):
    machine, _ = native_recovery()
    run_to(machine, recovery.CALLER, recovery.CLOBBER_PC, 'irq_recovery_discarded', thumb=False)
    sp = 0x40007B9C
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0xF3)
    machine.write(sp + 0x24, struct.pack('<I', fence.SAVED_RETURN))
    for index, value in enumerate([fence.ADDRESS, 0x303, 0x80000300, 0x34, 23, 0x13, 1,
            0x4000612C, 0, 0, 0x400079E0, 0x40007BD4, 0x40007BD4, sp, 0x40000E93]):
        machine.cpu.set_reg(index, value)
    run_to(machine, 0x40000EC2, fence.CLOBBER_PC, 'original_idle_discarded')
    assert machine.opaque_idle_emi_fence.snapshot()['completed_discards'] == 1
    assert machine.opaque_idle_emi_recovery.snapshot()['completed_discards'] == 1
    assert machine.read(fence.KNOWN_STORE, 4) == struct.pack('<I', 1)
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None


@pytest.mark.parametrize('reader', ['read', 'diagnostic_memory_read'])
@pytest.mark.parametrize('offset,width', [(0, 2), (0, 4), (2, 2), (0xFFE, 2)])
def test_byte_memory_apis_never_call_either_reserved_page_guard(native_recovery, reader, offset, width):
    machine, _ = native_recovery()
    machine.cpu.branch(recovery.READ_PC | 1)
    before = (machine.opaque_idle_emi_recovery.snapshot(), machine.opaque_idle_emi_fence.snapshot())
    sentinel = ('trap', 'retain existing diagnostic')
    machine.pending = sentinel
    with pytest.raises(Trap, match='MMIO or unmapped'):
        getattr(machine, reader)(recovery.ADDRESS + offset, width)
    assert machine.pending is sentinel
    assert (machine.opaque_idle_emi_recovery.snapshot(), machine.opaque_idle_emi_fence.snapshot()) == before
    assert not any(region.base <= recovery.ADDRESS < region.base + region.size
                   for region in machine.memory.descriptors)
    assert machine._active_opaque_control is None


@pytest.mark.parametrize('offset,width', [(0, 1), (0, 4), (2, 2), (0xFFE, 2)])
def test_recovery_does_not_expand_page_widths_addresses_or_writes(native_recovery, offset, width):
    machine, _ = native_recovery()
    machine.cpu.branch(recovery.READ_PC | 1)
    with pytest.raises(Trap, match='exact native'):
        machine.board.read(recovery.ADDRESS + offset, width)
    with pytest.raises(Trap, match='no writable storage'):
        machine.board.write(recovery.ADDRESS + offset, width, 0)
    assert machine.opaque_idle_emi_recovery.snapshot()['admitted_reads'] == 0
    assert machine.opaque_idle_emi_fence.snapshot()['admitted_reads'] == 0


def test_wrong_native_pc_remains_diagnostic_instead_of_falling_through_to_zero(native_recovery):
    machine, _ = native_recovery()
    machine.write(0x40009000, struct.pack('<2H', 0x8808, 0xE7FE))  # Independent LDRH r0,[r1].
    machine.cpu.set_reg(1, recovery.ADDRESS)
    machine.cpu.branch(0x40009001)
    with pytest.raises(Trap, match='exact native discarded halfword'):
        machine.run(1, quantum=2)
    assert machine.opaque_idle_emi_recovery.snapshot()['admitted_reads'] == 0
    assert machine.opaque_idle_emi_fence.snapshot()['admitted_reads'] == 0
    assert machine.board.accesses[-1]['value'] is None


def test_pending_flash_restoration_blocks_recovery_without_supplying_bus_data(native_recovery):
    machine, _ = native_recovery()
    machine.flash_bus.pending.append((machine.profile.image_base, 2))
    try:
        with pytest.raises(Trap, match='pending mapped NOR restorations'):
            run_to(machine, recovery.CALLER, recovery.CLOBBER_PC, 'unproved_recovery', thumb=False)
    finally:
        machine.flash_bus.restore()
    assert machine.opaque_idle_emi_recovery.snapshot()['admitted_reads'] == 0
    assert machine.device_transaction is None


def test_pending_tail_preflights_board_writes_before_mutating_known_config(native_recovery):
    machine, _ = native_recovery()
    run_to(machine, recovery.CALLER, recovery.READ_PC, 'before_reserved_read', thumb=False)
    assert machine.board.read(recovery.ADDRESS, 2) == 0
    assert machine._active_opaque_control is machine.opaque_idle_emi_recovery
    assert machine.opaque_idle_emi_recovery.sequence_pending
    with pytest.raises(Trap, match='unexpected Board write'):
        machine.board.write(0x80000118, 2, 1)
    assert machine.board.config[0x80000118] == 0
    assert machine.opaque_idle_emi_recovery.sequence_pending


def test_strict_profile_keeps_both_optional_guards_and_the_page_absent(native_recovery):
    machine, _ = native_recovery(selected=False)
    assert machine.opaque_idle_emi_fence is machine.opaque_idle_emi_recovery is None
    assert not any(start <= recovery.ADDRESS <= end for start, end, permissions in machine.uc.mem_regions())
    with pytest.raises(Trap, match='MMIO or unmapped'):
        machine.read(recovery.ADDRESS, 2)
    with pytest.raises(Trap, match='Unknown essential MMIO'):
        machine.board.read(recovery.ADDRESS, 2)
