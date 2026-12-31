"""Host UDP transport shared by the native WDP adapters."""

from ipaddress import ip_address
import json
from pathlib import Path
import re
import socket

from .audio.dialup import DialupAudio


MAX_DATAGRAM = 65507
WAP_UDP_PORT = 9201
OPEN_ID_GATEWAY_HOST = 'wap.open.id.au'
_DNS_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')


def add_arguments(parser):
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--wap-udp-adapter', metavar='HOST:PORT',
                      help='Override the saved WAP UDP gateway (headless runs connect at startup)')
    mode.add_argument('--wap-udp-replay', type=Path, metavar='JSONL',
                      help='Replay captured WDP ingress by absolute epoch without a socket')
    parser.add_argument('--wap-udp-trace', type=Path, metavar='JSONL',
                        help='New trace file (default: wap-udp.jsonl under the output directory)')
    parser.add_argument('--allow-nonloopback', action='store_true',
                        help='Allow an explicitly selected non-loopback WAP UDP endpoint')
    parser.add_argument('--enable-internet', action='store_true',
                        help='Enable Internet when opening the phone window')


def enabled(args):
    configured = args.wap_udp_adapter is not None or args.wap_udp_replay is not None
    if not configured and (args.wap_udp_trace is not None or args.allow_nonloopback):
        raise ValueError('WAP UDP options require --wap-udp-adapter or --wap-udp-replay')
    return configured


def endpoint(value, allow_nonloopback=False, *,
             nonloopback_error='WAP UDP endpoint outside loopback requires --allow-nonloopback'):
    """Validate a destination without resolving its name."""
    value = value.strip()
    host, separator, port = value.rpartition(':')
    if not separator or (value.startswith('[') and value.endswith(']')):
        host, port = value, str(WAP_UDP_PORT)
    bracketed = host.startswith('[') and host.endswith(']')
    if bracketed:
        host = host[1:-1]
    if not port.isascii() or not port.isdecimal() or '%' in host:
        raise ValueError('WAP UDP endpoint requires an address and numeric port')
    number = int(port)
    if not 1 <= number <= 65535:
        raise ValueError('WAP UDP port must be 1 through 65535')
    try:
        address = ip_address(host)
    except ValueError:
        try:
            name = host.encode('idna').decode('ascii').lower().removesuffix('.')
        except UnicodeError:
            name = ''
        if bracketed or len(name) > 253 or not all(_DNS_LABEL.fullmatch(label) for label in name.split('.')):
            raise ValueError('Use a DNS name or an IPv4 or IPv6 address.') from None
        if not allow_nonloopback:
            raise ValueError(nonloopback_error) from None
        return socket.AF_UNSPEC, (name, number)
    mapped = getattr(address, 'ipv4_mapped', None)
    if not allow_nonloopback and not (mapped or address).is_loopback:
        raise ValueError(nonloopback_error)
    return (socket.AF_INET if address.version == 4 else socket.AF_INET6), (str(address), number)


def resolve_udp_address(address):
    family, destination = address
    if family != socket.AF_UNSPEC:
        return address
    addresses = socket.getaddrinfo(*destination, type=socket.SOCK_DGRAM, proto=socket.IPPROTO_UDP)
    if not addresses:
        raise OSError(f'No UDP address found for {destination[0]}.')
    family, _, _, _, destination = addresses[0]
    return family, destination


def connect_udp(address):
    family, destination = resolve_udp_address(address)
    connection = socket.socket(family, socket.SOCK_DGRAM)
    try:
        connection.setblocking(False)
        connection.connect(destination)
    except BaseException:
        connection.close()
        raise
    return connection


def replay_events(path):
    previous = -1
    with path.open(encoding='utf-8') as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
                epoch, direction = row['epoch'], row['direction']
                if type(epoch) is not int or epoch < max(previous, 0):
                    raise ValueError('epochs must be nonnegative and nondecreasing')
                previous = epoch
                if direction in ('in', 'out'):
                    data = bytes.fromhex(row['data'])
                    if len(data) > MAX_DATAGRAM or row['size'] != len(data):
                        raise ValueError('invalid UDP datagram size')
                    if direction == 'in':
                        yield epoch, data
                elif direction == 'error':
                    if row['operation'] == 'receive':
                        yield epoch, None
                else:
                    raise ValueError('unknown direction')
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(f'{path}:{line_number}: invalid WAP UDP trace: {error}') from error


class DatagramTransport:
    """A connected socket or epoch-driven replay. The caller owns guest delivery."""

    supports_dialup_monitor = False

    def __init__(self, args, output):
        self.address = (endpoint(args.wap_udp_adapter, args.allow_nonloopback)
                        if args.wap_udp_adapter is not None else None)
        self.replay = (list(replay_events(args.wap_udp_replay))
                       if args.wap_udp_replay is not None else None)
        self.path = args.wap_udp_trace or output / 'wap-udp.jsonl'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.trace = self.path.open('x', encoding='utf-8', buffering=1)
        self.socket = None
        self.replay_cursor = 0
        self.counts = dict(sent=0, received=0, pulled=0, indicated=0, errors=0)
        try:
            if self.address is not None:
                self.socket = connect_udp(self.address)
        except BaseException:
            self.trace.close()
            raise

    def start_replay(self, epoch):
        self.replay_cursor = 0
        if self.replay is not None:
            while (self.replay_cursor < len(self.replay)
                   and self.replay[self.replay_cursor][0] <= epoch):
                self.replay_cursor += 1

    def close_host(self):
        if self.socket is not None:
            self.socket.close()
            self.socket = None
        self.trace.close()

    def log_at(self, epoch, direction, data=None, **fields):
        if data is not None:
            fields.update(size=len(data), data=data.hex())
        self.trace.write(json.dumps(dict(epoch=epoch, direction=direction, **fields)) + '\n')

    def poll(self, epoch, accept):
        if self.replay is not None:
            while self.replay_cursor < len(self.replay):
                arrival, data = self.replay[self.replay_cursor]
                if arrival > epoch:
                    break
                self.replay_cursor += 1
                accept(data)
            return
        if self.socket is None:
            return
        for _ in range(64):
            try:
                data = self.socket.recv(65535)
            except BlockingIOError:
                return
            except OSError:
                accept(None)
                return
            accept(data)

    def record_ingress(self, epoch, data):
        if data is None:
            self.log_at(epoch, 'error', operation='receive')
            self.counts['errors'] += 1
        else:
            self.log_at(epoch, 'in', data)
            self.counts['received'] += 1

    def send_at(self, epoch, data):
        try:
            if self.socket is not None and self.socket.send(data) != len(data):
                raise OSError('Incomplete UDP send')
        except OSError as error:
            self.log_at(epoch, 'error', data, operation='send', detail=str(error))
            self.counts['errors'] += 1
            return -1
        self.log_at(epoch, 'out', data)
        self.counts['sent'] += 1
        return 0


class CircuitSwitchedDatagramTransport(DatagramTransport):
    """A datagram bridge whose guest-facing bearer uses dial-up."""

    supports_dialup_monitor = True

    def __init__(self, args, output):
        super().__init__(args, output)
        self.dialup_monitor = None

    def set_dialup_monitor(self, audio):
        self.dialup_disconnected()
        self.dialup_monitor = DialupAudio(audio) if audio is not None else None

    def dialup_connected(self):
        if self.dialup_monitor is not None:
            self.dialup_monitor.connect()

    def dialup_disconnected(self):
        if self.dialup_monitor is not None:
            self.dialup_monitor.stop()

    def dialup_received(self, data):
        if self.dialup_monitor is not None:
            self.dialup_monitor.receive(data)

    def send_at(self, epoch, data):
        result = super().send_at(epoch, data)
        if result == 0 and self.dialup_monitor is not None:
            self.dialup_monitor.transmit(data)
        return result

    def close_host(self):
        self.set_dialup_monitor(None)
        super().close_host()
