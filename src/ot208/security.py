"""Strict observed SE transport; optional external compatibility replay.

Native D69CC programs BCON/BSEED, alternates word BSRC writes with BDEC
reads, and copies those results itself. The MT6223 datasheet section 3.17
corroborates this interface and documents DIS-bit passthrough. The enabled
SK/RS/MR algorithm remains UNKNOWN and is never replaced by zero or identity.

EMULATOR POLICY: an explicitly selected ui-first manifest can replay one
externally supplied output for an exact firmware/source/seed/mode operation.
Every input word is checked in order. This establishes compatibility only;
it does not establish authentic plaintext or implement the hardware cipher.
Neither reference bytes nor a firmware image are bundled with this module.
"""
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path

from phoneemu.errors import Trap


SE_BASE = 0x80170000
MANIFEST_FIELDS = frozenset(('firmware_sha256', 'source_offset', 'source_sha256',
                             'length', 'seed', 'mode', 'operation',
                             'output_path', 'output_sha256'))


def _digest(value, name):
    if (not isinstance(value, str) or len(value) != 64 or
            any(c not in '0123456789abcdefABCDEF' for c in value)):
        raise ValueError(f'SE replay {name} must be a SHA-256 hex digest')
    return value.lower()


def _integer(value, name, maximum=0xFFFFFFFF):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError(f'SE replay {name} must be an unsigned integer <= {maximum}')
    return value


@dataclass(frozen=True)
class _Replay:
    firmware_sha256: str
    source_offset: int
    source_sha256: str
    length: int
    seed: int
    mode: int
    operation: str
    output_sha256: str
    _source: bytes = field(repr=False)
    _output: bytes = field(repr=False)

    def metadata(self):
        return {name: getattr(self, name) for name in
                ('firmware_sha256', 'source_offset', 'source_sha256', 'length',
                 'seed', 'mode', 'operation', 'output_sha256')}


def load_replay_manifest(path, firmware_data, *, mode):
    """Validate external inputs; source_offset is a byte offset in the image.

    Numeric fields are JSON integers. output_path is absolute or relative to
    the manifest directory. No firmware or output bytes are written anywhere.
    """
    if mode != 'ui-first':
        raise ValueError("External SE replay requires mode='ui-first'")
    if not isinstance(firmware_data, (bytes, bytearray, memoryview)):
        raise ValueError('SE replay requires the external firmware byte buffer')
    firmware_data = bytes(firmware_data)
    path = Path(path)
    manifest = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(manifest, dict) or set(manifest) != MANIFEST_FIELDS:
        raise ValueError('SE replay manifest must contain exactly the documented fields')
    firmware_hash = _digest(manifest['firmware_sha256'], 'firmware_sha256')
    source_hash = _digest(manifest['source_sha256'], 'source_sha256')
    output_hash = _digest(manifest['output_sha256'], 'output_sha256')
    offset = _integer(manifest['source_offset'], 'source_offset')
    length = _integer(manifest['length'], 'length')
    seed = _integer(manifest['seed'], 'seed')
    replay_mode = _integer(manifest['mode'], 'mode', 15)
    if offset & 3 or not length or length & 3 or offset + length > len(firmware_data):
        raise ValueError('SE replay source range must contain aligned words inside the firmware')
    if replay_mode != 14 or manifest['operation'] != 'decrypt':
        raise ValueError('SE replay supports only the observed mode-14 decrypt operation')
    if hashlib.sha256(firmware_data).hexdigest() != firmware_hash:
        raise ValueError('SE replay firmware SHA-256 mismatch')
    source = firmware_data[offset:offset + length]
    if hashlib.sha256(source).hexdigest() != source_hash:
        raise ValueError('SE replay source SHA-256 mismatch')
    output_name = manifest['output_path']
    if not isinstance(output_name, str) or not output_name.strip():
        raise ValueError('SE replay output_path must name an external file')
    output_path = Path(output_name)
    if not output_path.is_absolute():
        output_path = path.parent / output_path
    output = output_path.read_bytes()
    if len(output) != length:
        raise ValueError('SE replay output length mismatch')
    if hashlib.sha256(output).hexdigest() != output_hash:
        raise ValueError('SE replay output SHA-256 mismatch')
    return _Replay(firmware_hash, offset, source_hash, length, seed, replay_mode,
                   'decrypt', output_hash, source, output)


class SecurityEngine:
    def __init__(self, *, mode='strict', firmware_data=None, replay_manifest=None,
                 base=SE_BASE):
        if mode not in ('strict', 'ui-first'):
            raise ValueError('SE mode must be strict or ui-first')
        if (type(base) is not int or base & 0xFFF or
                not 0 <= base <= 0xFFFFF000):
            raise ValueError('SE base must be a page-aligned 32-bit address')
        self.base = base
        self.mode = mode
        self.replay = (load_replay_manifest(replay_manifest, firmware_data, mode=mode)
                       if replay_manifest is not None else None)
        self.control = 0
        self.seed = None
        self.pending_source = None
        self.replay_index = 0
        self.replay_seed_armed = False
        self.source_writes = 0
        self.output_reads = 0
        self.seed_writes = 0
        self.replayed_words = 0
        self.passthrough_words = 0
        self.completed_replays = 0
        self.restarts = 0

    def _reject(self, address, width, operation, value=None):
        raise Trap(f'Unsupported OT208 SE {operation}: address={address!r}, '
                   f'width={width!r}, value={value!r}, control={self.control:#x}, '
                   f'replay_index={self.replay_index}')

    def _access(self, address, width, operation, value=None):
        if type(address) is not int or type(width) is not int:
            self._reject(address, width, operation, value)
        offset = address - self.base
        # Early native 0x080D695E reads this control field with LDRH.
        if width != 4 and not (operation == 'read' and offset == 0xC0 and width == 2):
            self._reject(address, width, operation, value)
        if offset not in (0xC0, 0xC4, 0xC8, 0xCC, 0xD0):
            self._reject(address, width, operation, value)
        if operation == 'write' and (type(value) is not int or not 0 <= value <= 0xFFFFFFFF):
            self._reject(address, width, operation, value)
        return offset

    @property
    def disabled(self):
        return bool(self.control & 1)

    def _partial_replay(self):
        return (self.replay is not None and
                (self.pending_source is not None or 0 < self.replay_index < self.replay.length // 4))

    def write(self, address, width, value):
        offset = self._access(address, width, 'write', value)
        if offset == 0xC0:
            if value != self.control and self._partial_replay():
                self._reject(address, width, 'control change during partial replay', value)
            self.control = value
            return
        if offset == 0xC8:
            if self.pending_source is not None or self.replay_index:
                self.restarts += 1
            self.seed = value
            self.seed_writes += 1
            self.pending_source = None
            self.replay_index = 0
            self.replay_seed_armed = True
            return
        if offset != 0xC4:
            self._reject(address, width, 'write to output', value)
        if self.pending_source is not None:
            self._reject(address, width, 'source overwrite before output read', value)
        if self.disabled:
            self.replay_seed_armed = False
        elif self.replay is not None:
            if (not self.replay_seed_armed or self.seed != self.replay.seed or
                    self.control & 15 != self.replay.mode):
                self._reject(address, width, 'replay seed/mode guard mismatch', value)
            if self.replay_index >= self.replay.length // 4:
                self._reject(address, width, 'replay source beyond the guarded block', value)
            start = self.replay_index * 4
            expected = int.from_bytes(self.replay._source[start:start + 4], 'little')
            if value != expected:
                self._reject(address, width, 'ordered replay ciphertext mismatch', value)
        self.pending_source = value
        self.source_writes += 1

    def read(self, address, width):
        offset = self._access(address, width, 'read')
        if offset == 0xC0:
            return self.control & (0xFFFF if width == 2 else 0xFFFFFFFF)
        if offset not in (0xCC, 0xD0):
            self._reject(address, width, 'read from write-only field')
        if self.pending_source is None:
            self._reject(address, width, 'output read without a new source word')
        if self.disabled:
            value = self.pending_source
            self.passthrough_words += 1
        else:
            if self.replay is None:
                self._reject(address, width, 'essential enabled cipher output; algorithm UNKNOWN')
            if offset != 0xD0 or self.control & 15 != self.replay.mode:
                self._reject(address, width, 'output outside the guarded decrypt operation')
            start = self.replay_index * 4
            value = int.from_bytes(self.replay._output[start:start + 4], 'little')
            self.replay_index += 1
            self.replayed_words += 1
            if self.replay_index == self.replay.length // 4:
                self.completed_replays += 1
                self.replay_seed_armed = False
        self.pending_source = None
        self.output_reads += 1
        return value

    def snapshot(self):
        return dict(control=self.control, seed=self.seed, disabled=self.disabled,
                    pending_source=self.pending_source is not None,
                    replay_index=self.replay_index, replay_seed_armed=self.replay_seed_armed,
                    source_writes=self.source_writes, output_reads=self.output_reads,
                    seed_writes=self.seed_writes, replayed_words=self.replayed_words,
                    passthrough_words=self.passthrough_words,
                    completed_replays=self.completed_replays, restarts=self.restarts,
                    replay=self.replay.metadata() if self.replay is not None else None,
                    mode=self.mode, algorithm='UNKNOWN',
                    policy=('EMULATOR POLICY: external exact-block compatibility replay'
                            if self.replay is not None else 'strict enabled-cipher boundary'),
                    compatibility_not_authenticity=self.replay is not None)
