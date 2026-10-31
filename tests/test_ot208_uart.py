"""Native setup banks and explicit transport boundaries for OT-208 UARTs."""
import pytest

from ot208.uart import UART_BASES, UARTChannel, UARTController
from phoneemu.errors import Trap


BASE = UART_BASES[0]


def test_native_baud_and_enhanced_setup_do_not_transmit_or_replace_status():
    uart = UARTChannel(BASE)
    # Raw 0x08102D00: clock guard, sample mode and DLAB divisor setup.
    uart.write(BASE + 0x34, 2, 15)
    uart.write(BASE + 0x24, 2, 0)
    uart.write(BASE + 0x0C, 2, 0x80)
    uart.write(BASE, 2, 7)
    uart.write(BASE + 4, 2, 0)
    assert uart.read(BASE, 2) == 7
    uart.write(BASE + 0x0C, 2, 3)
    # Raw 0x081AD654: EFR and XON/XOFF fields, including LSR/MSR aliases.
    uart.write(BASE + 0x0C, 2, 0xBF)
    for offset, value in ((8, 0), (0x10, 1), (0x18, 0), (0x14, 1), (0x1C, 0)):
        uart.write(BASE + offset, 2, value)
        assert uart.read(BASE + offset, 2) == value
    uart.write(BASE + 0x0C, 2, 3)
    assert uart.read(BASE + 0x14, 2) == 0x60
    assert uart.read(BASE + 0x18, 2) == 0
    assert uart.read(BASE + 8, 2) == 1
    assert uart.tx_bytes == b''
    uart.write(BASE + 0x10, 2, 3)
    uart.write(BASE + 4, 2, 0)
    uart.write(BASE + 0x48, 2, 1)
    assert uart.read(BASE + 0x10, 2) == 3
    assert uart.read(BASE + 0x48, 2) == 1
    uart.write(BASE + 0x0C, 2, 0xBF)
    assert uart.read(BASE + 0x10, 2) == 1
    assert uart.read(BASE + 0x14, 2) == 1


def test_divisor_banks_are_separate_from_ier_rx_and_transmitted_bytes():
    uart = UARTChannel(BASE)
    uart.write(BASE + 4, 2, 1)
    uart.feed_rx(b'R')
    uart.write(BASE + 0x0C, 2, 0x83)
    uart.write(BASE, 2, 0x34)
    uart.write(BASE + 4, 2, 0x12)
    assert uart.read(BASE, 2) == 0x34
    assert uart.read(BASE + 4, 2) == 0x12
    uart.write(BASE + 0x0C, 2, 3)
    assert uart.read(BASE + 4, 2) == 1
    assert uart.read(BASE, 2) == ord('R')
    assert uart.tx_bytes == b''


def test_native_transmit_poll_and_bytes_are_ordered_and_channel_local():
    uart = UARTController()
    for channel, payload in enumerate((b'Boot\r\n', b'\x00\xff')):
        base = UART_BASES[channel]
        for byte in payload:
            assert uart.read(base + 0x14, 2) & 0x20
            uart.write(base, 2, byte)
        assert uart.channels[channel].tx_bytes == payload
    assert uart.channels[0].tx_bytes == b'Boot\r\n'
    assert uart.channels[1].tx_bytes == b'\x00\xff'


def test_receive_bytes_exist_only_after_explicit_feed_and_are_consumed_once():
    uart = UARTController()
    assert uart.read(BASE + 0x14, 2) == 0x60
    with pytest.raises(Trap, match='no explicit input'):
        uart.read(BASE, 2)
    uart.feed_rx(0, b'AT\r')
    assert uart.read(BASE + 0x14, 2) == 0x61
    assert bytes(uart.read(BASE, 2) for _ in range(3)) == b'AT\r'
    assert uart.read(BASE + 0x14, 2) == 0x60
    assert uart.channels[0].tx_bytes == b''  # No synthesized AT reply.
    with pytest.raises(Trap):
        uart.read(BASE, 2)


def test_pending_irq_cause_is_diagnostic_instead_of_silently_idle():
    uart = UARTChannel(BASE)
    uart.write(BASE + 4, 2, 1)
    uart.feed_rx(b'x')
    assert uart.interrupt_pending
    with pytest.raises(Trap, match='interrupt cause'):
        uart.read(BASE + 8, 2)
    assert uart.read(BASE, 2) == ord('x')
    assert uart.read(BASE + 8, 2) == 1
    uart.write(BASE + 4, 2, 2)
    with pytest.raises(Trap, match='interrupt cause'):
        uart.read(BASE + 8, 2)


def test_busy_transmitter_and_normal_status_writes_are_diagnostic():
    uart = UARTChannel(BASE, tx_ready=False, modem_status=0x80)
    assert uart.read(BASE + 0x14, 2) == 0
    assert uart.read(BASE + 0x18, 2) == 0x80
    for address, value in ((BASE, 65), (BASE + 0x14, 0x60), (BASE + 0x18, 0)):
        with pytest.raises(Trap):
            uart.write(address, 2, value)
    assert uart.tx_bytes == b''


@pytest.mark.parametrize('width', [1, 4, 8, True])
def test_wrong_width_traps_without_consuming_or_transmitting(width):
    uart = UARTChannel(BASE)
    uart.feed_rx(b'x')
    with pytest.raises(Trap):
        uart.read(BASE, width)
    with pytest.raises(Trap):
        uart.write(BASE, width, 65)
    assert uart.tx_bytes == b''
    assert uart.read(BASE, 2) == ord('x')


@pytest.mark.parametrize('offset', [2, 0x1C, 0x30, 0x3C, 0x4C, 0x100])
def test_unknown_register_or_unestablished_bank_traps(offset):
    uart = UARTChannel(BASE)
    with pytest.raises(Trap):
        uart.read(BASE + offset, 2)
    with pytest.raises(Trap):
        uart.write(BASE + offset, 2, 0)


def test_unestablished_fifo_reset_and_word_to_byte_truncation_trap():
    uart = UARTChannel(BASE)
    uart.feed_rx(b'x')
    with pytest.raises(Trap, match='FIFO reset'):
        uart.write(BASE + 8, 2, 2)
    with pytest.raises(Trap):
        uart.write(BASE, 2, 0x141)
    assert uart.read(BASE, 2) == ord('x')
    assert uart.tx_bytes == b''


def test_exact_known_configuration_latches_and_snapshot_are_independent():
    uart = UARTController()
    for index, offset in enumerate(sorted(UARTChannel.CONFIG_OFFSETS)):
        uart.write(BASE + offset, 2, index + 1)
        assert uart.read(BASE + offset, 2) == index + 1
        assert uart.read(UART_BASES[1] + offset, 2) == 0
    state = uart.snapshot()
    state['channels'][0]['config'][0x24] = 999
    assert uart.read(BASE + 0x24, 2) != 999
    with pytest.raises(Trap):
        uart.read(0x80140000, 2)


@pytest.mark.parametrize('value', [-1, 0x10000, True, None])
def test_invalid_write_values_are_diagnostic(value):
    uart = UARTChannel(BASE)
    with pytest.raises(Trap):
        uart.write(BASE + 0x10, 2, value)


def test_constructor_and_feed_validation():
    for base in (-1, BASE + 1, True, 0x100000000):
        with pytest.raises(ValueError):
            UARTChannel(base)
    with pytest.raises(ValueError):
        UARTChannel(BASE, tx_ready=1)
    with pytest.raises(ValueError):
        UARTChannel(BASE, modem_status=0x10000)
    uart = UARTController()
    for channel in (-1, 2, True):
        with pytest.raises(ValueError):
            uart.feed_rx(channel, b'x')
    with pytest.raises(ValueError):
        uart.feed_rx(0, 4)
