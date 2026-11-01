"""Digital output state follows exact MCU writes, without external RF data."""
import os

import pytest

from ot208.bpi import BASE, BPIRegisters
from phoneemu.errors import Trap


def test_control_sets_documented_bank_and_pin_drives_without_data_or_replies():
    registers = BPIRegisters()
    assert registers.snapshot()['petev'] == 0
    assert registers.snapshot()['configured_pin_drive_milliamps'] == [2, 2, 2]
    registers.write(BASE, 2, 0xF)
    snapshot = registers.snapshot()
    assert snapshot['petev'] == 1 and snapshot['configured_pin_drive_milliamps'] == [8, 8, 8]
    assert snapshot['immediate_output'] is None
    assert snapshot['active_slots'] == snapshot['write_slots'] == {}
    assert 'no replies' in snapshot['rf_inputs_and_results']
    with pytest.raises(Trap, match='write-only'):
        registers.read(BASE, 2)


def test_write_and_active_banks_are_distinct_and_mode_changes_do_not_copy_them():
    registers = BPIRegisters()
    registers.write(BASE + 4, 2, 0x155)
    assert registers.read(BASE + 4, 2) == 0x155
    registers.write(BASE, 2, 0xF)
    with pytest.raises(Trap, match='unprogrammed selected buffer'):
        registers.read(BASE + 4, 2)
    registers.write(BASE + 4, 2, 0x2AA)
    assert registers.read(BASE + 4, 2) == 0x2AA
    registers.write(BASE, 2, 0xE)
    assert registers.read(BASE + 4, 2) == 0x155
    assert registers.snapshot()['immediate_output'] is None


def test_all42_documented_slots_are_halfword_word_spaced_and_bounded():
    registers = BPIRegisters()
    for slot in range(42):
        address = BASE + 4 + slot * 4
        registers.write(address, 2, slot * 19 & 0x3FF)
        assert registers.read(address, 2) == slot * 19 & 0x3FF
    assert len(registers.snapshot()['write_slots']) == 42
    assert registers.snapshot()['active_slots'] == {}
    with pytest.raises(Trap):
        registers.write(BASE + 0xAA, 2, 0)


def test_immediate_output_is_unknown_until_mcu_authors_it():
    registers = BPIRegisters()
    with pytest.raises(Trap, match='reset UNKNOWN'):
        registers.read(BASE + 0xAC, 2)
    registers.write(BASE + 0xAC, 2, 0x321)
    assert registers.read(BASE + 0xAC, 2) == 0x321
    registers.write(BASE, 2, 1)
    assert registers.snapshot()['immediate_output'] == 0x321
    assert registers.snapshot()['active_slots'] == {}
    registers.write(BASE + 0xAC, 2, 0)
    assert registers.snapshot()['immediate_output'] == 0


@pytest.mark.parametrize('width', [1, 4, True])
@pytest.mark.parametrize('offset', [0, 4, 0xA8, 0xAC])
def test_exact_access_widths_are_not_widened_or_fragmented(width, offset):
    registers = BPIRegisters()
    with pytest.raises(Trap, match='halfword'):
        registers.write(BASE + offset, width, 0)
    with pytest.raises(Trap, match='halfword'):
        registers.read(BASE + offset, width)
    assert registers.control_writes == registers.data_writes == 0


@pytest.mark.parametrize('offset,value', [(0, 0x10), (4, 0x400), (0xAC, 0xFFFF),
                                         (0, -1), (4, True), (4, 0x10000)])
def test_reserved_fields_and_invalid_values_do_not_mutate_state(offset, value):
    registers = BPIRegisters()
    before = registers.snapshot()
    with pytest.raises(Trap, match='field bits'):
        registers.write(BASE + offset, 2, value)
    assert registers.snapshot() == before


@pytest.mark.parametrize('offset', [2, 6, 0xAE, 0xB0, 0xB4, 0xB8, 0x100])
def test_unknown_registers_and_ambiguous_enable_resets_remain_strict(offset):
    registers = BPIRegisters()
    with pytest.raises(Trap, match='unsupported register'):
        registers.read(BASE + offset, 2)
    with pytest.raises(Trap, match='unsupported register'):
        registers.write(BASE + offset, 2, 0)


def test_actual_external_boot_control_fragment_uses_halfword_f():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
    image = load_unlocked(path)[0].data
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x08000000, 0x400000)
    uc.mem_write(0x08000000, image)
    uc.mem_map(BASE, 0x1000)
    registers = BPIRegisters()
    actual = []

    def write(cpu, kind, address, width, value, user):
        actual.append((address, width, value))
        registers.write(address, width, value)

    uc.hook_add(UC_HOOK_MEM_WRITE, write, begin=BASE, end=BASE + 0xFFF)
    uc.emu_start(0x08192787, 0x0819278C, count=10)
    assert actual == [(BASE, 2, 0xF)]
    assert registers.snapshot()['petev'] == 1
    assert registers.snapshot()['immediate_output'] is None
