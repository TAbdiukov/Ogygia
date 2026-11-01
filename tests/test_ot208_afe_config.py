"""Passive halfword setup never starts AFE hardware or invents status/identity."""
import pytest

from ot208.afe_config import AFEConfiguration, COEFFICIENTS, WRITES, ZERO_RESETS
from phoneemu.errors import Trap


def test_exact_native_initialization_and_documented_zero_read_modify_writes():
    backing = {}
    model = AFEConfiguration(backing)
    for address in ZERO_RESETS:
        assert model.read_override(address, 2) == 0
    writes = ((0x80400000, 0), (0x80500110, 0), (0x8050010C, 0),
              (0x80500100, 0x777), (0x80500108, 0x84), (0x80400020, 0),
              (0x80400024, 0), (0x80500208, 0), (0x80500204, 0x1120),
              (0x80500200, 0x77), (0x80400014, 0))
    for address, value in writes:
        assert model.write_override(address, 2, value)
        assert model.read_override(address, 2) == value
    assert model.write_override(0x80400018, 2, model.read_override(0x80400018, 2) & 0xFF08)
    assert model.write_override(0x80500104, 2, 0x40)
    assert model.write_override(0x8040000C, 2, 0x80)
    assert model.write_override(0x80400024, 2, model.read_override(0x80400024, 2) | 0x100)
    assert model.write_override(0x8040000C, 2, model.read_override(0x8040000C, 2) | 1)
    assert backing[0x80400024] == 0x100 and backing[0x8040000C] == 0x81
    assert backing[0x80400000] == backing[0x80400020] == 0


def test_equalizer_exactly45_native_halfword_writes_never_become_readable_ram():
    model = AFEConfiguration({})
    assert sorted(COEFFICIENTS) == list(range(0x80400040, 0x804000F4, 4))
    assert len(COEFFICIENTS) == 45
    for index, address in enumerate(sorted(COEFFICIENTS)):
        assert model.write_override(address, 2, 0x7FFF if index == 0 else 0)
        with pytest.raises(Trap, match='write-only'):
            model.read_override(address, 2)
    assert model.snapshot()['coefficient_registers'] == 45


@pytest.mark.parametrize('address', [0x80400000, 0x80400014, 0x80400018, 0x80400020,
                                    0x8050010C, 0x80500110, 0x80500208])
def test_unmodeled_enable_power_interface_loopback_or_agc_requests_remain_strict(address):
    model = AFEConfiguration({})
    for value in (1, 2, 0x8000, 0xFFFF):
        with pytest.raises(Trap, match='operation/configuration'):
            model.write_override(address, 2, value)
    assert model.read_override(address, 2) == 0


def test_nonzero_analog_reset_is_not_replaced_by_zero_and_revision_remains_unowned():
    backing = {}
    model = AFEConfiguration(backing)
    assert 0x80500108 not in backing
    with pytest.raises(Trap, match='no established reset/native value'):
        model.read_override(0x80500108, 2)
    model.write_override(0x80500108, 2, 0x84)
    assert model.read_override(0x80500108, 2) == 0x84
    assert model.read_override(0x80500004, 2) is None
    assert not model.write_override(0x80500004, 2, 0x8C01)
    model.write_override(0x80500104, 2, 0x4F)
    assert model.read_override(0x80500104, 2) == 0x4F


@pytest.mark.parametrize('width', [1, 4, True])
def test_all_owned_accesses_preserve_exact_halfword_width(width):
    model = AFEConfiguration({})
    for address in WRITES:
        with pytest.raises(Trap, match='width'):
            model.read_override(address, width)
        with pytest.raises(Trap, match='width'):
            model.write_override(address, width, WRITES[address][0])


@pytest.mark.parametrize('address', [0x80400004, 0x80400010, 0x80400028, 0x80400030,
    0x80400044 + 2, 0x804000F4, 0x80500114, 0x8050020C, 0x80500400, 0x5800021E])
def test_unowned_neighbors_and_active_calibration_units_are_not_range_wide_shadows(address):
    model = AFEConfiguration({})
    assert model.read_override(address, 2) is None
    assert not model.write_override(address, 2, 0)


def test_existing_backing_state_is_retained_but_invalid_values_do_not_leak_out():
    backing = {0x8040000C: 0x80, 0x80500108: 0x84}
    model = AFEConfiguration(backing)
    assert model.read_override(0x8040000C, 2) == 0x80
    assert model.read_override(0x80500108, 2) == 0x84
    for value in (True, 0x10000, 0x1234):
        backing[0x8040000C] = value
        with pytest.raises(Trap, match='retained'):
            model.read_override(0x8040000C, 2)
    with pytest.raises(ValueError):
        AFEConfiguration(None)
