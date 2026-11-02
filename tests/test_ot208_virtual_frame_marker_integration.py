"""Approved frame-input routing uses native fragments, preserving strict data.

Readiness, prior virtual-input counts and completed cleanup state are explicit
fixture setup. Actual marker1 production, BFE save/RO restore, and essential
consumer instructions execute unchanged from the external image.
"""
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208 import opaque_frame_marker as frame
from ot208 import opaque_bfe_backup as backup
from ot208 import virtual_frame_marker as virtual
from phoneemu.errors import Trap
from test_ot208_sherif import ready_states


FRAME_SP, CAL_SP, READ_SP = 0x40002000, 0x40005C04, 0x40005C44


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


@pytest.fixture
def native_machine():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(policy='virtual-input'):
        events = []
        profile = OT208Profile(variant='alnl1-unlocked', mode='ui-first', ram_size=0xA000,
            dsp_policy='boot-peer', calibration_policy='virtual-failure', frame_control_policy=policy,
            entry=virtual.CONSUMER, reset_cpsr=0xF3, remap=False, nor_identification=False,
            assert_bootstrap=False, timers=False, interrupts=False, boot_power=False,
            boot_inputs=False, security_engine=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        assert (machine.virtual_frame_marker is not None) == (policy == 'virtual-input')
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent frame-input fixture RAM')
        machine.map_region(0x40000000, 0xA000, 'independent frame-input fixture SRAM')
        # Only readiness is seeded. The actual marker is not seeded and has to
        # be authored by the following native store before the input can work.
        states = ready_states()
        memory = machine.board.sherif
        memory._state_callbacks = tuple(lambda state=states[name]: state
            for name in ('peer', 'configuration', 'audio', 'opaque'))
        memory._word_callbacks = tuple((name, lambda: {}) for name in ('peer', 'configuration', 'audio'))
        assert memory.try_activate() and memory.word_known_mask(frame.ADDRESS) == 0
        for destination, source, size in ((frame.CALLEE, frame.CALLEE_SOURCE, frame.CALLEE_SIZE),
                (frame.CALLER, frame.CALLER_SOURCE, frame.CALLER_SIZE),
                (backup.CALLER, backup.CALLER_SOURCE, backup.CALLER_SIZE)):
            offset = source - 0x08000000
            machine.write(destination, machine.firmware.data[offset:offset + size])
        machine.write(FRAME_SP + 0x14, struct.pack('<I', 0x400017FB))
        machine.write(FRAME_SP + 0x2C, struct.pack('<I', 0x0819A267))
        machine.write(0xBB4C0, b'\1')
        for n, value in {4: 0xBB468, 5: 0xBB4B8, 6: 0x50000220, 13: FRAME_SP}.items():
            machine.cpu.set_reg(n, value)
        run_to(machine, frame.READ_PC, 0x400032B6, 'native_frame_marker_authored')
        assert memory.known_words[frame.ADDRESS] == 1 and memory.word_known_mask(frame.ADDRESS) == 0xFFFF
        assert machine.opaque_frame_marker.snapshot()['global_store_observed']
        machine.write(CAL_SP + 0x44, struct.pack('<I', backup.SAVED_RETURN))
        machine.write(CAL_SP + 0x6C, struct.pack('<I', backup.OUTER_RETURN))
        machine.write(0xE0000, b'\x9C\0')
        machine.write(0x45A00, struct.pack('<I', 0x12345678))
        machine.board.bfe.write_override(backup.ADDRESS, 2, 6)
        machine.board.bfe.write_override(0x80500408, 2, 0)
        for n, value in {0: 0x80500400, 4: 0x459EC, 13: CAL_SP}.items():
            machine.cpu.set_reg(n, value)
        run_to(machine, backup.READ_PC, 0x080EB3CC, 'native_backup_complete')
        # The three earlier approved virtual reads have separate real-native
        # regressions. Seed their observer counters here instead of rerunning
        # the complete calibration callback and its unrelated RF setup.
        machine.virtual_calibration_failure._next = 3
        machine.virtual_calibration_failure._frame_sp = CAL_SP
        machine.write(0x459EC, b'\1\0')
        machine.write(0x459C8, b'\xFF\x7F')
        machine.write(0x459B8, b'\0\0')
        machine.write(0x459BE, b'\0\0')
        for n, value in {0: 0x80500400, 4: 0x459EC, 5: 0x080EB305, 6: 0xE0000,
                         13: CAL_SP, 14: backup.SAVED_RETURN}.items():
            machine.cpu.set_reg(n, value)
        run_to(machine, backup.RESTORE_READ_PC, 0x080EB4B4, 'native_restore_complete')
        machine.write(0x459EC, b'\x0C\0')  # Independently established completed native cleanup state.
        for n, value in {0: 0x50000220, 1: virtual.CONSUMER | 1, 3: 0x12, 4: 0xB9E28,
                         5: 1, 6: 0x08230D24, 7: 0x08230C28, 13: READ_SP + 8,
                         14: backup.SAVED_RETURN}.items():
            machine.cpu.set_reg(n, value)
        return machine, events
    return create


def test_approved_input_routes_actual_native_read_without_mutating_known_word_or_taint(native_machine):
    machine, events = native_machine()
    before_ram = machine.diagnostic_memory_read(backup.SHADOW, 4)
    before_words = machine.board.sherif.known_words
    run_to(machine, virtual.CONSUMER, backup.SAVED_RETURN & ~1, 'native_virtual_frame_return')
    state = machine.virtual_frame_marker.snapshot()
    assert state['issued_test_inputs'] == 1 and not state['sequence_pending']
    assert machine.cpu.reg(13) == READ_SP + 8
    assert machine.board.sherif.known_words == before_words
    assert machine.board.sherif.known_words[frame.ADDRESS] == 1
    assert machine.board.sherif.word_known_mask(frame.ADDRESS) == 0xFFFF
    assert machine.diagnostic_memory_read(backup.SHADOW, 4) == before_ram
    assert machine.opaque_bfe_backup.snapshot()['unknown_bit_mask'] == 0xE000
    assert machine.opaque_bfe_backup.known_overwrite_bytes == 0
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    assert not [event for _, event, _ in events if event == 'native_firmware_assertion']
    with pytest.raises(Trap, match='unknown CALRCOUT'):
        machine.read(backup.SHADOW, 2)
    assert machine.diagnostic('checked')['virtual_frame_marker']['issued_test_inputs'] == 1


def test_strict_setting_keeps_real_known1_and_reaches_original_native_assertion(native_machine):
    machine, _ = native_machine(policy='strict')
    assert machine.virtual_frame_marker is None
    machine.cpu.branch(virtual.CONSUMER | 1)
    with pytest.raises(Trap, match='Native firmware assertion at 0x081d3eac; lr=0x0819748f'):
        machine.run(1, quantum=100)
    assert machine.cpu.reg(2) == 3912
    assert machine.board.sherif.known_words[frame.ADDRESS] == 1
    assert machine.board.sherif.word_known_mask(frame.ADDRESS) == 0xFFFF
    assert machine.opaque_bfe_backup.snapshot()['unknown_bit_mask'] == 0xE000


@pytest.mark.parametrize('failure', ['state', 'override', 'caller', 'fault_count', 'producer_code'])
def test_changed_essential_context_traps_before_supplying_any_virtual_input(native_machine, failure):
    machine, _ = native_machine()
    if failure == 'state': machine.write(0x459EC, b'\0\0')
    elif failure == 'override': machine.write(0xB9E36, b'\1\0')
    elif failure == 'caller': machine.write(READ_SP + 0x2C, bytes(4))
    elif failure == 'fault_count': machine.virtual_calibration_failure._next = 2
    else: machine.write(frame.CALLEE, b'\0\0')
    machine.cpu.branch(virtual.CONSUMER | 1)
    with pytest.raises(Trap, match='virtual frame marker'):
        machine.run(1, quantum=30)
    assert machine.virtual_frame_marker.snapshot()['issued_test_inputs'] == 0
    assert machine.board.sherif.known_words[frame.ADDRESS] == 1
    assert machine.opaque_bfe_backup.snapshot()['unknown_bit_mask'] == 0xE000


def test_other_read_sites_see_known_mcu1_and_functional_reads_cannot_issue_input(native_machine):
    machine, _ = native_machine()
    machine.cpu.branch(0x080ED304 | 1)
    assert machine.board.read(frame.ADDRESS, 2) == 1
    for reader in (machine.read, machine.diagnostic_memory_read):
        with pytest.raises(Trap, match='MMIO or unmapped'):
            reader(frame.ADDRESS, 2)
    assert machine.virtual_frame_marker.snapshot()['issued_test_inputs'] == 0


def test_second_native_consumer_does_not_reuse_the_single_virtual_input(native_machine):
    machine, _ = native_machine()
    run_to(machine, virtual.CONSUMER, backup.SAVED_RETURN & ~1, 'first_native_virtual_frame_return')
    machine.cpu.set_reg(1, virtual.CONSUMER | 1)
    machine.cpu.set_reg(13, READ_SP + 8)
    machine.cpu.set_reg(14, backup.SAVED_RETURN)
    machine.cpu.branch(virtual.CONSUMER | 1)
    with pytest.raises(Trap, match='only one exact'):
        machine.run(1, quantum=20)
    assert machine.virtual_frame_marker.snapshot()['issued_test_inputs'] == 1
    assert machine.board.sherif.known_words[frame.ADDRESS] == 1
    assert machine.board.sherif.word_known_mask(frame.ADDRESS) == 0xFFFF
    assert machine.opaque_bfe_backup.snapshot()['unknown_bit_mask'] == 0xE000
