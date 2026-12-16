"""Versioned bundled device contracts and separately editable host preferences.

Definitions index model-owned implementation and evidence; they do not create a
new hardware decoder. User preferences can select only the documented host
allowlist, never replace entrypoints, memory maps or compatibility fingerprints.
"""
from __future__ import annotations

from dataclasses import dataclass
import copy
import importlib
import json
from pathlib import Path
import re
import sys
from types import MappingProxyType
from typing import Mapping

from . import APP_SLUG
from .screen_palettes import DEVICE_DEFAULT, SCREEN_PALETTES, resolve_palette_id


SCHEMA_VERSION = 1
HOST_FIELDS = frozenset({'numpad_arrangement', 'rotation_controls', 'rotation',
                         'save_state_directory', 'timing_mode', 'native_poll_cache', 'allow_any_input',
                         'at_socket_host', 'at_socket_port', 'screen_palette'})
CONFIDENCE = frozenset({'CONFIRMED', 'STRONG INFERENCE', 'TENTATIVE', 'UNKNOWN'})
_ID = re.compile(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z')
_ENTRYPOINT = re.compile(r'[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*:[a-zA-Z_]\w*\Z')
_MEDIA_EXTENSION = re.compile(r'\.[a-z0-9]+\Z')
_MEDIA_ENTRYPOINTS = {'media_library', 'media_render'}


def definition_directory() -> Path:
    """Find package data independently of the user's current directory."""
    if getattr(sys, 'frozen', False):
        return Path(sys._MEIPASS) / 'devices'
    source = Path(__file__).resolve().parents[2] / 'devices'
    if source.is_dir():
        return source
    return Path(sys.prefix) / 'share' / APP_SLUG / 'devices'


def _freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value):
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


@dataclass(frozen=True)
class DeviceDefinition:
    id: str
    display_name: str
    definition_path: Path
    data: Mapping

    @property
    def release_year(self):
        return self.data.get('release_year')

    @property
    def entrypoints(self):
        return self.data['entrypoints']

    @property
    def host_defaults(self):
        return self.data['host_defaults']

    @property
    def at_channels(self):
        return self.data.get('at_channels', ())

    @property
    def media_extensions(self):
        return self.data.get('media_player', {}).get('extensions', ())

    def snapshot(self):
        return _thaw(self.data)


def device_ids() -> tuple[str, ...]:
    """List installed implementations; a model needs code as well as a contract."""
    return tuple(sorted(path.parent.name for path in
                        definition_directory().glob('*/definition.json')
                        if _ID.fullmatch(path.parent.name)))


def _validate_host_values(value):
    if not isinstance(value, dict) or set(value) - HOST_FIELDS:
        raise ValueError('Host settings contain unknown fields; hardware settings belong to model profiles')
    if value.get('numpad_arrangement') not in ('phone', 'original'):
        raise ValueError('Host numpad_arrangement must be phone or original')
    if type(value.get('rotation_controls')) is not bool:
        raise ValueError('Host rotation_controls must be a boolean')
    if type(value.get('rotation')) is not int or value['rotation'] not in (0, 90, 180, 270):
        raise ValueError('Host rotation must be 0, 90, 180 or 270 degrees')
    if ('screen_palette' in value and value['screen_palette'] != DEVICE_DEFAULT
            and resolve_palette_id(value['screen_palette']) is None):
        raise ValueError('Host screen_palette must be ' + ', '.join((DEVICE_DEFAULT, *SCREEN_PALETTES)))
    if value.get('timing_mode') not in ('auto', 'realtime', 'deterministic'):
        raise ValueError('Host timing_mode must be auto, realtime or deterministic')
    if type(value.get('native_poll_cache')) is not bool:
        raise ValueError('Host native_poll_cache must be a boolean')
    if type(value.get('allow_any_input')) is not bool:
        raise ValueError('Host allow_any_input must be a boolean')
    # These are saved preferences only; loading them never starts an endpoint.
    from .at_interfaces import socket_settings
    socket_settings(value.get('at_socket_host', '127.0.0.1'), value.get('at_socket_port', 0))
    directory = value.get('save_state_directory')
    if not isinstance(directory, str) or not directory.strip() or '\x00' in directory:
        raise ValueError('Host save_state_directory must be a nonempty path')


def get_device_definition(device_id: str) -> DeviceDefinition:
    if not isinstance(device_id, str) or not _ID.fullmatch(device_id):
        raise ValueError('Invalid device identifier')
    path = definition_directory() / device_id / 'definition.json'
    try:
        data = json.loads(path.read_text(encoding='utf8'))
    except FileNotFoundError as error:
        raise ValueError(f'Unsupported device: {device_id}') from error
    if (not isinstance(data, dict) or type(data.get('schema_version')) is not int or
            data['schema_version'] != SCHEMA_VERSION):
        raise ValueError('Unsupported device definition schema_version')
    if (data.get('id') != device_id or not isinstance(data.get('display_name'), str)
            or not data['display_name']):
        raise ValueError('Device definition identity does not match its directory')
    if 'release_year' in data:
        year = data['release_year']
        if type(year) is not int or not 1 <= year <= 9999:
            raise ValueError('Device release_year must be a calendar year')
    entrypoints = data.get('entrypoints')
    if (not isinstance(entrypoints, dict) or not {'cli', 'parser', 'machine', 'settings'} <= entrypoints.keys() or
            any(not isinstance(value, str) or not _ENTRYPOINT.fullmatch(value)
                for value in entrypoints.values())):
        raise ValueError('Device definition entrypoints must be module:attribute references')
    media_entrypoints = _MEDIA_ENTRYPOINTS & entrypoints.keys()
    if 'media_player' in data:
        media = data['media_player']
        extensions = media.get('extensions') if isinstance(media, dict) else None
        if (not isinstance(extensions, list) or not extensions or set(media) != {'extensions'}
                or any(not isinstance(ext, str) or not _MEDIA_EXTENSION.fullmatch(ext) for ext in extensions)
                or len(set(extensions)) != len(extensions) or media_entrypoints != _MEDIA_ENTRYPOINTS):
            raise ValueError('Media Player needs unique file extensions and library and render entrypoints')
    elif media_entrypoints or {'media_validate', 'media_notice'} & entrypoints.keys():
        raise ValueError('Media Player entrypoints require a media_player declaration')
    _validate_host_values(data.get('host_defaults'))
    channels = data.get('at_channels', [])
    if not isinstance(channels, list):
        raise ValueError('Device at_channels must be an array')
    seen = set()
    for channel in channels:
        if (not isinstance(channel, dict) or set(channel) - {'id', 'label', 'endpoints', 'adapter',
                'exclusive_group', 'activation_label', 'protocol'} or
                not isinstance(channel.get('id'), str) or not _ID.fullmatch(channel['id']) or
                channel.get('protocol', 'at') not in ('at', 'raw') or
                channel['id'] in seen or not isinstance(channel.get('label'), str) or not channel['label'] or
                not isinstance(channel.get('adapter'), str) or not _ENTRYPOINT.fullmatch(channel['adapter']) or
                not isinstance(channel.get('endpoints'), list) or not channel['endpoints'] or
                any(endpoint not in ('console', 'stdio', 'socket') for endpoint in channel['endpoints']) or
                len(set(channel['endpoints'])) != len(channel['endpoints']) or
                channel.get('exclusive_group') is not None and
                    (not isinstance(channel['exclusive_group'], str) or not _ID.fullmatch(channel['exclusive_group'])) or
                channel.get('activation_label') is not None and
                    (not isinstance(channel['activation_label'], str) or not channel['activation_label'])):
            raise ValueError('Device AT channels need unique stable IDs, labels, adapters and supported endpoints')
        seen.add(channel['id'])
    for section in ('cpu', 'firmware', 'memory', 'peripherals', 'hle'):
        records = data.get(section)
        if section in ('cpu', 'firmware'):
            if not isinstance(records, dict):
                raise ValueError(f'Device definition {section} must be an object')
            records = [records]
        if not isinstance(records, list) or any(
                not isinstance(record, dict) or not isinstance(record.get('confidence'), str)
                or record['confidence'] not in CONFIDENCE
                or not isinstance(record.get('implementation'), str) or not record['implementation']
                or not isinstance(record.get('evidence'), list) or not record['evidence']
                or any(not isinstance(item, str) or not item for item in record['evidence'])
                for record in records):
            raise ValueError(f'Device definition {section} needs implementation, confidence and evidence')
    documentation = data.get('documentation')
    if (not isinstance(documentation, dict) or not isinstance(documentation.get('index'), str)
            or not documentation['index'] or any(not isinstance(item, str) or not item
                                                 for item in documentation.values())):
        raise ValueError('Device definition needs a documentation index')
    return DeviceDefinition(device_id, data['display_name'], path, _freeze(data))


def load_device_entrypoint(device_id: str, name: str = 'cli'):
    """Resolve a trusted bundled implementation, never an editable user value."""
    reference = get_device_definition(device_id).entrypoints.get(name)
    if reference is None:
        raise ValueError(f'Device {device_id} has no {name} entrypoint')
    module, attribute = reference.split(':')
    return getattr(importlib.import_module(module), attribute)


def select_firmware_device(firmware, requested=None):
    """Apply bundled image identity and detection policy for a firmware source."""
    machines = device_ids()
    if requested == 'auto':
        requested = None
    if requested is not None and requested not in machines:
        raise ValueError(f'Unsupported device: {requested!r}')
    if firmware is None:
        return requested or 'lg-w5200', False

    definitions = {machine: get_device_definition(machine).entrypoints for machine in machines}
    matches = {}

    def matching(entrypoint):
        result = []
        for machine, entrypoints in definitions.items():
            reference = entrypoints.get(entrypoint)
            if reference is None:
                continue
            if reference not in matches:
                matches[reference] = load_device_entrypoint(machine, entrypoint)(firmware)
            if matches[reference]:
                result.append(machine)
        return result

    identities = matching('image_identity')
    if len(identities) > 1:
        raise ValueError('Ambiguous firmware identity: ' + ', '.join(identities))
    if requested is not None:
        if identities and requested != identities[0]:
            raise ValueError(f'Firmware belongs to {identities[0]}; the requested device is {requested}')
        return requested, False
    if identities and 'detector' not in definitions[identities[0]]:
        raise ValueError(f'Firmware for {identities[0]} requires explicit '
                         f'--machine {identities[0]}; automatic detection is not enabled')
    detected = matching('detector')
    if len(detected) > 1:
        raise ValueError('Ambiguous firmware layout; select --machine explicitly: ' + ', '.join(detected))
    return (detected[0] if detected else 'lg-w5200'), bool(detected)


def load_host_settings(device_id: str, path=None, overrides=(), *, base=None) -> dict:
    """Load preferences; explicit host values override legacy model preferences."""
    result = _thaw(get_device_definition(device_id).host_defaults)
    result.setdefault('at_socket_host', '127.0.0.1')
    result.setdefault('at_socket_port', 0)
    if base is not None:
        if not isinstance(base, dict) or set(base) - HOST_FIELDS:
            raise ValueError('Host base preferences must contain only host setting fields')
        result.update(copy.deepcopy(base))
    if path is not None:
        path = Path(path)
        if path.suffix.lower() == '.toml':
            import tomllib
            custom = tomllib.loads(path.read_text(encoding='utf8'))
        else:
            custom = json.loads(path.read_text(encoding='utf8'))
        if not isinstance(custom, dict) or set(custom) - HOST_FIELDS:
            raise ValueError('Host settings contain unknown fields; hardware settings belong to model profiles')
        result.update(copy.deepcopy(custom))
    for assignment in overrides:
        if not isinstance(assignment, str) or '=' not in assignment:
            raise ValueError('Host overrides must be key=value')
        key, encoded = assignment.split('=', 1)
        if key not in HOST_FIELDS:
            raise ValueError(f'Unknown host setting: {key}')
        try:
            value = json.loads(encoded)
        except ValueError:
            value = encoded
        result[key] = value
    _validate_host_values(result)
    return result
