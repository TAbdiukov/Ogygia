"""Synthetic wire faults test framing and retries, not firmware acceptance."""
from collections import deque
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from ot756_uart_protocol import (ACK, NAK, Control, Corrupt, DiagnosticLink,
                                 Frame, FrameDecoder, ProtocolError, encode_frame)


class Wire:
    def __init__(self, replies):
        self.replies = deque(replies)
        self.writes = []
        self.baudrates = []

    def write(self, data):
        self.writes.append(data)

    def read(self, size, timeout):
        if not self.replies:
            raise TimeoutError('Synthetic timeout')
        data = self.replies.popleft()
        if len(data) > size:
            self.replies.appendleft(data[size:])
        return data[:size]

    def set_baudrate(self, baud):
        self.baudrates.append(baud)


def link_for(*events, retries=3):
    wire = Wire([b'noise\x10', b'\x0e', *events])
    link = DiagnosticLink(wire, retries=retries)
    link.handshake(settle=0)  # Existing parser/fault units have no remote configuration delay.
    return link, wire


def test_every_payload_byte_fragmented_at_every_wire_byte():
    payload = bytes(range(256))
    decoder = FrameDecoder()
    result = []
    for value in encode_frame(payload):
        result.extend(decoder.feed(bytes((value,))))
    assert result == [Frame(2, payload)]
    # The checksum itself may be DLE and is not doubled.
    assert FrameDecoder().feed(encode_frame(b'\x10')) == [Frame(2, b'\x10')]


def test_corrupt_frame_and_framing_loss_recover_without_partial_result():
    bad = bytearray(encode_frame(b'abc'))
    bad[2] ^= 1
    assert FrameDecoder().feed(bad + encode_frame(b'correct')) == [
        Corrupt('Payload XOR mismatch'), Frame(2, b'correct')]
    assert FrameDecoder().feed(b'\x10\x02truncated' + encode_frame(b'new')) == [
        Corrupt('Invalid DLE escape or truncated frame'), Frame(2, b'new')]


def test_oversized_frame_has_bounded_storage_and_recovers():
    decoder = FrameDecoder(4)
    events = decoder.feed(b'\x10\x02' + b'A' * 10000 + encode_frame(b'ok'))
    assert events == [Corrupt('Frame exceeds configured bound'), Frame(2, b'ok')]
    assert not decoder.payload


def test_handshake_and_response_before_request_ack():
    link, wire = link_for(encode_frame(b'result') + b'\x10\x06')
    assert wire.writes == [b'\x10\x0a\x10\x0e', b'\x10\x06']
    assert wire.baudrates == [38400]
    assert link.exchange(b'read') == b'result'
    assert wire.writes[-2:] == [encode_frame(b'read'), b'\x10\x06']


@pytest.mark.parametrize('settle', (None, 0, 60))
def test_handshake_changes_host_baud_then_waits_before_ack(monkeypatch, settle):
    import ot756_uart_protocol as protocol
    order=[]
    class ObservedWire(Wire):
        def write(self, data):
            order.append(('write', data));super().write(data)
        def set_baudrate(self, baud):
            order.append(('baud', baud));super().set_baudrate(baud)
    wire=ObservedWire([b'\x10\x1e'])
    link=DiagnosticLink(wire, timeout=0.01)
    def wait(seconds):
        assert not link.ready and wire.writes==[b'\x10\x0a\x10\x1e']
        assert wire.baudrates==[115200]
        order.append(('wait', seconds))
    monkeypatch.setattr(protocol.time, 'sleep', wait)
    link.handshake(selector=0x1E, **({} if settle is None else {'settle':settle}))
    seconds=1.0 if settle is None else settle
    assert order==[('write',b'\x10\x0a\x10\x1e'),('baud',115200),
                   *([('wait',seconds)] if seconds else []),('write',b'\x10\x06')]
    assert link.ready and not link.poisoned


@pytest.mark.parametrize('settle',(-1,3601,float('nan'),float('inf'),True,'1'))
def test_invalid_handshake_settle_rejects_before_wire_activity(settle):
    wire=Wire([]);link=DiagnosticLink(wire)
    with pytest.raises(ValueError,match='settle'):
        link.handshake(settle=settle)
    assert not wire.writes and not wire.baudrates and not link.ready


def test_failed_quiet_interval_never_sends_handshake_ack(monkeypatch):
    import ot756_uart_protocol as protocol
    wire=Wire([b'\x10\x0e']);link=DiagnosticLink(wire)
    def failed_wait(_):raise RuntimeError('Synthetic settle interruption')
    monkeypatch.setattr(protocol.time,'sleep',failed_wait)
    with pytest.raises(RuntimeError,match='settle interruption'):
        link.handshake()
    assert link.poisoned and not link.ready and wire.writes==[b'\x10\x0a\x10\x0e']


def test_explicit_nak_resends_exact_sequence_and_request():
    link, wire = link_for(b'\x10\x15', b'\x10\x06' + encode_frame(b'good'))
    assert link.exchange(b'read') == b'good'
    assert wire.writes[2:4] == [encode_frame(b'read')] * 2
    assert link.statistics['retransmissions'] == 1


def test_bad_checksum_nak_then_correct_reply():
    bad = encode_frame(b'good')[:-1] + b'!'
    link, wire = link_for(b'\x10\x06' + bad, encode_frame(b'good'))
    assert link.exchange(b'read') == b'good'
    assert b'\x10\x15' in wire.writes
    assert link.statistics['corrupt_frames'] == 1


def test_old_response_duplicate_is_acknowledged_and_never_reused():
    first = encode_frame(b'first')
    second = encode_frame(b'second', 0x82)
    link, wire = link_for(b'\x10\x06' + first, first + b'\x10\x06' + second)
    assert link.exchange(b'read1') == b'first'
    assert link.exchange(b'read2') == b'second'
    assert encode_frame(b'read2', 0x82) in wire.writes
    assert link.statistics['duplicate_frames'] == 1


def test_ambiguous_timeout_poisoned_session_has_no_blind_retransmit():
    link, wire = link_for(b'\x10\x06')
    with pytest.raises(TimeoutError):
        link.exchange(b'read')
    assert wire.writes.count(encode_frame(b'read')) == 1
    assert link.poisoned
    with pytest.raises(ProtocolError, match='handshake'):
        link.exchange(b'next')


@pytest.mark.parametrize('events', [
    [b'\x10\x15'] * 4,
    [encode_frame(b'wrong-first', 0x82)],
    [encode_frame(b'result') + b'\x10\x15'],
])
def test_invalid_native_exchange_fails_closed(events):
    link, _ = link_for(*events)
    with pytest.raises(ProtocolError):
        link.exchange(b'read')
    assert link.poisoned


def test_repeated_sequence_with_different_bytes_is_rejected():
    link, _ = link_for(b'\x10\x06' + encode_frame(b'first'),
                       encode_frame(b'changed'))
    assert link.exchange(b'read1') == b'first'
    with pytest.raises(ProtocolError, match='different payload'):
        link.exchange(b'read2')


def test_control_split_and_unknown_selector_validation():
    decoder = FrameDecoder()
    assert decoder.feed(b'\x10') == []
    assert decoder.feed(b'\x06\x10\x15') == [Control(ACK), Control(NAK)]
    link = DiagnosticLink(Wire([]))
    with pytest.raises(ValueError, match='selector'):
        link.handshake(3)


def test_at_echo_cannot_masquerade_as_diagnostic_negotiation():
    wire = Wire([b'\x10\x0a\x10\x0e'])
    link = DiagnosticLink(wire)
    with pytest.raises(ProtocolError, match='echoing AT input'):
        link.handshake()
    assert link.poisoned and not link.ready


def test_unknown_control_during_exchange_fails_closed():
    link, _ = link_for(b'\x10\x0a')
    with pytest.raises(ProtocolError, match='control 0A'):
        link.exchange(b'read')
