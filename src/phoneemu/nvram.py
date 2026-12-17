"""Portable phone storage archives, independent of resumable CPU/build state.

Device settings travel with committed NOR bytes. Host paths, endpoints and
presentation preferences remain local. Alcatel images use deltas against the
external firmware so unchanged firmware is never copied into an archive.
"""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
import copy
import json
import os
from pathlib import Path
import struct
import tempfile
import zipfile
import zlib

FORMAT, VERSION = 'phoneemu-nvram', 1
MAX_STORAGE = 32 * 1024 * 1024
MAX_PAYLOAD = 96 * 1024 * 1024
MAX_METADATA = 1024 * 1024
_HEADER = struct.Struct('<II')


@dataclass(frozen=True)
class NvramBundle:
    device_id: str
    data: bytes
    config: dict


def _aliases(first, second):
    return (first.resolve() == second.resolve() or
            first.exists() and second.exists() and first.samefile(second))


def local_nvram_target(machine, protected_inputs=(), modifying=True):
    """Validate the one local backing file before an import/reset mutation."""
    if modifying and machine.flash.read_only:
        raise ValueError('NVRAM is read-only; import and reset are unavailable')
    if machine.flash.path is None:
        return None
    path = Path(machine.flash.path).absolute()
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError('Local NVRAM must be a regular file, not a symbolic link')
    for source in (machine.firmware.path, *protected_inputs):
        if source is not None and _aliases(path, Path(source)):
            raise ValueError('Local NVRAM aliases a protected firmware or configuration input')
    return path.resolve()


def _export_target(machine, path, protected_inputs):
    path = Path(path).absolute()
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError('NVRAM export must be a regular file, not a symbolic link')
    for source in (machine.firmware.path, getattr(machine.flash, 'path', None), *protected_inputs):
        if source is None:
            continue
        source = Path(source)
        if _aliases(path, source) or source.is_dir() and path.resolve().is_relative_to(source.resolve()):
            raise ValueError('NVRAM export aliases a protected firmware, local NVRAM or configuration input')
    return path.resolve()


_LG_LOCAL = {
    'nvram': ('path', 'fresh', 'read_only'),
    'cpu': ('native_hooks',),
    'display': ('scale', 'show_secondary', 'startup_logo', 'dump_frames'),
    'input': ('allow_any', 'bindings', 'numpad_arrangement', 'virtual_rows'),
    'audio': ('playback', 'volume', 'wav_dump'),
    'scheduler': ('max_quanta',),
    'sim': ('inserted',),
}


def _configuration(machine):
    if machine.model_id == 'lg-w5200':
        config = copy.deepcopy(machine.config)
        config.pop('diagnostics', None)
        config.pop('at', None)
        for section, fields in _LG_LOCAL.items():
            for field in fields:
                config[section].pop(field, None)
        return config
    if machine.model_id in ('alcatel-ot715', 'alcatel-ot756'):
        config = asdict(machine.profile)
        config.pop('scale', None)
        config.pop('sim_inserted', None)
        return config
    if machine.model_id == 'alcatel-ot208':
        from ot208.persistence import supports_storage
        if not supports_storage(machine):
            raise ValueError('NVRAM requires the unlocked OT-208 virtual storage profile')
        return dict(variant=machine.profile.variant, nvram_policy=machine.profile.nvram_policy)
    raise ValueError('This device has no portable NVRAM adapter')


def _configuration_for_import(machine, value):
    if not isinstance(value, dict):
        raise ValueError('NVRAM metadata requires device configuration')
    if machine.model_id == 'lg-w5200':
        from w5200.config import merge, validate_config
        config = copy.deepcopy(machine.config)
        # Archives may only set device fields; never local file paths or host IO.
        allowed = _configuration(machine)
        for section, fields in value.items():
            if (section not in allowed or not isinstance(fields, dict)
                    or set(fields) - set(allowed[section])):
                raise ValueError('NVRAM metadata contains unsupported or local configuration')
        merge(config, value)
        return validate_config(config)
    if machine.model_id == 'alcatel-ot715':
        from ot715.profile import OT715Profile
        local = dict(scale=machine.profile.scale, sim_inserted=machine.profile.sim_inserted)
        cls = OT715Profile
    elif machine.model_id == 'alcatel-ot756':
        from ot756.profile import OT756Profile
        local, cls = {}, OT756Profile
    elif machine.model_id == 'alcatel-ot208':
        if value != _configuration(machine):
            raise ValueError('NVRAM requires the matching OT-208 virtual storage profile')
        return value
    else:
        raise ValueError('This device has no portable NVRAM adapter')
    if set(value) - set(_configuration(machine)):
        raise ValueError('NVRAM metadata contains unsupported or local configuration')
    try:
        return asdict(cls(**dict(value, **local)))
    except (TypeError, KeyError) as error:
        raise ValueError('Invalid NVRAM device configuration') from error


def _storage(machine, config=None):
    """Return raw committed backing, baseline and address without bus side effects."""
    flash = machine.flash
    if machine.model_id == 'lg-w5200':
        settings = machine.config if config is None else config
        size, base = settings['nvram']['size'], settings['nvram']['base']
        if type(size) is not int or not 0 < size <= MAX_STORAGE or type(base) is not int:
            raise ValueError('Invalid configured NVRAM geometry')
        return bytes(flash.data), None, base, size
    if machine.model_id == 'alcatel-ot715':
        return bytes(flash.data), flash._baseline, flash.base, flash.size
    if machine.model_id == 'alcatel-ot756':
        from ot756.flash import BASE, BANK_SIZE, SECTOR_SIZE
        data = bytearray(flash._baseline)
        for index, sector in flash.sectors.items():
            if not flash.valid_sector(index, sector):
                raise ValueError('Invalid committed NVRAM sector')
            data[index * SECTOR_SIZE:(index + 1) * SECTOR_SIZE] = sector
        data=bytes(data)
        flash.validate_array_bytes(data)
        return data, flash._baseline, BASE, BANK_SIZE
    raise ValueError('This device has no portable NVRAM adapter')


def _encode_deltas(data, baseline):
    parts, start = [], None
    for offset, (current, original) in enumerate(zip(data, baseline)):
        if current != original and start is None:
            start = offset
        elif current == original and start is not None:
            parts.extend((_HEADER.pack(start, offset - start), data[start:offset]))
            start = None
    if start is not None:
        parts.extend((_HEADER.pack(start, len(data) - start), data[start:]))
    return b''.join(parts)


def _decode_deltas(payload, baseline, limit):
    data, cursor, previous_end = bytearray(baseline), 0, 0
    while cursor < len(payload):
        if len(payload) - cursor < _HEADER.size:
            raise ValueError('Truncated NVRAM delta header')
        offset, size = _HEADER.unpack_from(payload, cursor)
        cursor += _HEADER.size
        if (size == 0 or offset < previous_end or offset + size > limit
                or cursor + size > len(payload)):
            raise ValueError('NVRAM delta overlaps or exceeds writable storage')
        data[offset:offset + size] = payload[cursor:cursor + size]
        previous_end = offset + size
        cursor += size
    return bytes(data)


def _ot208_geometry(machine):
    from ot208.persistence import VOLUME_END, VOLUME_START
    return (machine.profile.image_base + VOLUME_START, VOLUME_END - VOLUME_START,
            sha256(machine.firmware.data[VOLUME_START:VOLUME_END]).hexdigest())


def export_nvram(machine, path, protected_inputs=()):
    """Write a complete self-describing portable file, even with no local backing."""
    path = _export_target(machine, path, protected_inputs)
    config = _configuration(machine)
    if machine.model_id == 'alcatel-ot208':
        from ot208.persistence import OT208StorageImage
        payload = OT208StorageImage(machine.firmware.data).capture(machine)
        base, size, baseline_sha256 = _ot208_geometry(machine)
        encoding = 'ot208-native-storage'
    else:
        data, baseline, base, size = _storage(machine)
        if len(data) != size or size > MAX_STORAGE:
            raise ValueError('Committed NVRAM does not match its geometry')
        payload = data if baseline is None else _encode_deltas(data, baseline)
        encoding = 'raw' if baseline is None else 'delta-runs'
        baseline_sha256 = None if baseline is None else sha256(baseline).hexdigest()
    storage = dict(base=base, size=size, encoding=encoding, baseline_sha256=baseline_sha256,
                   payload_sha256=sha256(payload).hexdigest())
    manifest = dict(format=FORMAT, version=VERSION, device_id=machine.model_id,
                    firmware_sha256=machine.firmware.sha256,
                    created_utc=datetime.now(timezone.utc).isoformat(),
                    config=config, storage=storage)
    metadata = json.dumps(manifest, sort_keys=True, allow_nan=False).encode('utf8')
    if len(metadata) > MAX_METADATA or len(payload) > MAX_PAYLOAD:
        raise ValueError('NVRAM export exceeds archive bounds')
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + '.',
                                         suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
        with zipfile.ZipFile(temporary, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('manifest.json', metadata)
            archive.writestr('nvram.bin', payload)
        _export_target(machine, path, protected_inputs)
        with temporary.open('r+b') as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return path


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate NVRAM metadata field')
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError('Non-finite NVRAM metadata number')


def read_nvram(machine, path):
    """Validate an archive completely before any guest or local storage mutation."""
    try:
        ot208 = machine.model_id == 'alcatel-ot208'
        max_payload = MAX_PAYLOAD
        if ot208:
            from ot208.persistence import MAX_CONTAINER_BYTES, OT208StorageImage
            max_payload = MAX_CONTAINER_BYTES
        with zipfile.ZipFile(path, 'r') as archive:
            entries = archive.infolist()
            if (len(entries) != 2 or {item.filename for item in entries} != {'manifest.json', 'nvram.bin'}
                    or any(item.flag_bits & 1 for item in entries)
                    or archive.getinfo('manifest.json').file_size > MAX_METADATA
                    or archive.getinfo('nvram.bin').file_size > max_payload):
                raise ValueError('Invalid NVRAM archive entries or size')
            manifest = json.loads(archive.read('manifest.json'), object_pairs_hook=_json_object,
                                  parse_constant=_reject_constant)
            payload = archive.read('nvram.bin')
        if (not isinstance(manifest, dict) or manifest.get('format') != FORMAT
                or type(manifest.get('version')) is not int or manifest['version'] != VERSION):
            raise ValueError('Unsupported NVRAM archive format')
        if manifest.get('device_id') != machine.model_id:
            raise ValueError('NVRAM belongs to a different device')
        if manifest.get('firmware_sha256') != machine.firmware.sha256:
            raise ValueError('NVRAM requires the same external firmware image')
        config = _configuration_for_import(machine, manifest.get('config'))
        if ot208:
            base, size, baseline_sha256 = _ot208_geometry(machine)
        else:
            _, baseline, base, size = _storage(machine, config)
            baseline_sha256 = None if baseline is None else sha256(baseline).hexdigest()
        storage = manifest.get('storage')
        if (not isinstance(storage, dict) or storage.get('base') != base
                or type(storage.get('base')) is not int or storage.get('size') != size
                or type(storage.get('size')) is not int
                or storage.get('payload_sha256') != sha256(payload).hexdigest()
                or storage.get('baseline_sha256') != baseline_sha256):
            raise ValueError('NVRAM integrity or storage geometry mismatch')
        if ot208:
            if storage.get('encoding') != 'ot208-native-storage':
                raise ValueError('Unsupported NVRAM storage encoding')
            OT208StorageImage(machine.firmware.data).validate(payload)
            data = payload
        elif baseline is None:
            if storage.get('encoding') != 'raw' or len(payload) != size:
                raise ValueError('Invalid raw NVRAM extent')
            data = payload
        else:
            if storage.get('encoding') != 'delta-runs':
                raise ValueError('Unsupported NVRAM storage encoding')
            data = _decode_deltas(payload, baseline, size)
            if machine.model_id == 'alcatel-ot756':
                machine.flash.validate_array_bytes(data)
        return NvramBundle(machine.model_id, data, config)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, KeyError, TypeError,
            UnicodeError, NotImplementedError, struct.error, RuntimeError,
            zlib.error, EOFError, RecursionError) as error:
        raise ValueError('Invalid NVRAM archive: ' + str(error)) from error
