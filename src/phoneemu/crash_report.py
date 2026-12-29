"""Small, standalone crash reports kept separate from local runtime captures."""

from collections import deque
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sys
from tempfile import NamedTemporaryFile
from traceback import extract_tb
from uuid import uuid4

from . import APP_NAME, __version__
from .artifacts import user_data_root


_CONTEXT_NUMBERS = ('seq', 'address', 'width', 'size', 'value', 'pc', 'lr', 'sp', 'cpsr',
                    'task', 'tcb', 'irq', 'quanta', 'tick', 'time', 'elapsed_ticks', 'thumb')
_CONTEXT_LABELS = ('category', 'event', 'operation', 'direction', 'task', 'mode')
_COUNTERS = ('quanta', 'time', 'virtual_ticks', 'requested_instructions', 'instruction_entries')


def report_directory():
    root = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path.cwd()
    return root / 'crashreports'


def _recent_context(rows):
    # Keep structural context, leaving out free-form messages, input and payload fields.
    return [dict(
        {name: row[name] for name in _CONTEXT_NUMBERS if type(row.get(name)) in (int, bool)},
        **{name: row[name][:80] for name in _CONTEXT_LABELS if isinstance(row.get(name), str)})
        for row in deque(rows, maxlen=32) if isinstance(row, dict)]


def _guest_context(machine, trace):
    context = {}
    cpu = getattr(machine, 'cpu', None)
    if callable(getattr(cpu, 'snapshot', None)):
        try:
            snapshot = cpu.snapshot()
        except Exception as error:
            context['cpu_snapshot_error'] = type(error).__name__
        else:
            registers = snapshot.get('registers', ())
            if len(registers) == 16:
                names = [*(f'r{index}' for index in range(13)), 'sp', 'lr', 'pc']
                context['cpu'] = dict(zip(names, registers), cpsr=snapshot.get('cpsr'))
    if machine is not None:
        profile = getattr(machine, 'profile', None)
        variant = getattr(profile, 'variant', None)
        if isinstance(variant, str):
            context['variant'] = variant
        context['counters'] = {name: value for name in _COUNTERS
                               if type(value := getattr(machine, name, None)) is int}
        context['milestones'] = {name: passed for name, passed in getattr(machine, 'milestones', {}).items()
                                 if type(passed) is bool}
        context['recent_blocks'] = [dict(address=address, size=size) for address, size in
                                    deque(getattr(machine, 'recent_blocks', ()), maxlen=32)]
        board = getattr(machine, 'board', None)
        accesses = getattr(board, 'transactions', getattr(board, 'accesses', ()))
        context['recent_mmio'] = _recent_context(accesses)
    trace = trace if trace is not None else getattr(machine, 'trace', None)
    context['recent_events'] = _recent_context(getattr(trace, 'recent', ()))
    return context


def _write_report(directory, filename, contents):
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / filename
    temporary = None
    try:
        with NamedTemporaryFile('w', encoding='utf8', dir=directory, suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            file.write(contents)
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return destination


def _announce(message):
    try:
        print(f'[{APP_NAME}] {message}', flush=True)
    except (OSError, ValueError):
        pass  # A closed diagnostic stream must not change the original error.


def save_crash_report(machine_id, error, *, machine=None, firmware=None, trace=None, phase='execution'):
    """Write one UTF-8 JSON report for a failure without changing emulator state."""
    try:
        now = datetime.now(timezone.utc)
        image = getattr(machine, 'firmware', None)
        image_path = getattr(image, 'path', None) or firmware
        fingerprint = getattr(machine, 'firmware_sha256', None) or getattr(image, 'sha256', None)
        keys = dict(
            schema_version=1, application=APP_NAME, version=__version__, created_utc=now.isoformat(),
            machine=machine_id, phase=phase,
            host=dict(os=platform.system(), architecture=platform.machine(), python=platform.python_version(),
                      packaged=bool(getattr(sys, 'frozen', False))),
            firmware=dict(name=Path(image_path).name if image_path else None, sha256=fingerprint),
            error=dict(type=type(error).__name__ if isinstance(error, Exception) else None,
                       message=str(error)[:4000],
                       stack=[dict(file=Path(frame.filename).name, line=frame.lineno, function=frame.name)
                              for frame in extract_tb(getattr(error, '__traceback__', None), limit=-24)]))
        try:
            keys['guest'] = _guest_context(machine, trace)
        except Exception as capture_error:
            keys['guest'] = {'capture_error': type(capture_error).__name__}
        contents = json.dumps(keys, indent=2, ensure_ascii=True) + '\n'
        filename = f'{now:%Y%m%dT%H%M%SZ}-{machine_id or "launcher"}-{uuid4().hex[:12]}.json'
        try:
            path = _write_report(report_directory(), filename, contents)
        except OSError:
            path = _write_report(user_data_root() / 'crashreports', filename, contents)
    except Exception as report_error:
        _announce(f'Could not write a crash report ({type(report_error).__name__}).')
        return None
    _announce(f'Crash report: {path.absolute()}')
    return path
