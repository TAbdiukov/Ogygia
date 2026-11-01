"""DMA configuration is retained state, never transfer/status emulation."""
import pytest

from ot208.startup_config import ACIF_CON0, DMA_LIMITERS, StartupConfiguration
from phoneemu.errors import Trap


def test_only_documented_limiter_resets_are_added_to_shared_backing():
    backing = {ACIF_CON0: 1, 0xDEADBEEF: 0x1234, 0x80030128: 0x32}
    configuration = StartupConfiguration(backing)
    assert configuration.backing is backing
    assert set(backing) == DMA_LIMITERS | {ACIF_CON0, 0xDEADBEEF}
    assert configuration.read_override(0x80030128, 4) == 0x32
    assert all(configuration.read_override(address, 4) == 0
               for address in DMA_LIMITERS - {0x80030128})
    assert backing[ACIF_CON0] == 1 and backing[0xDEADBEEF] == 0x1234


@pytest.mark.parametrize('value', [0, 10, 50, 100, 200, 255])
def test_six_exact_native_word_limiters_retain_documented_low8_values(value):
    configuration = StartupConfiguration({})
    for address in DMA_LIMITERS:
        assert configuration.write_override(address, 4, value) is True
        assert configuration.read_override(address, 4) == value


def test_acif_word_view_retains_halfword_backing_and_native_mask_preserves_other_bits():
    backing = {}
    configuration = StartupConfiguration(backing)
    # Earlier board-owned native STRH initializes SIM power saving.
    backing[ACIF_CON0] = 1
    assert configuration.read_override(ACIF_CON0, 4) == 1
    value = 0xD5A5FFFF
    assert configuration.write_override(ACIF_CON0, 4, value)
    native_rmw = configuration.read_override(ACIF_CON0, 4) & 0xFFFFFE01
    assert configuration.write_override(ACIF_CON0, 4, native_rmw)
    assert backing[ACIF_CON0] == value & ~0x1FE
    assert backing[ACIF_CON0] & 1 == 1
    assert backing[ACIF_CON0] & 0xFFFFFE00 == value & 0xFFFFFE00


def test_acif_read_requires_existing_configuration_instead_of_inventing_reset():
    backing = {}
    configuration = StartupConfiguration(backing)
    assert ACIF_CON0 not in backing
    with pytest.raises(Trap, match='no prior native value'):
        configuration.read_override(ACIF_CON0, 4)
    assert ACIF_CON0 not in backing
    configuration.write_override(ACIF_CON0, 4, 0)
    assert configuration.read_override(ACIF_CON0, 4) == 0


@pytest.mark.parametrize('address', [0x80030128, ACIF_CON0])
@pytest.mark.parametrize('width', [1, 2, 8, 0, True, 4.0])
def test_known_register_wrong_architectural_width_is_diagnostic(address, width):
    backing = {ACIF_CON0: 1}
    configuration = StartupConfiguration(backing)
    before = backing.copy()
    with pytest.raises(Trap, match='width'):
        configuration.read_override(address, width)
    with pytest.raises(Trap, match='width'):
        configuration.write_override(address, width, 0)
    assert backing == before


@pytest.mark.parametrize('value', [-1, 256, 0xFFFFFFFF, True, 1.5, None])
def test_reserved_dma_value_bits_are_rejected_without_silent_masking(value):
    configuration = StartupConfiguration({})
    with pytest.raises(Trap, match='value'):
        configuration.write_override(0x80030428, 4, value)
    assert configuration.read_override(0x80030428, 4) == 0


@pytest.mark.parametrize('value', [-1, 0x100000000, True, 1.5, None])
def test_acif_retains_only_unsigned_word_values(value):
    backing = {ACIF_CON0: 0x12345678}
    configuration = StartupConfiguration(backing)
    with pytest.raises(Trap, match='value'):
        configuration.write_override(ACIF_CON0, 4, value)
    assert backing[ACIF_CON0] == 0x12345678


@pytest.mark.parametrize('address', [0x80030118, 0x8003011C, 0x80030228,
                                    0x80030B28, 0x80500004, 0x80500200,
                                    0x80000704, 0x80030129])
def test_unowned_registers_and_essential_starts_are_left_unsupported(address):
    backing = {}
    configuration = StartupConfiguration(backing)
    before = backing.copy()
    assert configuration.read_override(address, 4) is None
    assert configuration.write_override(address, 4, 0) is False
    assert backing == before


def test_corrupted_shared_value_is_diagnostic_on_read():
    configuration = StartupConfiguration({ACIF_CON0: 1})
    configuration.backing[0x80030128] = 0x100
    with pytest.raises(Trap, match='value'):
        configuration.read_override(0x80030128, 4)
