"""Saved, model-specific overrides for firmware launched from the dashboard."""
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile

from .screen_palettes import DEVICE_DEFAULT, SCREEN_PALETTES
from .startup_settings import MODE_LABELS, MODES
from .wap_gateway import REMOTE_GATEWAY_LABEL


@dataclass(frozen=True)
class LaunchSetting:
    name: str
    label: str
    choices: tuple | None = None
    checkbox: bool = False


GATEWAY_SETTINGS = (
    LaunchSetting('wap-gateway', 'WAP gateway'),
    LaunchSetting('allow-nonloopback', REMOTE_GATEWAY_LABEL, checkbox=True),
)


def launch_settings(source):
    device = source.device_id
    settings = []
    locked = device == 'alcatel-ot208' and source.variant != 'Unlocked'
    if not locked:
        if device == 'alcatel-ot715':
            default = 'Dashboard default (Inserted)'
        elif device == 'alcatel-ot756':
            default = 'Machine default (Inserted)'
        else:
            default = 'Machine default (Absent)'
        settings.append(LaunchSetting('sim', 'Local test SIM',
                                      ((None, default),
                                       ('on', 'Inserted'), ('off', 'Absent'))))
    if device == 'alcatel-ot756':
        settings.append(LaunchSetting('fast-nor', 'Fast NOR',
                                      ((None, 'Machine default (On)'), ('on', 'On'), ('off', 'Off'))))
        settings.append(LaunchSetting('large-java-heap', 'Larger Java heap',
                                      ((None, 'Machine default (Off)'), ('on', 'On'), ('off', 'Off'))))
        settings.append(LaunchSetting('extra-openwave-heap', 'Extra Openwave heap',
                                      ((None, 'Machine default (Off)'), ('on', 'On'), ('off', 'Off'))))
    elif device == 'alcatel-ot715':
        settings.append(LaunchSetting('cyberpoint', 'Cyberpoint',
                                      ((None, 'Machine default (Off)'), ('on', 'On'), ('off', 'Off'))))
    if device != 'lg-w5200' and not locked:
        settings.append(LaunchSetting('startup-settings', 'Startup optimizations',
                                      ((None, 'Use phone preference'), *zip(MODES, MODE_LABELS))))
    if device in ('lg-w5200', 'alcatel-ot715'):
        settings.append(LaunchSetting('screen_palette', 'Screen palette',
                                      ((None, 'Use phone preference'), (DEVICE_DEFAULT, 'Device default'),
                                       *((name, colors[0]) for name, colors in SCREEN_PALETTES.items()))))
    if device in ('lg-w5200', 'alcatel-ot715', 'alcatel-ot756'):
        settings.append(LaunchSetting('enable-internet', 'Enable Internet at startup', checkbox=True))
    return tuple(settings)


def _read(path):
    try:
        values = json.loads(path.read_text(encoding='utf8'))
    except FileNotFoundError:
        return {}
    if not isinstance(values, dict) or any(not isinstance(row, dict) for row in values.values()):
        raise ValueError('Invalid launch settings file')
    return values


def selected_values(path, source):
    saved = _read(path).get(source.device_id, {})
    values = {}
    for option in launch_settings(source):
        value = saved.get(option.name, False if option.checkbox else None)
        valid = type(value) is bool if option.checkbox else any(value == choice for choice, _ in option.choices)
        if not valid:
            raise ValueError(f'Invalid launch setting for {option.label}')
        values[option.name] = value
    return values


def save_launch_settings(path, source, edits):
    values = _read(path)
    device = values.setdefault(source.device_id, {})
    for option in launch_settings(source):
        value = edits[option.name]
        if value is None or (option.checkbox and not value):
            device.pop(option.name, None)
        else:
            device[option.name] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump(values, stream, indent=2)
            stream.write('\n')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def launch_arguments(path, source):
    arguments = []
    for option, value in selected_values(path, source).items():
        if option == 'sim' and value is None and source.device_id == 'alcatel-ot715':
            value = 'on'
        if value is None:
            continue
        if option == 'screen_palette':
            arguments.extend(('--host-set', f'screen_palette={value}'))
        elif option == 'startup-settings':
            arguments.extend(('--startup-settings', value))
        elif option == 'enable-internet':
            if value:
                arguments.append('--enable-internet')
        else:
            arguments.append(f'--{option}' if value == 'on' else f'--no-{option}')
    return arguments
