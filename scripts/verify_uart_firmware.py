"""Compare a completed UART acquisition with an independently held original.

This verifier reads files only after acquisition. It never repairs, masks or
supplies acquired bytes, and imports no emulator or UART implementation.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys


class VerificationError(ValueError):
    """The input is not a complete, unchanged UART acquisition."""


def compare(acquisition, original, *, sample_limit=32, chunk_size=1024 * 1024):
    """Stream both complete files and count every differing byte position.

    Missing or additional original bytes count as differing positions too.
    ``sample_limit`` bounds only the diagnostic sample, never the comparison.
    A stale/corrupt/incomplete acquisition cannot return MATCH, even if an
    independently held file happens to equal its available prefix.
    """
    if (type(sample_limit) is not int or not 0 <= sample_limit <= 10000
            or type(chunk_size) is not int or not 1 <= chunk_size <= 16 * 1024 * 1024):
        raise ValueError('Expected bounded nonnegative sample limit and positive chunk size')
    directory, original = Path(acquisition).resolve(), Path(original).resolve()
    firmware, manifest_path = directory / 'firmware.bin', directory / 'manifest.json'
    try:
        manifest_bytes = manifest_path.read_bytes()
        manifest = json.loads(manifest_bytes)
    except (OSError, ValueError) as error:
        raise VerificationError(f'Cannot read acquisition manifest: {error}') from error
    if (type(manifest) is not dict or manifest.get('format') != 'uart-acquisition-v1'
            or manifest.get('complete') is not True or manifest.get('status') != 'complete'
            or manifest.get('output') != 'firmware.bin'):
        raise VerificationError('Require a completed UART manifest naming firmware.bin')
    declared = manifest.get('length')
    if (type(declared) is not int or declared <= 0
            or type(manifest.get('completed_bytes')) is not int
            or manifest['completed_bytes'] != declared):
        raise VerificationError('Manifest does not declare every requested byte complete')
    expected_hash = manifest.get('sha256')
    if type(expected_hash) is not str or re.fullmatch('[0-9a-f]{64}', expected_hash) is None:
        raise VerificationError('Manifest must contain the completed acquisition SHA-256')
    try:
        if not firmware.is_file() or firmware.stat().st_size != declared:
            raise VerificationError('Acquired file size differs from completed manifest length')
        if firmware == original or firmware.samefile(original):
            raise VerificationError('Original must be a separate, independently held file')
        acquired_hash, original_hash = sha256(), sha256()
        offset = mismatch_count = acquired_size = original_size = 0
        sample = []
        with firmware.open('rb') as acquired_stream, original.open('rb') as original_stream:
            while True:
                acquired_bytes = acquired_stream.read(chunk_size)
                original_bytes = original_stream.read(chunk_size)
                if not acquired_bytes and not original_bytes:
                    break
                acquired_size += len(acquired_bytes)
                original_size += len(original_bytes)
                acquired_hash.update(acquired_bytes)
                original_hash.update(original_bytes)
                common = min(len(acquired_bytes), len(original_bytes))
                if acquired_bytes != original_bytes:
                    for index in range(common):
                        if acquired_bytes[index] != original_bytes[index]:
                            mismatch_count += 1
                            if len(sample) < sample_limit:
                                sample.append(dict(offset=offset + index,
                                                   acquired=acquired_bytes[index],
                                                   original=original_bytes[index]))
                    extra = max(len(acquired_bytes), len(original_bytes)) - common
                    mismatch_count += extra
                    for index in range(common, min(common + extra, common + sample_limit-len(sample))):
                        sample.append(dict(offset=offset + index,
                                           acquired=acquired_bytes[index] if index < len(acquired_bytes) else None,
                                           original=original_bytes[index] if index < len(original_bytes) else None))
                offset += max(len(acquired_bytes), len(original_bytes))
        if acquired_size != declared or acquired_hash.hexdigest() != expected_hash:
            raise VerificationError('Acquired file failed its completed manifest size/SHA-256 check')
    except OSError as error:
        raise VerificationError(f'Cannot compare complete input files: {error}') from error
    return dict(format='uart-firmware-comparison-v1',
                status='MATCH' if mismatch_count == 0 else 'MISMATCH',
                byte_for_byte_equal=mismatch_count == 0,
                acquisition_directory=str(directory), acquired_file=str(firmware),
                original_file=str(original), declared_acquisition_bytes=declared,
                acquired_bytes=acquired_size, original_bytes=original_size,
                acquired_sha256=acquired_hash.hexdigest(), original_sha256=original_hash.hexdigest(),
                manifest_sha256=sha256(manifest_bytes).hexdigest(),
                mismatch_count=mismatch_count, mismatch_sample=sample,
                mismatch_sample_limit=sample_limit,
                scope='Every byte compared; no repair, substitution or mismatch masking')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--acquisition', type=Path, required=True,
                        help='Directory containing a complete UART manifest and firmware.bin')
    parser.add_argument('--original', type=Path, required=True,
                        help='Independent original image; used only for this final comparison')
    parser.add_argument('--report', type=Path, required=True, help='NEW JSON report file')
    parser.add_argument('--sample-limit', type=int, default=32,
                        help='Maximum reported mismatch positions (default: 32; comparison stays exhaustive)')
    options = parser.parse_args(argv)
    if not 0 <= options.sample_limit <= 10000:
        parser.error('Sample limit must be from 0 to 10000')
    report_path = options.report.resolve()
    if report_path.exists():
        parser.error('Report must be a new file; existing files are never overwritten')
    if report_path in {options.original.resolve(),
                       (options.acquisition / 'firmware.bin').resolve(),
                       (options.acquisition / 'firmware.bin.part').resolve(),
                       (options.acquisition / 'manifest.json').resolve()}:
        parser.error('Report path must differ from all acquisition and original inputs')
    try:
        report = compare(options.acquisition, options.original, sample_limit=options.sample_limit)
        status = 0 if report['byte_for_byte_equal'] else 1
    except (OSError, ValueError) as error:
        report = dict(format='uart-firmware-comparison-v1', status='INVALID_INPUT',
                      byte_for_byte_equal=False, error=str(error))
        status = 2
    try:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with report_path.open('x', encoding='utf-8', newline='\n') as stream:
            json.dump(report, stream, indent=2, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as error:
        print(f'Cannot save comparison report: {error}', file=sys.stderr)
        return 2
    print(json.dumps(report, separators=(',', ':'), allow_nan=False))
    return status


if __name__ == '__main__':
    raise SystemExit(main())
