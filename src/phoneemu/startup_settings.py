"""Host preferences shared by phones with native startup optimizations."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile

from . import APP_SLUG


MODES = ('original-always', 'no-action', 'optimized-first', 'optimized-always')
DEFAULT_MODE = 'optimized-first'
MODE_LABELS = ('Original firmware defaults every startup', 'No action',
               'Optimized defaults on first startup only', 'Optimized defaults every startup')
PREFERENCES_FILENAME = 'startup-settings.json'


@contextmanager
def apply_setting(device, setting, previous, value, *, original, captions=None, width=1):
    """Yield whether to write and report the change after successful application."""
    changed = previous != value
    yield changed
    if not changed:
        return

    def display(raw_value):
        raw = ('0x' + raw_value.hex() if isinstance(raw_value, bytes)
               else f'{raw_value:#0{2 + width * 2}x}')
        caption = captions.get(raw_value) if captions else None
        return f'{caption} ({raw})' if caption else raw

    preset = 'original defaults' if original else 'optimized defaults'
    print(f'[{device}] Startup optimization ({preset}) | '
          f'{setting}: {display(previous)} -> {display(value)}', flush=True)


def _preference_root():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.config')


def preference_path(device):
    return _preference_root() / APP_SLUG / device / PREFERENCES_FILENAME


def validate_mode(mode):
    if type(mode) is not str or mode not in MODES:
        raise ValueError('Invalid startup optimization mode')
    return mode


def restarts_now(mode):
    return mode in ('original-always', 'optimized-always')


def load_preferences(path, *, legacy=(), default=DEFAULT_MODE):
    validate_mode(default)
    paths = [path]
    root = _preference_root()
    if path.name == PREFERENCES_FILENAME and path.parent.parent == root / APP_SLUG:
        paths.append(root / 'w5200emu' / path.parent.name / path.name)
    for candidate in paths:
        try:
            settings = json.loads(candidate.read_text(encoding='utf8'))
        except FileNotFoundError:
            continue
        break
    else:
        return default
    if type(settings) is dict and set(settings) == {'mode'}:
        return validate_mode(settings['mode'])
    if (type(settings) is dict and settings.keys() <= set(legacy)
            and all(type(value) is bool for value in settings.values())):
        return default
    raise ValueError('Invalid startup settings preferences')


def save_preferences(path, mode, *, replace_file=os.replace):
    validate_mode(mode)
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = tempfile.NamedTemporaryFile(mode='w', encoding='utf8', dir=path.parent, delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            json.dump({'mode': mode}, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        replace_file(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
