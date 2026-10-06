"""Build the independent OT-715 GSM-HR decoder; never compile firmware C.

Use an existing Zig compiler with --zig, or a system C compiler through --cc.
No compiler or decoder dependency is downloaded. Source/output hashes prevent
reuse of stale generated libraries. Windows packages require the x64 DLL.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'src' / 'ot715' / 'native'
OUTPUT = ROOT / 'build' / 'ot715-vox'
ABI = 1
DLL_NAME = 'ot715_vox.dll' if sys.platform == 'win32' else 'libot715_vox.dylib' if sys.platform == 'darwin' else 'libot715_vox.so'


def source_hashes(source=SOURCE):
    files = [source / 'vox_decoder.c', *sorted((source / 'gsmhr').glob('*.c')),
             *sorted((source / 'gsmhr').glob('*.h'))]
    return {path.relative_to(source).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in files}


def source_digest(hashes):
    return hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def cached_build(source=SOURCE, output=OUTPUT):
    try:
        metadata = json.loads((output / 'build.json').read_text())
        library = output / DLL_NAME
        hashes = source_hashes(source)
        if (metadata.get('abi') == ABI and metadata.get('library') == DLL_NAME
                and metadata.get('sources') == hashes
                and metadata.get('source_sha256') == source_digest(hashes)
                and metadata.get('library_sha256') == hashlib.sha256(library.read_bytes()).hexdigest()
                and metadata.get('library_bytes') == library.stat().st_size):
            return metadata
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zig', type=Path, help='existing Zig executable; builds x64 Windows DLL on Windows')
    parser.add_argument('--cc', help='existing C compiler executable (default: cc on non-Windows)')
    args = parser.parse_args(argv)
    if args.zig and args.cc:
        parser.error('choose one compiler')
    if cached_build() is not None:
        print('Reusing verified OT715 VOX decoder: ' + str(OUTPUT / DLL_NAME))
        return 0
    compiler = str(args.zig.resolve()) if args.zig else args.cc or (shutil.which('cc') if sys.platform != 'win32' else None)
    if not compiler:
        parser.error('OT715 VOX requires an existing C compiler. Use --zig PATH or --cc PATH; no guessed audio fallback exists.')
    if args.zig and not args.zig.is_file():
        parser.error('Zig compiler does not exist: ' + compiler)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    library = OUTPUT / DLL_NAME
    sources = [SOURCE / 'vox_decoder.c', *sorted((SOURCE / 'gsmhr').glob('*.c'))]
    command = [compiler]
    if args.zig:
        command += ['cc']
        if sys.platform == 'win32':
            command += ['-target', 'x86_64-windows-gnu']
    command += ['-O2', '-fwrapv', '-std=c99', '-shared']
    if sys.platform != 'win32':
        command += ['-fPIC', '-fvisibility=hidden']
    if sys.platform == 'win32' and not args.zig:
        command += ['-Wl,--no-insert-timestamp']
    command += [*map(str, sources), '-o', str(library)]
    subprocess.run(command, check=True)
    hashes = source_hashes()
    version = subprocess.run([compiler, 'version' if args.zig else '--version'],
                             capture_output=True, text=True, check=True).stdout.strip()
    metadata = dict(abi=ABI, compiler=compiler, compiler_version=version, command=command,
                    sources=hashes, source_sha256=source_digest(hashes),
                    library_sha256=hashlib.sha256(library.read_bytes()).hexdigest(),
                    library_bytes=library.stat().st_size, library=DLL_NAME)
    (OUTPUT / 'build.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print(library)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
