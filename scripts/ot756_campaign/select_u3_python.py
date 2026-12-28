"""Select a Windows campaign interpreter without launching firmware or a receiver."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
REQUIRED_VERSION = '3.15'
VERSION = ('import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}"); '
           'sys.exit(sys.implementation.name != "cpython")')
DRIVER = 'import sys; import check_ot756_wap_udp; print(sys.executable)'


def run_probe(command, environment):
    try:
        return subprocess.run(command, env=environment, capture_output=True, text=True,
                              check=False, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return None


def registered_pythons(environment):
    launcher = shutil.which('py.exe')
    if launcher:
        listing = run_probe([launcher, '-0p'], environment)
        if listing and listing.returncode == 0:
            for line in listing.stdout.splitlines():
                match = re.fullmatch(r'\s*-\S+(?:\s+\*)?\s+(.+\.exe)\s*', line, re.IGNORECASE)
                if match:
                    yield match[1]


def select(root, environment, bootstrap, *, require_driver=True):
    environment = environment.copy()
    environment.pop('PYTHONHOME', None)
    venv = root / '.venv'
    site = venv / 'Lib' / 'site-packages'
    config = venv / 'pyvenv.cfg'
    match = None
    if config.is_file():
        match = re.search(r'(?m)^version\s*=\s*(\d+\.\d+)', config.read_text(encoding='utf-8'))
    workspace_version = match[1] if match and site.is_dir() else None
    base = [str(root / 'src'), str(root / 'scripts')]
    inherited = [path for path in environment.get('PYTHONPATH', '').split(os.pathsep) if path]
    inherited = [path for path in inherited if Path(path).resolve() != site.resolve()]
    override = environment.get('OGYGIA_PYTHON')
    active = environment.get('VIRTUAL_ENV')
    active_python = [str(Path(active) / 'Scripts' / 'python.exe')] if active else []
    candidates = ([override] if override else
                  [*active_python, str(venv / 'Scripts' / 'python.exe'),
                   *registered_pythons(environment), bootstrap])

    probed = set()
    for candidate in candidates:
        executable = shutil.which(candidate)
        if not executable or os.path.normcase(executable) in probed:
            continue
        probed.add(os.path.normcase(executable))
        clean = environment | {'PYTHONPATH': os.pathsep.join(base)}
        version = run_probe([executable, '-c', VERSION], clean)
        if not version or version.returncode:
            continue
        numeric = version.stdout.strip()
        if numeric != REQUIRED_VERSION:
            continue
        paths = base + ([str(site)] if numeric == workspace_version else [])
        if not require_driver:
            return executable, os.pathsep.join(paths)
        for python_path in dict.fromkeys(map(os.pathsep.join, (paths, paths + inherited))):
            probe = run_probe([executable, '-c', DRIVER], environment | {'PYTHONPATH': python_path})
            if probe and probe.returncode == 0 and probe.stdout.strip():
                return probe.stdout.splitlines()[-1], python_path
    return None


def main():
    args = sys.argv[1:]
    inspect_only = args and (args[0] in ('status', 'summarize', '-h', '--help') or '--dry-run' in args)
    require_driver = not inspect_only
    selected = select(ROOT, os.environ, sys.executable, require_driver=require_driver)
    if selected:
        print('|'.join(selected))
        return 0
    override = os.environ.get('OGYGIA_PYTHON')
    detail = ' with the campaign dependencies installed' if require_driver else ''
    source = f'OGYGIA_PYTHON ({override}) does not point to' if override else 'Could not find'
    print(f'Error: {source} CPython {REQUIRED_VERSION}{detail}. '
          'Set up the repository .venv or set OGYGIA_PYTHON to its python.exe.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
