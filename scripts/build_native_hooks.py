"""Build the optional CRT-free x64 observer DLL with local MSVC or explicit Zig.

No firmware, compiler download, SDK libraries, Python headers, or runtime CRT is
required. Build metadata records source and output hashes. Source execution has
an automatic Python fallback when this helper has not been built.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src" / "w5200" / "native" / "hooks.c"
OUTPUT = ROOT / "build" / "native"
ABI_VERSION = 1


def cached_build(source=SOURCE, output=OUTPUT):
    """Return metadata only when both current source and DLL are exactly known.

    A loaded DLL cannot be overwritten on Windows. Reusing an identical verified
    build avoids needless linking while another emulator process is running.
    Missing, malformed, stale or modified artifacts never qualify for reuse.
    """
    try:
        metadata = json.loads((output / "build.json").read_text())
        dll = output / "w5200_native.dll"
        if (not isinstance(metadata, dict) or metadata.get("abi") != ABI_VERSION
                or metadata.get("source_sha256") != hashlib.sha256(source.read_bytes()).hexdigest()
                or metadata.get("dll_sha256") != hashlib.sha256(dll.read_bytes()).hexdigest()
                or metadata.get("dll_bytes") != dll.stat().st_size):
            return None
        return metadata
    except (OSError, ValueError, TypeError):
        return None


def find_msvc():
    candidates = []
    found = shutil.which("cl.exe")
    if found:
        candidates.append(Path(found))
    for env_name in ("ProgramFiles(x86)", "ProgramFiles"):
        base = Path(os.environ.get(env_name, "C:/Program Files (x86)"))
        candidates.extend((base / "Microsoft Visual Studio").glob(
            "*/*/VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe"))
    def version(path):
        versions = [tuple(map(int, p.split('.'))) for p in path.parts
                    if re.fullmatch(r'\d+\.\d+\.\d+', p)]
        return versions[-1] if versions else (0,)
    for compiler in sorted(set(candidates), key=version, reverse=True):
        linker = compiler.with_name("link.exe")
        if compiler.is_file() and linker.is_file() and compiler.parent.name.lower() == "x64":
            return compiler, linker
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--optional", action="store_true",
                        help="succeed with a Python fallback when no local MSVC compiler exists")
    parser.add_argument("--zig", type=Path, metavar="PATH",
                        help="use this existing Zig executable instead of discovering MSVC")
    args = parser.parse_args(argv)
    zig = args.zig.resolve() if args.zig is not None else None
    if zig is not None and not zig.is_file():
        parser.error(f"Zig compiler is not an existing file: {zig}")
    if cached_build(SOURCE, OUTPUT) is not None:
        print("Reusing verified native observers: " + str(OUTPUT / "w5200_native.dll"))
        return 0
    if zig is not None:
        toolchain = zig, zig
    else:
        toolchain = find_msvc() if sys.platform == "win32" else None
    if toolchain is None:
        message = "Native observers unavailable: local MSVC x64 compiler/linker not found; Python hooks remain supported."
        if (OUTPUT / "w5200_native.dll").exists():
            parser.error("Existing native DLL failed its source/output hash checks and cannot be rebuilt. "
                         "Refusing to package stale or modified native observers.")
        if args.optional:
            print(message)
            return 0
        parser.error(message)
    compiler, linker = toolchain
    compiler_details = {"compiler_kind": "msvc", "target": "x86_64-windows-msvc"}
    if zig is not None:
        try:
            version = subprocess.run([str(zig), "version"], check=True,
                                     capture_output=True, text=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError) as error:
            parser.error(f"Cannot execute Zig compiler {zig}: {error}")
        compiler_details.update(compiler_kind="zig", compiler_version=version,
                                linker_kind="lld-link")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    obj = OUTPUT / "hooks.obj"
    dll = OUTPUT / "w5200_native.dll"
    if zig is not None:
        commands = [
            [str(zig), "cc", "-target", "x86_64-windows-msvc", "-O2",
             "-fno-stack-protector", "-nostdlib", "-nostdinc", "-c", str(SOURCE), "-o", str(obj)],
            [str(zig), "lld-link", "/NOLOGO", "/DLL", "/NOENTRY", "/NODEFAULTLIB",
             "/MACHINE:X64", "/Brepro", "/OUT:" + str(dll), str(obj)],
        ]
    else:
        commands = [
            [str(compiler), "/nologo", "/O2", "/GS-", "/Zl", "/Brepro", "/c",
             str(SOURCE), "/Fo" + str(obj)],
            [str(linker), "/NOLOGO", "/DLL", "/NOENTRY", "/NODEFAULTLIB",
             "/MACHINE:X64", "/Brepro", "/OUT:" + str(dll), str(obj)],
        ]
    for command in commands:
        subprocess.run(command, check=True)
    metadata = {"abi": ABI_VERSION, "compiler": str(compiler), "linker": str(linker),
        **compiler_details,
        "source": str(SOURCE.relative_to(ROOT)),
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "dll_sha256": hashlib.sha256(dll.read_bytes()).hexdigest(),
        "dll_bytes": dll.stat().st_size, "commands": commands}
    (OUTPUT / "build.json").write_text(json.dumps(metadata, indent=2) + '\n')
    print(dll)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
