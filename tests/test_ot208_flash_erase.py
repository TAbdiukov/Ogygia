"""Only the evidenced filesystem sectors accept immediate native erase cycles."""
import struct

import pytest

from ot208.flash import NorFlash, NATIVE_ERASE_SECTORS
from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from phoneemu.errors import Trap


WRITABLE = ((0x3A0000, 0x3F8000),)


def sequence(base):
    return ((base + 0xAAA, 0xAA), (base + 0x554, 0x55), (base + 0xAAA, 0x80),
            (base + 0xAAA, 0xAA), (base + 0x554, 0x55), (base, 0x30))


def commands(flash, cycles):
    result = None
    for address, value in cycles:
        result = flash.command(address, 2, value)
    return result


def enabled_flash(**options):
    return NorFlash(writable_regions=WRITABLE, erase_sectors=NATIVE_ERASE_SECTORS, **options)


def test_geometry_keeps_the_actual_five_large_and_four_small_sectors():
    assert NATIVE_ERASE_SECTORS == ((0x3A0000, 0x10000), (0x3B0000, 0x10000),
        (0x3C0000, 0x10000), (0x3D0000, 0x10000), (0x3E0000, 0x10000),
        (0x3F0000, 0x2000), (0x3F2000, 0x2000), (0x3F4000, 0x2000), (0x3F6000, 0x2000))


@pytest.mark.parametrize('offset,size', NATIVE_ERASE_SECTORS)
def test_exact_native_sector_sequence_returns_one_bounded_array_operation(offset, size):
    flash = enabled_flash()
    commands(flash, sequence(offset)[:-1])
    assert flash.state == 'AMD_ERASE_UNLOCK_2' and flash.erase_requests == 0
    assert flash.read_override(offset + 2, 2) is None  # No fake busy/status word.
    assert flash.command(offset, 2, 0x30) == ('erase', offset, size)
    assert flash.state == 'ARRAY' and flash.command_base == 0
    assert flash.erase_requests == 1 and flash.erased_sectors == 0  # Bus commits separately.


def test_program_permission_does_not_implicitly_enable_sector_erase():
    flash = NorFlash(writable_regions=WRITABLE)
    commands(flash, sequence(0x3A0000)[:2])
    with pytest.raises(Trap):
        flash.command(0x3A0AAA, 2, 0x80)
    assert flash.state == 'AMD_UNLOCK_2' and flash.erase_requests == 0


@pytest.mark.parametrize('address,width,value', [
    (0x3A0002, 2, 0x30), (0x3B0000, 2, 0x30), (0, 2, 0x30),
    (0x3F8000, 2, 0x30), (0x3A0AAA, 2, 0x10),
    (0x3A0000, 1, 0x30), (0x3A0000, 4, 0x30), (0x3A0000, 2, 0xB0),
])
def test_unknown_sector_chip_erase_width_or_suspend_traps_before_array_operation(address, width, value):
    flash = enabled_flash()
    commands(flash, sequence(0x3A0000)[:-1])
    with pytest.raises(Trap):
        flash.command(address, width, value)
    assert flash.state == 'AMD_ERASE_UNLOCK_2' and flash.erase_requests == 0


def test_second_unlock_cannot_switch_sector_or_skip_the_ordered_prefix():
    flash = enabled_flash()
    commands(flash, sequence(0x3A0000)[:3])
    for address, value in ((0x3B0AAA, 0xAA), (0x3A0554, 0x55), (0x3A0000, 0x30)):
        with pytest.raises(Trap):
            flash.command(address, 2, value)
    assert flash.state == 'AMD_ERASE_SETUP'


@pytest.mark.parametrize('sectors', [((0x390000, 0x10000),), ((0x3F0000, 0x10000),),
    ((0x3A0000, 0x20000),), ((0x3F8000, 0x2000),), ((True, 0x10000),),
    ((0x3A0000, 0x10000), (0x3A0000, 0x10000))])
def test_only_distinct_evidenced_geometry_can_be_configured(sectors):
    with pytest.raises(ValueError):
        NorFlash(writable_regions=WRITABLE, erase_sectors=sectors)


@pytest.mark.parametrize('writable', [(), ((0x3A0000, 0x3A8000),)])
def test_whole_erase_extent_must_already_have_explicit_write_permission(writable):
    with pytest.raises(ValueError):
        NorFlash(writable_regions=writable, erase_sectors=((0x3A0000, 0x10000),))


def guest(tmp_path, *, sector=0x3A0000, size=0x400000):
    image = bytes(b'\xA5' * size)
    path = tmp_path / 'independent-erase.img'
    path.write_bytes(image)
    machine = OT208Machine(path, OT208Profile(entry=0x40000000, remap=False))
    machine.flash.writable_regions = WRITABLE
    machine.flash.configure_erase_sectors(NATIVE_ERASE_SECTORS)
    machine.flash_bus.enabled = True
    code, literals = [], []
    def load(register, value):
        pc = 4 * len(code)
        literal = 0x200 + 4 * len(literals)
        code.append(0xE59F0000 | (register << 12) | (literal - pc - 8))
        literals.append(value)
    for address, value in sequence(sector):
        load(0, 0x08000000 + address)
        load(1, value)
        code.append(0xE1C010B0)
    # Native poll uses repeated reads at sector+2, then actual full equality.
    code.extend((0xE1D020B2, 0xE1D030B2, 0xE5904000, 0xEAFFFFFE))
    machine.map_region(0x40000000, 0x1000, 'independent erase-test SRAM')
    machine.write(0x40000000, struct.pack('<' + 'I' * len(code), *code))
    machine.write(0x40000200, struct.pack('<' + 'I' * len(literals), *literals))
    return machine, path, image


@pytest.mark.parametrize('sector,size', [(0x3A0000, 0x10000), (0x3F6000, 0x2000)])
def test_guest_erases_exact_extent_and_polls_actual_ff_without_changing_inputs(tmp_path, sector, size):
    machine, path, original = guest(tmp_path, sector=sector)
    assert machine.run(1, quantum=17) == 'budget_exhausted'
    assert machine.flash.erase_requests == machine.flash.erased_sectors == 0
    assert machine.read(0x08000000, len(original)) == original
    assert machine.run(1, quantum=1) == 'budget_exhausted'  # Final30 store boundary.
    expected = bytearray(original)
    expected[sector:sector + size] = b'\xFF' * size
    assert machine.read(0x08000000, len(original)) == bytes(expected)
    assert machine.flash_bus.baseline == expected and machine.flash_bus.pending == []
    assert machine.flash.erase_requests == machine.flash.erased_sectors == 1
    assert machine.run(1, quantum=3) == 'budget_exhausted'
    assert machine.cpu.reg(2) == machine.cpu.reg(3) == 0xFFFF
    assert machine.cpu.reg(4) == 0xFFFFFFFF
    assert path.read_bytes() == original == machine.firmware.data
    assert machine.flash.programmed_halfwords == 0


def test_guest_erase_cannot_extend_a_short_image_even_with_valid_known_geometry(tmp_path):
    machine, path, original = guest(tmp_path, size=0x3A8000)
    with pytest.raises(Trap, match='erase extent outside the confirmed array'):
        machine.run(1, quantum=18)
    assert len(machine.flash_bus.baseline) == len(original)
    assert machine.read(0x08000000, len(original)) == original
    assert path.read_bytes() == original == machine.firmware.data
    assert machine.flash.erase_requests == 1 and machine.flash.erased_sectors == 0
    assert machine.flash_bus.pending == []
