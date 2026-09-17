import pytest

from ot715.serial import BoardControlEndpoint, SerialFIFO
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


def test_adc_reads_remain_unknown_without_explicit_samples():
    endpoint = BoardControlEndpoint()
    assert endpoint.exchange(bytes.fromhex('ce 10')) == bytes(2)
    endpoint.advance(1000)
    for request in (bytes.fromhex('ea 00'), bytes.fromhex('a8 00 00')):
        with pytest.raises(Trap, match='unknown board-control read'):
            endpoint.exchange(request)
    assert endpoint.snapshot()['adc']['enabled'] is False
    assert endpoint.adc_started == endpoint.adc_completed == 0


def test_adc_start_is_required_and_status_reads_do_not_advance_conversion():
    endpoint = BoardControlEndpoint(adc_samples={3: 0x234}, adc_conversion_ticks=3)
    assert endpoint.exchange(bytes.fromhex('ea 00')) == bytes(2)
    with pytest.raises(Trap, match='before a completed conversion'):
        endpoint.exchange(bytes.fromhex('a8 00 00'))
    endpoint.exchange(bytes.fromhex('ce 03'))  # channel selection without start
    endpoint.advance(100)
    assert endpoint.exchange(bytes.fromhex('ea 00')) == bytes(2)
    endpoint.exchange(bytes.fromhex('ce b3'))  # preserved high flags, channel3, start
    for _ in range(20):
        assert endpoint.exchange(bytes.fromhex('ea 00')) == bytes(2)
    assert endpoint.adc_started == 1 and endpoint.adc_completed == 0
    endpoint.advance(2)
    assert endpoint.exchange(bytes.fromhex('ea 00')) == bytes(2)
    endpoint.advance(1)
    assert endpoint.exchange(bytes.fromhex('ea 00')) == bytes.fromhex('00 01')
    assert endpoint.exchange(bytes.fromhex('a8 00 00')) == bytes.fromhex('00 02 34')
    assert endpoint.adc_completed == 1


def test_adc_unknown_channel_and_busy_restart_do_not_replace_a_pending_sample():
    endpoint = BoardControlEndpoint(adc_samples={0: 100, 1: 900}, adc_conversion_ticks=2)
    with pytest.raises(Trap, match='channel 2 has no configured sample.*tx=ce 12'):
        endpoint.exchange(bytes.fromhex('ce 12'))
    assert endpoint.registers == {} and endpoint.adc_started == 0
    endpoint.exchange(bytes.fromhex('ce 10'))
    with pytest.raises(Trap, match='conversion is busy'):
        endpoint.exchange(bytes.fromhex('ce 11'))
    assert endpoint.registers[14] == (1, 0x10)
    endpoint.advance(2)
    assert endpoint.exchange(bytes.fromhex('a8 00 00')) == bytes.fromhex('00 00 64')
    # A completed conversion can be replaced; it does not require an invented
    # result-consumption acknowledgement. The new start clears old readiness.
    endpoint.exchange(bytes.fromhex('ce 11'))
    assert endpoint.exchange(bytes.fromhex('ea 00')) == bytes(2)
    with pytest.raises(Trap, match='before a completed conversion'):
        endpoint.exchange(bytes.fromhex('a8 00 00'))
    endpoint.advance(2)
    assert endpoint.exchange(bytes.fromhex('a8 00 00')) == bytes.fromhex('00 03 84')
    assert endpoint.exchange(bytes.fromhex('a8 00 00')) == bytes.fromhex('00 03 84')
    assert endpoint.adc_started == endpoint.adc_completed == 2


def test_adc_responses_require_exact_packets_and_do_not_enable_other_reads():
    endpoint = BoardControlEndpoint(adc_samples={0: 500})
    for request in ('ea', 'ea 00 00', 'a8 00', 'a8 00 00 00', 'ee 00', 'a2 00 00'):
        with pytest.raises(Trap, match='unknown board-control read'):
            endpoint.exchange(bytes.fromhex(request))


def test_adc_serial_fifo_delivers_causal_status_and_big_endian_result():
    events = []
    serial = SerialFIFO(adc_samples={0: 763}, adc_conversion_ticks=3,
                        trace=lambda *args, **fields: events.append((args, fields)))

    def transfer(data):
        enqueue(serial, bytes.fromhex(data))
        serial.write(BASE, 2, 1)
        assert serial.read(BASE + 4, 2) == 0
        serial.advance(1)
        return bytes(serial.read(BASE + 0x14, 1) for _ in range(serial.read(BASE + 4, 2)))

    assert transfer('ce 10') == bytes(2)  # conversion starts at tick1, due4
    assert transfer('ea 00') == bytes(2)  # poll transferred at tick2: still busy
    for _ in range(20):
        assert serial.read(BASE + 4, 2) == 0
    assert serial.endpoint.adc_completed == 0
    serial.advance(2)
    assert serial.read(BASE + 4, 2) == 0  # conversion completion creates no FIFO reply
    assert transfer('ea 00') == bytes.fromhex('00 01')
    assert transfer('a8 00 00') == bytes.fromhex('00 02 fb')
    assert serial.completed == 4 and serial.endpoint.adc_completed == 1
    adc_events = [(args[1], fields['ticks']) for args, fields in events if args[1] in ('adc_start', 'adc_ready')]
    assert adc_events == [('adc_start', 1), ('adc_ready', 4)]


def test_adc_bulk_time_advancement_preserves_transfer_and_conversion_order():
    bulk = SerialFIFO(adc_samples={2: 512}, adc_conversion_ticks=3)
    split = SerialFIFO(adc_samples={2: 512}, adc_conversion_ticks=3)
    for serial in (bulk, split):
        enqueue(serial, bytes.fromhex('ce 12'))
        serial.write(BASE, 2, 1)
    bulk.advance(7)
    for _ in range(7):
        split.advance(1)
    assert bulk.snapshot() == split.snapshot()
    assert bulk.endpoint.adc_completed == 1 and bulk.endpoint.adc_ready
    assert list(bulk.rx) == [0, 0]  # completion itself adds no unsolicited ADC reply


@pytest.mark.parametrize('options', [dict(adc_samples={16: 0}), dict(adc_samples={1: 1024}),
                                     dict(adc_samples={0: True}), dict(adc_conversion_ticks=0)])
def test_adc_profile_requires_bounded_samples_and_positive_delay(options):
    with pytest.raises(ValueError):
        SerialFIFO(**options)


@pytest.mark.parametrize('status', [0, 0x40, 0x80, 0xC0])
def test_board_status0_is_explicit_input_state_not_control_write_readback(status):
    endpoint = BoardControlEndpoint(board_status0=status)
    assert endpoint.exchange(bytes.fromhex('e0 00')) == bytes((0, status))
    for control in (0x0D, 0xFF, 0):
        endpoint.exchange(bytes((0xC0, control)))
        assert endpoint.registers[0] == (1, control)
        assert endpoint.exchange(bytes.fromhex('e0 00')) == bytes((0, status))
    for request in ('e0', 'e0 00 00', 'e1 00', 'a0 00 00'):
        with pytest.raises(Trap, match='unknown board-control read'):
            endpoint.exchange(bytes.fromhex(request))
    assert endpoint.snapshot()['board_status0'] == status


def test_board_status0_read_uses_delayed_fifo_transfer_and_traces_the_hle_value():
    events = []
    serial = SerialFIFO(board_status0=0, trace=lambda *args, **fields: events.append((args, fields)))
    enqueue(serial, bytes.fromhex('e0 00'))
    serial.write(BASE, 2, 1)
    for _ in range(10):
        assert serial.read(BASE + 4, 2) == 0
    assert serial.completed == 0
    serial.advance(1)
    assert serial.read(BASE + 4, 2) == 2
    assert bytes(serial.read(BASE + 0x14, 1) for _ in range(2)) == bytes(2)
    assert serial.completed == 1
    assert any(args == ('serial', 'board_status0') and fields['value'] == 0 for args, fields in events)
    for invalid in (-1, 1, 0x100, True):
        with pytest.raises(ValueError, match='input bits 6 and 7'):
            SerialFIFO(board_status0=invalid)
