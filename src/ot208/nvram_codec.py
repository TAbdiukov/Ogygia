"""Public deterministic virtual NVRAM encoding, never a hardware cipher.

Only native-created records in this process can be decoded. Registry entries
are committed after the native output/trailer counts complete. Imported unknown
ciphertext is diagnostic even though the virtual XOR transform is reversible.
No guest memory, filesystem, firmware input or engine register is accessed here.
"""
from dataclasses import dataclass
import hashlib
import re

from phoneemu.errors import Trap
from .hle_access import require_hle_access
from .provisioning import UNLOCKED_SHA256


# Version 1 containers use this domain to encode their saved data.
DOMAIN = b'w5200emu/ot208/virtual-nvram/v1\0'
PATH_PREFIX = 'Z:\\NVRAM\\NVD_DATA\\'
MAX_RECORD_BYTES = 4 * 1024 * 1024
ACTIONS = frozenset(('create', 'update', 'read'))
RAM_RANGES = ((0, 0x100000), (0x40000000, 0x4000A000))
READ_RANGES = RAM_RANGES + ((0x08000000, 0x08400000),)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _guard(condition, detail):
    if not condition:
        raise Trap('Unsupported OT208 virtual NVRAM: ' + detail)


def _integer(value, minimum=0, maximum=0xFFFFFFFF):
    return type(value) is int and minimum <= value <= maximum


def _extent(address, length, ranges):
    return (_integer(address) and _integer(length, 1, MAX_RECORD_BYTES)
            and not ((address | length) & 3)
            and any(start <= address < address + length <= end for start, end in ranges))


def _encode(data, seed):
    """XOR each LE32 word with SHA256(public domain || LE32 seed || LE64 index).

    This public reversible encoding has no claim of security or resemblance to
    MT6223 hardware. Provenance checks, rather than this transform, gate reads.
    """
    result = bytearray(len(data))
    for offset in range(0, len(data), 4):
        mask = hashlib.sha256(DOMAIN + seed.to_bytes(4, 'little')
                              + (offset // 4).to_bytes(8, 'little')).digest()[:4]
        result[offset:offset + 4] = bytes(a ^ b for a, b in zip(data[offset:offset + 4], mask))
    return bytes(result)


@dataclass(frozen=True)
class VirtualNvramOperation:
    sequence: int
    operation: str
    seed: int
    input_bytes: bytes
    output_bytes: bytes
    trailing_source_only_zeros: int
    provenance: tuple

    def summary(self):
        return dict(sequence=self.sequence, operation=self.operation, seed=self.seed,
                    length=len(self.input_bytes), input_sha256=_digest(self.input_bytes),
                    output_sha256=_digest(self.output_bytes),
                    expected_output_words=len(self.output_bytes) // 4,
                    trailing_source_only_zeros=self.trailing_source_only_zeros,
                    provenance=dict(self.provenance),
                    policy='EMULATOR POLICY: public virtual NVRAM encoding; hardware cipher UNKNOWN')


@dataclass(frozen=True)
class _RegisteredBlock:
    seed: int
    plaintext: bytes
    ciphertext: bytes
    provenance: tuple


class VirtualNvramCodec:
    def __init__(self, firmware_sha256, *, max_records=1024, max_bytes=16 * 1024 * 1024):
        if firmware_sha256 != UNLOCKED_SHA256:
            raise ValueError('Virtual NVRAM requires the exact unlocked image identity')
        if not _integer(max_records, 1) or not _integer(max_bytes, 1):
            raise ValueError('Virtual NVRAM registry limits must be positive unsigned integers')
        self.firmware_sha256 = firmware_sha256
        self.max_records, self.max_bytes = max_records, max_bytes
        self._registry = {}
        self._paths = {}
        self._pending = None
        self._sequence = 0
        self._registry_bytes = 0
        self.completed_encryptions = 0
        self.completed_decryptions = 0

    def _metadata(self, fields, payload, provenance):
        _guard(isinstance(fields, dict) and isinstance(provenance, dict), 'native metadata is missing')
        for name, value in dict(pc=0x080D685C, mode_word=14,
                                mode=14, predicted_control=0xC0E).items():
            _guard(type(fields.get(name)) is int and fields[name] == value,
                   'native wrapper mismatch: ' + name)
        _guard(fields.get('control_before') in (0xC00, 0xC0E)
               and fields.get('errors') == [] and fields.get('word_aligned') is True,
               'native ordinary-memory validation failed')
        direction = fields.get('direction_selector')
        _guard(type(direction) is int and direction in (0, 1), 'unsupported direction')
        operation = 'encrypt' if direction else 'decrypt'
        _guard(fields.get('operation') == operation, 'native operation mismatch')
        source, destination, length = (fields.get(key) for key in ('source', 'destination', 'length'))
        _guard(_extent(source, length, READ_RANGES) and _extent(destination, length, RAM_RANGES),
               'source/destination extent is not bounded ordinary memory')
        overlap = source < destination + length and destination < source + length
        _guard(fields.get('source_destination_overlap') is overlap
               and (not overlap or source == destination), 'unsupported partial source/destination overlap')
        _guard(_integer(fields.get('seed')) and len(payload) == length
               and _digest(payload) == fields.get('live_source_sha256'),
               'immutable input length/hash mismatch')
        sp, seed_pointer = fields.get('sp'), fields.get('seed_pointer')
        _guard(_extent(sp, 8, RAM_RANGES) and _extent(seed_pointer, 4, RAM_RANGES),
               'native stack/seed pointer is not bounded ordinary memory')
        arguments = fields.get('arguments')
        _guard(type(arguments) is list and all(type(value) is int for value in arguments)
               and arguments == [direction, source, length, seed_pointer],
               'native argument register mismatch')
        count = length // 4
        _guard(type(fields.get('expected_output_words')) is int and fields['expected_output_words'] == count
               and type(fields.get('trailing_source_only_zeros')) is int
               and fields['trailing_source_only_zeros'] == ((-2 * count) & 3),
               'native word/trailer count mismatch')
        action, basename, path = (provenance.get(key) for key in ('action', 'basename', 'path'))
        _guard(provenance.get('kind') == 'native-nvram' and provenance.get('validated') is True
               and isinstance(action, str) and action in ACTIONS and provenance.get('encrypted') is True,
               'unvalidated NVRAM provenance')
        _guard(isinstance(basename, str) and re.fullmatch(r'[A-Za-z0-9_]{8}', basename) is not None
               and path == PATH_PREFIX + basename, 'unsupported native record path')
        _guard((operation == 'encrypt' and action in ('create', 'update'))
               or (operation == 'decrypt' and action == 'read'), 'native action/direction mismatch')
        require_hle_access('virtual-nvram.' + action, fields.get('lr'))
        require_hle_access('virtual-nvram.' + action, provenance.get('caller_lr'))
        _guard(provenance.get('frame_sp') == sp + 0x18,
               'native NVRAM caller frame mismatch')
        record_size = provenance.get('record_size')
        _guard(_integer(record_size, 1, MAX_RECORD_BYTES - 5)
               and _integer(provenance.get('record_index_or_count'), 1), 'invalid native record geometry')
        stride = record_size + 2 + ((record_size + 2) & 3)
        _guard(not stride & 3 and provenance.get('packed_record_size') == stride
               and length % stride == 0, 'native packed-record geometry mismatch')
        if operation == 'encrypt':
            _guard(length == stride, 'native write must encode exactly one packed record')
        else:
            _guard(length == stride * provenance['record_index_or_count'], 'native read count mismatch')
        if action == 'create':
            _guard(provenance.get('created_in_runtime') is True, 'imported records cannot establish runtime ownership')
        else:
            _guard(path in self._paths, 'record path was not created in this runtime')
        if path in self._paths:
            _guard(self._paths[path] == (record_size, stride), 'native record layout changed')
        kept = ('kind', 'action', 'path', 'basename', 'caller_lr', 'frame_sp', 'record_size',
                'packed_record_size', 'record_index_or_count', 'encrypted')
        metadata = {key: provenance[key] for key in kept}
        metadata.update(validated=True, created_in_runtime=provenance.get('created_in_runtime') is True)
        return operation, fields['seed'], record_size, stride, tuple(sorted(metadata.items()))

    @staticmethod
    def _checksum(payload, record_size, stride):
        for offset in range(0, len(payload), stride):
            record = payload[offset:offset + stride]
            checksum = bytes((sum(record[:record_size:2]) & 255,
                              sum(record[1:record_size:2]) & 255))
            _guard(record[record_size:record_size + 2] == checksum,
                   'native two-lane record checksum mismatch')

    def begin_native_call(self, fields, source_bytes, *, provenance):
        _guard(self._pending is None, 'a prior native operation is incomplete')
        _guard(isinstance(source_bytes, (bytes, bytearray, memoryview)), 'source bytes are missing')
        _guard(len(source_bytes) <= MAX_RECORD_BYTES, 'source exceeds the declared capture bound')
        payload = bytes(source_bytes)
        operation, seed, record_size, stride, metadata = self._metadata(fields, payload, provenance)
        path = dict(metadata)['path']
        if operation == 'encrypt':
            self._checksum(payload, record_size, stride)
            output = _encode(payload, seed)
            key = (seed, _digest(output), path)
            previous = self._registry.get(key)
            if previous is not None:
                _guard(previous.plaintext == payload and previous.ciphertext == output,
                       'registered block identity conflict')
            else:
                _guard(len(self._registry) < self.max_records
                       and self._registry_bytes + 2 * len(payload) <= self.max_bytes,
                       'runtime registry capacity exceeded')
        else:
            records = []
            for offset in range(0, len(payload), stride):
                encoded = payload[offset:offset + stride]
                registered = self._registry.get((seed, _digest(encoded), path))
                _guard(registered is not None and registered.ciphertext == encoded,
                       'ciphertext was not created by this runtime for this path/seed')
                records.append(registered.plaintext)
            output = b''.join(records)
            self._checksum(output, record_size, stride)
        self._sequence += 1
        result = VirtualNvramOperation(self._sequence, operation, seed, payload, output,
                                       fields['trailing_source_only_zeros'], metadata)
        self._pending = result
        return result

    def complete(self, operation, *, output_words, trailing_source_writes):
        _guard(operation is self._pending and operation is not None, 'operation is not this codec pending call')
        _guard(type(output_words) is int and output_words == len(operation.output_bytes) // 4
               and type(trailing_source_writes) is int
               and trailing_source_writes == operation.trailing_source_only_zeros,
               'native output/trailer operation is incomplete')
        metadata = dict(operation.provenance)
        if operation.operation == 'encrypt':
            key = (operation.seed, _digest(operation.output_bytes), metadata['path'])
            if key not in self._registry:
                self._registry[key] = _RegisteredBlock(operation.seed, operation.input_bytes,
                                                       operation.output_bytes, operation.provenance)
                self._registry_bytes += len(operation.input_bytes) + len(operation.output_bytes)
            self._paths[metadata['path']] = (metadata['record_size'], metadata['packed_record_size'])
            self.completed_encryptions += 1
        else:
            self.completed_decryptions += 1
        self._pending = None
        return operation.summary()

    def abort(self, operation):
        _guard(operation is self._pending and operation is not None, 'operation is not this codec pending call')
        self._pending = None

    def snapshot(self):
        return dict(policy='EMULATOR POLICY: public virtual NVRAM encoding; imported ciphertext rejected',
                    hardware_cipher='UNKNOWN', firmware_sha256=self.firmware_sha256,
                    persistent=False, registry_blocks=len(self._registry), registry_bytes=self._registry_bytes,
                    completed_encryptions=self.completed_encryptions,
                    completed_decryptions=self.completed_decryptions,
                    pending=self._pending.summary() if self._pending is not None else None,
                    records=[dict(seed=record.seed, length=len(record.plaintext),
                                  ciphertext_sha256=_digest(record.ciphertext),
                                  plaintext_sha256=_digest(record.plaintext), provenance=dict(record.provenance))
                             for record in self._registry.values()])
