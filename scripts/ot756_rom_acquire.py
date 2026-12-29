"""Read the mapped OT-756 image over a native diagnostic UART on loopback."""

from __future__ import annotations

import argparse
from contextlib import closing
from dataclasses import dataclass
from hashlib import file_digest, sha256
import ipaddress
import json
import math
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
import time

from alcatel_serial_backup import record
from dump_ot756_uart import TCPTransport
from ot756_campaign.receipts import campaign_lock
from ot756_uart_protocol import BAUD_SELECTORS, DiagnosticLink, ProtocolError
from ot756_uart_rpc import DiagnosticReader, MAX_BLOCK, RPCError


@dataclass(frozen=True)
class Profile:
    banks: tuple[tuple[int, int], ...]
    chunk_size: int
    baud_selector: int

    @property
    def image_size(self):
        return sum(size for _, size in self.banks)

    def ranges(self, offset, length):
        ranges = []
        bank_offset = 0
        for base, size in self.banks:
            start = max(offset, bank_offset)
            end = min(offset + length, bank_offset + size)
            if start < end:
                ranges.append(dict(address=base + start - bank_offset, image_offset=start,
                                   length=end - start))
            bank_offset += size
        return ranges


PROFILES = {'ot756': Profile(((0x02800000, 0x800000), (0x03800000, 0x800000)), MAX_BLOCK, 0x1E)}
FORMAT = 'ot756-rom-acquisition-v1'
COPY_BUFFER = 1024 * 1024
SAMPLE_CHUNKS = 3


def loopback(value):
    host, separator, port = value.rpartition(':')
    try:
        address = ipaddress.ip_address(host.removeprefix('[').removesuffix(']'))
        if separator and address.is_loopback and port.isascii() and port.isdecimal() and 0 < int(port) < 65536:
            return f'[{address}]:{int(port)}' if address.version == 6 else f'{address}:{int(port)}'
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('Use a numeric loopback IP and port, such as 127.0.0.1:19568')


def integer(value):
    try:
        return int(value, 0)
    except ValueError as error:
        raise argparse.ArgumentTypeError('Expected a decimal or 0x-prefixed integer') from error


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError('Acquisition wall-time cap reached')
    return seconds


class RecordedTCP(TCPTransport):
    def __init__(self, endpoint, timeout, deadline, settle, transcript):
        self.deadline = deadline
        self.timeout = timeout
        self.settle = settle
        self.transcript = transcript
        super().__init__(endpoint, min(timeout, remaining(deadline)))

    def read(self, size, timeout):
        data = super().read(size, min(timeout, remaining(self.deadline)))
        if data:
            record(self.transcript, 'RX', data)
        return data

    def write(self, data):
        self.socket.settimeout(min(self.timeout, remaining(self.deadline)))
        super().write(data)
        record(self.transcript, 'TX', data)

    def set_baudrate(self, baud):
        if remaining(self.deadline) <= self.settle:
            raise TimeoutError('Acquisition wall-time cap is shorter than the remaining handshake settle')
        super().set_baudrate(baud)


class ReadSession:
    def __init__(self, options, profile, deadline, transcript):
        self.options = options
        self.profile = profile
        self.deadline = deadline
        self.transcript = transcript
        self.transport = None
        self.reader = None

    def connect(self):
        options = self.options
        self.transport = RecordedTCP(options.tcp, options.timeout, self.deadline,
                                     options.handshake_settle, self.transcript)
        link = DiagnosticLink(self.transport, timeout=options.timeout)
        link.handshake(selector=self.profile.baud_selector, settle=options.handshake_settle)
        self.reader = DiagnosticReader(link, verify_checksum=True)

    def close(self):
        if self.transport is not None:
            self.transport.close()
        self.transport = self.reader = None

    def read(self, address, count):
        for attempt in range(1, self.options.attempts + 1):
            remaining(self.deadline)
            try:
                if self.reader is None:
                    self.connect()
                return self.reader.read_block(address, count)
            except (OSError, ProtocolError, RPCError) as error:
                if not isinstance(error, RPCError):
                    # An unfinished link exchange can have a late reply. Retry only
                    # after a new connection completes native negotiation.
                    self.close()
                if attempt == self.options.attempts:
                    raise RuntimeError(f'Read at 0x{address:08x} failed after {attempt} attempts: {error}') from error
                print(f'Retry {attempt} at 0x{address:08x} after {error}', file=sys.stderr, flush=True)


def save_json(path, document):
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', newline='\n', prefix=path.name + '.',
                                dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(document, stream, indent=2, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def planned_blocks(ranges, chunk_size):
    offset = 0
    for entry in ranges:
        for position in range(0, entry['length'], chunk_size):
            size = min(chunk_size, entry['length'] - position)
            yield offset, entry['address'] + position, size
            offset += size


def verify_prefix(path, state, length, chunk_size, *, complete):
    offset = state['offset']
    size = path.stat().st_size
    max_size = length if complete else offset + chunk_size
    if not offset <= size <= min(length, max_size):
        raise ValueError('Acquisition file size is inconsistent with the resume offset')
    digest = sha256()
    with path.open('rb') as stream:
        count = offset
        while count:
            data = stream.read(min(count, COPY_BUFFER))
            if not data:
                raise ValueError('Acquisition ended before the recorded offset')
            digest.update(data)
            count -= len(data)
    if digest.hexdigest() != state['sha256']:
        raise ValueError('Acquisition prefix does not match the resume SHA-256')
    return digest


def compare_image(path, reference, reference_offset, length, expected_sha256, reference_sha256):
    acquired_hash, reference_hash = sha256(), sha256()
    first = None
    with path.open('rb') as image, reference.open('rb') as original:
        original.seek(reference_offset)
        for position in range(0, length, COPY_BUFFER):
            size = min(length - position, COPY_BUFFER)
            data, expected = image.read(size), original.read(size)
            if len(data) != size or len(expected) != size:
                raise ValueError('Acquisition or reference ended during final comparison')
            acquired_hash.update(data)
            reference_hash.update(expected)
            if first is None and data != expected:
                first = reference_offset + position + next(
                    i for i, (a, b) in enumerate(zip(data, expected)) if a != b)
        if image.read(1) or acquired_hash.hexdigest() != expected_sha256:
            raise ValueError('Acquisition changed before final comparison')
        original.seek(0)
        if file_digest(original, 'sha256').hexdigest() != reference_sha256:
            raise ValueError('Reference changed during acquisition')
    return dict(status='MATCH' if first is None else 'MISMATCH',
                reference_range_sha256=reference_hash.hexdigest(), first_mismatching_offset=first)


def check_output_paths(directory, reference, paths):
    if directory.is_symlink():
        raise ValueError('The output directory must not be a symbolic link')
    for path in paths:
        if path.is_symlink() or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1 or
                                                   path.samefile(reference))):
            raise ValueError(f'Unsafe acquisition path {path}')


def acquire(options, profile, ranges, length, started, deadline):
    directory, reference = options.output, options.reference
    part, final = directory / 'firmware.bin.part', directory / 'firmware.bin'
    resume, sidecar = directory / 'resume.json', directory / 'firmware.bin.json'
    transcript_path = directory / 'uart-transcript.log'
    if reference.stat().st_size != profile.image_size:
        raise ValueError(f'Reference must be exactly {profile.image_size} bytes')
    with reference.open('rb') as stream:
        reference_digest = file_digest(stream, 'sha256').hexdigest()
    plan = dict(profile=options.profile, endpoint=options.tcp, ranges=ranges, length=length,
                chunk_size=profile.chunk_size, reference_sha256=reference_digest)
    if not options.resume:
        directory.mkdir(parents=True)
    check_output_paths(directory, reference, (part, final, resume, sidecar, transcript_path,
                                              directory / '.campaign-running'))
    with campaign_lock(directory):
        if sidecar.exists():
            raise ValueError('The acquisition already has its final sidecar')
        if options.resume:
            state = json.loads(resume.read_text(encoding='utf-8'))
            offset = state['offset']
            if (state['format'] != FORMAT or state['plan'] != plan or type(offset) is not int or
                    (offset != length and offset not in {block[0] for block in planned_blocks(ranges, profile.chunk_size)}) or
                    type(state['elapsed_seconds']) not in (int, float) or
                    not math.isfinite(state['elapsed_seconds']) or state['elapsed_seconds'] < 0):
                raise ValueError('Resume parameters do not match this profile, reference, endpoint or range')
            if final.exists() and (offset != length or part.exists()):
                raise ValueError('Final image conflicts with the incomplete acquisition')
        else:
            state = dict(format=FORMAT, plan=plan, offset=0, elapsed_seconds=0, sha256=sha256().hexdigest())
            save_json(resume, state)
        offset = state['offset']
        image = final if final.exists() else part
        if offset == 0 and not image.exists():
            image.touch(exist_ok=False)
        digest = verify_prefix(image, state, length, profile.chunk_size, complete=image == final)
        previous_elapsed = state['elapsed_seconds']
        sample = None
        if offset < length:
            with (part.open('r+b') as stream, transcript_path.open('a', encoding='utf-8') as transcript,
                  closing(ReadSession(options, profile, deadline, transcript)) as session):
                stream.truncate(offset)
                stream.seek(offset)
                session.connect()
                sample_start = time.monotonic()
                last_notice = sample_start
                sample_chunks = 0
                for position, address, size in planned_blocks(ranges, profile.chunk_size):
                    if position < offset:
                        continue
                    data = session.read(address, size)
                    if stream.write(data) != len(data):
                        raise OSError('Short write to acquisition file')
                    stream.flush()
                    os.fsync(stream.fileno())
                    digest.update(data)
                    completed = position + size
                    now = time.monotonic()
                    state.update(offset=completed, elapsed_seconds=previous_elapsed + now - started,
                                 sha256=digest.hexdigest())
                    save_json(resume, state)
                    sample_chunks += 1
                    if sample is None and (sample_chunks == SAMPLE_CHUNKS or completed == length):
                        sample = dict(bytes=completed - offset, seconds=max(time.monotonic() - sample_start, 1e-9))
                        last_notice = -math.inf
                    if sample is not None and (now - last_notice >= 1 or completed == length):
                        eta = (length - completed) * sample['seconds'] / sample['bytes']
                        print(f'{completed}/{length} bytes verified | ETA {eta:.1f} s', file=sys.stderr, flush=True)
                        last_notice = now
        comparison = compare_image(image, reference, options.offset, length, state['sha256'], reference_digest)
        if image == part:
            os.replace(part, final)
        receipt = dict(format=FORMAT, **plan, elapsed_seconds=previous_elapsed + time.monotonic() - started,
                       sha256=state['sha256'], timing_sample=sample, comparison=comparison)
        save_json(sidecar, receipt)
        return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=sorted(PROFILES), default='ot756')
    parser.add_argument('--tcp', type=loopback, required=True)
    parser.add_argument('--output', type=Path, help='New directory, or the same directory with --resume')
    parser.add_argument('--reference', type=Path, default=os.environ.get('OT756_FIRMWARE'))
    parser.add_argument('--offset', type=integer, default=0, help='File offset in the original image')
    parser.add_argument('--length', type=integer, help='Acquisition size in bytes, defaulting to the rest of the image')
    parser.add_argument('--timeout', type=float, default=60, help='Deadline per native exchange in seconds')
    parser.add_argument('--wall-seconds', type=float, default=12 * 3600, help='Total client time cap in seconds')
    parser.add_argument('--handshake-settle', type=float, default=5, help='Quiet time before the probe ACK in seconds')
    parser.add_argument('--attempts', type=int, default=3, help='Maximum read/checksum attempts per chunk')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--resume', action='store_true')
    mode.add_argument('--probe-only', action='store_true', help='Negotiate diagnostics without issuing an RPC')
    mode.add_argument('--dry-run', action='store_true', help='Print address ranges without opening the endpoint')
    options = parser.parse_args(argv)
    profile = PROFILES[options.profile]
    length = profile.image_size - options.offset if options.length is None else options.length
    if not 0 <= options.offset < options.offset + length <= profile.image_size:
        parser.error('Range must lie inside the profile image')
    if (not all(math.isfinite(value) and value > 0 for value in (options.timeout, options.wall_seconds)) or
            not math.isfinite(options.handshake_settle) or not 0 <= options.handshake_settle <= 3600 or
            options.attempts < 1):
        parser.error('Require positive time caps/attempts and a settle time of 0 to 3600 seconds')
    ranges = profile.ranges(options.offset, length)
    if options.dry_run:
        print(json.dumps(dict(profile=options.profile, ranges=ranges, size=length, chunk_size=profile.chunk_size)))
        return 0
    if options.output is None or (not options.probe_only and options.reference is None):
        parser.error('--output is required, and acquisition also needs --reference or OT756_FIRMWARE')
    started = time.monotonic()
    deadline = started + options.wall_seconds
    try:
        if options.probe_only:
            options.output.mkdir(parents=True)
            with (options.output / 'uart-transcript.log').open('x', encoding='utf-8') as transcript:
                with closing(ReadSession(options, profile, deadline, transcript)) as session:
                    session.connect()
            print(f'PROBE OK | {BAUD_SELECTORS[profile.baud_selector]} baud')
            return 0
        receipt = acquire(options, profile, ranges, length, started, deadline)
        comparison = receipt['comparison']
        if comparison['status'] == 'MATCH':
            print(f'MATCH | {length} bytes | SHA-256 {receipt["sha256"]}')
            return 0
        print(f'MISMATCH | first ROM offset 0x{comparison["first_mismatching_offset"]:08x} | SHA-256 {receipt["sha256"]}')
        return 2
    except KeyboardInterrupt:
        print('Interrupted. Resume from the last verified chunk.', file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        print(f'Acquisition failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
