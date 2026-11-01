import pytest

from ot208.afc import AFCRegisters, BASE
from phoneemu.errors import Trap


def test_documented_resets_and_native_configuration():
    afc = AFCRegisters()
    assert afc.read(BASE, 2) == 0
    assert afc.read(BASE + 0x14, 2) == 255
    afc.write(BASE, 2, 0)
    afc.write(BASE + 0x14, 2, 8125)
    assert afc.read(BASE, 2) == 0
    assert afc.read(BASE + 0x14, 2) == 8125
    assert afc.snapshot()['power_up_period'] == 8125


@pytest.mark.parametrize('period', [0, 1, 254, 255, 256, 8125, 8191])
def test_power_up_period_retains_full_documented_thirteen_bits(period):
    afc = AFCRegisters()
    afc.write(BASE + 0x14, 2, period)
    assert afc.read(BASE + 0x14, 2) == period
    assert afc.read(BASE, 2) == 0


@pytest.mark.parametrize('offset', [0, 0x14])
@pytest.mark.parametrize('width', [0, 1, 3, 4, 8, None, True, 2.0])
def test_exact_halfword_access_required_without_mutation(offset, width):
    afc = AFCRegisters()
    before = afc.snapshot()
    with pytest.raises(Trap, match='width'):
        afc.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        afc.write(BASE + offset, width, 0)
    assert afc.snapshot() == before


@pytest.mark.parametrize('value', [1, 2, 4, 8, 16, 32, 0x3F, 0x40, 0xFFFF, -1, None, False, 0.0])
def test_control_modes_and_reserved_bits_are_diagnostic(value):
    afc = AFCRegisters()
    before = afc.snapshot()
    with pytest.raises(Trap, match='control'):
        afc.write(BASE, 2, value)
    assert afc.snapshot() == before


@pytest.mark.parametrize('value', [-1, 8192, 0xFFFF, 0x10000, None, True, 255.0])
def test_period_rejects_out_of_range_and_inexact_values(value):
    afc = AFCRegisters()
    afc.write(BASE + 0x14, 2, 8125)
    before = afc.snapshot()
    with pytest.raises(Trap, match='13-bit'):
        afc.write(BASE + 0x14, 2, value)
    assert afc.snapshot() == before


@pytest.mark.parametrize('offset', [1, 2, 4, 8, 0xC, 0x10, 0x16, 0x18, 0x100, 0xFFFF])
def test_data_buffers_and_unknown_registers_are_not_zero_or_latches(offset):
    afc = AFCRegisters()
    before = afc.snapshot()
    with pytest.raises(Trap, match='Unknown essential AFC read'):
        afc.read(BASE + offset, 2)
    with pytest.raises(Trap, match='Unknown essential AFC write'):
        afc.write(BASE + offset, 2, 0)
    assert afc.snapshot() == before


@pytest.mark.parametrize('base', [-4, 1, 2, True, None, 0.0, 0xFFFFFFEC, 0x100000000])
def test_invalid_base_is_rejected(base):
    with pytest.raises(ValueError):
        AFCRegisters(base=base)


def test_relocation_and_snapshot_independence():
    afc = AFCRegisters(base=0x4000)
    afc.write(0x4014, 2, 8125)
    snapshot = afc.snapshot()
    snapshot['power_up_period'] = 1
    assert afc.read(0x4014, 2) == 8125
    with pytest.raises(Trap):
        afc.read(BASE, 2)
