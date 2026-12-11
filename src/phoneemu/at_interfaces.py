"""Capability-driven host AT endpoints; guest byte paths remain model-owned.

All methods run on the emulation/UI thread. Network operations are nonblocking,
numeric addresses avoid blocking name resolution, and each channel has one owner.
"""
from __future__ import annotations

from dataclasses import dataclass
import errno
import importlib
import ipaddress
import socket

from .device_definition import get_device_definition
from .at_stdio import ATStdio


@dataclass(frozen=True)
class ATChannel:
    id: str
    label: str
    endpoints: tuple[str, ...]
    adapter: str
    exclusive_group: str | None = None
    activation_label: str | None = None
    protocol: str = 'at'


def channels_for(device_id):
    return tuple(ATChannel(**dict(channel, endpoints=tuple(channel['endpoints'])))
                 for channel in get_device_definition(device_id).at_channels)


def socket_settings(host, port):
    if not isinstance(host, str):
        raise ValueError('AT bind address must be a numeric IPv4 or IPv6 address')
    try:
        address = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError('AT bind address must be a numeric IPv4 or IPv6 address (default 127.0.0.1)') from error
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError('AT socket port must be an integer from 0 to 65535; 0 allocates a free port')
    return str(address), port


def add_at_arguments(parser, *, serial_aliases=False):
    kind = 'serial' if serial_aliases else 'AT'
    parser.add_argument('--at-list-channels', *(['--serial-list-ports'] if serial_aliases else []), action='store_true',
                        help=f"List this device's {kind} channel IDs and endpoints, then exit")
    parser.add_argument('--at-console', *(['--serial-console'] if serial_aliases else []), action='append', default=[], metavar='CHANNEL',
                        help=f'Open a dedicated {kind} terminal for CHANNEL (requires a display)')
    parser.add_argument('--at-stdio', *(['--serial-stdio'] if serial_aliases else []), action='append', default=[], metavar='CHANNEL',
                        help='Use terminal stdin/stdout for CHANNEL (one owner; diagnostics go to stderr)')
    parser.add_argument('--at-socket', *(['--serial-socket'] if serial_aliases else []), action='append', default=[], metavar='CHANNEL[=HOST:PORT]',
                        help='Expose CHANNEL as raw TCP; omitted settings use shared host preferences (loopback/port 0 by default)')


def list_channels(device_id):
    channels = channels_for(device_id)
    protocols = {c.protocol for c in channels}
    kind = ('serial and AT ports' if len(protocols)>1 else
            'serial ports' if protocols=={'raw'} else 'AT channels')
    lines = [f'{get_device_definition(device_id).display_name} {kind}:']
    for channel in channels:
        lines.append(f'  {channel.id}: {channel.label} ({", ".join(channel.endpoints)}; one endpoint owner)')
        if channel.activation_label:
            lines.append(f'    {channel.activation_label}')
    if not channels:
        lines.append('  No implemented AT channels.')
    return '\n'.join(lines)


def validate_requests(channels, requests, *, headless=False):
    known = {channel.id: channel for channel in channels}
    seen, groups, stdin_owner = set(), set(), False
    for channel_id, endpoint, host, port in requests:
        channel = known.get(channel_id)
        if channel is None:
            raise ValueError(f'Unknown AT channel {channel_id!r}; valid IDs: {", ".join(known) or "none"}. Use --at-list-channels.')
        if endpoint not in channel.endpoints:
            raise ValueError(f'{channel_id} does not support {endpoint}; supported endpoints: {", ".join(channel.endpoints)}')
        if channel_id in seen:
            raise ValueError(f'Duplicate or conflicting endpoint requests for AT channel {channel_id}; choose one endpoint')
        if channel.exclusive_group and channel.exclusive_group in groups:
            raise ValueError(f'AT channel {channel_id} shares exclusive hardware group {channel.exclusive_group}')
        if endpoint == 'console' and headless:
            raise ValueError('AT Console requires a graphical display; use --at-socket for headless access')
        if endpoint == 'socket':
            socket_settings('127.0.0.1' if host is None else host, 0 if port is None else port)
        if endpoint == 'stdio':
            if stdin_owner:
                raise ValueError('Only one AT Command line channel can own stdin')
            if host is not None or port is not None:
                raise ValueError('AT Command line does not take a socket address')
            stdin_owner = True
        seen.add(channel_id)
        if channel.exclusive_group:
            groups.add(channel.exclusive_group)
    return requests


def at_requests(args, device_id, *, headless=False):
    requests = [(name, 'console', None, None) for name in getattr(args, 'at_console', ())]
    requests.extend((name, 'stdio', None, None) for name in getattr(args, 'at_stdio', ()))
    for value in getattr(args, 'at_socket', ()):
        if '=' not in value:
            requests.append((value, 'socket', None, None))
            continue
        name, encoded = value.split('=', 1)
        host = None
        if encoded.startswith('['):
            closing = encoded.find(']:')
            if closing < 0:
                raise ValueError('IPv6 AT addresses use CHANNEL=[ADDRESS]:PORT')
            host, number = encoded[1:closing], encoded[closing + 2:]
        elif ':' in encoded:
            host, number = encoded.rsplit(':', 1)
            host = host or None
        else:
            number = encoded
        try:
            port = int(number)
        except ValueError as error:
            raise ValueError('AT socket port must be an integer from 0 to 65535') from error
        validated_host, port = socket_settings('127.0.0.1' if host is None else host, port)
        if host is not None:
            host = validated_host
        requests.append((name, 'socket', host, port))
    if getattr(args, 'at_script', None) and any(row[0] == 'native' for row in requests):
        raise ValueError('--at-script owns the native AT channel; run scripts and live endpoints separately')
    return validate_requests(channels_for(device_id), requests, headless=headless)


class ATSocket:
    """A single-client, bounded TCP byte endpoint with no guest interpretation."""
    def __init__(self, port, *, host='127.0.0.1', max_buffer=65536, io_quantum=16384):
        host, port = socket_settings(host, port)
        if type(max_buffer) is not int or not 1 <= max_buffer <= 1048576:
            raise ValueError('AT TCP buffer must be from 1 to 1048576 bytes')
        if type(io_quantum) is not int or not 1 <= io_quantum <= max_buffer:
            raise ValueError('AT TCP quantum must fit its buffer')
        self.max_buffer, self.io_quantum = max_buffer, io_quantum
        self._client = self._listener = None
        self._rx, self._tx = bytearray(), bytearray()
        self.connections = self.rejected_connections = self.disconnects = 0
        self.host_rx_bytes = self.uart_rx_bytes = self.uart_tx_bytes = self.host_tx_bytes = 0
        self.discarded_rx_bytes = self.discarded_tx_bytes = 0
        self.last_error = None
        listener = socket.socket(socket.AF_INET6 if ':' in host else socket.AF_INET, socket.SOCK_STREAM)
        try:
            # Windows SO_REUSEADDR can hide a conflict by sharing a listener.
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            listener.bind((host, port))
            listener.listen(1)
            listener.setblocking(False)
        except OSError as error:
            listener.close()
            if error.errno == errno.EADDRINUSE or getattr(error, 'winerror', None) == 10048:
                raise OSError('AT port is in use. Choose another in Socket settings.') from error
            raise
        except BaseException:
            listener.close()
            raise
        self._listener = listener
        self.address = listener.getsockname()[:2]

    @property
    def connected(self):
        return self._client is not None

    @property
    def closed(self):
        return self._listener is None

    def _accept(self):
        try:
            client, _ = self._listener.accept()
        except BlockingIOError:
            return
        if self._client is not None:
            self.rejected_connections += 1
            client.close()
            return
        try:
            client.setblocking(False)
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except BaseException:
            client.close()
            raise
        self._client = client
        self.connections += 1
        self.last_error = None

    def _send(self):
        if not self._tx or self._client is None:
            return
        try:
            sent = self._client.send(self._tx[:self.io_quantum])
        except BlockingIOError:
            return
        except OSError as error:
            self.close_client(error)
            return
        if not sent:
            self.close_client()
            return
        del self._tx[:sent]
        self.host_tx_bytes += sent

    def _deliver(self, port):
        if self._rx:
            data = bytes(self._rx[:self.io_quantum])
            accepted = port.receive(data)
            if type(accepted) is not int or not 0 <= accepted <= len(data):
                raise ValueError('AT adapter receive returned an invalid accepted byte count')
            del self._rx[:accepted]
            self.uart_rx_bytes += accepted

    def poll(self, port):
        if self.closed:
            return
        self._accept()
        self._send()
        if self._client is not None:
            # Inspect a disconnect before handing staged commands to the guest.
            capacity = min(self.io_quantum, self.max_buffer - len(self._rx))
            try:
                # A full host queue must still observe EOF. Peek one byte
                # without accepting input beyond the bounded staging budget.
                data = (self._client.recv(capacity) if capacity else
                        self._client.recv(1, socket.MSG_PEEK))
            except BlockingIOError:
                data = None
            except OSError as error:
                self.close_client(error)
                data = None
            if data == b'':
                self.close_client()
            elif data and capacity:
                self._rx.extend(data)
                self.host_rx_bytes += len(data)
            if self._client is not None:
                self._deliver(port)
        # Preserve unsolicited output before connection in a bounded host queue.
        capacity = min(self.io_quantum, self.max_buffer - len(self._tx))
        if capacity:
            data = port.drain_tx(capacity)
            if not isinstance(data, bytes) or len(data) > capacity:
                raise ValueError('AT adapter transmit drain exceeded the byte budget')
            self._tx.extend(data)
            self.uart_tx_bytes += len(data)
        elif self._client is not None:
            self.close_client('Slow AT client exceeded the bounded output buffer')
        else:
            raise ValueError('AT output exceeded the bounded buffer without a client; endpoint disabled')
        self._send()

    def close_client(self, error=None):
        if error is not None:
            self.last_error = str(error)
        if self._client is not None:
            self._client.close()
            self._client = None
            self.disconnects += 1
        self.discarded_rx_bytes += len(self._rx)
        self.discarded_tx_bytes += len(self._tx)
        self._rx.clear()
        self._tx.clear()

    def close(self):
        self.close_client()
        if self._listener is not None:
            self._listener.close()
            self._listener = None

    def snapshot(self):
        return dict(address=self.address, listening=not self.closed, connected=self.connected,
                    max_buffer=self.max_buffer, io_quantum=self.io_quantum,
                    connections=self.connections, rejected_connections=self.rejected_connections,
                    disconnects=self.disconnects, rx_buffered=len(self._rx), tx_buffered=len(self._tx),
                    host_rx_bytes=self.host_rx_bytes, uart_rx_bytes=self.uart_rx_bytes,
                    uart_tx_bytes=self.uart_tx_bytes, host_tx_bytes=self.host_tx_bytes,
                    discarded_rx_bytes=self.discarded_rx_bytes, discarded_tx_bytes=self.discarded_tx_bytes,
                    last_error=self.last_error)


class ATInterfaceManager:
    def __init__(self, machine, host_settings=None, *, channels=None, adapters=None):
        self.machine = machine
        self.channels = channels_for(machine.model_id) if channels is None else tuple(channels)
        self.host_settings = host_settings if host_settings is not None else {}
        default = socket_settings(self.host_settings.get('at_socket_host', '127.0.0.1'),
                                  self.host_settings.get('at_socket_port', 0))
        self._settings = {channel.id: default for channel in self.channels}
        self._endpoints, self._errors = {}, {}
        self._console_factory = None
        self._adapters = adapters if adapters is not None else self._make_adapters(machine)
        machine.at_interfaces = self

    def _make_adapters(self, machine):
        result = {}
        for channel in self.channels:
            module, symbol = channel.adapter.split(':')
            result[channel.id] = getattr(importlib.import_module(module), symbol)(machine)
        return result

    def _channel(self, channel_id):
        channel = next((channel for channel in self.channels if channel.id == channel_id), None)
        if channel is None:
            raise ValueError(f'Unknown AT channel {channel_id!r}; use --at-list-channels')
        return channel

    def availability(self, channel_id):
        channel = self._channel(channel_id)
        reason = self._adapters[channel_id].unavailable_reason()
        if reason:
            return reason
        if channel.exclusive_group:
            for other in self.channels:
                if other.id != channel_id and other.exclusive_group == channel.exclusive_group and other.id in self._endpoints:
                    return f'Shares hardware with active channel {other.label}; turn it Off first'
        return None

    def preparation_action(self, channel_id):
        self._channel(channel_id)
        prepare = getattr(self._adapters[channel_id], 'preparation_action', None)
        return prepare() if prepare else None

    def preparation_label(self, channel_id):
        channel = self._channel(channel_id)
        label = getattr(self._adapters[channel_id], 'preparation_label', None)
        return (label() if label else None) or channel.activation_label

    def preparation_hint(self, channel_id):
        self._channel(channel_id)
        hint = getattr(self._adapters[channel_id], 'preparation_hint', None)
        return hint() if hint else None

    def preparation_checked(self, channel_id):
        self._channel(channel_id)
        checked = getattr(self._adapters[channel_id], 'preparation_checked', None)
        value = checked() if checked else None
        if value is not None and type(value) is not bool:
            raise ValueError('Interface checkbox state must be boolean or absent')
        return value

    def perform_preparation(self, channel_id):
        self._channel(channel_id)
        action = getattr(self._adapters[channel_id], 'perform_preparation', None)
        if action is None:
            return False
        action()
        return True

    def after_run(self, result):
        for adapter in self._adapters.values():
            advance = getattr(adapter, 'after_run', None)
            if advance is not None:
                result = advance(result)
        return result

    def state(self, channel_id):
        self._channel(channel_id)
        value = self._endpoints.get(channel_id)
        kind, endpoint = value if value else ('off', None)
        return dict(endpoint=kind, address=getattr(endpoint, 'address', None),
                    connected=bool(endpoint and endpoint.connected),
                    last_error=(getattr(endpoint, 'last_error', None) or self._errors.get(channel_id)))

    def socket_settings(self, channel_id):
        self._channel(channel_id)
        return self._settings[channel_id]

    def set_socket_settings(self, channel_id, host, port):
        self._channel(channel_id)
        value = socket_settings(host, port)
        self._settings[channel_id] = value
        # Follow existing live preference conventions: no implicit file writes.
        self.host_settings.update(at_socket_host=value[0], at_socket_port=value[1])

    def set_console_factory(self, factory):
        self._console_factory = factory

    @property
    def console_focused(self):
        return any(kind == 'console' and getattr(endpoint, 'focused', False)
                   for kind, endpoint in self._endpoints.values())

    def _check_open(self, channel_id, kind):
        channel = self._channel(channel_id)
        if kind not in channel.endpoints:
            raise ValueError(f'{channel.label} does not support {kind}')
        if channel_id in self._endpoints:
            raise ValueError(f'{channel.label} already has an endpoint; select Off before changing ownership')
        reason = self.availability(channel_id)
        if reason:
            raise ValueError(reason)
        return channel

    def _reset_buffers(self, channel_id):
        reset = getattr(self._adapters[channel_id], 'reset_host_buffers', None)
        if reset:
            reset()

    def enable_console(self, channel_id):
        value = self._endpoints.get(channel_id)
        if value and value[0] == 'console':
            value[1].focus()
            self._errors.pop(channel_id, None)
            return
        try:
            channel = self._check_open(channel_id, 'console')
            if self._console_factory is None:
                raise ValueError('AT Console requires an available graphical display; use --at-socket headlessly')
            self._reset_buffers(channel_id)
            endpoint = self._console_factory(channel, lambda: self.disable(channel_id))
            self._endpoints[channel_id] = ('console', endpoint)
            self._errors.pop(channel_id, None)
        except (ValueError, OSError) as error:
            self._errors[channel_id] = str(error)
            raise

    def enable_socket(self, channel_id, host=None, port=None):
        try:
            self._check_open(channel_id, 'socket')
            default_host, default_port = self.socket_settings(channel_id)
            host, port = socket_settings(default_host if host is None else host,
                                         default_port if port is None else port)
            self._reset_buffers(channel_id)
            endpoint = ATSocket(port, host=host)
            self._endpoints[channel_id] = ('socket', endpoint)
            self._settings[channel_id] = (host, port)
            self._errors.pop(channel_id, None)
            return endpoint.address
        except (ValueError, OSError) as error:
            self._errors[channel_id] = str(error)
            raise

    def enable_stdio(self, channel_id):
        endpoint = None
        try:
            self._check_open(channel_id, 'stdio')
            reason = ATStdio.owner_reason()
            if reason:
                raise ValueError(reason)
            endpoint = ATStdio()
            self._reset_buffers(channel_id)
            self._endpoints[channel_id] = ('stdio', endpoint)
            self._errors.pop(channel_id, None)
        except (ValueError, OSError) as error:
            if endpoint is not None:
                try:
                    endpoint.close()
                except (ValueError, OSError) as cleanup_error:
                    self._errors[channel_id] = f'{error}; endpoint cleanup failed: {cleanup_error}'
                    raise error from cleanup_error
            self._errors[channel_id] = str(error)
            raise

    def disable(self, channel_id):
        self._channel(channel_id)
        value = self._endpoints.pop(channel_id, None)
        failure = None
        try:
            if value:
                value[1].close()
        except (ValueError, OSError) as error:
            failure = error
        try:
            self._reset_buffers(channel_id)
        except (ValueError, OSError) as error:
            failure = failure or error
        if failure is not None:
            self._errors[channel_id] = str(failure)
            raise failure

    def start_requests(self, requests):
        validate_requests(self.channels, requests)
        started = []
        try:
            for channel_id, kind, host, port in requests:
                if kind == 'console':
                    self.enable_console(channel_id)
                elif kind == 'stdio':
                    self.enable_stdio(channel_id)
                else:
                    self.enable_socket(channel_id, host, port)
                started.append(channel_id)
        except (ValueError, OSError):
            for channel_id in started:
                try:
                    self.disable(channel_id)
                except (ValueError, OSError) as cleanup_error:
                    self._errors[channel_id] = str(cleanup_error)
            raise

    def poll(self):
        for channel_id, (kind, endpoint) in list(self._endpoints.items()):
            try:
                if self.availability(channel_id):
                    raise ValueError(self.availability(channel_id))
                previous_disconnects = getattr(endpoint, 'disconnects', 0)
                endpoint.poll(self._adapters[channel_id])
                if getattr(endpoint, 'disconnects', 0) != previous_disconnects:
                    self._reset_buffers(channel_id)
                if getattr(endpoint, 'closed', False):
                    self.disable(channel_id)
            except (ValueError, OSError) as error:
                message = str(error)
                try:
                    self.disable(channel_id)
                except (ValueError, OSError) as cleanup_error:
                    message += f'; endpoint cleanup failed: {cleanup_error}'
                self._errors[channel_id] = message

    def handle_event(self, event):
        for _, endpoint in list(self._endpoints.values()):
            handler = getattr(endpoint, 'handle_event', None)
            if handler and handler(event):
                return True
        return False

    def close(self):
        failure = None
        for channel_id in list(self._endpoints):
            try:
                self.disable(channel_id)
            except (ValueError, OSError) as error:
                self._errors[channel_id] = str(error)
                failure = failure or error
        for adapter in self._adapters.values():
            close = getattr(adapter, 'close_service', None)
            if close is not None:
                try:
                    close()
                except (ValueError, OSError) as error:
                    failure = failure or error
        if failure is not None:
            raise failure

    def rebind(self, machine):
        if machine.model_id != self.machine.model_id:
            raise ValueError('AT manager cannot rebind to a different device; create a new manager')
        adapters = self._make_adapters(machine)
        try:
            self.close()
        except (ValueError, OSError):
            # Guest replacement has already been validated. Endpoint state is
            # Off after all cleanup attempts; expose failures as host notices
            # instead of abandoning a committed firmware reset or state load.
            pass
        self.machine.at_interfaces = None
        self.machine = machine
        self._adapters = adapters
        machine.at_interfaces = self
        for channel in self.channels:
            self._reset_buffers(channel.id)

    def snapshot(self):
        return {channel.id: self.state(channel.id) for channel in self.channels}
