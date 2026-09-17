import pytest

from ot715.serial import SerialFIFO
from phoneemu.errors import Trap


BASE = SerialFIFO.BASE


def enqueue(serial, data):
    serial.write(BASE, 2, 0)
    for value in data:
        serial.write(BASE + 8, 2, value)


def test_reset_drain_is_empty_and_does_not_claim_a_completed_transfer():
    events = []
    serial = SerialFIFO(trace=lambda *a, **kw: events.append((a, kw)))
    serial.write(BASE, 2, 0)
    assert serial.read(BASE + 0x14, 1) == 0
    assert serial.read(BASE + 4, 2) == 0
    assert serial.completed == 0
    assert serial.empty_reads == 1
    assert events[-1][0] == ('serial', 'empty_rx_discard')
    with pytest.raises(Trap, match='unsupported read'):
        serial.read(BASE + 0x10, 1)


def test_known_write_completes_after_time_and_drains_one_byte_at_a_time():
    serial = SerialFIFO()
    enqueue(serial, bytes.fromhex('82 10 62'))
    serial.write(BASE, 2, 1)
    for _ in range(20):
        assert serial.read(BASE + 4, 2) == 0
    serial.advance(0)
    assert serial.completed == 0
    serial.advance(1)
    assert serial.read(BASE + 4, 2) == 3
    assert serial.endpoint.registers == {2: (2, 0x1062)}
    serial.write(BASE, 2, 0x200)
    serial.write(BASE, 2, 0)
    for remaining in (2, 1, 0):
        assert serial.read(BASE + 0x14, 1) == 0
        assert serial.read(BASE + 4, 2) == remaining
    assert serial.completed == 1
    assert serial.read(BASE + 4, 2) & 0x800 == 0


def test_fifo_full_is_causal_and_overflow_is_rejected():
    serial = SerialFIFO()
    enqueue(serial, [0xC0, 1, 2, 3])
    assert serial.read(BASE + 4, 2) == 0x8000
    with pytest.raises(Trap, match='overflow'):
        serial.write(BASE + 8, 2, 4)
    # Starting an unrecognized packet does not generate success or RX data.
    serial.write(BASE, 2, 1)
    with pytest.raises(Trap, match='tx=c0 01 02 03'):
        serial.advance(1)
    assert serial.read(BASE + 4, 2) == 0


@pytest.mark.parametrize('command,length', [(0xE0, 2), (0xA2, 3), (0xA4, 3)])
def test_endpoint_read_is_explicit_even_after_a_related_register_write(command, length):
    serial = SerialFIFO(context=lambda: {'pc': 0x03C1BAC0})
    enqueue(serial, bytes.fromhex('82 10 62'))
    serial.write(BASE, 2, 1)
    serial.advance(1)
    for _ in range(3):
        serial.read(BASE + 0x14, 1)
    enqueue(serial, bytes([command]) + bytes(length - 1))
    serial.write(BASE, 2, 1)
    with pytest.raises(Trap, match='unknown board-control read.*start PC=0x03c1bac0'):
        serial.advance(1)
    assert serial.read(BASE + 4, 2) == 0
    assert serial.completed == 1


def test_access_widths_and_unknown_controls_are_not_silent():
    serial = SerialFIFO()
    with pytest.raises(Trap, match='unsupported read'):
        serial.read(BASE + 0x14, 2)
    with pytest.raises(Trap, match='unsupported write'):
        serial.write(BASE + 8, 1, 0)
    with pytest.raises(Trap, match='unsupported control'):
        serial.write(BASE, 2, 0x801)
    assert serial.control == 0x200
    with pytest.raises(ValueError):
        serial.advance(-1)
