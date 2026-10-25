"""Build the optional Python stable-ABI OT756 clock-history validator locally.

No firmware/reference inputs or compiler downloads are used. Missing headers or
toolchains may retain the Python validator with --optional. A stale generated
library is never silently reused.
"""
import argparse
import struct
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import sysconfig

from build_native_hooks import find_msvc

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'src'/'ot756'/'native'/'clock_history.c'
OUTPUT = ROOT/'build'/'ot756-clock'
LIBRARY = 'ot756_clock_history.dll'
METADATA = 'clock-history-build.json'
ABI = 1


def runtime_supported():
    return (sys.platform == 'win32' and sys.implementation.name == 'cpython'
            and struct.calcsize('P') == 8 and sys.version_info >= (3, 11)
            and not sysconfig.get_config_var('Py_GIL_DISABLED')
            and 't' not in getattr(sys, 'abiflags', ''))


def cached_build(source=SOURCE, output=OUTPUT):
    if not runtime_supported():
        return None
    try:
        metadata = json.loads((output/METADATA).read_text(encoding='utf-8'))
        library = output/LIBRARY
        if (type(metadata) is dict and type(metadata.get('abi')) is int
                and metadata.get('abi') == ABI and metadata.get('limited_api') == '0x030b0000'
                and metadata.get('source_sha256') == hashlib.sha256(source.read_bytes()).hexdigest()
                and metadata.get('library') == LIBRARY
                and metadata.get('library_sha256') == hashlib.sha256(library.read_bytes()).hexdigest()
                and metadata.get('library_bytes') == library.stat().st_size):
            return metadata
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zig', type=Path, help='existing Zig executable instead of local MSVC')
    parser.add_argument('--optional', action='store_true')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    output = args.output.resolve()
    zig = args.zig.resolve() if args.zig else None
    if zig is not None and not zig.is_file():
        parser.error('Zig executable does not exist: '+str(zig))
    if not runtime_supported():
        message = 'Optional OT756 clock-history validator requires Windows x64 CPython3.11+ with the GIL enabled.'
        if args.optional:
            print(message+' Python validation remains supported.')
            return 0
        parser.error(message)
    if cached_build(SOURCE, output) is not None:
        print('Reusing verified OT756 clock-history validator: '+str(output/LIBRARY))
        return 0
    include = Path(sysconfig.get_path('include'))
    python_lib = Path(sys.base_prefix)/'libs'/'python3.lib'
    toolchain = (zig, zig) if zig else find_msvc() if sys.platform == 'win32' else None
    available = (toolchain is not None and (include/'Python.h').is_file() and python_lib.is_file())
    if not available:
        message = 'Optional OT756 clock-history validator unavailable: Windows x64 CPython3.11+ headers/import library and a local compiler are required.'
        if (output/LIBRARY).exists():
            parser.error('Existing OT756 clock-history validator failed identity checks and cannot be rebuilt. '+message)
        if args.optional:
            print(message+' Python validation remains supported.')
            return 0
        parser.error(message)
    output.mkdir(parents=True, exist_ok=True)
    compiler, linker = toolchain
    obj, library = output/'clock_history.obj', output/LIBRARY
    if zig:
        commands = [
            [str(zig), 'cc', '-target', 'x86_64-windows-gnu', '-O2', '-fno-stack-protector',
             '-DPy_LIMITED_API=0x030B0000', '-I'+str(include), '-c', str(SOURCE), '-o', str(obj)],
            [str(zig), 'lld-link', '/NOLOGO', '/DLL', '/NOENTRY', '/NODEFAULTLIB', '/MACHINE:X64',
             '/Brepro', '/OUT:'+str(library), str(obj), str(python_lib)]]
        version = subprocess.run([str(zig), 'version'], check=True, capture_output=True, text=True).stdout.strip()
    else:
        commands = [[str(compiler), '/nologo', '/O2', '/GS-', '/Zl', '/Brepro', '/c',
                     '/DPy_LIMITED_API=0x030B0000', '/I'+str(include), str(SOURCE), '/Fo'+str(obj)],
                    [str(linker), '/NOLOGO', '/DLL', '/NOENTRY', '/NODEFAULTLIB', '/MACHINE:X64',
                     '/Brepro', '/OUT:'+str(library), str(obj), str(python_lib)]]
        version = None
    for command in commands:
        subprocess.run(command, check=True)
    metadata = dict(abi=ABI, limited_api='0x030b0000', library=LIBRARY,
        source=str(SOURCE.relative_to(ROOT)), source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        library_sha256=hashlib.sha256(library.read_bytes()).hexdigest(), library_bytes=library.stat().st_size,
        compiler=str(compiler), compiler_kind='zig' if zig else 'msvc', compiler_version=version,
        python_include=str(include), python_import_library=str(python_lib), commands=commands)
    (output/METADATA).write_text(json.dumps(metadata, indent=2)+'\n', encoding='utf-8')
    print(library)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
