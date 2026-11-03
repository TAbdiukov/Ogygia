"""External cold storage for native NOR bytes and approved virtual NVRAM.

Call only between CPU runs. This owns no MMIO hook, cipher operation, native
file operation or shutdown completion. The original firmware remains immutable.
"""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
import zlib

from phoneemu.errors import Trap
from .flash import NATIVE_ERASE_SECTORS
from .nvram_codec import (VirtualNvramCodec, _RegisteredBlock, _encode, PATH_PREFIX,
                          CALLERS, MAX_RECORD_BYTES, RAM_RANGES)
from .variant import UNLOCKED_IMAGE_SHA256


FORMAT, VERSION = 'ot208-native-storage', 1
POLICY = 'native-nor-and-approved-virtual-nvram-v1'
MAX_CONTAINER_BYTES = 32 * 1024 * 1024
MAX_REGISTRY_BYTES, MAX_RECORDS = 16 * 1024 * 1024, 1024
REPOSITORY = Path(__file__).resolve().parents[2]


def _require(condition, detail):
    if not condition:
        raise ValueError('Invalid OT208 persistent storage: ' + detail)


def _int(value, minimum=0, maximum=0xFFFFFFFF):
    return type(value) is int and minimum <= value <= maximum


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf8')


def _pairs(items):
    result = {}
    for key, value in items:
        _require(key not in result, 'duplicate JSON field')
        result[key] = value
    return result


def _pack(data):
    return dict(length=len(data), sha256=sha256(data).hexdigest(),
                zlib=base64.b64encode(zlib.compress(data)).decode('ascii'))


def _unpack(record, maximum):
    _require(type(record) is dict and set(record) == {'length', 'sha256', 'zlib'}
        and _int(record['length'], 1, maximum) and type(record['sha256']) is str
        and re.fullmatch('[0-9a-f]{64}', record['sha256']) is not None
        and type(record['zlib']) is str and len(record['zlib']) <= 2 * maximum + 4096,
        'malformed bounded payload')
    try:
        compressed = base64.b64decode(record['zlib'], validate=True)
        decoder = zlib.decompressobj()
        result = decoder.decompress(compressed, record['length'] + 1)
        _require(decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data
            and len(result) == record['length'] and sha256(result).hexdigest() == record['sha256'],
            'payload size/hash or compressed extent differs')
        return result
    except (ValueError, zlib.error) as error:
        raise ValueError('Invalid OT208 persistent storage: compressed payload') from error


def _path(path):
    return (type(path) is str and path.startswith(PATH_PREFIX)
            and re.fullmatch('[A-Za-z0-9_]{8}', path[len(PATH_PREFIX):]) is not None)


def _codec_document(codec):
    _require(type(codec) is VirtualNvramCodec and codec.firmware_sha256 == UNLOCKED_IMAGE_SHA256
        and codec.max_records == MAX_RECORDS and codec.max_bytes == MAX_REGISTRY_BYTES
        and codec._pending is None and type(codec._registry) is dict and type(codec._paths) is dict
        and len(codec._registry) <= MAX_RECORDS and _int(codec._registry_bytes, 0, MAX_REGISTRY_BYTES),
        'virtual codec identity, bounds or pending operation')
    _require(all(type(r) is _RegisteredBlock and type(r.plaintext) is bytes
        and type(r.ciphertext) is bytes and 0 < len(r.plaintext) == len(r.ciphertext) <= MAX_RECORD_BYTES
        for r in codec._registry.values())
        and sum(len(r.plaintext) + len(r.ciphertext) for r in codec._registry.values()) == codec._registry_bytes,
        'virtual registry payload/accounting differs')
    records = []
    for key, record in codec._registry.items():
        _require(type(record) is _RegisteredBlock and key == (record.seed,
            sha256(record.ciphertext).hexdigest(), dict(record.provenance).get('path')),
            'virtual block lost its native registry identity')
        records.append(dict(seed=record.seed, plaintext=_pack(record.plaintext),
            ciphertext=_pack(record.ciphertext), provenance=dict(record.provenance)))
    records.sort(key=lambda r: (r['provenance']['path'], r['seed'], r['ciphertext']['sha256']))
    return dict(format='approved-virtual-nvram-registry-v1',
        paths=[dict(path=path, record_size=layout[0], packed_record_size=layout[1])
               for path, layout in sorted(codec._paths.items())], records=records)


def _read_codec(document):
    _require(type(document) is dict and set(document) == {'format', 'paths', 'records'}
        and document['format'] == 'approved-virtual-nvram-registry-v1'
        and type(document['paths']) is list and type(document['records']) is list
        and len(document['paths']) <= MAX_RECORDS and len(document['records']) <= MAX_RECORDS,
        'virtual registry container')
    paths, registry, created, total = {}, {}, set(), 0
    for row in document['paths']:
        _require(type(row) is dict and set(row) == {'path', 'record_size', 'packed_record_size'}
            and _path(row['path']) and row['path'] not in paths
            and _int(row['record_size'], 1, MAX_RECORD_BYTES - 5)
            and type(row['packed_record_size']) is int,
            'native record path/geometry')
        size, stride = row['record_size'], row['packed_record_size']
        _require(stride == size + 2 + ((size + 2) & 3) and not stride & 3,
            'native packed-record formula')
        paths[row['path']] = (size, stride)
    for row in document['records']:
        _require(type(row) is dict and set(row) == {'seed', 'plaintext', 'ciphertext', 'provenance'}
            and _int(row['seed']) and type(row['provenance']) is dict,
            'virtual block layout/seed')
        meta = row['provenance']
        keys = {'kind', 'action', 'path', 'basename', 'caller_lr', 'frame_sp', 'record_size',
                'packed_record_size', 'record_index_or_count', 'encrypted', 'validated', 'created_in_runtime'}
        _require(set(meta) == keys and meta['kind'] == 'native-nvram'
            and meta['action'] in ('create', 'update') and _path(meta['path'])
            and type(meta['basename']) is str
            and meta['path'] == PATH_PREFIX + meta['basename']
            and type(meta['encrypted']) is bool and meta['encrypted'] is True
            and type(meta['validated']) is bool and meta['validated'] is True
            and type(meta['created_in_runtime']) is bool
            and type(meta['caller_lr']) is int and meta['caller_lr'] == CALLERS[meta['action']]
            and _int(meta['frame_sp']) and not meta['frame_sp'] & 3
            and any(a <= meta['frame_sp'] < b for a, b in RAM_RANGES)
            and _int(meta['record_index_or_count'], 1)
            and type(meta['record_size']) is int and type(meta['packed_record_size']) is int
            and paths.get(meta['path']) == (meta['record_size'], meta['packed_record_size']),
            'block lacks native create/update/path provenance')
        if meta['action'] == 'create':
            _require(meta['created_in_runtime'] is True, 'creation was not native runtime ownership')
            created.add(meta['path'])
        plain, cipher = _unpack(row['plaintext'], MAX_RECORD_BYTES), _unpack(row['ciphertext'], MAX_RECORD_BYTES)
        _require(len(plain) == len(cipher) == meta['packed_record_size']
            and _encode(plain, row['seed']) == cipher, 'virtual block transform/stride mismatch')
        try:
            VirtualNvramCodec._checksum(plain, meta['record_size'], meta['packed_record_size'])
        except Trap as error:
            raise ValueError('Invalid OT208 persistent storage: native record checksum') from error
        key = (row['seed'], sha256(cipher).hexdigest(), meta['path'])
        _require(key not in registry, 'duplicate virtual block identity')
        registry[key] = _RegisteredBlock(row['seed'], plain, cipher, tuple(sorted(meta.items())))
        total += len(plain) + len(cipher)
        _require(total <= MAX_REGISTRY_BYTES, 'virtual registry byte bound')
    _require(set(paths) == created, 'path has no retained native creation proof')
    return registry, paths, total


class OT208PersistentStorage:
    """Host attachment; exclude it from warm archives and rebind after load.

    ``restore`` is cold-reset-only. ``flush`` must run after the CPU returns,
    after FlashBus.restore, and defers while command/crypto work is incomplete.
    """
    def __init__(self, firmware_data, path, *, protected_inputs=(), firmware_root=None, read_only=False):
        _require(isinstance(firmware_data, (bytes, bytearray, memoryview)), 'external image required')
        self._image = bytes(firmware_data)
        _require(len(self._image) == 0x400000 and sha256(self._image).hexdigest() == UNLOCKED_IMAGE_SHA256,
            'only the exact external unlocked image is supported')
        _require(type(read_only) is bool, 'read-only policy must be boolean')
        original = Path(path).expanduser()
        _require(not original.is_symlink(), 'storage target must not be a symbolic link')
        self.path = original.resolve()
        self.read_only = read_only
        self._protected = tuple(Path(p).expanduser().resolve() for p in protected_inputs if p is not None)
        self._firmware_root = None if firmware_root is None else Path(firmware_root).expanduser().resolve()
        self._last_digest = None
        self.loaded = False
        self.commits = 0
        self.last_flush_deferred = False
        self.last_sector_count = self.last_registry_blocks = 0
        self._paths_guard()

    def _paths_guard(self, machine=None):
        _require(not self.path.is_relative_to(REPOSITORY) and not self.path.is_symlink(),
            'storage must be external to the repository and not a symbolic link')
        protected = list(self._protected)
        if self._firmware_root is not None:
            protected.append(self._firmware_root)
        if machine is not None:
            protected.append(Path(machine.firmware.path).resolve())
            metadata = machine.variant_metadata or {}
            protected.extend(Path(item['path']).resolve() for item in metadata.get('inputs', ()))
            if metadata.get('scatter_path'):
                protected.append(Path(metadata['scatter_path']).resolve())
        for target in protected:
            _require(self.path != target and not (target.is_dir() and self.path.is_relative_to(target))
                and not (self.path.exists() and target.exists() and self.path.samefile(target)),
                'target aliases firmware, configuration or another protected input')

    def _components(self, machine):
        _require(machine.profile.variant == 'alnl1-unlocked' and machine.profile.nvram_policy == 'virtual'
            and machine.firmware.sha256 == UNLOCKED_IMAGE_SHA256, 'machine firmware or virtual-storage profile differs')
        bus, codec = machine.flash_bus, getattr(machine.security, 'nvram_codec', None)
        _require(bus is not None and type(bus.baseline) is bytearray and len(bus.baseline) == len(self._image)
            and tuple(machine.flash.erase_sectors) == NATIVE_ERASE_SECTORS
            and tuple(machine.flash.writable_regions) == ((0x3A0000, 0x3F8000),)
            and type(codec) is VirtualNvramCodec, 'native NOR geometry or approved virtual codec differs')
        return bus, codec

    def _idle(self, machine, bus, codec):
        return (machine.flash.state == 'ARRAY' and not bus.pending and codec._pending is None
            and getattr(machine.security, 'nvram_operation', None) is None
            and getattr(machine.security, 'pending_source', None) is None
            and getattr(machine.security, '_phase', None) in ('unarmed', 'complete')
            and machine.device_transaction is None)

    def _document(self, machine):
        bus, codec = self._components(machine)
        _require(bytes(bus.baseline[:0x3A0000]) == self._image[:0x3A0000]
            and bytes(bus.baseline[0x3F8000:]) == self._image[0x3F8000:],
            'native array changes protected firmware/factory bytes')
        sectors = []
        for offset, size in NATIVE_ERASE_SECTORS:
            data = bytes(bus.baseline[offset:offset+size])
            if data != self._image[offset:offset+size]:
                sectors.append(dict(offset=offset, size=size, data=_pack(data)))
        registry = _codec_document(codec)
        _read_codec(registry)  # Never commit a malformed live registry.
        return dict(format=FORMAT, version=VERSION, policy=POLICY,
            firmware_sha256=UNLOCKED_IMAGE_SHA256, sectors=sectors, virtual_nvram=registry)

    def restore(self, machine):
        self._paths_guard(machine)
        bus, codec = self._components(machine)
        _require(machine.instruction_clock() == 0 and machine.device_clock() == 0
            and machine.board.remap_state == 0 and self._idle(machine, bus, codec)
            and bytes(bus.baseline) == self._image and not codec._registry and not codec._paths
            and codec._registry_bytes == codec._sequence == codec.completed_encryptions == codec.completed_decryptions == 0,
            'restore requires a genuine fresh reset, never a running or warm-restored phone')
        if not self.path.exists():
            self._last_digest = sha256(_json(self._document(machine))).hexdigest()
            return False
        _require(self.path.is_file() and self.path.stat().st_size <= MAX_CONTAINER_BYTES, 'container exceeds size bound')
        document = json.loads(self.path.read_text(encoding='utf8'), object_pairs_hook=_pairs)
        _require(type(document) is dict and set(document) == {
            'format', 'version', 'policy', 'firmware_sha256', 'sectors', 'virtual_nvram'}
            and document['format'] == FORMAT and type(document['version']) is int and document['version'] == VERSION
            and document['policy'] == POLICY and document['firmware_sha256'] == UNLOCKED_IMAGE_SHA256
            and type(document['sectors']) is list and len(document['sectors']) <= len(NATIVE_ERASE_SECTORS),
            'container format, policy or firmware identity differs')
        candidate, seen = bytearray(self._image), set()
        for row in document['sectors']:
            _require(type(row) is dict and set(row) == {'offset', 'size', 'data'}
                and type(row['offset']) is int and type(row['size']) is int
                and (row['offset'], row['size']) in NATIVE_ERASE_SECTORS and row['offset'] not in seen,
                'duplicate or protected NOR sector extent')
            data = _unpack(row['data'], row['size'])
            _require(len(data) == row['size'], 'NOR sector payload size differs')
            candidate[row['offset']:row['offset']+row['size']] = data
            seen.add(row['offset'])
        registry, paths, total = _read_codec(document['virtual_nvram'])
        # All identities, records, extents and payloads are checked before any
        # guest mutation. Only the external writable volume is restored.
        for offset, size in NATIVE_ERASE_SECTORS:
            data = bytes(candidate[offset:offset+size])
            if data != self._image[offset:offset+size]:
                machine.write(bus.base+offset, data)
        bus.baseline[:] = candidate
        codec._registry, codec._paths, codec._registry_bytes = registry, paths, total
        self._last_digest = sha256(_json(document)).hexdigest()
        self.loaded = True
        self.last_sector_count, self.last_registry_blocks = len(seen), len(registry)
        return True

    def flush(self, machine):
        self._paths_guard(machine)
        bus, codec = self._components(machine)
        if not self._idle(machine, bus, codec):
            self.last_flush_deferred = True
            return False  # Retry after the CPU/command/crypto boundary completes.
        self.last_flush_deferred = False
        document = self._document(machine)
        encoded = _json(document)
        digest = sha256(encoded).hexdigest()
        if digest == self._last_digest:
            return False
        if (self._last_digest is None and self.path.is_file()
                and self.path.stat().st_size <= MAX_CONTAINER_BYTES
                and sha256(self.path.read_bytes()).hexdigest() == digest):
            # A complete warm archive is authoritative; recognize an identical
            # existing container without cold-restoring over that live phone.
            self._last_digest = digest
            self.last_sector_count, self.last_registry_blocks = len(document['sectors']), len(codec._registry)
            return False
        if self.read_only:
            raise Trap('OT208 read-only persistent storage cannot commit changed native data')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile('wb', dir=self.path.parent, prefix=self.path.name+'.', suffix='.tmp', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            self._paths_guard(machine)
            os.replace(temporary, self.path)
        except OSError as error:
            raise Trap('OT208 durable storage commit failed: ' + str(error)) from error
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        self._last_digest = digest
        self.commits += 1
        self.last_sector_count, self.last_registry_blocks = len(document['sectors']), len(codec._registry)
        return True

    def snapshot(self):
        return dict(policy=POLICY, path=str(self.path), read_only=self.read_only, loaded=self.loaded,
            durable_commits=self.commits, saved_native_sectors=self.last_sector_count,
            flush_deferred_for_native_work=self.last_flush_deferred,
            saved_virtual_blocks=self.last_registry_blocks, hardware_cipher='UNKNOWN; not implemented',
            scope='external native NOR deltas plus validated emulator-created virtual NVRAM ownership; cold reset only',
            shutdown_completion='not supplied; flush only at host boundaries after native work')
