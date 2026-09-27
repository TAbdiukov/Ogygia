"""Causal OT-only SIM serial transfers, including original firmware helpers."""
import pytest

from ot715.aux_serial import AuxSerialPort
from phoneemu.errors import Trap
from phoneemu.sim_card import SimCard
from test_ot715_aux_serial import original_serial


def endpoint(inserted=True):
    lines = []
    card = SimCard({'inserted': inserted})
    port = AuxSerialPort(offline=True, card=card, irq=lines.append)
    for address in port.CONFIGURATION:
        port.write(address, 2, 0)
    port.write(port.EVENT_CONTROL, 2, 3)
    port.write(port.CONTROL, 2, 0x80)
    port.write(port.CONTROL, 2, 3)
    return port, card, lines


def receive(port, count):
    data = bytearray()
    for _ in range(count):
        port.advance(1)
        assert port.read(port.INTERRUPT_STATE, 2) == 1
        assert port.read(port.STATUS, 2) == 0x100
        data.append(port.read(port.RX_DATA, 2))
    return bytes(data)


def transmit(port, data):
    for value in data:
        port.write(port.TX_DATA, 2, value)
    port.write(port.CONTROL, 2, 0x103)
    port.write(port.CONTROL, 2, 0x403)
    assert not port.pending_events
    port.advance(1)
    assert port.read(port.INTERRUPT_STATE, 2) == 2


def test_atr_requires_native_reset_and_delayed_byte_consumption():
    port, card, lines = endpoint()
    assert card.resets == 1 and port.reset_count == 1
    assert port.pending_events == 0 and lines == []
    assert receive(port, 2) == b'\x3b\x00'
    assert lines == [True, False, True, False]
    assert port.read(port.STATUS, 2) == 0
    with pytest.raises(Trap, match='no completed byte'):
        port.read(port.RX_DATA, 2)
    port.advance(100)
    assert port.pending_events == 0 and card.transactions == 0


def test_absent_card_has_no_reset_answer_and_insert_requires_real_reset():
    port, card, lines = endpoint(False)
    port.advance(100)
    assert not port.rx and not card.resets and not lines
    port.set_inserted(True)
    port.advance(100)
    assert not port.rx and not card.resets
    port.write(port.CONTROL, 2, 0)
    port.write(port.CONTROL, 2, 3)
    assert receive(port, 2) == b'\x3b\x00'
    port.set_inserted(False)
    assert not port.pending_events and not port.reset_released


def test_original_t0_select_get_response_and_errors_preserve_command_lifecycle():
    port, card, lines = endpoint()
    receive(port, 2)
    transmit(port, bytes.fromhex('a0a4000002'))
    assert receive(port, 1) == b'\xa4'
    assert card.transactions == 0
    transmit(port, bytes.fromhex('3f00'))
    assert receive(port, 2) == bytes.fromhex('9f16')
    transmit(port, bytes.fromhex('a0c0000016'))
    response = receive(port, 25)
    assert response[0] == 0xC0 and response[1:23] == card.file_status(0x3F00)
    assert response[-2:] == bytes.fromhex('9000')
    transmit(port, bytes.fromhex('a0a4000002'))
    receive(port, 1)
    transmit(port, bytes.fromhex('1234'))
    assert receive(port, 2) == bytes.fromhex('9404')
    assert card.selected == 0x3F00


def test_legacy_sleep_completes_as_a_real_delayed_card_transaction():
    port, card, lines = endpoint()
    receive(port, 2)
    selected, files = card.selected, dict(card.files)
    transmit(port, bytes.fromhex('a0fa000000'))
    assert card.transactions == 1 and not port.rx
    assert receive(port, 2) == bytes.fromhex('9000')
    assert card.selected == selected and card.files == files
    assert not card.header and not card.pending_data
    # SLEEP is a normal compatibility command, not a host-induced reset.
    transmit(port, bytes.fromhex('a0a4000002'))
    assert receive(port, 1) == b'\xa4'
    transmit(port, bytes.fromhex('7f20'))
    assert receive(port, 2) == bytes.fromhex('9f16')


@pytest.mark.parametrize('header,data,expected', [
    ('a0fa010000', b'', '6b00'),
    ('a0fa000100', b'', '6b00'),
    ('a0fa000001', b'', '6700'),
    ('a0fa000000', b'\x00', '6700'),
    ('a188000010', b'\x00' * 16, '6e00'),
    ('a088000010', b'\x00' * 16, '6d00'),
])
def test_sleep_does_not_relax_invalid_parameters_or_authentication(header, data, expected):
    card = SimCard({'inserted': True})
    assert card.command(bytes.fromhex(header), data) == bytes.fromhex(expected)


def test_irq_mask_retains_pending_byte_and_reset_cancels_inflight_bytes():
    port, card, lines = endpoint()
    port.write(port.EVENT_CONTROL, 2, 0)
    port.advance(1)
    assert port.pending_events == 1 and not port.irq_asserted
    port.write(port.EVENT_CONTROL, 2, 1)
    assert port.irq_asserted
    port.write(port.CONTROL, 2, 0)
    assert not port.irq_asserted and not port.rx and port.rx_due is None
    port.advance(100)
    assert not port.pending_events


def test_absent_receiver_does_not_prevent_local_tx_completion():
    port, card, lines = endpoint(False)
    transmit(port, bytes.fromhex('a0a4000002'))
    port.advance(100)
    assert port.tx_due is None and not port.tx and not port.rx
    assert not card.header and card.transactions == 0 and not port.pending_events


def test_retained_tx_start_bit_is_not_a_new_transmit_command():
    port, card, lines = endpoint()
    receive(port, 2)
    port.write(port.CONTROL, 2, 0x403)
    port.write(port.TX_DATA, 2, 0xA0)
    port.write(port.CONTROL, 2, 0x443)
    port.advance(1)
    assert port.tx_due is None and bytes(port.tx) == b'\xa0'
    port.write(port.CONTROL, 2, 0x103)
    port.write(port.CONTROL, 2, 0x403)
    port.advance(1)
    assert port.read(port.INTERRUPT_STATE, 2) == 2
    assert bytes(card.header) == b'\xa0'


def test_second_tx_cannot_overwrite_an_unconsumed_completion():
    port, card, lines = endpoint()
    receive(port, 2)
    port.write(port.TX_DATA, 2, 0xA0)
    port.write(port.CONTROL, 2, 0x403)
    port.advance(1)
    with pytest.raises(Trap, match='idle configured'):
        port.write(port.TX_DATA, 2, 0xA4)
    assert port.read(port.INTERRUPT_STATE, 2) == 2
    port.write(port.TX_DATA, 2, 0xA4)
    assert bytes(port.tx) == b'\xa4'


def test_external_original_reset_and_tx_rx_routines_use_local_card(original_serial):
    core, port, timers, trace = original_serial
    port.card = SimCard({'inserted': True})
    core.write(0x030932EC, b'\x01')
    core.call(0x03C22CB2)
    assert port.card.resets == 0
    core.call(0x03CF091C, 0)
    assert port.reset_released and port.card.resets == 1
    # The original one-byte RX helper is used during ATR parsing.
    port.advance(1)
    assert core.call(0x03CF0C7C, 0, 0x00100200) == 1
    assert core.read(0x00100200, 1) == b'\x3b'
    port.advance(1)
    assert core.call(0x03CF0C7C, 0, 0x00100200) == 1
    assert core.read(0x00100200, 1) == b'\x00'
    # Native stores queue the complete header and trigger its transmission.
    core.write(0x00100200, bytes.fromhex('a0a4000002'))
    core.call(0x03CF0B8C, 0, 0x00100200, 5)
    assert port.tx_due is not None and port.card.transactions == 0
    port.advance(1)
    assert port.read(port.INTERRUPT_STATE, 2) == 2
    port.advance(1)
    # Native FIFO/status reader obtains the actual T=0 procedure byte.
    assert core.call(0x03CF0BC0, 0, 0x00100220, 0) == 1
    assert core.read(0x00100220, 1) == b'\xa4'
    core.write(0x00100200, bytes.fromhex('3f00'))
    core.call(0x03CF0B8C, 0, 0x00100200, 2)
    port.advance(1)
    assert port.read(port.INTERRUPT_STATE, 2) == 2
    assert receive(port, 2) == bytes.fromhex('9f16')
    assert port.card.transactions == 1 and port.card.selected == 0x3F00


def test_external_native_serial_irq_sets_first_atr_byte_flag(original_serial):
    core, port, timers, trace = original_serial
    port.card = SimCard({'inserted': True})
    core.write(0x030932EC, b'\x01')
    core.call(0x03C22CB2)
    # Run the native parser initializer and callback registration used by
    # C21FF6. Surrounding task/event plumbing is not replaced by this fixture.
    core.call(0x03C219CA)
    core.call(0x03C24C22, 0, 0, 0x03C21C7F)
    core.call(0x03CF091C, 0)
    assert core.read(0x03084694, 1) == b'\x00'
    port.advance(1)
    assert port.pending_events == 1
    core.call(0x03C22D48)
    assert core.read(0x03084694, 1) == b'\x01'
    assert core.read(0x030848A4, 2) == b'\x01\x00'
    assert core.read(0x0308469C, 1) == b'\x3b'
    assert not port.pending_events
