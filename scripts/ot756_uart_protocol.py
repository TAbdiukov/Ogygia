"""Original OT756 diagnostic UART framing, independent of emulator internals.

Evidence anchors: native B3D932/B3D9B4 (TX), B3DED8 (RX), B3DE7E
(negotiation). Addresses describe the investigated image, not client inputs.
The transport supplies read(size, timeout), write(data), and optionally
set_baudrate(baud). Timeout means an empty read; a closed connection must raise.
"""
from collections import deque
from dataclasses import dataclass
from functools import reduce
import math
from operator import xor
import time


DLE = 0x10
ACK = 0x06
NAK = 0x15
SEQUENCES = (0x02, 0x82)
BAUD_SELECTORS = {0x0C: 9600, 0x0D: 19200, 0x0E: 38400,
                  0x1F: 57600, 0x1E: 115200}


class ProtocolError(RuntimeError):
    """The native link cannot provide an unambiguous checked response."""


def payload_xor(payload):
    return reduce(xor, payload, 0)


def encode_frame(payload, sequence=0x02):
    """Checksum covers unescaped payload only; its byte is sent unescaped."""
    if sequence not in SEQUENCES or not isinstance(payload, bytes):
        raise ValueError('Expected bytes and a native 02/82 sequence')
    return (bytes((DLE, sequence)) + payload.replace(b'\x10', b'\x10\x10')
            + bytes((DLE, 3, payload_xor(payload))))


@dataclass(frozen=True)
class Frame:
    sequence: int
    payload: bytes


@dataclass(frozen=True)
class Control:
    value: int


@dataclass(frozen=True)
class Corrupt:
    reason: str


class FrameDecoder:
    """Incremental bounded decoder; framing loss never yields partial data."""

    def __init__(self, maximum=4096):
        if not 1 <= maximum <= 65536:
            raise ValueError('Invalid maximum frame size')
        self.maximum = maximum
        self.state = 'idle'
        self.sequence = None
        self.payload = bytearray()

    def feed(self, data):
        events = []
        for value in data:
            if self.state == 'idle':
                if value == DLE:
                    self.state = 'control'
            elif self.state == 'control':
                if value in SEQUENCES:
                    self.sequence = value
                    self.payload.clear()
                    self.state = 'data'
                else:
                    events.append(Control(value))
                    self.state = 'control' if value == DLE else 'idle'
            elif self.state == 'data':
                if value == DLE:
                    self.state = 'escape'
                else:
                    self.payload.append(value)
            elif self.state == 'escape':
                if value == DLE:
                    self.payload.append(value)
                    self.state = 'data'
                elif value == 3:
                    self.state = 'checksum'
                else:
                    events.append(Corrupt('Invalid DLE escape or truncated frame'))
                    self.payload.clear()
                    if value in SEQUENCES:
                        self.sequence = value
                        self.state = 'data'
                    else:
                        self.state = 'idle'
            elif self.state == 'checksum':
                if value == payload_xor(self.payload):
                    events.append(Frame(self.sequence, bytes(self.payload)))
                else:
                    events.append(Corrupt('Payload XOR mismatch'))
                self.payload.clear()
                self.state = 'idle'
            if len(self.payload) > self.maximum:
                events.append(Corrupt('Frame exceeds configured bound'))
                self.payload.clear()
                self.state = 'idle'
        return events


class DiagnosticLink:
    """Stop-and-wait native diagnostic link with alternating sequence bits.

    A timeout after sending a request leaves its outcome unknown and poisons
    the session. Start a new native diagnostic session before trying again.
    Only an explicit native NAK causes retransmission of the identical request.
    """

    def __init__(self, transport, timeout=30.0, retries=3, maximum=4096):
        if timeout <= 0 or retries < 0:
            raise ValueError('Expected positive timeout and nonnegative retries')
        self.transport = transport
        self.timeout = float(timeout)
        self.retries = retries
        self.maximum = maximum
        self.decoder = FrameDecoder(maximum)
        self.events = deque()
        self.tx_sequence = SEQUENCES[0]
        self.rx_sequence = None
        self.rx_payload = None
        self.ready = False
        self.poisoned = False
        self.statistics = dict(requests=0, retransmissions=0,
                               corrupt_frames=0, duplicate_frames=0)

    def _control(self, value):
        self.transport.write(bytes((DLE, value)))

    def _event(self, deadline):
        while not self.events:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProtocolError('Diagnostic UART timed out; request outcome is unknown')
            data = self.transport.read(4096, remaining)
            if data:
                self.events.extend(self.decoder.feed(data))
        return self.events.popleft()

    def handshake(self, selector=0x0E, settle=1.0):
        """Negotiate checksummed mode; initial native diagnostic baud is 38400.

        Native firmware maps unknown selectors to 0D/19200. Restrict the client
        to the five evidenced selectors instead of guessing a rate.
        After its selector reply the phone still drains TX and reconfigures
        its UART. Wait settle seconds after the host baud change before ACK.
        This separate quiet interval does not consume the negotiation timeout.
        """
        if selector not in BAUD_SELECTORS:
            raise ValueError('Unsupported native baud selector')
        if (type(settle) not in (int, float) or not 0 <= settle <= 3600
                or not math.isfinite(settle)):
            raise ValueError('Handshake settle must be finite seconds from 0 through 3600')
        if self.poisoned or self.ready:
            raise ProtocolError('Handshake requires a fresh native diagnostic session')
        try:
            self.transport.write(bytes((DLE, 0x0A, DLE, selector)))
            deadline = time.monotonic() + self.timeout
            while True:
                event = self._event(deadline)
                if isinstance(event, Control) and event.value == selector:
                    break
                if isinstance(event, Control):
                    raise ProtocolError(
                        f'Unexpected negotiation control {event.value:02X}; '
                        'the selected port may be echoing AT input')
                if isinstance(event, Corrupt):
                    raise ProtocolError('Corrupt data during diagnostic handshake')
                # A binary data frame here means this is already an active link.
                if isinstance(event, Frame):
                    raise ProtocolError('Unexpected data during diagnostic handshake')
            switch = getattr(self.transport, 'set_baudrate', None)
            if switch is not None:
                switch(BAUD_SELECTORS[selector])
            if settle:
                time.sleep(settle)
            self._control(ACK)
            self.ready = True
        except Exception:
            self.poisoned = True
            raise

    def exchange(self, payload):
        if not self.ready or self.poisoned:
            raise ProtocolError('A fresh successful diagnostic handshake is required')
        if not isinstance(payload, bytes) or not 1 <= len(payload) <= self.maximum:
            raise ValueError('Request must be bounded nonempty bytes')
        frame = encode_frame(payload, self.tx_sequence)
        acknowledged = False
        response = None
        retries = 0
        try:
            self.transport.write(frame)
            self.statistics['requests'] += 1
            deadline = time.monotonic() + self.timeout
            while not acknowledged or response is None:
                event = self._event(deadline)
                if isinstance(event, Corrupt):
                    self.statistics['corrupt_frames'] += 1
                    retries += 1
                    if retries > self.retries:
                        raise ProtocolError('Too many corrupt diagnostic frames')
                    self._control(NAK)
                elif isinstance(event, Control):
                    if event.value == ACK:
                        acknowledged = True
                    elif event.value == NAK:
                        if acknowledged or response is not None:
                            raise ProtocolError('NAK after request acceptance is ambiguous')
                        retries += 1
                        if retries > self.retries:
                            raise ProtocolError('Native diagnostic request repeatedly rejected')
                        self.transport.write(frame)
                        self.statistics['retransmissions'] += 1
                    elif event.value == 0x0F:
                        raise ProtocolError('Native diagnostic session closed')
                    else:
                        raise ProtocolError(
                            f'Unexpected native diagnostic control {event.value:02X}')
                elif isinstance(event, Frame):
                    if event.sequence == self.rx_sequence:
                        if event.payload != self.rx_payload:
                            raise ProtocolError('Repeated sequence carries different payload')
                        self._control(ACK)
                        self.statistics['duplicate_frames'] += 1
                        continue
                    expected = 0x02 if self.rx_sequence is None else self.rx_sequence ^ 0x80
                    if event.sequence != expected or response is not None:
                        raise ProtocolError('Unexpected diagnostic response sequence')
                    self.rx_sequence, self.rx_payload = event.sequence, event.payload
                    response = event.payload
                    self._control(ACK)
            self.tx_sequence ^= 0x80
            return response
        except Exception:
            self.poisoned = True
            raise
