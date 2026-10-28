"""Firmware acquisition with repeated complete-block reads and durable evidence.

The reader callback MUST bind its reply to the requested address/count, validate
the target protocol's framing/checksum and reject duplicates/stale replies. This
module sees successful byte strings, not packets; independent calls must cause
independent target reads. Host hashes protect saved data, not the UART wire.

Acquisition always creates a new output directory. There is deliberately no
resume mode: cached data is never silently trusted against a different target.
"""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path


class AcquisitionError(RuntimeError):
    """The requested bytes could not be acquired with the required agreement."""


@dataclass(frozen=True)
class AcquisitionConfig:
    start: int
    length: int
    block_size: int = 256
    reads: int = 3
    max_attempts: int = 5

    def __post_init__(self):
        if any(type(value) is not int for value in (
                self.start, self.length, self.block_size, self.reads, self.max_attempts)):
            raise ValueError('Acquisition parameters must be integers')
        if not 0 <= self.start < 2**32 or not 0 < self.length <= 2**32-self.start:
            raise ValueError('Acquisition range must fit the 32-bit address space')
        if self.block_size < 1:
            raise ValueError('block_size must be positive')
        if not 2 <= self.reads <= self.max_attempts:
            raise ValueError('Require at least two reads and max_attempts >= reads')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _save_manifest(path, document):
    temporary = path.with_name(path.name + '.tmp')
    with temporary.open('w', encoding='utf-8', newline='\n') as stream:
        json.dump(document, stream, indent=2, allow_nan=False)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _record(stream, event):
    stream.write(json.dumps(event, separators=(',', ':'), allow_nan=False) + '\n')
    stream.flush()


def acquire(reader, output_dir, config, *, progress=None, metadata=None):
    """Acquire a range into a new directory and return its completed manifest.

    ``reader(address, count) -> bytes`` must perform a fresh, protocol-validated
    target read on every call. Exceptions are failed attempts, never votes.
    At least ``reads`` valid samples are required. A complete observed block
    must have a strict majority of valid samples and at least two matches.
    Attempts, including failures, are bounded by ``max_attempts`` per block.

    ``progress`` optionally receives a dict after each accepted block. Outputs
    remain ``firmware.bin.part`` on failure or interruption; only a fully
    acquired, locally revalidated file is promoted to ``firmware.bin``.
    All artifacts contain target data/evidence and must stay outside commits.
    """
    if not isinstance(config, AcquisitionConfig):
        raise TypeError('config must be AcquisitionConfig')
    metadata = {} if metadata is None else metadata
    # Reject unserializable metadata before creating any acquisition artifacts.
    json.dumps(metadata, allow_nan=False)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=False)
    part = output / 'firmware.bin.part'
    final = output / 'firmware.bin'
    manifest_path = output / 'manifest.json'
    document = dict(format='uart-acquisition-v1', complete=False, status='acquiring',
                    started_at=_now(), start=config.start, length=config.length,
                    block_size=config.block_size, required_reads=config.reads,
                    max_attempts=config.max_attempts, completed_bytes=0,
                    total_attempts=0, blocks=[], metadata=metadata,
                    attempt_log='attempts.jsonl', output=part.name,
                    integrity='Native checks belong to the reader; repeated whole-block '
                              'agreement detects independent errors. Host SHA-256 checks '
                              'stored bytes, not systematic target errors.')
    _save_manifest(manifest_path, document)
    next_checkpoint = 1024 * 1024
    try:
        with part.open('xb') as stream, (output / 'attempts.jsonl').open(
                'x', encoding='utf-8', newline='\n') as journal:
            offset = 0
            while offset < config.length:
                address = config.start + offset
                count = min(config.block_size, config.length-offset)
                samples = Counter()
                valid_reads = 0
                block = dict(offset=offset, address=address, size=count,
                             attempts=0, valid_reads=0, matching_reads=0)
                document['current_block'] = block
                accepted = None
                for attempt in range(1, config.max_attempts+1):
                    block['attempts'] = attempt
                    document['total_attempts'] += 1
                    event = dict(offset=offset, address=address, size=count, attempt=attempt)
                    try:
                        raw = reader(address, count)
                        if not isinstance(raw, bytes) or len(raw) != count:
                            raise AcquisitionError('Reader returned a non-bytes or wrong-length block')
                    except Exception as error:
                        event.update(status='error', error_type=type(error).__name__, error=str(error))
                        _record(journal, event)
                        continue
                    valid_reads += 1
                    samples[raw] += 1
                    candidate, matches = samples.most_common(1)[0]
                    block.update(valid_reads=valid_reads, matching_reads=matches)
                    event.update(status='sample', sha256=sha256(raw).hexdigest())
                    _record(journal, event)
                    if valid_reads >= config.reads and matches >= 2 and matches*2 > valid_reads:
                        accepted = candidate
                        break
                if accepted is None:
                    raise AcquisitionError(
                        f'No whole-block agreement at 0x{address:08X}: '
                        f'{valid_reads} valid reads in {block["attempts"]} attempts')
                stream.write(accepted)
                stream.flush()
                os.fsync(stream.fileno())
                block['sha256'] = sha256(accepted).hexdigest()
                document['blocks'].append(block.copy())
                offset += count
                document['completed_bytes'] = offset
                document.pop('current_block', None)
                _record(journal, dict(status='accepted', **block))
                if offset >= next_checkpoint:
                    _save_manifest(manifest_path, document)
                    next_checkpoint = offset + 1024 * 1024
                if progress is not None:
                    progress(dict(**block, completed_bytes=offset, total_bytes=config.length))
        # Re-read actual on-disk bytes, validating each accepted block and the
        # exact length before computing the final file hash.
        digest = sha256()
        with part.open('rb') as stream:
            for block in document['blocks']:
                raw = stream.read(block['size'])
                if len(raw) != block['size'] or sha256(raw).hexdigest() != block['sha256']:
                    raise AcquisitionError('Saved output failed its block hash verification')
                digest.update(raw)
            if stream.read(1):
                raise AcquisitionError('Saved output has unexpected trailing bytes')
        document.update(sha256=digest.hexdigest(), finished_at=_now())
        try:
            os.replace(part, final)
            document.update(complete=True, status='complete', output=final.name)
            _save_manifest(manifest_path, document)
        except BaseException:
            # A failure to record completion must not leave an apparent final
            # output behind, including a signal delivered immediately after
            # the rename itself. Existing directories were refused at entry.
            if final.exists() and not part.exists():
                os.replace(final, part)
            raise
    except BaseException as error:
        document.update(complete=False, status='interrupted' if isinstance(error, KeyboardInterrupt)
                        else 'failed', finished_at=_now(), output=part.name,
                        error_type=type(error).__name__, error=str(error))
        _save_manifest(manifest_path, document)
        raise
    return document
