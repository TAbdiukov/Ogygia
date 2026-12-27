"""Per-model WAP gateway preferences shared by the dashboard and phone windows."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .artifacts import user_data_root
from .wap_udp import endpoint


DEFAULT_GATEWAY = '127.0.0.1:9201'


def gateway_preference_path(device_id):
    return user_data_root() / device_id / 'wap-gateway.json'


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
