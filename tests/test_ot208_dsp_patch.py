"""PATCH1 retains native data widths without shared-mailbox acknowledgements."""
import pytest

from ot208.dsp_patch import (DSPPatchConfiguration, BASE, CLEAR_ADDRESSES,
                             DESCRIPTORS, CONTROL, CONFIGURATION)
from phoneemu.errors import Trap


def test_native_word_clear_then_four_halfword_descriptors_and_enable_control():
    backing = {}
    model = DSPPatchConfiguration(backing)
    assert backing == {}  # Reset contents are not invented.
    assert len(CLEAR_ADDRESSES) == 65 and len(DESCRIPTORS) == 64
    for address in sorted(CLEAR_ADDRESSES):
        assert model.write_override(address, 4, 0)
    for index, address in enumerate(sorted(DESCRIPTORS)):
        value = (index * 7919 + 0x1234) & 0xFFFF  # Independent synthetic descriptor data.
        assert model.write_override(address, 2, value)
        assert model.read_override(address, 2) == value
        assert backing[address] == value
    assert model.write_override(CONTROL, 2, 0x303)
    for _ in range(3):
        assert model.read_override(CONTROL, 2) == 0x303
    assert model.snapshot()['word_zero_clears'] == 65
    assert model.snapshot()['halfword_writes'] == 65
    assert model.snapshot()['dsp_execution'] == 'UNKNOWN'


def test_halfword_write_preserves_existing_high_lane_and_native_word_clear_resets_both():
    backing = {BASE: 0xABCD1234}
    model = DSPPatchConfiguration(backing)
    assert model.write_override(BASE, 2, 0xBEEF)
    assert backing[BASE] == 0xABCDBEEF
    assert model.read_override(BASE, 2) == 0xBEEF
    assert model.write_override(BASE, 4, 0)
    assert backing[BASE] == model.read_override(BASE, 2) == 0


def test_descriptor_and_control_require_prior_native_write_not_synthetic_reset():
    model = DSPPatchConfiguration({})
    for address in CONFIGURATION:
        with pytest.raises(Trap, match='no prior native write'):
            model.read_override(address, 2)
        with pytest.raises(Trap, match='no prior native write'):
            model.write_override(address, 2, 0)


def test_early_native_sixteen_descriptor_word_stores_zero_extend_and_allow_later_halfwords():
    backing = {}
    model = DSPPatchConfiguration(backing)
    model.write_override(CONTROL, 4, 0)
    for index, address in enumerate(sorted(DESCRIPTORS)):
        value = (index * 7919 + 0x1234) & 0xFFFF
        assert model.write_override(address, 4, value)
        assert backing[address] == value and model.read_override(address, 2) == value
        assert model.write_override(address, 2, value ^ 0xFFFF)
        assert backing[address] == value ^ 0xFFFF
    assert model.snapshot()['word_writes'] == 65
    with pytest.raises(Trap):
        model.write_override(CONTROL, 4, 1)


@pytest.mark.parametrize('width,value', [(1, 0), (4, 0x10000), (4, 0xFFFFFFFF),
    (True, 0), (2, True), (2, -1), (2, 0x10000)])
def test_exact_native_write_forms_reject_other_widths_or_values(width, value):
    backing = {BASE: 0}
    model = DSPPatchConfiguration(backing)
    with pytest.raises(Trap):
        model.write_override(BASE, width, value)
    assert backing[BASE] == 0


@pytest.mark.parametrize('width', [1, 4, True])
def test_configuration_readback_is_halfword_only(width):
    model = DSPPatchConfiguration({BASE: 0})
    with pytest.raises(Trap, match='read width'):
        model.read_override(BASE, width)


def test_only_native_enable_bit_positions_are_retained_and_never_auto_clear():
    model = DSPPatchConfiguration({CONTROL: 0})
    for value in (0, 1, 2, 0x100, 0x200, 0x303):
        assert model.write_override(CONTROL, 2, value)
        assert model.read_override(CONTROL, 2) == value
    for value in (4, 0x40, 0x4000, 0xFFFF):
        with pytest.raises(Trap, match='enable bits'):
            model.write_override(CONTROL, 2, value)
    assert model.read_override(CONTROL, 2) == 0x303


@pytest.mark.parametrize('address', [BASE + 2, BASE + 0x42, BASE + 0x104,
    0x80300000, 0x80320000, 0x80330000, 0x5000008A, 0x6000F000])
def test_other_dsp_devices_gaps_and_command_mailboxes_remain_unowned(address):
    model = DSPPatchConfiguration({})
    assert model.read_override(address, 2) is None
    assert not model.write_override(address, 2, 0)


def test_backing_state_and_snapshot_are_not_mutated_by_reads():
    backing = {BASE: 0x11223344, CONTROL: 0x303}
    model = DSPPatchConfiguration(backing)
    before = dict(backing)
    assert model.read_override(BASE, 2) == 0x3344
    assert backing == before
    snapshot = model.snapshot()
    snapshot['words'][f'{BASE:08x}'] = 0
    assert backing == before
    backing[BASE] = 0x100000000
    with pytest.raises(Trap, match='Invalid retained'):
        model.read_override(BASE, 2)
    with pytest.raises(ValueError):
        DSPPatchConfiguration(None)
