"""OT-715 Internet menu lifecycle and WSP 1.0 gateway probe."""

from argparse import Namespace
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
from uuid import uuid4

from phoneemu.artifacts import user_data_root
from phoneemu.wap_udp import connect_udp, endpoint

from .wap_udp import WapUdp


DEFAULT_GATEWAY = '127.0.0.1:9201'


def gateway_preference_path():
    return user_data_root() / 'alcatel-ot715' / 'wap-gateway.json'


def load_gateway(path):
    try:
        settings = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return DEFAULT_GATEWAY, False
    if (not isinstance(settings, dict) or not isinstance(settings.get('gateway'), str)
            or type(settings.get('allow_nonloopback')) is not bool):
        raise ValueError('Invalid WAP gateway preferences')
    gateway, allow_nonloopback = settings['gateway'], settings['allow_nonloopback']
    endpoint(gateway, allow_nonloopback)
    return gateway, allow_nonloopback


def save_gateway(path, gateway, allow_nonloopback):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                prefix=path.name + '.', suffix='.tmp', delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(dict(gateway=gateway, allow_nonloopback=allow_nonloopback), stream)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def gateway_address(host, port, allow_nonloopback):
    return endpoint(f'{host.strip()}:{port}', allow_nonloopback,
                    nonloopback_error='Select Allow non-loopback gateway.')


def _uintvar(payload, offset):
    value = 0
    for end, octet in enumerate(payload[offset:offset + 5], offset + 1):
        value = (value << 7) | (octet & 0x7f)
        if value > 0xffffffff:
            break
        if not octet & 0x80:
            return value, end
    raise ValueError('Gateway returned an invalid WSP ConnectReply.')


class GatewayProbe:
    """Probe using a separate WSP 1.0 session and no page request."""

    def __init__(self, address):
        self.socket = connect_udp(address)
        try:
            self.socket.send(bytes.fromhex('0e00012201100000'))
        except OSError:
            self.close()
            raise
        self.deadline = monotonic() + 3

    def poll(self):
        if monotonic() >= self.deadline:
            raise TimeoutError('No WSP ConnectReply within the probe timeout.')
        for _ in range(8):
            try:
                reply = self.socket.recv(65535)
            except BlockingIOError:
                return None
            if len(reply) < 3 or reply[1:3] != b'\x80\x01':
                raise ValueError('Gateway returned an unexpected UDP reply.')
            if reply[0] in (0x18, 0x19) and len(reply) == 3:
                continue
            if reply[0] & ~0x05 != 0x12 or reply[3:4] != b'\x02':
                raise ValueError('Gateway did not return a complete WSP ConnectReply.')
            session, session_end = _uintvar(reply, 4)
            capabilities, offset = _uintvar(reply, session_end)
            headers, offset = _uintvar(reply, offset)
            if not session or offset + capabilities + headers != len(reply):
                raise ValueError('Gateway returned an invalid WSP ConnectReply.')
            try:
                self.socket.send(b'\x18\x00\x01')
                self.socket.send(b'\x0e\x00\x02\x00\x05' + reply[4:session_end])
            except OSError:
                return 'Got WAP ConnectReply. Session cleanup send failed.'
            return 'Gateway replied to WAP Connect.'
        return None

    def close(self):
        self.socket.close()


class WindowInternet:
    def __init__(self, machine, ui, output, preferences, *, gateway=None, allow_nonloopback=False):
        self.machine = machine
        self.ui = ui
        self.output = output
        self.preferences = preferences
        self.transport = None
        self.enabled = False
        if gateway is None:
            try:
                gateway, allow_nonloopback = load_gateway(preferences)
            except (OSError, ValueError) as error:
                gateway, allow_nonloopback = DEFAULT_GATEWAY, False
                ui.set_notice(f'Could not load saved WAP gateway. Using {gateway}. {error}')
        self.gateway = gateway
        self.allow_nonloopback = allow_nonloopback
        _, (host, port) = endpoint(gateway, allow_nonloopback)
        ui.configure_internet_gateway(host, port, allow_nonloopback, apply=self.apply_gateway,
                                      probe=self.probe_gateway)

    @staticmethod
    def probe_gateway(host, port, allow_nonloopback):
        return GatewayProbe(gateway_address(host, port, allow_nonloopback))

    def apply_gateway(self, host, port, allow_nonloopback):
        address = gateway_address(host, port, allow_nonloopback)
        host, port = address[1]
        gateway = f'[{host}]:{port}' if ':' in host else f'{host}:{port}'
        transport = self.transport
        changed = self.enabled and transport is not None and address != transport.address
        replacement = connect_udp(address) if changed else None
        try:
            save_gateway(self.preferences, gateway, allow_nonloopback)
        except BaseException:
            if replacement is not None:
                replacement.close()
            raise
        self.gateway, self.allow_nonloopback = gateway, allow_nonloopback
        if transport is not None:
            transport.address = address
            if replacement is not None:
                transport.replace_live_socket(replacement)
        self.ui.set_notice(f'WAP gateway switched to {gateway}. Reopen the page to connect.'
                           if changed else f'WAP gateway saved as {gateway}.')
        return host, port, allow_nonloopback

    def enable(self):
        if self.transport is None:
            args = Namespace(wap_udp_adapter=self.gateway, allow_nonloopback=self.allow_nonloopback,
                             wap_udp_replay=None,
                             wap_udp_trace=self.output / f'wap-udp-{uuid4().hex}.jsonl')
            transport = WapUdp(args, self.output)
            try:
                transport.attach(self.machine)
            except BaseException:
                transport.close()
                raise
            self.transport = transport
        else:
            self.transport.replace_live_socket(connect_udp(self.transport.address))
        self.enabled = True
        self.ui.set_internet_enabled(True)

    def toggle(self):
        if self.enabled:
            self.transport.replace_live_socket(None)
            self.enabled = False
            self.ui.set_internet_enabled(False)
            self.ui.set_notice('Internet disabled.')
        else:
            self.enable()
            self.ui.set_notice(f'Internet enabled through the WAP gateway at {self.gateway}.')

    def rebind(self, machine):
        was_enabled = self.enabled
        self.close()
        self.machine = machine
        if was_enabled:
            try:
                self.enable()
            except (OSError, ValueError) as error:
                self.ui.set_notice(f'Could not reconnect Internet: {error}')

    def close(self):
        if self.transport is not None:
            self.transport.close()
            self.transport = None
        self.enabled = False
        self.ui.set_internet_enabled(False)
