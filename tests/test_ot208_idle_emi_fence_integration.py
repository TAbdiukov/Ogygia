"""The reserved IDLE fence page is an exact device, never ordinary memory."""
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208 import opaque_idle_emi_fence as fence
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


SP = 0x40007B9C


def run_to(machine, start, end, reason, *, quantum=30):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', reason)
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=end, end=end)
    machine.cpu.branch(start | 1)
    try:
        assert machine.run(1, quantum=quantum) == reason
    finally:
        machine.uc.hook_del(hook)


def prepare_context(machine):
    for index, value in enumerate([fence.ADDRESS, 0x303, 0x80000300, 0x34, 23, 0x13, 1,
        0x4000612C, 0, 0, 0x400079E0, 0x40007BD4, 0x40007BD4, SP, 0x40000E93]):
        machine.cpu.set_reg(index, value)


@pytest.fixture
def native_fence():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(*, selected=True):
        events = []
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
            dsp_policy='boot-peer', calibration_policy='virtual-failure',
            frame_control_policy='virtual-input' if selected else 'strict',
            entry=0x40000EC0, reset_cpsr=0xF3, remap=False, nor_identification=True,
            assert_bootstrap=False, timers=False, interrupts=False, boot_power=False,
            boot_inputs=False, security_engine=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        machine.map_region(0x40000000, 0xA000, 'independent native IDLE frame')
        for destination, source, size in ((fence.HELPER, fence.HELPER_SOURCE, fence.HELPER_SIZE),
                                          (fence.VENEER, fence.VENEER_SOURCE, fence.VENEER_SIZE)):
            offset = source - 0x08000000
            machine.write(destination, machine.firmware.data[offset:offset + size])
        machine.write(SP + 0x24, struct.pack('<I', fence.SAVED_RETURN))
        prepare_context(machine)
        assert (machine.opaque_idle_emi_fence is not None) == selected
        # Execute the actual native DMA_GLBSTA word load, rather than setting
        # its read counter or fabricating a drained-DMA status fixture.
        run_to(machine, 0x40000E98, 0x40000E9C, 'native_dma_idle_observed')
        assert machine.board.dma.snapshot()['global_status_reads'] == 1
        prepare_context(machine)
        return machine, events
    return create


def test_native_fence_discards_opaque_halfword_and_observes_only_unrelated_known_store(native_fence):
    machine, events = native_fence()
    # This preceding native sequence computes the reserved address and known
    # incoming flags; the test does not forge flags at the discard boundary.
    run_to(machine, 0x40000EC2, fence.CLOBBER_PC, 'native_idle_fence_discarded')
    model = machine.opaque_idle_emi_fence
    state = model.snapshot()
    assert state['admitted_reads'] == state['completed_discards'] == state['native_known_stores'] == 1
    assert not state['sequence_pending'] and state['persistent_unknown_ram'] == 'none; unknown read is never stored'
    assert machine.read(fence.KNOWN_STORE, 4) == b'\1\0\0\0'
    assert machine.cpu.reg(0) == 0 and machine.cpu.cpsr == 0x400000F3
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    assert not any(region.base <= fence.ADDRESS < region.base + region.size
                   for region in machine.memory.descriptors)
    reads = [fields for category, event, fields in events if category == 'mmio' and event == 'access'
             and fields['address'] == fence.ADDRESS]
    assert [(item['direction'], item['width'], item['pc']) for item in reads] == [('read', 2, fence.READ_PC)]
    assert machine.diagnostic('checked')['opaque_idle_emi_fence']['completed_discards'] == 1


@pytest.mark.parametrize('reader', ['read', 'diagnostic_memory_read'])
@pytest.mark.parametrize('offset,width', [(0, 2), (0, 4), (2, 2), (0xFFE, 2)])
def test_byte_memory_apis_reject_the_device_page_before_any_fence_callback(native_fence, reader, offset, width):
    machine, _ = native_fence()
    machine.cpu.branch(fence.READ_PC | 1)
    before = machine.opaque_idle_emi_fence.snapshot()
    sentinel = ('trap', 'preserve preexisting diagnostics')
    machine.pending = sentinel
    with pytest.raises(Trap, match='MMIO or unmapped'):
        getattr(machine, reader)(fence.ADDRESS + offset, width)
    assert machine.pending is sentinel and machine.opaque_idle_emi_fence.snapshot() == before
    assert machine._active_opaque_control is None


@pytest.mark.parametrize('offset,width', [(0, 1), (0, 4), (2, 2), (0xFFE, 2)])
def test_board_has_no_other_read_width_address_or_writable_page_contract(native_fence, offset, width):
    machine, _ = native_fence()
    machine.cpu.branch(fence.READ_PC | 1)
    with pytest.raises(Trap, match='exact native discarded halfword'):
        machine.board.read(fence.ADDRESS + offset, width)
    with pytest.raises(Trap, match='no writable storage'):
        machine.board.write(fence.ADDRESS + offset, width, 0)
    assert machine.opaque_idle_emi_fence.snapshot()['admitted_reads'] == 0


def test_wrong_guest_caller_cannot_turn_reserved_page_into_a_zero_memory_alias(native_fence):
    machine, _ = native_fence()
    machine.write(0x40009000, struct.pack('<2H', 0x8808, 0xE7FE))  # Independent LDRH r0,[r1].
    machine.cpu.set_reg(1, fence.ADDRESS)
    machine.cpu.branch(0x40009001)
    with pytest.raises(Trap, match='exact native discarded halfword'):
        machine.run(1, quantum=2)
    assert machine.opaque_idle_emi_fence.snapshot()['admitted_reads'] == 0
    assert machine.board.accesses[-1]['value'] is None


def test_strict_profile_keeps_reserved_page_unmapped(native_fence):
    machine, _ = native_fence(selected=False)
    assert machine.opaque_idle_emi_fence is None
    assert not any(start <= fence.ADDRESS <= end for start, end, permissions in machine.uc.mem_regions())
    with pytest.raises(Trap, match='MMIO or unmapped'):
        machine.read(fence.ADDRESS, 2)
    with pytest.raises(Trap, match='Unknown essential MMIO'):
        machine.board.read(fence.ADDRESS, 2)


def test_pending_flash_restoration_prevents_an_unproved_fence_reply(native_fence):
    machine, _ = native_fence()
    machine.cpu.branch(fence.READ_PC | 1)
    machine.flash_bus.pending.append((machine.profile.image_base, 2))
    try:
        with pytest.raises(Trap, match='pending mapped NOR restorations'):
            machine.board.read(fence.ADDRESS, 2)
    finally:
        machine.flash_bus.restore()
    assert machine.opaque_idle_emi_fence.snapshot()['admitted_reads'] == 0


def test_second_fence_needs_a_new_actual_native_dma_read(native_fence):
    machine, _ = native_fence()
    run_to(machine, 0x40000EC2, fence.CLOBBER_PC, 'first_idle_fence_discarded')
    prepare_context(machine)
    with pytest.raises(Trap, match='new native global DMA-status'):
        run_to(machine, 0x40000EC2, fence.CLOBBER_PC, 'unproved_repeat_fence')
    run_to(machine, 0x40000E98, 0x40000E9C, 'new_native_dma_idle_observed')
    prepare_context(machine)
    machine.cpu.set_reg(3, 3)  # Actual next loop carries elapsed qbits, not prologue0x34.
    run_to(machine, 0x40000EC2, fence.CLOBBER_PC, 'second_idle_fence_discarded')
    assert machine.opaque_idle_emi_fence.snapshot()['completed_discards'] == 2
    assert machine.cpu.reg(3) == 3
    assert machine.board.dma.snapshot()['global_status_reads'] == 2
