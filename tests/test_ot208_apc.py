import pytest

from ot208.apc import APCRegisters, BASE, CONTROL_OFFSET
from phoneemu.errors import Trap


CONTROL = BASE + CONTROL_OFFSET


def test_documented_control_reset_and_native_gprs_selection():
    apc = APCRegisters()
    assert apc.read(CONTROL, 2) == 2
    assert apc.snapshot()['mode'] == 'GSM'
    apc.write(CONTROL, 2, 0)
    assert apc.read(CONTROL, 2) == 0
    assert apc.snapshot()['mode'] == 'GPRS'
    apc.write(CONTROL, 2, 2)
    assert apc.read(CONTROL, 2) == 2


@pytest.mark.parametrize('width', [0, 1, 3, 4, 8, None, True, 2.0])
def test_control_rejects_inexact_access_width_without_mutation(width):
    apc = APCRegisters()
    before = apc.snapshot()
    with pytest.raises(Trap, match='width'):
        apc.read(CONTROL, width)
    with pytest.raises(Trap, match='width'):
        apc.write(CONTROL, width, 0)
    assert apc.snapshot() == before


@pytest.mark.parametrize('value', [1, 3, 4, 0x8000, 0xFFFF, -1, 0x10000, None, True, 0.0])
def test_force_power_reserved_and_invalid_values_remain_diagnostic(value):
    apc = APCRegisters()
    apc.write(CONTROL, 2, 0)
    before = apc.snapshot()
    with pytest.raises(Trap, match='force DAC'):
        apc.write(CONTROL, 2, value)
    assert apc.snapshot() == before


@pytest.mark.parametrize('offset', [0, 4, 0x10, 0x18, 0x20, 0xDC, 0xDE, 0xE1, 0xE2, 0x100, 0xFFFF])
def test_unknown_profile_output_and_adjacent_registers_are_not_latches(offset):
    apc = APCRegisters()
    before = apc.snapshot()
    with pytest.raises(Trap, match='Unknown essential APC read'):
        apc.read(BASE + offset, 2)
    with pytest.raises(Trap, match='Unknown essential APC write'):
        apc.write(BASE + offset, 2, 0)
    assert apc.snapshot() == before


@pytest.mark.parametrize('address', [None, True, float(CONTROL), '802500e0'])
def test_address_types_are_exact(address):
    apc = APCRegisters()
    with pytest.raises(Trap):
        apc.read(address, 2)
    with pytest.raises(Trap):
        apc.write(address, 2, 0)


@pytest.mark.parametrize('base', [-4, 1, 2, True, None, 0.0, 0xFFFFFF20, 0x100000000])
def test_invalid_base_is_rejected(base):
    with pytest.raises(ValueError):
        APCRegisters(base=base)


def test_relocated_component_and_snapshot_are_independent():
    apc = APCRegisters(base=0x4000)
    apc.write(0x40E0, 2, 0)
    snapshot = apc.snapshot()
    assert snapshot['base'] == 0x4000
    snapshot['control'] = 3
    assert apc.read(0x40E0, 2) == 0
    with pytest.raises(Trap):
        apc.read(CONTROL, 2)
