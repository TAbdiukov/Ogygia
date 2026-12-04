"""Host preferences shared by phones with native startup optimizations."""
import json
import os
from pathlib import Path
import tempfile


MODES = ('original-always', 'no-action', 'optimized-first', 'optimized-always')
DEFAULT_MODE = 'optimized-first'
MODE_LABELS = ('Original firmware defaults every startup', 'No action',
               'Optimized defaults on first startup only', 'Optimized defaults every startup')


def preference_path(device):
    root = Path(os.environ.get('LOCALAPPDATA') or Path.home() / '.config')
    return root / 'w5200emu' / device / 'startup-settings.json'


def validate_mode(mode):
    if type(mode) is not str or mode not in MODES:
        raise ValueError('Invalid startup optimization mode')
    return mode


def restarts_now(mode):
    return mode in ('original-always', 'optimized-always')


def load_preferences(path, *, legacy=(), default=DEFAULT_MODE):
    validate_mode(default)
    try:
        settings = json.loads(path.read_text(encoding='utf8'))
    except FileNotFoundError:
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
