"""Run the external OT-311 handoff scanner and verify its intake evidence.

Firmware, reference C, the supplied scanner, and generated extracts stay outside
the repository. Only reviewed metadata belongs in device documentation.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys


REPOSITORY = Path(__file__).resolve().parents[1]
CSV_FILES = (
    'binary_blocks.csv', 'binary_first_256_word_views.csv', 'binary_strings.csv',
    'c_absolute_memory_accesses.csv', 'c_call_tokens.csv',
    'c_decompiler_address_names.csv', 'c_direct_numeric_calls.csv',
    'c_numeric_constants.csv', 'c_string_literals.csv',
)
CATEGORY_COLUMNS = (
    'encoding', 'pattern', 'width_bytes', 'looks_decompiler_generated',
    'prefix', 'address_like_candidate',
)


class ReconError(ValueError):
    """An intake run failed its reproducibility or external-input contract."""


def external_path(path: Path, label: str, *, file: bool = False) -> Path:
    resolved = Path(path).expanduser().resolve()
    if resolved.is_relative_to(REPOSITORY):
        raise ReconError(f'{label} must be outside the repository: {resolved}')
    if file and not resolved.is_file():
        raise ReconError(f'{label} is not a file: {resolved}')
    return resolved


def identity(path: Path) -> dict:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return {'path': str(path), 'filename': path.name,
            'size': path.stat().st_size, 'sha256': digest.hexdigest()}


def verify_manifest(manifest: dict, inputs: dict) -> None:
    for name in ('firmware', 'decompiler_c'):
        observed = manifest.get(name)
        if not isinstance(observed, dict):
            raise ReconError(f'Scanner manifest lacks {name}')
        expected = inputs[name]
        for field in ('size', 'sha256'):
            if observed.get(field) != expected[field]:
                raise ReconError(f'Scanner manifest {name} {field} mismatch')
        try:
            same_path = Path(observed['path']).resolve() == Path(expected['path'])
        except (KeyError, TypeError, ValueError):
            same_path = False
        if not same_path:
            raise ReconError(f'Scanner manifest {name} path mismatch')


def summarize_csv(path: Path) -> dict:
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise ReconError(f'Generated CSV has no header: {path.name}')
        columns = reader.fieldnames
        categories = {name: Counter() for name in CATEGORY_COLUMNS if name in columns}
        count = 0
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ReconError(f'Malformed row in {path.name} at CSV row {count + 2}')
            count += 1
            for name, values in categories.items():
                values[row[name] or 'UNSPECIFIED'] += 1
    return {'rows': count, 'columns': columns,
            'sha256': identity(path)['sha256'],
            'categories': {name: dict(sorted(values.items()))
                           for name, values in categories.items()}}


def report_text(summary: dict) -> str:
    lines = ['# OT-311 reconnaissance intake', '',
             'Generated scanner items are TENTATIVE search leads. Counts and hashes',
             'are CONFIRMED intake metadata; they do not establish CPU, MMIO, GUI,',
             'or input compatibility. No firmware or decompiler text is reproduced.', '',
             '| Input | Bytes | SHA-256 |', '| --- | ---: | --- |']
    for name, item in summary['inputs'].items():
        lines.append(f"| {name} | {item['size']} | `{item['sha256']}` |")
    lines += ['', '| Inventory | Rows |', '| --- | ---: |']
    for name, item in summary['inventories'].items():
        lines.append(f"| {name} | {item['rows']} |")
        for column, counts in item['categories'].items():
            values = ', '.join(f'{key}: {value}' for key, value in counts.items())
            lines.append(f'| {name}: {column} | {values} |')
    lines += ['', 'All original inputs were hashed before and after the scanner run.',
              'The scanner manifest paths, lengths, and hashes match those inputs.',
              'CSV contents and scanner logs remain in this external run directory.', '',
              'Reproduce using the explicit input paths in `summary.json` and a new',
              'external output directory; use the same scanner hash and interpreter.', '']
    return '\n'.join(lines)


def run_recon(*, scanner: Path, firmware: Path, c_path: Path, output: Path) -> dict:
    paths = {name: external_path(path, name, file=True) for name, path in
             (('scanner', scanner), ('firmware', firmware), ('decompiler_c', c_path))}
    output = external_path(output, 'output')
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ReconError('Output must be a new or empty external directory')
    inputs = {name: identity(path) for name, path in paths.items()}
    output.mkdir(parents=True, exist_ok=True)
    generated = output / 'generated'
    command = [sys.executable, str(paths['scanner']), '--firmware',
               str(paths['firmware']), '--c', str(paths['decompiler_c']),
               '--out', str(generated)]
    result = subprocess.run(command, cwd=output, capture_output=True, check=False)
    (output / 'scanner.stdout.txt').write_bytes(result.stdout)
    (output / 'scanner.stderr.txt').write_bytes(result.stderr)
    if result.returncode:
        raise ReconError(f'Scanner exited {result.returncode}; inspect external scanner logs')
    for name, path in paths.items():
        if identity(path) != inputs[name]:
            raise ReconError(f'Input changed during scanner execution: {name}')
    try:
        manifest = json.loads((generated / 'manifest.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ReconError(f'Cannot read generated scanner manifest: {error}') from error
    if not isinstance(manifest, dict):
        raise ReconError('Scanner manifest must be an object')
    verify_manifest(manifest, inputs)
    actual = {path.name for path in generated.glob('*.csv')}
    missing = set(CSV_FILES) - actual
    if missing:
        raise ReconError(f'Missing scanner inventories: {", ".join(sorted(missing))}')
    # Include additional CSVs if a newer supplied scanner produces them.
    inventories = {name: summarize_csv(generated / name) for name in sorted(actual)}
    summary = {'schema': 1, 'scope': 'intake metadata; no runtime milestone accepted',
               'confidence': {'input_identity': 'CONFIRMED',
                              'generated_candidates': 'TENTATIVE',
                              'gui_frame': 'UNKNOWN', 'interactive_key': 'UNKNOWN'},
               'interpreter': {'path': sys.executable, 'version': sys.version},
               'inputs': inputs, 'inventories': inventories}
    (output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n',
                                       encoding='utf-8', newline='\n')
    (output / 'report.md').write_text(report_text(summary), encoding='utf-8', newline='\n')
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scanner', required=True, type=Path)
    parser.add_argument('--firmware', required=True, type=Path)
    parser.add_argument('--c', required=True, type=Path, dest='c_path')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        summary = run_recon(**vars(args))
    except (OSError, ReconError) as error:
        print(f'OT-311 reconnaissance failed: {error}', file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
