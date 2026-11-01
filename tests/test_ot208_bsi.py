"""BSI boot context is retained data, never a made-up RF response."""
import pytest

from ot208.bsi import BASE, CONTROL_OFFSETS, BSIRegisters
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
    assert before['rf_responses'] == 'unsupported'
    assert 'active transfers unsupported' in before['controls_and_transfers']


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


@pytest.mark.parametrize('offset,value', [(0x190, 0xFFFFFFFF), (0x194, 15),
                                       (0x1A0, 0), (0x198, 0), (0x19C, 0),
                                       (0x18, 0), (0x180, 0), (9, 0)])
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


def test_native_control_reset_and_complete_inactive_initialization_path():
    bsi = BSIRegisters(0xABCD, 0x1357)
    assert bsi.read(BASE, 2) == 0
    native_control = bsi.read(BASE, 2) & 0xFEFF
    bsi.write(BASE, 2, native_control)
    assert len(CONTROL_OFFSETS) == 44
    for offset in sorted(CONTROL_OFFSETS):
        bsi.write(BASE + offset, 2, 20)
    bsi.write(BASE, 2, native_control | 0x100)
    for offset in sorted(CONTROL_OFFSETS):
        bsi.write(BASE + offset, 2, 20)
    bsi.write(BASE, 2, 0xA7)
    bsi.write(BASE + 0x1A4, 2, 44)
    assert bsi.read(BASE, 2) == 0xA7
    assert bsi.read(BASE + 0x1A4, 2) == 44
    assert bsi.registers == {8: 0xABCD, 0x10: 0x1357}
    snapshot = bsi.snapshot()
    expected = {BASE + offset: 20 for offset in CONTROL_OFFSETS}
    assert snapshot['inactive_write_controls'] == snapshot['inactive_active_controls'] == expected
    assert snapshot['rf_responses'] == 'unsupported'


def test_active_buffer_control_selection_never_fills_an_unprogrammed_bank():
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='no prior native'):
        bsi.read(BASE + 4, 2)
    bsi.write(BASE + 4, 2, 20)
    assert bsi.read(BASE + 4, 2) == 20
    bsi.write(BASE, 2, 0x100)
    with pytest.raises(Trap, match='no prior native'):
        bsi.read(BASE + 4, 2)
    bsi.write(BASE + 4, 2, 20)
    assert bsi.read(BASE + 4, 2) == 20
    with pytest.raises(Trap, match='active-buffer data read'):
        bsi.read(BASE + 8, 4)
    with pytest.raises(Trap, match='active-buffer data write'):
        bsi.write(BASE + 8, 4, 1)


@pytest.mark.parametrize('value', [8, 0xAF, 0x1FF, 0x200, -1, True, None])
def test_immediate_transfer_and_unsupported_control_fields_never_succeed(value):
    bsi = BSIRegisters()
    before = bsi.snapshot()
    with pytest.raises(Trap, match='immediate transfer or reserved'):
        bsi.write(BASE, 2, value)
    assert bsi.snapshot() == before


@pytest.mark.parametrize('offset', [4, 0x13C, 0x144, 0x174])
@pytest.mark.parametrize('value', [0, 19, 0x1F, 0x3FF, True, None])
def test_only_observed_reserved_event20_slot_configuration_is_passive(offset, value):
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='inactive event20'):
        bsi.write(BASE + offset, 2, value)
    assert bsi.write_controls == bsi.active_controls == {}


@pytest.mark.parametrize('offset', [0, 4, 0x13C, 0x144, 0x174, 0x1A4])
@pytest.mark.parametrize('width', [1, 4, 8, True])
def test_passive_control_path_preserves_exact_halfword_widths(offset, width):
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='width'):
        bsi.read(BASE + offset, width)
    with pytest.raises(Trap, match='width'):
        bsi.write(BASE + offset, width, 0)


@pytest.mark.parametrize('value', [0, 28, 43, 45, 0xFFFF, True, None])
def test_unprogrammed_pair_count_and_unobserved_pair_requests_are_diagnostic(value):
    bsi = BSIRegisters()
    with pytest.raises(Trap, match='no prior native'):
        bsi.read(BASE + 0x1A4, 2)
    with pytest.raises(Trap, match='only native44-slot'):
        bsi.write(BASE + 0x1A4, 2, value)
    assert bsi.pair_count is None
