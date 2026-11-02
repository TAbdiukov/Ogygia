"""The native runtime bridge copies fresh MCU RAM, with no DSP read result.

The initial 300 writes are independently admitted through the existing Board
contracts. The new caller/loop then executes unchanged external instructions.
This focused fixture does not claim a cold bootstrap or DSP execution.
"""
import hashlib
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE

from ot208 import dsp_bridge as bridge
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


RUNTIME_SP, RUNTIME_SOURCE, RUNTIME_DESTINATION = 0x2802C, 0x45C14, 0x68217F2C
PREFIX_KEYS = ('source', 'destination', 'writes', 'expected_writes', 'complete',
    'captured_sha256_le16', 'ram_copies', 'ram_copies_complete', 'rom_copies',
    'rom_copies_complete', 'late_ram_copies', 'late_ram_copies_complete', 'total_writes')


def guarded_store(machine, address, value, pc, sp, registers):
    machine.cpu.branch(pc | 1)
    machine.cpu.set_reg(13, sp)
    for index, data in enumerate(registers):
        machine.cpu.set_reg(index, data)
    machine.board.write(address, 2, value)


def complete_prefix(machine):
    """Exercise every existing admission; never patch internal copy counters."""
    sp = 0x40001000
    machine.write(sp + 20, struct.pack('<I', bridge.SAVED_RETURN))
    for index, value in enumerate(struct.unpack_from('<31H', machine.firmware.data, bridge.SOURCE - 0x08000000)):
        address = bridge.DESTINATION + 2 * index
        guarded_store(machine, address, value, bridge.STORE_PC, sp,
            (30 - index, bridge.SOURCE + 2 * (index + 1), address))
    machine.write(0x45BA8, b'\1')
    machine.write(0x45C00, b'\0')
    machine.write(sp - 4, struct.pack('<I', bridge.NESTED_RETURN))
    ram_words = [tuple(0x110 + stage * 0x200 + 11 * index for index in range(45)) for stage in range(2)]
    for (_, source, _, _), values in zip(bridge.RAM_COPIES, ram_words):
        machine.write(source, struct.pack('<45H', *values))
    for stage, ((_, source, destination, pc), values) in enumerate(zip(bridge.RAM_COPIES, ram_words)):
        for index, value in enumerate(values):
            address = destination + 2 * index
            registers = ((source + 2 * (index + 1), bridge.RAM_COPIES[1][1], index)
                         if stage == 0 else (index, source + 2 * (index + 1), address))
            guarded_store(machine, address, value, pc, sp - 16, registers)
    for _, source, destination, count, pc in bridge.ROM_COPIES:
        values = struct.unpack_from(f'<{count}H', machine.firmware.data, source - 0x08000000)
        for index, value in enumerate(values):
            address = destination + 2 * index
            guarded_store(machine, address, value, pc, sp,
                (address, count - 1 - index, source + 2 * (index + 1)))
    for offset, value in ((0, 0x081A9C43), (4, 0x080F1219), (20, 0x080E9605)):
        machine.write(sp + offset, struct.pack('<I', value))
    late_words = [tuple(0x70 + stage * 0x100 + 17 * index for index in range(count))
                  for stage, (_, _, _, count, _) in enumerate(bridge.LATE_RAM_COPIES)]
    for (_, source, _, count, _), values in zip(bridge.LATE_RAM_COPIES, late_words):
        machine.write(source, struct.pack(f'<{count}H', *values))
    for stage, ((_, source, destination, count, pc), values) in enumerate(zip(bridge.LATE_RAM_COPIES, late_words)):
        for index, value in enumerate(values):
            address = destination + 2 * index
            registers = ((source + 2 * (index + 1), bridge.LATE_RAM_COPIES[1][1], address, count - 1 - index)
                         if stage == 0 else (address, source + 2 * (index + 1), count - 1 - index, value))
            guarded_store(machine, address, value, pc, sp - 4, registers)
    assert machine.board.dsp_bridge.snapshot()['total_writes'] == 300


def prepare_runtime(machine, *, epoch=0):
    values = tuple(0x320 + epoch * 0x100 + 19 * index for index in range(12))
    machine.write(RUNTIME_SOURCE, struct.pack('<12H', *values))
    # The native helper PUSH supplies SP+0 and SP+4 itself. The fixture supplies
    # its already-existing outer call frames, independently of the old SRAM one.
    machine.write(RUNTIME_SP + 0x0C, struct.pack('<I', 0x081B6FFB))
    machine.write(RUNTIME_SP + 0x14, struct.pack('<I', 0x0813CE6D))
    machine.cpu.set_reg(4, RUNTIME_SOURCE)
    machine.cpu.set_reg(13, RUNTIME_SP + 8)
    machine.cpu.set_reg(14, 0x081B6FFB)
    return values


def run_runtime(machine, *, start=0x080F1250):
    def stop(uc, pc, width, user):
        machine.pending = ('stop', 'native_runtime_bridge_returned')
        uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop, begin=0x080F125A, end=0x080F125A)
    machine.cpu.branch(start | 1)
    try:
        assert machine.run(1, quantum=100) == 'native_runtime_bridge_returned'
    finally:
        machine.uc.hook_del(hook)


@pytest.fixture
def native_runtime_bridge():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    def create(*, enabled=True, prefix=True, selected=True):
        events = []
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000, mode='ui-first',
            dsp_policy='boot-peer', calibration_policy='virtual-failure',
            frame_control_policy='virtual-input' if selected else 'strict',
            entry=0x080F1250, reset_cpsr=0xF3, remap=False, nor_identification=True,
            assert_bootstrap=False, timers=False, interrupts=False, boot_power=False,
            boot_inputs=False, security_engine=False, capture_frames=False)
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
                               events.append((category, event, fields)))
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'independent native runtime parameter RAM and task frame')
        machine.map_region(0x40000000, 0xA000, 'independent earlier native copy frame')
        assert machine.board.dsp_bridge.snapshot()['runtime_parameters']['enabled'] is selected
        # Keep this fixture's earlier audio prerequisite explicit. No DSP words,
        # results, boot-peer acknowledgements or native task records are supplied.
        model = bridge.DSPBridgeWrites(machine.firmware.data, memory_read=machine.read,
            audio_snapshot=lambda: dict(firmware_sha256=bridge.UNLOCKED_SHA256, complete=True,
                writes=18, expected_writes=18, native_index=0))
        machine.board.dsp_bridge = model
        model.configure_runtime_parameters(enabled=enabled)
        if prefix:
            complete_prefix(machine)
        values = prepare_runtime(machine)
        return machine, events, values
    return create


def test_actual_native_null_second_source_copies_twelve_fresh_words_preserving_prefix(native_runtime_bridge):
    machine, events, values = native_runtime_bridge()
    prefix = machine.board.dsp_bridge.snapshot()
    before = len(events)
    run_runtime(machine)
    state = machine.board.dsp_bridge.snapshot()
    assert {key: state[key] for key in PREFIX_KEYS} == {key: prefix[key] for key in PREFIX_KEYS}
    runtime = state['runtime_parameters']
    assert runtime['enabled'] and runtime['complete'] and runtime['completed_copies'] == 1
    assert runtime['writes'] == runtime['expected_writes'] == 12 and runtime['frame_sp'] == RUNTIME_SP
    assert runtime['captured_sha256_le16'] == hashlib.sha256(struct.pack('<12H', *values)).hexdigest()
    assert state['runtime_parameter_writes'] == 12 and state['all_captured_writes'] == 312
    accesses = [fields for category, event, fields in events[before:]
                if category == 'mmio' and event == 'access']
    stores = [item for item in accesses if item['direction'] == 'write']
    assert [(item['address'], item['width'], item['value'], item['pc']) for item in stores] == [
        (RUNTIME_DESTINATION + 2 * index, 2, value, 0x081A9C68) for index, value in enumerate(values)]
    assert not any(item['direction'] == 'read' for item in accesses)
    assert machine.read(RUNTIME_SP, 8) == struct.pack('<2I', RUNTIME_SOURCE, 0x080F125B)
    assert machine.cpu.reg(1) == 0 and machine.cpu.reg(13) == RUNTIME_SP + 8
    assert machine.device_transaction is None and machine._active_opaque_control is None
    assert state['reads_acknowledgements_and_results'] == 'unsupported'
    with pytest.raises(Trap, match='read outputs are UNKNOWN'):
        machine.board.read(RUNTIME_DESTINATION, 2)
    for reader in (machine.read, machine.diagnostic_memory_read):
        with pytest.raises(Trap, match='MMIO or unmapped'):
            reader(RUNTIME_DESTINATION, 2)
    assert not any(region.base <= RUNTIME_DESTINATION < region.base + region.size
                   for region in machine.memory.descriptors)


@pytest.mark.parametrize('selected', [False, True])
def test_machine_constructor_selects_runtime_output_contract_only_with_frame_policy(native_runtime_bridge, selected):
    # The factory verifies the machine-owned constructor before attaching its
    # independent prefix/audio prerequisite fixture.
    machine, _, _ = native_runtime_bridge(enabled=False, prefix=False, selected=selected)
    assert not machine.board.dsp_bridge.snapshot()['runtime_parameters']['enabled']


def test_second_native_call_recaptures_current_source_without_rewriting_initial_proof(native_runtime_bridge):
    machine, _, first_values = native_runtime_bridge()
    prefix = machine.board.dsp_bridge.snapshot()
    run_runtime(machine)
    values = prepare_runtime(machine, epoch=1)
    assert values != first_values
    run_runtime(machine)
    state = machine.board.dsp_bridge.snapshot()
    assert state['runtime_parameters']['completed_copies'] == 2
    assert state['runtime_parameters']['captured_sha256_le16'] == hashlib.sha256(struct.pack('<12H', *values)).hexdigest()
    assert state['runtime_parameter_writes'] == 24 and state['all_captured_writes'] == 324
    assert {key: state[key] for key in PREFIX_KEYS} == {key: prefix[key] for key in PREFIX_KEYS}


@pytest.mark.parametrize('failure', ['disabled', 'prefix', 'saved_wrapper', 'saved_outer', 'caller_code'])
def test_runtime_transfer_requires_enabled_policy_complete_prefix_and_new_call_chain(native_runtime_bridge, failure):
    machine, _, _ = native_runtime_bridge(enabled=failure != 'disabled', prefix=failure != 'prefix')
    if failure in ('saved_wrapper', 'saved_outer'):
        machine.write(RUNTIME_SP + (0x0C if failure == 'saved_wrapper' else 0x14), struct.pack('<I', 0))
    elif failure == 'caller_code':
        machine.write(0x080F123C, b'\0\0')
    with pytest.raises(Trap):
        run_runtime(machine)
    assert machine.board.dsp_bridge.snapshot()['runtime_parameter_writes'] == 0


def test_source_mutation_during_native_loop_cannot_become_fresh_bridge_data(native_runtime_bridge):
    machine, _, _ = native_runtime_bridge()
    calls = []
    def mutate(uc, pc, width, user):
        calls.append(pc)
        if len(calls) == 2:
            machine.write(RUNTIME_SOURCE + 2, b'\xFF\xFF')
    hook = machine.uc.hook_add(UC_HOOK_CODE, mutate, begin=0x081A9C68, end=0x081A9C68)
    try:
        with pytest.raises(Trap, match='source changed'):
            run_runtime(machine)
    finally:
        machine.uc.hook_del(hook)
    state = machine.board.dsp_bridge.snapshot()
    assert state['runtime_parameter_writes'] == 1 and state['runtime_parameters']['completed_copies'] == 0
    assert state['total_writes'] == 300 and state['all_captured_writes'] == 301
    with pytest.raises(Trap, match='read outputs are UNKNOWN'):
        machine.board.read(RUNTIME_DESTINATION, 2)
