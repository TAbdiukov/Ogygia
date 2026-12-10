"""Configure only this project's unsigned Windows launcher for Unicorn.

PyInstaller's stock bootloader declares Control Flow Guard. Unicorn 2.1.4's
setjmp/longjmp execution path is incompatible with that process policy.
This changes the generated application's declaration, never system settings,
DLLs, firmware, or installed PyInstaller bootloaders. Apply before code signing.
Upstream documentation recommends compiling a bootloader with --no-cfg:
https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#windows-executables-and-control-flow-guard-cfg
"""
from pathlib import Path
import argparse
import hashlib
import json
import pefile


def configure(mode, package_dir=None, *, ot208=False):
    root=Path(__file__).resolve().parent.parent
    if mode not in ('debug', 'release'):
        raise ValueError('Launcher mode must be debug or release')
    name = f'ogygia-ot208-{mode}' if ot208 else f'ogygia-{mode}'
    package = Path(package_dir) if package_dir is not None else root / 'dist' / name
    path = package / f'{name}.exe'
    before=path.read_bytes()
    pe=pefile.PE(data=before)
    if pe.FILE_HEADER.Machine != 0x8664:
        raise ValueError('This compatibility declaration is validated only for x86-64 Windows')
    security=pe.OPTIONAL_HEADER.DATA_DIRECTORY[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_SECURITY']]
    if security.VirtualAddress or security.Size:
        raise ValueError('Configure the unsigned launcher before code signing')
    original=pe.OPTIONAL_HEADER.DllCharacteristics
    pe.OPTIONAL_HEADER.DllCharacteristics=original & ~0x4000
    pe.OPTIONAL_HEADER.CheckSum=pe.generate_checksum()
    after=pe.write()
    if len(after) != len(before):
        raise ValueError('Unexpected executable size change')
    verified=pefile.PE(data=after)
    if verified.OPTIONAL_HEADER.DllCharacteristics != original & ~0x4000:
        raise ValueError('Launcher compatibility declaration validation failed')
    path.write_bytes(after)
    report=dict(executable=path.name,reason='Unicorn 2.1.4 native longjmp requires a process without CFG',
                operation='Clear only generated unsigned launcher IMAGE_DLLCHARACTERISTICS_GUARD_CF; update PE checksum',
                system_settings_changed=False,original_dll_characteristics=hex(original),
                final_dll_characteristics=hex(verified.OPTIONAL_HEADER.DllCharacteristics),
                sha256_before=hashlib.sha256(before).hexdigest(),sha256_after=hashlib.sha256(after).hexdigest())
    (path.parent/'launcher-compatibility.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['debug','release'])
    parser.add_argument('--package-dir',type=Path,help='Explicit clean package directory, e.g. a staged build')
    parser.add_argument('--ot208', action='store_true', help='Configure the standalone OT-208 launcher')
    args=parser.parse_args()
    configure(args.mode, args.package_dir, ot208=args.ot208)
