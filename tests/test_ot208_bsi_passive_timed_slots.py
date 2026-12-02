"""The first native timed pair is MCU write-bank data, never an RF response."""
import os
import struct

import pytest

from ot208.bsi import (BASE, CONTROL_OFFSETS, PASSIVE_TIMED_SLOT_CONTROLS,
                       PASSIVE_TIMED_DATA_OFFSETS, BSIRegisters)
from phoneemu.errors import Trap


ENABLE_ADDRESSES = (0x80200158, 0x8020015C)


def configured(callback=None):
    bsi = BSIRegisters(tdma_enable_snapshot=callback)
    for offset in CONTROL_OFFSETS:
        bsi.write(BASE + offset, 2, 20)
    bsi.write(BASE, 2, 0x100)
    for offset in CONTROL_OFFSETS:
        bsi.write(BASE + offset, 2, 20)
    bsi.write(BASE, 2, 0xA7)
    bsi.write(BASE + 0x1A4, 2, 44)
    return bsi


def disabled_banks():
    return dict.fromkeys(ENABLE_ADDRESSES, 0)


def test_passive_timed_pair_requires_explicit_owner_and_keeps_default_strict():
    bsi = configured()
    before = bsi.snapshot()
    with pytest.raises(Trap, match='no explicit disabled-TDMA owner'):
        bsi.write(BASE + 4, 2, 0x1700)
    assert bsi.snapshot() == before


def test_actual_d0_d1_write_bank_configuration_is_retained_without_transfer_or_active_copy():
    bsi = configured(disabled_banks)
    active_before = dict(bsi.active_controls)
    for offset, width, value in ((4, 2, 0x1700), (8, 4, 0x6184),
                                  (0xC, 2, 0x1700), (0x10, 4, 0x731586)):
        bsi.write(BASE + offset, width, value)
        assert bsi.read(BASE + offset, width) == value
    assert bsi.active_controls == active_before and not bsi.active_data
    assert bsi.transmission_count == 0 and not bsi.transmissions
    state = bsi.snapshot()['passive_timed_slot_configuration']
    assert state['captured_controls'] == {BASE + 4: 0x1700, BASE + 0xC: 0x1700}
    assert state['control_write_count'] == 2 and state['selected_bank'] == 'write'
    assert state['tdma_enables_at_last_control_write'] == disabled_banks()
    state['captured_controls'][BASE + 4] = 0
    assert bsi.passive_timed_slot_controls[4] == 0x1700
    assert 'no validation' in state['scope']

    full = bsi.snapshot()
    receive = bsi.receive_snapshot()
    capture = receive.pop('passive_timed_slot_configuration')
    assert receive == {key: full[key] for key in ('data_registers', 'control', 'pair_count', 'write_controls')}
    assert capture == {key: full['passive_timed_slot_configuration'][key]
                       for key in ('enabled', 'control_write_count', 'selected_bank')}
    receive['data_registers'][BASE + 8] = 0
    assert bsi.read(BASE + 8, 4) == 0x6184


@pytest.mark.parametrize('banks', [None, {}, {ENABLE_ADDRESSES[0]: 0},
    {ENABLE_ADDRESSES[1]: 0}, {ENABLE_ADDRESSES[0]: False, ENABLE_ADDRESSES[1]: 0},
    {ENABLE_ADDRESSES[0]: 0, ENABLE_ADDRESSES[1]: 1},
    {ENABLE_ADDRESSES[0]: 1, ENABLE_ADDRESSES[1]: 0},
    {ENABLE_ADDRESSES[0]: 0.0, ENABLE_ADDRESSES[1]: 0}])
def test_missing_unknown_or_active_tdma_banks_stop_before_control_mutation(banks):
    bsi = configured(lambda: banks)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='both be known zero'):
        bsi.write(BASE + 4, 2, 0x1700)
    assert bsi.snapshot() == before


def test_enable_owner_failure_is_diagnostic_without_control_mutation():
    def unavailable():
        raise RuntimeError('owner is unavailable')
    bsi = configured(unavailable)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='snapshot unavailable'):
        bsi.write(BASE + 4, 2, 0x1700)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('value', [True, 0, 1, {}, 'disabled'])
def test_enable_snapshot_configuration_rejects_noncallables(value):
    with pytest.raises(ValueError, match='callable TDMA'):
        BSIRegisters(tdma_enable_snapshot=value)


@pytest.mark.parametrize('failure', ['bank', 'control', 'pair_count', 'missing_peer', 'active_peer', 'phase', 'base'])
def test_passive_timed_store_requires_exact_prepared_native_context(failure):
    bsi = configured(disabled_banks)
    if failure == 'bank':
        bsi.write(BASE, 2, 0x1A7)
    elif failure == 'control':
        bsi.write(BASE, 2, 0)
    elif failure == 'pair_count':
        bsi.pair_count = None
    elif failure == 'missing_peer':
        del bsi.write_controls[0x14]
    elif failure == 'active_peer':
        bsi.write_controls[0x14] = 0x1700
    elif failure == 'phase':
        bsi.tx_phase = 'armed'
    else:
        bsi.base = 0x12340000
    before = bsi.snapshot()
    with pytest.raises(Trap, match='native A7 write-bank'):
        bsi.write(bsi.base + 4, 2, 0x1700)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('offset,value', [(4, 0x1701), (4, 0x9700), (4, 0x1600),
    (4, 0x1720), (0x14, 0x1700), (0x1C, 0x1700), (4, True)])
def test_other_slots_events_lengths_reserved_fields_and_device_remain_diagnostic(offset, value):
    bsi = configured(disabled_banks)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='BSI slot'):
        bsi.write(BASE + offset, 2, value)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('offset', [4, 0xC])
@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0, None])
def test_new_slot_controls_preserve_exact_halfword_width(offset, width):
    bsi = configured(disabled_banks)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='width'):
        bsi.write(BASE + offset, width, 0x1700)
    assert bsi.snapshot() == before


def test_post_configuration_tdma_activation_stays_diagnostic_for_each_fresh_word():
    banks = disabled_banks()
    bsi = configured(lambda: banks)
    bsi.write(BASE + 4, 2, 0x1700)
    banks[ENABLE_ADDRESSES[0]] = 1
    before = bsi.snapshot()
    for offset, width, value in ((8, 4, 0x6184), (0xC, 2, 0x1700), (0x10, 4, 0x731586)):
        with pytest.raises(Trap, match='both be known zero'):
            bsi.write(BASE + offset, width, value)
        assert bsi.snapshot() == before


def test_unmodeled_validation_never_supplies_stale_active_readback_or_immediate_transfer():
    bsi = configured(disabled_banks)
    bsi.write(BASE + 4, 2, 0x1700)
    bsi.write(BASE + 8, 4, 0x6184)
    bsi.write(BASE, 2, 0x1A7)
    for operation in (lambda: bsi.read(BASE + 4, 2), lambda: bsi.read(BASE + 0xC, 2)):
        before = bsi.snapshot()
        with pytest.raises(Trap, match='validation effects UNKNOWN'):
            operation()
        assert bsi.snapshot() == before
    with pytest.raises(Trap, match='no actual TDMA validation timing owner'):
        bsi.write(BASE + 4, 2, 0x177F)
    with pytest.raises(Trap, match='one fresh D0 word'):
        bsi.write(BASE, 2, 0xAF)
    assert bsi.transmission_count == 0


def test_held_initializer_preserves_data_bank_history_and_never_calls_owner():
    calls = []
    def snapshot():
        calls.append(1)
        return disabled_banks()
    bsi = configured()
    for attribute in ('passive_timed_slot_controls', 'passive_timed_slot_write_count',
                      'passive_timed_tdma_enables', 'tdma_enable_snapshot'):
        delattr(bsi, attribute)
    before = dict(bsi.write_controls), dict(bsi.active_controls), dict(bsi.registers)
    bsi.initialize_passive_timed_slots(tdma_enable_snapshot=snapshot)
    assert not calls and (bsi.write_controls, bsi.active_controls, bsi.registers) == before
    bsi.write(BASE + 4, 2, 0x1700)
    assert calls == [1]
    state = bsi.snapshot()
    bsi.initialize_passive_timed_slots()
    bsi.initialize_passive_timed_slots(tdma_enable_snapshot=snapshot)
    assert bsi.snapshot() == state and calls == [1]


def test_bounded_four_window_control_map_covers_exactly_standard_slots0_through19():
    expected = (0x1700, 0x1700, 0x1101, 0x1702, 0x1702, 0x1103,
                0x1704, 0x1704, 0x1105, 0x1706, 0x1706, 0x1107,
                0x1708, 0x1708, 0x1709, 0x1709, 0x170A, 0x170A, 0x170B, 0x170B)
    assert PASSIVE_TIMED_SLOT_CONTROLS == {4 + 8 * slot: word for slot, word in enumerate(expected)}
    assert PASSIVE_TIMED_DATA_OFFSETS == frozenset(8 + 8 * slot for slot in range(20))


@pytest.mark.parametrize('control_offset,word', sorted(PASSIVE_TIMED_SLOT_CONTROLS.items()))
def test_each_native_batch_slot_retains_exact_control_and_word_without_active_effect(control_offset, word):
    bsi = configured(disabled_banks)
    active = dict(bsi.active_controls)
    bsi.write(BASE + control_offset, 2, word)
    data_offset = control_offset + 4
    bsi.write(BASE + data_offset, 4, 0x12345678)
    assert bsi.read(BASE + control_offset, 2) == word
    assert bsi.read(BASE + data_offset, 4) == 0x12345678
    assert bsi.active_controls == active and not bsi.active_data and not bsi.transmissions


@pytest.mark.parametrize('control_offset,word', sorted(PASSIVE_TIMED_SLOT_CONTROLS.items()))
def test_other_event_at_a_known_batch_slot_remains_diagnostic(control_offset, word):
    bsi = configured(disabled_banks)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='BSI slot'):
        bsi.write(BASE + control_offset, 2, word ^ 1)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('data_offset', sorted(PASSIVE_TIMED_DATA_OFFSETS - {8, 0x10}))
def test_extended_data_has_no_cold_input_and_requires_its_prior_control(data_offset):
    bsi = configured(disabled_banks)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='no prior native programmed value'):
        bsi.read(BASE + data_offset, 4)
    with pytest.raises(Trap, match='prior native write-bank control'):
        bsi.write(BASE + data_offset, 4, 0)
    assert bsi.snapshot() == before
    with pytest.raises(Trap, match='Unknown essential BSI'):
        BSIRegisters().write(BASE + data_offset, 4, 0)


@pytest.mark.parametrize('width', [0, 1, 2, 8, True, 4.0, None])
def test_extended_data_preserves_exact_word_width(width):
    bsi = configured(disabled_banks)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='width'):
        bsi.write(BASE + 0x68, width, 0x685)
    with pytest.raises(Trap, match='width'):
        bsi.read(BASE + 0x68, width)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('offset', [0xA8, 0xB0, 0x140, 0x148, 0x180])
def test_words_outside_the_bounded_twenty_slot_batch_stay_diagnostic(offset):
    bsi = configured(disabled_banks)
    with pytest.raises(Trap, match='Unknown essential BSI'):
        bsi.write(BASE + offset, 4, 0)


def test_extended_data_rechecks_disabled_tdma_and_preserves_history_during_upgrade():
    banks = disabled_banks()
    bsi = configured(lambda: banks)
    bsi.write(BASE + 0x64, 2, 0x1708)
    banks[ENABLE_ADDRESSES[0]] = 1
    before = bsi.snapshot()
    with pytest.raises(Trap, match='both be known zero'):
        bsi.write(BASE + 0x68, 4, 0x685)
    assert bsi.snapshot() == before
    banks[ENABLE_ADDRESSES[0]] = 0
    bsi.write(BASE + 0x68, 4, 0x685)
    count = bsi.passive_timed_slot_write_count
    del bsi.passive_timed_data_write_count
    bsi.initialize_passive_timed_slots()
    assert bsi.passive_timed_slot_write_count == count and bsi.registers[0x68] == 0x685
    assert bsi.passive_timed_data_write_count == 0


def test_event_enable_retention_after_timed_programming_rechecks_disabled_tdma():
    banks = disabled_banks()
    bsi = configured(lambda: banks)
    bsi.write(BASE + 0x64, 2, 0x1708)
    bsi.write(BASE + 0x190, 2, 0xFFFF)
    assert bsi.read(BASE + 0x190, 2) == 0xFFFF and not bsi.transmissions
    banks[ENABLE_ADDRESSES[1]] = 1
    before = bsi.snapshot()
    with pytest.raises(Trap, match='both be known zero'):
        bsi.write(BASE + 0x194, 2, 0xF)
    assert bsi.snapshot() == before


def test_external_native_first_pair_executes_all_four_exact_mixed_width_stores():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    # Independent ordinary MCU source context reproduces the captured branch.
    # The native instructions select their words from external ROM and RAM.
    cpu.mem_write(0x45A28, bytes((0, 2)))
    cpu.mem_write(0x45A3C, struct.pack('<I', 0x731586))
    cpu.reg_write(UC_ARM_REG_SP, 0x90000)
    bsi, writes, reads = configured(disabled_banks), [], []
    def write(cpu, access, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        bsi.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda cpu, access, address, width, value, user: reads.append(address),
                 begin=BASE, end=BASE + 0xFFF)
    cpu.emu_start(0x08198725, 0x08198774, count=100)
    assert writes == [(0x0819875C, BASE + 4, 2, 0x1700),
                      (0x08198768, BASE + 8, 4, 0x6184),
                      (0x0819876C, BASE + 0xC, 2, 0x1700),
                      (0x08198772, BASE + 0x10, 4, 0x731586)]
    assert not reads and cpu.reg_read(UC_ARM_REG_PC) == 0x08198774
    assert bsi.registers == {8: 0x6184, 0x10: 0x731586}
    assert bsi.active_controls == dict.fromkeys(CONTROL_OFFSETS, 20)
    assert not bsi.active_data and bsi.transmission_count == 0
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image


def test_external_native_four_window_batch_executes_all_three_helpers_without_transfer():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    bsi, writes, reads = configured(disabled_banks), [], []
    def write(cpu, access, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        bsi.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda cpu, access, address, width, value, user: reads.append(address),
                 begin=BASE, end=BASE + 0xFFF)
    for index in range(4):
        # The selected row bounds the actual caller to a prefix of indices0..3.
        # Fixtures exercise all admitted native groups without claiming a real
        # runtime has already reached the later groups.
        cpu.mem_write(0x45A28, bytes((index, 2, index, 0, 4, 0)))
        cpu.mem_write(0x45A3C, struct.pack('<I', 0x731586))
        cpu.mem_write(0x45A44, struct.pack('<I', 0x685))
        cpu.reg_write(UC_ARM_REG_SP, 0x90000)
        cpu.emu_start(0x080EE037, 0x080EE042, count=500)
        assert cpu.reg_read(UC_ARM_REG_PC) == 0x080EE042
        assert cpu.reg_read(UC_ARM_REG_SP) == 0x90000
        primary, secondary = 4 + 24 * index, 0x64 + 16 * index
        assert writes[-10:] == [
            (0x0819875C, BASE + primary, 2, 0x1700 | (2 * index)),
            (0x08198768, BASE + primary + 4, 4, 0x6184),
            (0x0819876C, BASE + primary + 8, 2, 0x1700 | (2 * index)),
            (0x08198772, BASE + primary + 12, 4, 0x731586),
            (0x081987EA, BASE + secondary, 2, 0x1700 | (8 + index)),
            (0x081987F0, BASE + secondary + 4, 4, 0x685),
            (0x081987F4, BASE + secondary + 8, 2, 0x1700 | (8 + index)),
            (0x08198806, BASE + secondary + 12, 4, 0x6384),
            (0x080EC592, BASE + primary + 16, 2, 0x1100 | (2 * index + 1)),
            (0x080EC59A, BASE + primary + 20, 4, 0x184)]
    assert len(writes) == 40 and not reads
    assert bsi.passive_timed_slot_controls == PASSIVE_TIMED_SLOT_CONTROLS
    assert bsi.passive_timed_slot_write_count == 20
    assert bsi.passive_timed_data_write_count == 18 and len(bsi.registers) == 20
    assert bsi.active_controls == dict.fromkeys(CONTROL_OFFSETS, 20)
    assert not bsi.active_data and bsi.transmission_count == 0
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image


@pytest.mark.parametrize('index', range(4))
def test_external_alternate_secondary_branch_stops_at_exact_reserved_control(index):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE') or os.environ.get('OT208_UNLOCKED_DIR')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (BASE, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    cpu.mem_write(0x45A28, bytes((index, 2, index, 0, 4, 0xFF)))
    cpu.mem_write(0x45A44, struct.pack('<I', 0x685))
    cpu.reg_write(UC_ARM_REG_SP, 0x90000)
    bsi, writes = configured(disabled_banks), []
    def write(cpu, access, address, width, value, user):
        writes.append((cpu.reg_read(UC_ARM_REG_PC), address, width, value))
        bsi.write(address, width, value)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    with pytest.raises(Trap, match='BSI slot'):
        cpu.emu_start(0x08198789, 0x08198808, count=100)
    secondary = BASE + 0x64 + 16 * index
    assert writes == [(0x081987B6, secondary, 2, 0x1700 | (8 + index)),
                      (0x081987BC, secondary + 4, 4, 0x685),
                      (0x081987C4, secondary + 8, 2, 0x14 | (8 + index))]
    assert secondary + 8 - BASE not in bsi.passive_timed_slot_controls
    assert bsi.transmission_count == 0
