"""BSI boot context is retained data, never a made-up RF response."""
import pytest

from ot208.bsi import BASE, BSIRegisters
from phoneemu.errors import Trap


def test_configured_virtual_cold_boot_inputs_are_exact_retained_words():
    bsi = BSIRegisters(boot_data=0x12345678, boot_aux=0x87654321)
    assert bsi.read(BASE + 8, 4) == 0x12345678
    assert bsi.read(BASE + 0x10, 4) == 0x87654321
    assert bsi.snapshot()['physical_reset_contents'] == 'UNKNOWN'
    assert 'virtual cold-boot inputs' in bsi.snapshot()['policy']


def test_default_zero_is_labelled_as_policy_and_reads_do_not_change_data():
    bsi = BSIRegisters()
    before = bsi.snapshot()
    for _ in range(10):
        assert bsi.read(BASE + 8, 4) == 0
        assert bsi.read(BASE + 0x10, 4) == 0
    assert bsi.snapshot() == before
    assert before['configured_boot_data'] == before['configured_boot_aux'] == 0
    assert before['controls_and_transfers'] == before['rf_responses'] == 'unsupported'


def test_native_marker_selects_second_retained_word_without_special_device_behavior():
    bsi = BSIRegisters(boot_data=0xABCD, boot_aux=0x1357)
    native_context = bsi.read(BASE + 8, 4) & 0xFFFF
    if native_context == 0xABCD:
        native_context = bsi.read(BASE + 0x10, 4) & 0xFFFF
    assert native_context == 0x1357
    assert bsi.registers == {8: 0xABCD, 0x10: 0x1357}


@pytest.mark.parametrize('offset', [8, 0x10])
@pytest.mark.parametrize('value', [0, 1, 0xABCD, 0x80000000, 0xFFFFFFFF])
def test_word_store_changes_only_its_selected_latch(offset, value):
    bsi = BSIRegisters(3, 5)
    other = 0x10 if offset == 8 else 8
    previous = bsi.read(BASE + other, 4)
    bsi.write(BASE + offset, 4, value)
    assert bsi.read(BASE + offset, 4) == value
    assert bsi.read(BASE + other, 4) == previous
    assert bsi.snapshot()['configured_boot_data'] == 3
    assert bsi.snapshot()['configured_boot_aux'] == 5


@pytest.mark.parametrize('offset', [8, 0x10])
@pytest.mark.parametrize('width', [1, 2, 8, 0, True, 4.0])
def test_data_registers_preserve_exact_word_accesses(offset, width):
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='width'):
        bsi.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        bsi.write(BASE + offset, width, 0)


@pytest.mark.parametrize('value', [-1, 0x100000000, True, 0.5, None])
def test_invalid_word_write_cannot_modify_retained_context(value):
    bsi = BSIRegisters(7, 9)
    before = bsi.snapshot()
    with pytest.raises(Trap, match='word'):
        bsi.write(BASE + 8, 4, value)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('offset,value', [(0, 0xA7), (0, 0xAF), (4, 0x1F),
                                       (0xC, 20), (0x190, 0xFFFFFFFF),
                                       (0x194, 15), (0x1A0, 0), (0x1A4, 44),
                                       (9, 0), (0x14, 0)])
def test_controls_immediate_transfers_and_unobserved_registers_remain_diagnostic(offset, value):
    bsi = BSIRegisters()
    before = bsi.snapshot()
    with pytest.raises(Trap, match='Unknown essential BSI'):
        bsi.write(BASE + offset, 4, value)
    with pytest.raises(Trap, match='Unknown essential BSI'):
        bsi.read(BASE + offset, 4)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('argument', ['boot_data', 'boot_aux'])
@pytest.mark.parametrize('value', [-1, 0x100000000, True, None])
def test_boot_context_configuration_requires_unsigned_words(argument, value):
    with pytest.raises(ValueError, match='unsigned word'):
        BSIRegisters(**{argument: value})


def test_relocated_instance_keeps_exact_address_bounds():
    bsi = BSIRegisters(11, 13, base=0x12340000)
    assert bsi.read(0x12340008, 4) == 11
    assert bsi.read(0x12340010, 4) == 13
    with pytest.raises(Trap, match='Unknown essential BSI'):
        bsi.read(BASE + 8, 4)
