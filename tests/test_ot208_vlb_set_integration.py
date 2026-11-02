"""Real native OR8 passes through Board, shared gate and the partial AFE owner.

The fixture executes the earlier45 coefficient reads and VLB clear, plus the
separate runtime12 and90 native output stores. Other bootstrap/task metadata
is independently supplied; this is not a cold-boot acceptance test.
"""
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.afe_config import COEFFICIENTS, WRITES, EQ_SAVED_RETURN
from ot208.dsp_bridge import DSPBridgeWrites, UNLOCKED_SHA256
from ot208.dsp_runtime_audio_copy import DSPRuntimeAudioCopy, SAVED_RETURNS, SOURCES, DESTINATIONS
from ot208.opaque_vlb_control import SAVED_RETURN as CLEAR_RETURN
from ot208.opaque_vlb_set import ADDRESS, READ_PC, STORE_PC, OpaqueAFEVLBSet
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap
from test_ot208_dsp_bridge_runtime_integration import complete_prefix, prepare_runtime, run_runtime


SP, TCB = 0x27FF4, 0x280AC


def run_to(machine, start, end, *, quantum=400):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_fragment_complete')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=end, end=end)
    machine.cpu.branch(start | 1)
    try:
        assert machine.run(1, quantum=quantum) == 'native_fragment_complete'
    finally:
        machine.uc.hook_del(hook)


@pytest.fixture
def native_vlb_set():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(*, enabled=True):
        events = []
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
            dsp_policy='boot-peer', calibration_policy='virtual-failure', frame_control_policy='virtual-input',
            entry=0x080DA5D0, reset_cpsr=0xF3, remap=False, nor_identification=True,
            assert_bootstrap=False, timers=False, interrupts=False, boot_power=False,
            boot_inputs=False, security_engine=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        assert machine.opaque_afe_vlb_set is not None
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent MED frame, task metadata and native sources')
        machine.map_region(0x40000000, 0xA000, 'independent earlier AFE and output frames')
        for address in COEFFICIENTS:
            machine.board.write(address, 2, WRITES[address][0])
        machine.write(0x4000100C, struct.pack('<I', EQ_SAVED_RETURN))
        machine.cpu.set_reg(13, 0x40001000)
        machine.cpu.set_reg(5, 0x80400040)
        run_to(machine, 0x080DA5D0, 0x080D905A)
        assert machine.opaque_afe_coefficients.snapshot()['discarded_reads'] == 45
        machine.board.afe.write_override(ADDRESS, 2, 8)  # Explicit prior MCU request fixture.
        machine.write(0x40007998, struct.pack('<I', CLEAR_RETURN))
        for index, value in {0: 0x80400000, 1: 0x1120, 2: 0, 3: ADDRESS, 13: 0x40007974}.items():
            machine.cpu.set_reg(index, value)
        run_to(machine, 0x080D8D48, 0x080D8D56)
        assert machine.opaque_afe_vlb.snapshot()['discarded_register_and_flags_verified']
        assert machine.board.afe.snapshot()['iir_request']['opaque_masked_clears'] == 1

        bridge = DSPBridgeWrites(machine.firmware.data, memory_read=machine.read,
            audio_snapshot=lambda: dict(firmware_sha256=UNLOCKED_SHA256, complete=True,
                writes=18, expected_writes=18, native_index=0))
        bridge.configure_runtime_parameters(enabled=True)
        machine.board.dsp_bridge = bridge
        complete_prefix(machine)
        prepare_runtime(machine)
        run_runtime(machine)
        copies = DSPRuntimeAudioCopy(machine.firmware.data, memory_read=machine.read,
            bridge_snapshot=bridge.snapshot, enabled=True)
        machine.board.dsp_runtime_audio_copy = copies
        for offset, value in (*SAVED_RETURNS, (0x10, 0x8330)):
            machine.write(SP + offset, struct.pack('<I', value))
        machine.write(SP, bytes(12))
        machine.write(0x8330, struct.pack('<I', 0x62374))
        for stage, source in enumerate(SOURCES):
            words = tuple(0x80 + 0x100 * stage + 13 * i for i in range(45))
            machine.write(source, struct.pack('<45H', *words))
        machine.write(0x40006594, struct.pack('<I', TCB))
        for offset, value in ((0xC, 0x5441534B), (0x24, 0x274B0), (0x30, 0xBF8), (0x5C, 0x081ED355)):
            machine.write(TCB + offset, struct.pack('<I', value))
        machine.write(TCB + 0x10, b'MED\0')
        for index, value in {0: SOURCES[0], 1: SOURCES[1], 2: 0, 3: DESTINATIONS[0],
                4: 0x80, 5: 45, 6: 0x58000220, 7: 0x8330, 10: 0x274B0,
                11: 0x280A4, 12: 0, 13: SP, 14: 0x0819CD1F}.items():
            machine.cpu.set_reg(index, value)
        # Execute both actual copy loops. Separate SHERIF count requests and
        # the DP_AUDIO_PAR RMW are outside this fixture's admission scope.
        run_to(machine, 0x081854F8, 0x08185506)
        run_to(machine, 0x08185508, 0x0818551C)
        assert copies.snapshot()['complete'] and copies.snapshot()['total_writes'] == 90
        assert machine.cpu.cpsr & 0xF0000000 == 0x60000000  # Real final CMP45 establishes carry.
        machine.opaque_afe_vlb_set = OpaqueAFEVLBSet(machine.firmware.data,
            memory_read=machine.diagnostic_memory_read, afe_snapshot=machine.board.afe.snapshot,
            runtime_copy_snapshot=copies.snapshot, record_partial=machine.board.afe.record_vlb_masked_set,
            word_known_mask=machine.board.afe.word_known_mask, registers=lambda n: machine.cpu.reg(n), enabled=enabled)
        return machine, events
    return create


def test_native_or8_mutates_owner_once_and_observes_real_global_store(native_vlb_set):
    machine, events = native_vlb_set()
    guard, order = machine.opaque_afe_vlb_set, []
    record, observe = guard._record, guard.observe_guest_write
    def record_once(**kwargs):
        order.append(('board', machine.board.afe.iir_request_count))
        return record(**kwargs)
    def observe_once(*args, **kwargs):
        order.append(('global', machine.board.afe.iir_request_count))
        return observe(*args, **kwargs)
    guard._record, guard.observe_guest_write = record_once, observe_once
    before = len(events)
    run_to(machine, 0x08185528, 0x08185532)
    state, request = guard.snapshot(), machine.board.afe.snapshot()['iir_request']
    assert state['completed'] and state['board_store_mutated'] and state['global_store_observed']
    assert sorted(kind for kind, count in order) == ['board', 'global']
    assert next(count for kind, count in order if kind == 'board') == 1
    assert request['requests'] == 2 and request['opaque_masked_sets'] == request['opaque_masked_clears'] == 1
    assert request['known_mask'] == 0xFFF7 and request['unknown_mask'] == 8 and request['current_bus_word'] == 8
    assert request['native_zero_overwrites'] == 0
    assert machine.cpu.reg(0) == machine.cpu.reg(1) == 8
    assert machine.cpu.cpsr & 0xF0000000 == 0x20000000
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert machine.device_transaction is None and not machine.opaque_debug_gate.active
    accesses = [data for category, event, data in events[before:] if category == 'mmio' and event == 'access']
    assert [(data['direction'], data['address'], data['width'], data['value'], data['pc']) for data in accesses] == [
        ('read', ADDRESS, 2, 0, READ_PC), ('write', ADDRESS, 2, 8, STORE_PC)]
    with pytest.raises(Trap, match='UNKNOWN'):
        machine.board.read(ADDRESS, 2)
    for reader in (machine.read, machine.diagnostic_memory_read):
        with pytest.raises(Trap, match='MMIO or unmapped'):
            reader(ADDRESS, 2)


def test_unrelated_pending_mmio_write_is_rejected_before_passive_owner_mutation(native_vlb_set):
    machine, _ = native_vlb_set()
    run_to(machine, 0x08185528, 0x0818552C)
    assert machine._active_opaque_control is machine.opaque_afe_vlb_set
    assert machine.board.config[0x80400024] == 0
    with pytest.raises(Trap, match='unrelated write'):
        machine.board.write(0x80400024, 2, 0x100)  # Valid passive config if no pending gate existed.
    assert machine.board.config[0x80400024] == 0
    assert machine.board.afe.iir_request_count == 1 and machine.board.afe.vlb_masked_sets == 0
    assert machine.opaque_afe_vlb_set.sequence_pending


@pytest.mark.parametrize('failure', ['disabled', 'task', 'source', 'width'])
def test_no_wrong_context_or_width_can_reuse_opaque_read(native_vlb_set, failure):
    machine, _ = native_vlb_set(enabled=failure != 'disabled')
    if failure == 'task':
        machine.write(TCB + 0x10, b'L1\0\0')
    elif failure == 'source':
        machine.write(SOURCES[0], b'\xFF\xFF')
    if failure == 'width':
        machine.cpu.branch(READ_PC | 1)
        machine.cpu.set_reg(2, ADDRESS)
        with pytest.raises(Trap, match='halfword'):
            machine.board.read(ADDRESS, 4)
    else:
        with pytest.raises(Trap):
            run_to(machine, 0x08185528, 0x08185532)
    assert not machine.opaque_afe_vlb_set.snapshot()['issued']
    assert machine.board.afe.word_known_mask(ADDRESS) == 0xFFF7
    assert machine.board.afe.iir_request_count == 1 and machine.board.afe.vlb_masked_sets == 0


def test_wrong_native_flags_stop_before_store_or_owner_mutation(native_vlb_set):
    machine, _ = native_vlb_set()
    machine.cpu.branch(0x08185529)
    assert machine.run(1, quantum=4) == 'budget_exhausted'
    assert machine.cpu.reg(15) == STORE_PC and machine.cpu.reg(0) == 8
    machine.uc.reg_write(UC_ARM_REG_CPSR, machine.cpu.cpsr & ~0x20000000)
    before = machine.instruction_clock()
    with pytest.raises(Trap, match='known MCU request and flags'):
        machine.run(1, quantum=1)
    assert machine.instruction_clock() == before and machine.cpu.reg(15) == STORE_PC
    assert machine.board.afe.iir_request_count == 1 and machine.board.afe.vlb_masked_sets == 0
    assert machine.board.afe.word_known_mask(ADDRESS) == 0xFFF7
