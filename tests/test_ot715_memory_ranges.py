"""Native address-range programming retains configuration without completion."""
import struct

import pytest

from ot715.memory_ranges import MemoryRangeControl
from phoneemu.errors import Trap
from test_ot715_factory_resources import abi, firmware  # noqa: F401


def test_strict_initial_configuration_is_unknown_and_reset_is_explicit():
    strict = MemoryRangeControl()
    with pytest.raises(Trap, match='unknown initial configuration'):
        strict.read(strict.MASK, 2)
    selected = MemoryRangeControl(mask_reset=0)
    assert selected.read(selected.MASK, 2) == 0
    assert not selected.written and selected.writes == 0
    for address in (selected.CONFIG, selected.RANGE_WORDS[0]):
        with pytest.raises(Trap, match='unknown initial configuration'):
            selected.read(address, 2)
    for value in (-1, 1, True, '0'):
        with pytest.raises(ValueError, match='explicitly zero or unknown'):
            MemoryRangeControl(mask_reset=value)


def test_mask_requires_complete_range_and_preserves_other_programmed_bits():
    bank = MemoryRangeControl(mask_reset=0)
    for index in range(4):
        registers = bank.range_registers(index)
        for address in registers[:-1]:
            bank.write(address, 2, 0x1234)
        previous = bank.snapshot()
        with pytest.raises(Trap, match='before all four address halves were written'):
            bank.write(bank.MASK, 2, (1 << (index + 1)) - 1)
        assert bank.snapshot() == previous
        bank.write(registers[-1], 2, 0x5678)
        bank.write(bank.MASK, 2, (1 << (index + 1)) - 1)
    assert bank.read(bank.MASK, 2) == 15
    bank.write(bank.MASK, 2, 0)
    assert bank.read(bank.MASK, 2) == 0
    assert len(bank.snapshot()['ranges']) == 4


def test_unknown_register_bits_widths_and_indices_remain_strict():
    bank = MemoryRangeControl(mask_reset=0)
    for address, width in ((bank.MASK, 4), (bank.CONFIG + 1, 1),
                           (bank.RANGE_WORDS[0] + 2, 2), (0x06004848, 2)):
        with pytest.raises(Trap, match='unsupported register/width'):
            bank.read(address, width)
        with pytest.raises(Trap, match='unsupported register/width'):
            bank.write(address, width, 0)
    with pytest.raises(Trap, match='configuration bits outside'):
        bank.write(bank.CONFIG, 2, 0x80)
    with pytest.raises(Trap, match='mask bits outside'):
        bank.write(bank.MASK, 2, 0x10)
    for value in (-1, 65536, True):
        with pytest.raises(Trap, match='fit a halfword'):
            bank.write(bank.RANGE_WORDS[0], 2, value)
    for index in (-1, 4, True):
        with pytest.raises(ValueError, match='index must be'):
            bank.range_registers(index)


@pytest.fixture
def native_ranges(abi):
    bank = MemoryRangeControl(mask_reset=0)
    abi.map_device(0x06004000, 0x1000, bank, 'fixture memory-range configuration')
    abi.memory_ranges = bank
    return abi


def descriptor(starts, ends, index=0, fields=(0, 1, 0)):
    return struct.pack('<8IH3B3x', *(starts + ends), index, *fields)


def test_external_native_config_selector_packs_flags_without_selecting_a_range(native_ranges):
    machine = native_ranges
    machine.write(0x030806B0, descriptor([0] * 4, [0] * 4))
    assert machine.call(0x03CEFADC, 0x030806B0, 2) == 8
    bank = machine.memory_ranges
    assert bank.read(bank.CONFIG, 2) == 8
    assert bank.read(bank.MASK, 2) == 0
    assert bank.writes == 1 and bank.snapshot()['ranges'] == {}


def test_external_native_range_helper_programs_all_four_pairs_and_mask(native_ranges):
    machine = native_ranges
    starts = [0x03FEA000, 0x03001234, 0x03024568, 0x00100100]
    ends = [0x03FF8FB8, 0x03002000, 0x03024ABC, 0x00100F00]
    for index in range(4):
        machine.write(0x030806B0, descriptor(starts, ends, index=index))
        machine.call(0x03CEFADC, 0x030806B0, 1)
        bank = machine.memory_ranges
        assert bank.read(bank.MASK, 2) == (1 << (index + 1)) - 1
        assert bank.snapshot()['ranges'][index] == dict(start=starts[index], end=ends[index])
        assert bank.writes == (index + 1) * 5
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


@pytest.mark.parametrize('ready,expected', [(0, 1), (1, 0)])
def test_external_native_registration_keeps_original_readiness_branch(native_ranges, ready, expected):
    machine = native_ranges
    machine.write(0x030806E3, bytes((ready,)))
    machine.write(0x00100100, struct.pack('<IIB', 0x03FEA000, 0x03FF8FB8, 1))
    assert machine.call(0x03C1A048, 0x00100100) == expected
    bank = machine.memory_ranges
    if ready:
        assert bank.snapshot()['ranges'] == {0: dict(start=0x03FEA000, end=0x03FF8FB8)}
        assert bank.read(bank.MASK, 2) == 1
        assert bank.writes == 5
    else:
        assert not bank.writes and bank.snapshot()['ranges'] == {}
    assert machine.read(0x03A00000, len(machine.firmware.data)) == machine.firmware.data


def test_external_real_reset_reaches_native_range_initializer_return_with_nor_unchanged(firmware, tmp_path):
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile

    machine = OT715Machine(firmware, native_hooks='python', output_dir=tmp_path,
                          profile=OT715Profile(factory_resource_fallback=True))

    def checkpoint(uc, address, size, data):
        machine.pending = ('stop', 'native_range_initializer_return')
        uc.emu_stop()

    machine._code_hook(checkpoint, 0x03C1E0F4)
    assert machine.run(3000, quantum=1000) == 'native_range_initializer_return'
    assert machine.cpu.reg(0) == 0
    bank = machine.memory_ranges
    assert bank.snapshot()['ranges'] == {0: dict(start=0x03FEA000, end=0x03FF8FB8)}
    assert bank.read(bank.CONFIG, 2) == 8 and bank.read(bank.MASK, 2) == 1
    assert bank.writes == 6
    raw = firmware.read_bytes()
    assert machine.read(0x03A00000, len(raw)) == bytes(machine.flash.data) == raw
    assert machine.read(0x03200000, 0x400000) == raw[0x200000:]
