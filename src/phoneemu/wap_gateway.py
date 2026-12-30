"""Per-model WAP gateway preferences shared by the dashboard and phone windows."""

import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import socket
from tempfile import NamedTemporaryFile
from threading import Event, Thread
from time import monotonic

from .artifacts import user_data_root
from .open_id_wap import verify_invitation
from .wap_udp import OPEN_ID_GATEWAY_HOST, WAP_UDP_PORT, endpoint, resolve_udp_address


DEFAULT_GATEWAY = f'127.0.0.1:{WAP_UDP_PORT}'
OPEN_ID_GATEWAY = f'{OPEN_ID_GATEWAY_HOST}:{WAP_UDP_PORT}'
GATEWAY_INPUT_LIMIT = 260
GATEWAY_ENTRY_HINT = 'Choose a preset or type a custom address.'
OPEN_ID_GATEWAY_LABEL = 'wap.open.id.au (invite-only)'
OPEN_ID_GATEWAY_DESCRIPTION = "Tim Abdiukov's gateway"
REMOTE_GATEWAY_LABEL = 'Allow remote gateways'
REMOTE_GATEWAY_HINT = 'Off restricts WAP to loopback IPs on this PC.'
REMOTE_GATEWAY_ERROR = f'Turn on {REMOTE_GATEWAY_LABEL} for this address.'


def gateway_preference_path(device_id):
    return user_data_root() / device_id / 'wap-gateway.json'


def format_gateway(host, port):
    host = host.strip()
    return f'[{host}]:{port}' if ':' in host and not host.startswith('[') else f'{host}:{port}'


def window_gateway_address(host, port, allow_nonloopback):
    return endpoint(format_gateway(host, port), allow_nonloopback,
                    nonloopback_error=REMOTE_GATEWAY_ERROR)


def probe_window_gateway(host, port, allow_nonloopback, regular_probe):
    address = window_gateway_address(host, port, allow_nonloopback)
    if address[1] == (OPEN_ID_GATEWAY_HOST, WAP_UDP_PORT):
        return probe_open_id_gateway(address, regular_probe)
    if address[0] == socket.AF_UNSPEC:
        return _ResolvingProbe(address, regular_probe)
    return regular_probe(address)


def probe_open_id_gateway(address, regular_probe):
    """Check the source-IP allowlist before using the phone's regular WSP probe."""
    return _ResolvingProbe(address, regular_probe, authorize=verify_invitation)


class _ResolvingProbe:
    """Resolve DNS off the UI thread. Only polling opens the regular probe socket."""

    def __init__(self, address, regular_probe, *, authorize=None):
        self.regular_probe = regular_probe
        self.authorize = authorize
        self.host = address[1][0]
        self.result = SimpleQueue()
        self.cancelled = Event()
        self.deadline = monotonic() + (6 if authorize is not None else 3)
        self.probe = None
        Thread(target=self.resolve, args=(address,), daemon=True).start()

    def resolve(self, address):
        try:
            resolved = resolve_udp_address(address)
            if self.authorize is not None and not self.cancelled.is_set():
                self.authorize(resolved)
            self.result.put((resolved, None))
        except (OSError, ValueError) as error:
            self.result.put((None, error))

    def poll(self):
        if self.probe is None:
            try:
                address, error = self.result.get_nowait()
            except Empty:
                if monotonic() >= self.deadline:
                    if self.authorize is not None:
                        raise TimeoutError(f'Could not verify the invitation for {self.host} within the probe timeout.')
                    raise TimeoutError(f'Could not resolve {self.host} within the probe timeout.')
                return None
            if error is not None:
                raise error
            self.probe = self.regular_probe(address)
        status = self.probe.poll()
        if status is not None and self.authorize is not None:
            return f'Invitation confirmed. {status}'
        return status

    def close(self):
        self.cancelled.set()
        if self.probe is not None:
            self.probe.close()


def load_gateway_preferences(path):
    try:
        settings = json.loads(path.read_text(encoding='utf8'))
    except FileNotFoundError:
        return DEFAULT_GATEWAY, False
    if (not isinstance(settings, dict) or not isinstance(settings.get('gateway'), str)
            or type(settings.get('allow_nonloopback')) is not bool):
        raise ValueError('Invalid WAP gateway preferences')
    gateway, allow_nonloopback = settings['gateway'], settings['allow_nonloopback']
    endpoint(gateway, allow_nonloopback)
    return gateway, allow_nonloopback


def save_gateway_preferences(path, gateway, allow_nonloopback, *, replace=os.replace):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent,
                                prefix=path.name + '.', suffix='.tmp', delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(dict(gateway=gateway, allow_nonloopback=allow_nonloopback), stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
