"""Identify source runs and portable Windows builds in diagnostics."""

from hashlib import file_digest
import json
from pathlib import Path
import re
import subprocess
import sys


_BUILD_RECEIPT = 'build-source.json'
_SOURCE_PATHS = ('src', 'devices', 'profiles', 'run.py', 'pyproject.toml')


def source_identity():
    root = Path(__file__).resolve().parents[2]
    if not (root / '.git').exists():
        return {}
    options = dict(cwd=root, capture_output=True, text=True, timeout=2,
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        revision = subprocess.run(['git', 'rev-parse', 'HEAD'], **options)
        status = subprocess.run(['git', '--no-optional-locks', 'status', '--porcelain', '--', *_SOURCE_PATHS], **options)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    commit = revision.stdout.strip()
    if revision.returncode or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', commit):
        return {}
    return dict(source_revision=commit, source_dirty=bool(status.stdout) if not status.returncode else None)


def build_identity():
    if not getattr(sys, 'frozen', False):
        return source_identity()
    binary = Path(sys.executable)
    result = {'executable': binary.name}
    try:
        identity = json.loads(binary.with_name(_BUILD_RECEIPT).read_text(encoding='utf8'))
        if isinstance(identity, dict):
            revision = identity.get('source_revision')
            if isinstance(revision, str) and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision):
                result['source_revision'] = revision
                if type(identity.get('source_dirty')) is bool:
                    result['source_dirty'] = identity['source_dirty']
    except (OSError, ValueError):
        pass
    try:
        with binary.open('rb') as stream:
            result['executable_sha256'] = file_digest(stream, 'sha256').hexdigest()
    except OSError:
        pass
    return result


if __name__ == '__main__':
    destination = Path(sys.argv[1]) / _BUILD_RECEIPT
    destination.write_text(json.dumps(source_identity(), separators=(',', ':')) + '\n', encoding='utf8')
