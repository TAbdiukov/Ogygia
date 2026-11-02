"""Post-timed immediate output uses real Board routing, never an RF reply."""
import copy
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208.bsi import BASE
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.tdma_clock import TDMAClock
from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from tests.test_ot208_bsi_post_timed_immediate import restore_captured_bsi
from tests.test_ot208_receive_policy_machine import create_machine


@pytest.fixture
def checkpoint():
    path = os.environ.get('OT208_BSI_POST_TIMED_CHECKPOINT')
    if not path:
        pytest.skip('external post-timed BSI checkpoint is not configured')
    root = Path(path)
    return root, json.loads((root / 'diagnostic.json').read_text())


def test_startup_constructor_binds_actual_bsi_timing_and_configuration_owners(create_machine):
    machine = create_machine()
    assert machine.bsi.tdma_timing_snapshot == machine.tdma_clock.snapshot
    assert machine.bsi.on_transmit == machine.bsi_transmitted
    assert machine.bsi.tdma_enable_snapshot() == {0x80200158: None, 0x8020015C: None}
    machine.board.config.update({0x80200158: 0, 0x8020015C: 0})
    assert machine.bsi.tdma_enable_snapshot() == {0x80200158: 0, 0x8020015C: 0}
    assert machine.bsi.transmission_count == 0


def test_non_startup_constructor_keeps_post_timed_writes_diagnostic(checkpoint):
    image = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not image:
        pytest.skip('external unlocked firmware is not configured')
    root, _ = checkpoint
    for mode, startup in (('strict', True), ('ui-first', False)):
        profile = OT208Profile(variant='alnl1-unlocked', ram_size=0xA000,
            entry=0x08000000, reset_cpsr=0x13, remap=False,
            boot_power=False, boot_inputs=False, assert_bootstrap=False,
            capture_frames=False, mode=mode, startup_config=startup)
        machine = OT208Machine(image, profile)
        assert machine.bsi.tdma_timing_snapshot is None
        restore_captured_bsi(machine.bsi, root)
        before = copy.deepcopy(machine.bsi.snapshot())
        machine.cpu.branch(0x080E5839)
        with pytest.raises(Trap):
            machine.board.write(BASE + 4, 2, 0x177F)
        assert machine.bsi.snapshot() == before


def test_actual_native_post_timed_helper_runs_through_board_and_its_own_delay(
        create_machine, checkpoint):
    root, diagnostic = checkpoint
    machine = create_machine()
    machine.memory.unmap(0)
    machine.map_region(0, 0x100000, 'captured post-timed BSI native RAM')
    if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
        machine.map_region(0x40000000, 0xA000, 'captured post-timed BSI native SRAM')
    low = (root / 'low-ram.bin').read_bytes()
    machine.write(0, low)
    machine.write(0x40000000, (root / 'sram.bin').read_bytes())
    restore_captured_bsi(machine.bsi, root)
    before = copy.deepcopy(machine.bsi.snapshot())
    assert before['transmission_count'] == 20
    assert before['transmit_phase'] == 'control' and before['control'] == 0x1A7
    assert before['passive_timed_slot_configuration']['control_write_count'] == 2740
    # Exact captured configuration and timing are predecessor fixtures. The
    # continuous counter below serves the unchanged native delay through Board;
    # no TDMA event, validation copy or historical event count is replayed.
    machine.board.config.update(machine.bsi.passive_timed_tdma_enables)
    timing = copy.deepcopy(diagnostic['tdma_clock'])
    clock = {'now': diagnostic['device_clock_ticks'] - 1}
    counter = TDMAClock(lambda: clock['now'])
    counter.epoch_instruction = timing['epoch_instruction']
    counter.last_instruction = clock['now']
    counter.counter = (clock['now'] // 32) % 5000
    counter.phase = clock['now'] % 32
    counter.wrap = timing['wrap']
    machine.tdma_clock = counter
    def timing_snapshot():
        timing['last_instruction'] = clock['now']
        timing['counter'] = (clock['now'] // 32) % 5000
        timing['timed_events']['total_qbits'] = clock['now'] // 32
        return timing
    machine.bsi.initialize_post_timed_immediate(tdma_timing_snapshot=timing_snapshot)
    initial_timing_counts = copy.deepcopy(timing['timed_events'])
    machine.uc.reg_write(UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    registers = diagnostic['registers']['registers']
    for register, value in enumerate(registers):
        machine.cpu.set_reg(register, value)
    machine.cpu.branch(registers[15] | 1)
    stop_pc, delay_entries = registers[14] & ~1, []
    def observe(uc, pc, width, user):
        if pc == stop_pc:
            machine.pending = ('stop', 'native_post_timed_bsi_helper_return')
            uc.emu_stop()
            return
        clock['now'] += 1
        if pc == 0x081AD7B8:
            delay_entries.append(machine.cpu.reg(0))
    hook = machine.uc.hook_add(UC_HOOK_CODE, observe)
    try:
        # Bare execution isolates this already captured native helper. All bus
        # operations still use the real Machine/Board and unchanged firmware.
        assert CoreMachine.run(machine, 1, quantum=10000) == 'native_post_timed_bsi_helper_return'
    finally:
        machine.uc.hook_del(hook)
    assert machine.cpu.reg(15) == stop_pc == 0x080EC458
    assert delay_entries == [16]
    bsi_writes = [(event['pc'], event['address'], event['width'], event['value'])
        for event in machine.board.accesses if event['direction'] == 'write'
        and BASE <= event['address'] < BASE + 0x1000]
    assert bsi_writes == [(0x080E5838, BASE + 4, 2, 0x177F),
        (0x080E583C, BASE + 8, 4, 4), (0x080E5840, BASE, 2, 0xAF)]
    reads = [event for event in machine.board.accesses if event['direction'] == 'read']
    assert reads and all(event['address'] == 0x80200000 and event['width'] == 2 for event in reads)
    after = machine.bsi.snapshot()
    assert after['transmission_count'] == 21
    assert after['recent_transmissions'][:-1] == before['recent_transmissions']
    newest = after['recent_transmissions'][-1]
    assert newest['data_word'] == newest['wire_value'] == 4 and newest['bit_length'] == 24
    assert newest['post_timed_provenance']['validation_epoch'] == [4999, 4939, 0, 32, 814]
    assert after['post_timed_immediate']['staging_count'] == 1
    assert after['post_timed_immediate']['transmission_count'] == 1
    for key in ('data_registers', 'write_controls', 'active_controls', 'programmed_event_enables'):
        assert after[key] == before[key]
    for key in ('captured_controls', 'control_write_count', 'extended_data_write_count',
                'tdma_enables_at_last_control_write'):
        assert after['passive_timed_slot_configuration'][key] == before['passive_timed_slot_configuration'][key]
    assert after['control'] == 0xA7 and after['transmit_phase'] == 'idle'
    assert after['rf_responses'] == 'unsupported'
    assert timing['timed_events'] == initial_timing_counts
    assert machine.read(0, 0x100000) == low
    assert machine.read(0x08000000, 0x400000) == machine.firmware.data
    with pytest.raises(Trap, match='Unknown essential BSI'):
        machine.board.read(BASE + 0x198, 2)
