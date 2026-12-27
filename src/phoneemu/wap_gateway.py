"""Per-model WAP gateway preferences shared by the dashboard and phone windows."""

import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
from tempfile import NamedTemporaryFile
from threading import Thread
from time import monotonic

from .artifacts import user_data_root
from .wap_udp import OPEN_ID_GATEWAY_HOST, WAP_UDP_PORT, endpoint, resolve_udp_address


DEFAULT_GATEWAY = f'127.0.0.1:{WAP_UDP_PORT}'


def gateway_preference_path(device_id):
    return user_data_root() / device_id / 'wap-gateway.json'


def window_gateway_address(host, port, allow_nonloopback):
    return endpoint(f'{host.strip()}:{port}', allow_nonloopback,
                    nonloopback_error='Select Allow non-loopback gateway.')


def probe_window_gateway(host, port, allow_nonloopback, regular_probe):
    address = window_gateway_address(host, port, allow_nonloopback)
    if address[1][0] == OPEN_ID_GATEWAY_HOST:
        return probe_open_id_gateway(address, regular_probe)
    return regular_probe(address)


def probe_open_id_gateway(address, regular_probe):
    """Entry point for the named preset, using the phone's regular WSP probe."""
    return _ResolvingProbe(address, regular_probe)


class _ResolvingProbe:
    """Resolve DNS off the UI thread. Only polling opens the regular probe socket."""

    def __init__(self, address, regular_probe):
        self.regular_probe = regular_probe
        self.result = SimpleQueue()
        self.deadline = monotonic() + 3
        self.probe = None
        Thread(target=self.resolve, args=(address,), daemon=True).start()

    def resolve(self, address):
        try:
            self.result.put((resolve_udp_address(address), None))
        except OSError as error:
            self.result.put((None, error))

    def poll(self):
        if self.probe is None:
            try:
                address, error = self.result.get_nowait()
            except Empty:
                if monotonic() >= self.deadline:
                    raise TimeoutError(f'Could not resolve {OPEN_ID_GATEWAY_HOST} within the probe timeout.')
                return None
            if error is not None:
                raise error
            self.probe = self.regular_probe(address)
        return self.probe.poll()

    def close(self):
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
