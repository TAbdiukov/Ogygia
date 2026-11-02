"""Native repeated debug reads and masked echoes retain unknown information.

Boot readiness and prior MCU configuration are independent fixtures. The
first/repeated cache tails and masked store/clobber execute external code.
"""
import struct

import pytest

from ot208 import opaque_dsp_debug_cache as cache
from ot208 import opaque_dsp_masked_echo as masked
from phoneemu.errors import Trap
from test_ot208_virtual_frame_marker_integration import native_machine, run_to


CACHE_SP, MASKED_SP = 0x40001000, 0x40005C44


def captured_request(machine):
    # Explicit fixture for the earlier actual command, whose own native
    # provenance and invalidation have separate regressions.
    machine.dsp_calibration._request = dict(command=7, address=0x5000008A, width=2,
        pc=0x080EBC20, frame_sp=0x40005AE0, state=0, external_table=0x08236D54)


def prepare_cache_entry(machine, *, command=False, r1=0):
    for n, value in {0: 0x50000080 if command else 0, 1: r1, 2: 1, 4: 0x5FAA,
        5: 0, 6: 0xB9F68, 7: 0x58000020 if command else 0x500000A0,
        12: 0x080ED305, 13: CACHE_SP, 14: 0x4000182B}.items():
        machine.cpu.set_reg(n, value)


@pytest.fixture
def used_cache(native_machine):
    machine, events = native_machine()
    captured_request(machine)
    for destination, source, size in ((cache.CALLER, cache.CALLER_SOURCE, cache.CALLER_SIZE),
                                      (cache.VENEER, cache.VENEER_SOURCE, cache.VENEER_SIZE)):
        offset = source - 0x08000000
        machine.write(destination, machine.firmware.data[offset:offset + size])
    machine.write(CACHE_SP + 0x1C, struct.pack('<I', 0x4000182B))
    machine.write(CACHE_SP + 0x34, struct.pack('<I', 0x0819A267))
    machine.board.dsp_configuration.registers[0x8030000C] = 0x40
    for address in (0x58000032, 0x58000038):
        assert machine.board.sherif.write_override(address, 2, 0, pc=0x08197800)
    prepare_cache_entry(machine)
    run_to(machine, cache.READ_PC, cache.CLOBBER_PC, 'first_a4_discard')
    # This is the actual known APB-cache update after the first bounded gate.
    run_to(machine, cache.CLOBBER_PC, 0x080ED430, 'known_apb_cache_update')
    assert machine.read(cache.NEXT_CACHE, 2) == b'\x40\0'
    prepare_cache_entry(machine, command=True)
    run_to(machine, cache.COMMAND_READ_PC, cache.COMMAND_FOLLOWING_PCS[-1], 'first_command_discard')
    assert machine.opaque_dsp_debug_cache.unknown_byte_mask == 0x303
    return machine, events


def test_actual_nonzero_r1_repeat_waits_for_known32_clobber_and_keeps_old_cache_unknown(used_cache):
    machine, _ = used_cache
    guard = machine.opaque_dsp_debug_cache
    original = machine.diagnostic_memory_read(cache.CACHE, 10)
    prepare_cache_entry(machine, r1=0xB9F68)
    machine.cpu.branch(cache.READ_PC | 1)
    assert machine.run(1, quantum=8) == 'budget_exhausted'
    assert machine.cpu.reg(15) == cache.CLOBBER_PC
    assert machine.cpu.reg(1) == 0xB9F68 and guard.sequence_pending
    assert machine._active_opaque_control is guard
    assert machine.cpu.cpsr & 0xF0000000 == 0x60000000  # Actual known40==40 CMP.
    with pytest.raises(Trap, match='unknown DSP debug-cache'):
        machine.read(cache.CACHE, 2)
    run_to(machine, cache.CLOBBER_PC, 0x080ED434, 'extended_known_r1_clobber')
    assert machine.cpu.reg(1) == 0 and machine.cpu.reg(7) == 0x58000020
    assert machine.cpu.cpsr & 0xF0000000 == 0x60000000
    assert not guard.sequence_pending and machine._active_opaque_control is None
    a4 = guard.snapshot()['sites'][0]
    assert a4['issued_count'] == a4['merged_count'] == a4['discarded_count'] == 2
    assert a4['cached_read_count'] == a4['extended_r1_count'] == 1
    prepare_cache_entry(machine, command=True)
    run_to(machine, cache.COMMAND_READ_PC, cache.COMMAND_FOLLOWING_PCS[-1], 'repeated_command_discard')
    command = guard.snapshot()['sites'][1]
    assert command['issued_count'] == command['merged_count'] == command['discarded_count'] == 2
    assert command['cached_read_count'] == 1
    assert guard.unknown_byte_mask == 0x303 and guard.known_overwrite_bytes == 0
    assert machine.diagnostic_memory_read(cache.CACHE, 10) == original
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    for address in (cache.CACHE, cache.COMMAND_CACHE):
        with pytest.raises(Trap, match='unknown DSP debug-cache'):
            machine.read(address, 2)


@pytest.mark.parametrize('bad_source', ['partial', 'nonzero'])
def test_repeat_cannot_get_a_known_r1_clobber_from_unknown_or_different_slave_word(used_cache, bad_source):
    machine, _ = used_cache
    memory = machine.board.sherif
    if bad_source == 'partial':
        memory._known_masks[0x58000032] = 1  # Independently seeded partial-knowledge fixture.
    else:
        assert memory.write_override(0x58000032, 2, 1)
    prepare_cache_entry(machine, r1=0xB9F68)
    machine.cpu.branch(cache.READ_PC | 1)
    with pytest.raises(Trap, match='word32'):
        machine.run(1, quantum=20)
    assert machine.opaque_dsp_debug_cache.unknown_byte_mask == 0x303
    assert machine.opaque_dsp_debug_cache.known_overwrite_bytes == 0
    assert machine.opaque_dsp_debug_cache.snapshot()['sites'][0]['issued_count'] == 1


@pytest.fixture
def masked_machine(native_machine):
    machine, events = native_machine()
    captured_request(machine)
    assert machine.opaque_dsp_masked_echo is not None
    assert machine.board.sherif.write_override(masked.KNOWN_ADDRESS, 2, 0, pc=0x08197800)
    for destination, source, size in ((masked.HELPER, masked.HELPER_SOURCE, masked.HELPER_SIZE),
            (masked.CALLER, masked.CALLER_SOURCE, masked.CALLER_SIZE),
            (masked.OUTER_CALLER, masked.OUTER_SOURCE, masked.OUTER_SIZE)):
        offset = source - 0x08000000
        machine.write(destination, machine.firmware.data[offset:offset + size])
    for offset, value in ((0x14, 0x4000323B), (0x2C, 0x400017FB), (0x44, 0x0819A267)):
        machine.write(MASKED_SP + offset, struct.pack('<I', value))
    for n, value in {0: 0, 1: 0xBB428, 2: 0xBB428, 4: 0, 5: 0xFFFF,
        6: 0x58000020, 7: 0x500000A0, 12: 0x08198A2D, 13: MASKED_SP, 14: 0x4000323B}.items():
        machine.cpu.set_reg(n, value)
    return machine, events


def test_actual_masked_echo_keeps_low11_unknown_and_generic_reads_invalidated(masked_machine):
    machine, _ = masked_machine
    words = machine.board.sherif.known_words
    run_to(machine, masked.READ_PC, masked.CLOBBER_PC, 'native_masked_echo_discard')
    state = machine.opaque_dsp_masked_echo.snapshot()
    assert state['known_mask'] == 0xF800 and state['unknown_mask'] == 0x07FF
    assert state['board_store_validated'] and state['global_store_observed']
    assert state['admitted_reads'] == state['completed_discards'] == 1
    assert machine.cpu.reg(0) == 0 and machine.cpu.cpsr & 0xF0000000 == 0x40000000
    assert machine.board.sherif.known_words == words
    assert machine.board.sherif.word_known_mask(masked.ADDRESS) == 0
    assert masked.ADDRESS not in machine.board.sherif.known_words
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None
    with pytest.raises(Trap, match='command/staging read is unavailable'):
        machine.board.read(masked.ADDRESS, 2)
    for reader in (machine.read, machine.diagnostic_memory_read):
        with pytest.raises(Trap, match='MMIO or unmapped'):
            reader(masked.ADDRESS, 2)
    assert machine.opaque_bfe_backup.snapshot()['unknown_bit_mask'] == 0xE000


def test_pending_masked_echo_preflights_unrelated_store_before_other_owner_mutation(masked_machine):
    machine, _ = masked_machine
    machine.cpu.branch(masked.READ_PC | 1)
    assert machine.run(1, quantum=1) == 'budget_exhausted'
    assert machine._active_opaque_control is machine.opaque_dsp_masked_echo
    before = dict(machine.board.bfe.backing)
    with pytest.raises(Trap, match='single native masked same-word'):
        machine.board.write(0x80500408, 2, 0x1234)
    assert machine.board.bfe.backing == before
    assert machine.opaque_dsp_masked_echo.snapshot()['known_mask'] == 0
    assert machine.board.sherif.word_known_mask(masked.ADDRESS) == 0
