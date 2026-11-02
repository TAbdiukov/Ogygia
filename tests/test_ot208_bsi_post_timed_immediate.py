"""Direct D0 output after timed programming requires peer and timing proofs."""
from collections import deque
import copy
import json
import os
from pathlib import Path

import pytest

from ot208.bsi import BASE, PASSIVE_TIMED_SLOT_CONTROLS, BSIRegisters
from phoneemu.errors import Trap
from tests.test_ot208_bsi_passive_timed_slots import configured, disabled_banks


def restore_captured_bsi(bsi, state):
    """Restore the exported historical owner fields, never an inferred active copy."""
    if not isinstance(state, dict):
        state = json.loads((Path(state) / 'bsi-host-state.json').read_text())
    expected = {'base', 'boot_data', 'boot_aux', 'registers', 'control', 'write_controls',
        'active_controls', 'pair_count', 'active_data', 'tx_phase', 'transmission_count',
        'event_enables', 'passive_timed_slot_controls', 'passive_timed_slot_write_count',
        'passive_timed_tdma_enables', 'passive_timed_data_write_count', 'transmissions'}
    assert set(state) == expected
    for key, value in copy.deepcopy(state).items():
        if isinstance(value, dict): value = {int(address): word for address, word in value.items()}
        if key == 'transmissions':
            for record in value: record['bits_msb_first'] = tuple(record['bits_msb_first'])
            value = deque(value, maxlen=64)
        setattr(bsi, key, value)


@pytest.fixture
def context():
    banks = disabled_banks()
    bsi = configured(lambda: banks)
    for offset, word in PASSIVE_TIMED_SLOT_CONTROLS.items():
        bsi.write(BASE + offset, 2, word)
        bsi.write(BASE + offset + 4, 4, 0x12340000 + offset)
    timing = dict(wrap=4999, event_validation_position=4939, epoch_instruction=0,
        instructions_per_qbit=32, last_instruction=130190062, counter=3439,
        timed_events=dict(validation_count=814, total_qbits=4068439))
    callback = lambda: timing
    bsi.initialize_post_timed_immediate(tdma_timing_snapshot=callback)
    bsi.write(BASE, 2, 0x1A7)
    return bsi, banks, timing, callback


def send(bsi, value=4):
    bsi.write(BASE + 4, 2, 0x177F)
    bsi.write(BASE + 8, 4, value)
    bsi.write(BASE, 2, 0xAF)


def test_post_timed_direct_output_preserves_all_write_history_and_unknown_active_view(context):
    bsi, banks, timing, _ = context
    before = copy.deepcopy((bsi.registers, bsi.write_controls, bsi.passive_timed_slot_controls,
        bsi.passive_timed_slot_write_count, bsi.passive_timed_data_write_count))
    send(bsi)
    assert (bsi.registers, bsi.write_controls, bsi.passive_timed_slot_controls,
        bsi.passive_timed_slot_write_count, bsi.passive_timed_data_write_count) == before
    assert bsi.transmission_count == 1 and bsi.active_data == {8: 4}
    record = bsi.snapshot()['recent_transmissions'][-1]
    assert record['data_word'] == record['wire_value'] == 4 and record['bit_length'] == 24
    assert record['post_timed_provenance']['validation_epoch'] == [4999, 4939, 0, 32, 814]
    assert 'UNKNOWN' in record['post_timed_provenance']['active_timed_buffer_readback']
    record['post_timed_provenance']['validation_epoch'][0] = 0
    assert bsi.snapshot()['recent_transmissions'][-1]['post_timed_provenance']['validation_epoch'][0] == 4999
    bsi.write(BASE, 2, 0x1A7)
    for address, width in ((BASE + 4, 2), (BASE + 0xC, 2), (BASE + 8, 4)):
        with pytest.raises(Trap): bsi.read(address, width)


def test_possible_timed_active_peer_is_not_falsely_promoted_to_inactive(context):
    bsi, _, _, _ = context
    bsi.active_controls[0xC] = 0x1700
    send(bsi)
    assert bsi.active_controls[0xC] == 0x1700 and bsi.transmission_count == 1


@pytest.mark.parametrize('failure', ['missing_active', 'missing_write', 'additional_active_immediate',
    'additional_write_immediate', 'unknown_active', 'unknown_write', 'pair_count'])
def test_complete_non_immediate_peer_provenance_is_required(context, failure):
    bsi, _, _, _ = context
    if failure == 'missing_active': del bsi.active_controls[0xC]
    elif failure == 'missing_write': del bsi.write_controls[0xC]
    elif failure == 'additional_active_immediate': bsi.active_controls[0xC] = 0x177F
    elif failure == 'additional_write_immediate': bsi.write_controls[0xC] = 0x177F
    elif failure == 'unknown_active': bsi.active_controls[0xC] = 0
    elif failure == 'unknown_write': bsi.write_controls[0xC] = 0
    else: bsi.pair_count = None
    before = bsi.snapshot()
    with pytest.raises(Trap): bsi.write(BASE + 4, 2, 0x177F)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('when', ['staging', 'data', 'trigger'])
def test_tdma_bsi_activation_stays_diagnostic_at_every_phase(context, when):
    bsi, banks, _, _ = context
    if when != 'staging': bsi.write(BASE + 4, 2, 0x177F)
    if when == 'trigger': bsi.write(BASE + 8, 4, 4)
    banks[0x80200158] = 1
    before = bsi.snapshot()
    with pytest.raises(Trap, match='both be known zero'):
        bsi.write(BASE + 4, 2, 0x177F) if when == 'staging' else (
            bsi.write(BASE + 8, 4, 4) if when == 'data' else bsi.write(BASE, 2, 0xAF))
    assert bsi.snapshot() == before and bsi.transmission_count == 0


@pytest.mark.parametrize('when', ['data', 'trigger'])
@pytest.mark.parametrize('failure', ['validation', 'clock', 'configuration', 'owner'])
def test_validation_epoch_and_bound_owner_cannot_change_after_direct_staging(context, when, failure):
    bsi, _, timing, _ = context
    bsi.write(BASE + 4, 2, 0x177F)
    if when == 'trigger': bsi.write(BASE + 8, 4, 4)
    if failure == 'validation': timing['timed_events']['validation_count'] += 1
    elif failure == 'clock': timing['last_instruction'] -= 1
    elif failure == 'configuration': timing['event_validation_position'] -= 1
    else: bsi.initialize_post_timed_immediate(tdma_timing_snapshot=lambda: timing)
    before = bsi.snapshot()
    with pytest.raises(Trap):
        bsi.write(BASE + 8, 4, 4) if when == 'data' else bsi.write(BASE, 2, 0xAF)
    assert bsi.snapshot() == before and bsi.transmission_count == 0


@pytest.mark.parametrize('state', [None, {}, {'timed_events': {}}, {'timed_events': {'validation_count': True}}])
def test_missing_or_partial_timing_proof_cannot_stage(context, state):
    bsi, _, _, _ = context
    bsi.initialize_post_timed_immediate(tdma_timing_snapshot=lambda: state)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='provenance'): bsi.write(BASE + 4, 2, 0x177F)
    assert bsi.snapshot() == before


def test_missing_timing_owner_is_strict_and_initializer_preserves_held_history(context):
    bsi, _, _, callback = context
    for key in ('tdma_timing_snapshot', 'post_timed_immediate_staging_count',
        'post_timed_immediate_transmission_count', '_post_timed_epoch', '_post_timed_timing_binding',
        '_post_timed_last_tick', '_post_timed_last_qbit'):
        delattr(bsi, key)
    before = copy.deepcopy((bsi.registers, bsi.write_controls, bsi.active_controls, bsi.transmissions,
                            bsi.passive_timed_slot_write_count, bsi.passive_timed_data_write_count))
    bsi.initialize_post_timed_immediate()
    with pytest.raises(Trap, match='no actual TDMA validation timing owner'):
        bsi.write(BASE + 4, 2, 0x177F)
    bsi.initialize_post_timed_immediate(tdma_timing_snapshot=callback)
    assert (bsi.registers, bsi.write_controls, bsi.active_controls, bsi.transmissions,
        bsi.passive_timed_slot_write_count, bsi.passive_timed_data_write_count) == before
    send(bsi)
    assert bsi.post_timed_immediate_transmission_count == 1


def test_no_unprepared_or_replayed_trigger_and_observer_cannot_mutate_history(context):
    bsi, _, _, _ = context
    def observer(record): record['post_timed_provenance']['validation_epoch'][0] = 0
    bsi.on_transmit = observer
    with pytest.raises(Trap): bsi.write(BASE, 2, 0xAF)
    send(bsi)
    with pytest.raises(Trap): bsi.write(BASE, 2, 0xAF)
    assert bsi.snapshot()['recent_transmissions'][0]['post_timed_provenance']['validation_epoch'][0] == 4999
    bsi.write(BASE, 2, 0x1A7)
    with pytest.raises(Trap): bsi.write(BASE, 2, 0xAF)
    send(bsi, 0x12345678)
    assert bsi.transmission_count == 2 and bsi.transmissions[-1]['data_word'] == 0x12345678


@pytest.mark.parametrize('value', [False, 0, 1, {}, 'clock'])
def test_timing_owner_must_be_callable(value):
    with pytest.raises(ValueError, match='callable TDMA timing'):
        BSIRegisters(tdma_timing_snapshot=value)


def test_external_native_post_timed_helper_stages_and_transmits_without_status_input():
    path, capture = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_BSI_POST_TIMED_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked firmware and post-timed BSI checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    diagnostic = json.loads((root / 'diagnostic.json').read_text())
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0, (root / 'low-ram.bin').read_bytes())
    cpu.mem_write(0x40000000, (root / 'sram.bin').read_bytes())
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    timing, clock = copy.deepcopy(diagnostic['tdma_clock']), {'now': diagnostic['device_clock_ticks'] - 1}
    def timing_snapshot():
        timing['last_instruction'] = clock['now']
        timing['timed_events']['total_qbits'] = clock['now'] // 32
        timing['counter'] = (clock['now'] // 32) % 5000
        return timing
    bsi = BSIRegisters(tdma_enable_snapshot=disabled_banks, tdma_timing_snapshot=timing_snapshot)
    restore_captured_bsi(bsi, root)
    before_write, before_timed = copy.deepcopy(bsi.write_controls), bsi.passive_timed_slot_write_count
    writes = []
    def code(cpu, pc, width, user):
        if pc == 0x081AD7B8: cpu.emu_stop()
        else: clock['now'] += 1
    def write(cpu, access, address, width, value, user):
        writes.append((address, width, value, cpu.reg_read(ids[15])))
        bsi.write(address, width, value)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.emu_start(0x080E5839, 0, count=10000)
    assert cpu.reg_read(ids[15]) == 0x081AD7B8 and cpu.reg_read(ids[0]) == 16
    assert writes == [(BASE + 4, 2, 0x177F, 0x080E5838), (BASE + 8, 4, 4, 0x080E583C), (BASE, 2, 0xAF, 0x080E5840)]
    assert bsi.transmission_count == 21 and bsi.transmissions[-1]['data_word'] == 4
    assert bsi.write_controls == before_write and bsi.passive_timed_slot_write_count == before_timed == 2740
    assert bsi.passive_timed_data_write_count == 2466
    assert bsi.post_timed_immediate_transmission_count == 1
    assert bsi.transmissions[-1]['post_timed_provenance']['validation_epoch'][-1] == 814
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
