"""Documented power-gate state is shared across direct and set/clear views."""
import pytest

from ot208.power_gates import BASE, FIELD_MASKS, RESET_VALUES, PowerGates
from phoneemu.errors import Trap


def test_visual_table_reset_fields_do_not_assume_all_ones():
    power = PowerGates()
    assert RESET_VALUES == (0xB04D, 0x4DF7, 0xFFFF, 1)
    assert FIELD_MASKS == (0xB84D, 0x4DFF, 0xFFFF, 1)
    assert [power.read_override(BASE + bank * 4, 2) for bank in range(4)] == list(RESET_VALUES)
    assert power.read_override(BASE, 2) & 0x800 == 0  # CLKSQ reset0.
    assert power.read_override(BASE + 4, 2) & 8 == 0  # UART1 reset0.


def test_bootstrap_clear_and_actual_l1_irdma_clear_use_same_canonical_bank0():
    power = PowerGates()
    assert power.write_override(BASE + 0x20, 2, 0xB800)
    assert power.read_override(BASE, 2) == 0x4D
    native_value = power.read_override(BASE, 2) & ~0x40
    assert power.write_override(BASE, 2, native_value)
    assert power.read_override(BASE, 2) == 0xD


@pytest.mark.parametrize('bank', range(4))
def test_set_clear_aliases_update_one_canonical_register_and_zero_is_noop(bank):
    power = PowerGates()
    address, mask = BASE + bank * 4, FIELD_MASKS[bank]
    assert power.write_override(address, 2, 0)
    assert power.write_override(address + 0x10, 2, mask)
    assert power.read_override(address, 2) == mask
    assert power.write_override(address + 0x10, 2, 0)
    assert power.read_override(address, 2) == mask
    bit = mask & -mask
    assert power.write_override(address + 0x20, 2, bit)
    assert power.read_override(address, 2) == mask & ~bit
    assert power.write_override(address + 0x20, 2, 0)
    assert power.read_override(address, 2) == mask & ~bit
    assert [power.read_override(BASE + other * 4, 2) for other in range(4) if other != bank] == [
        reset for other, reset in enumerate(RESET_VALUES) if other != bank]


def test_known_mode_pairs_and_adc_clock_clear_are_retained_without_device_completion():
    power = PowerGates()
    power.write_override(BASE + 0x18, 2, 0x76C)
    power.write_override(BASE + 0x28, 2, 0x11)
    assert power.read_override(BASE + 8, 2) == 0xFFEE
    power.write_override(BASE + 0x18, 2, 0x440)
    power.write_override(BASE + 0x28, 2, 0x33D)
    assert power.read_override(BASE + 8, 2) == 0xFCC2
    # This is just a gate bit. The board must retain its existing separate
    # ADC/seed enable side effect when routing this native alias store.
    power.write_override(BASE + 0x28, 2, 1)
    assert power.snapshot()['peripheral_timing_and_ready'] == 'unsupported'


def test_shared_backing_preserves_existing_canonical_values_and_unrelated_state():
    backing = {BASE: 0x4D, BASE + 4: 0x80, 0xDEADBEEF: 123, BASE + 0x20: 0xB800}
    power = PowerGates(backing)
    assert power.backing is backing
    assert power.read_override(BASE, 2) == 0x4D
    power.write_override(BASE + 0x10, 2, 1)
    assert backing[BASE] == 0x4D
    power.write_override(BASE + 0x20, 2, 1)
    assert backing[BASE] == 0x4C
    # Legacy diagnostic alias entries do not determine canonical state/order.
    assert backing[BASE + 0x20] == 0xB800 and backing[0xDEADBEEF] == 123


@pytest.mark.parametrize('offset', range(0, 0x30, 4))
@pytest.mark.parametrize('width', [0, 1, 4, 8, True, 2.0])
def test_all_owned_views_require_exact_halfword_width(offset, width):
    power = PowerGates()
    before = power.snapshot()
    with pytest.raises(Trap, match='width'):
        power.read_override(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        power.write_override(BASE + offset, width, 0)
    assert power.snapshot() == before


@pytest.mark.parametrize('offset', range(0x10, 0x30, 4))
def test_write_alias_reads_are_diagnostic_instead_of_zero(offset):
    with pytest.raises(Trap, match='no modeled read value'):
        PowerGates().read_override(BASE + offset, 2)


@pytest.mark.parametrize('bank,value', [(0, 2), (0, 0xFFFF), (1, 0x8000), (1, 0x200), (3, 2)])
@pytest.mark.parametrize('alias', [0, 0x10, 0x20])
def test_reserved_field_requests_are_rejected_without_mutation(bank, value, alias):
    power = PowerGates()
    before = power.snapshot()
    with pytest.raises(Trap, match='fields'):
        power.write_override(BASE + 4 * bank + alias, 2, value)
    assert power.snapshot() == before


@pytest.mark.parametrize('value', [-1, 0x10000, True, None, 1.5])
def test_invalid_halfword_values_are_rejected(value):
    power = PowerGates()
    before = power.snapshot()
    with pytest.raises(Trap, match='fields'):
        power.write_override(BASE + 8, 2, value)
    assert power.snapshot() == before


@pytest.mark.parametrize('address', [BASE - 4, BASE + 2, BASE + 0x30, BASE + 0x34,
                                    BASE + 0x38, 0x80300000, 0x80200218])
def test_unknown_controls_are_left_unhandled(address):
    power = PowerGates()
    before = power.snapshot()
    assert power.read_override(address, 2) is None
    assert power.write_override(address, 2, 0) is False
    assert power.snapshot() == before
