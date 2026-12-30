"""Small, standalone crash reports kept separate from local runtime captures."""

from collections import deque
from datetime import datetime, timezone
from functools import partial
import json
from pathlib import Path
import platform
import sys
from tempfile import NamedTemporaryFile
from traceback import walk_tb
from uuid import uuid4

from . import APP_NAME, __version__
from .artifacts import user_data_root
from .build_identity import build_identity


_CONTEXT_NUMBERS = ('seq', 'address', 'width', 'size', 'value', 'access', 'pc', 'lr', 'sp', 'cpsr',
                    'return_pc', 'task', 'tcb', 'irq', 'mode', 'quanta', 'tick', 'time',
                    'emulated_time', 'elapsed_ticks', 'repeat', 'iterations', 'known', 'passed', 'thumb')
_CONTEXT_LABELS = ('category', 'event', 'name', 'operation', 'direction', 'task', 'mode', 'state', 'time_unit')
_COUNTERS = ('quanta', 'time', 'virtual_ticks', 'requested_instructions', 'instruction_entries')
_LAUNCH_OPTIONS = ('headless', 'max_quanta', 'quantum', 'stop_at', 'realtime', 'deterministic', 'tick_hz',
                   'fresh_nvram', 'read_only_nvram', 'no_storage', 'storage_read_only',
                   'sim', 'enable_internet', 'startup_settings', 'mute')
_PROFILE_OPTIONS = ('variant', 'mode', 'quantum', 'cpu_work_scale', 'cpu_slice_divisor', 'ticks_per_quantum',
                    'frame_interval', 'free_counter_ratio', 'timer0_board_clock', 'nor_deadline_clock',
                    'factory_resource_fallback', 'reset_cause', 'sim_inserted', 'serial_cable',
                    'enable_cyberpoint', 'rom_library_hle', 'virtual_reset_remap',
                    'counter_ticks_per_opportunity', 'virtual_frame_timebase', 'virtual_epoch_policy',
                    'fast_nor', 'large_java_heap', 'large_openwave_heap', 'virtual_sound',
                    'instructions_per_tick', 'poll_limit', 'sim_policy', 'nvram_policy', 'dsp_policy')
_LG_OPTIONS = {
    'boot': ('format', 'entry', 'image_base', 'thumb'),
    'scheduler': ('quantum', 'realtime_quantum', 'stack_alignment'),
    'timer': ('tick_hz', 'quanta_per_tick', 'enabled'),
    'cpu': ('native_hooks', 'halfword_policy', 'thumb_bx_pc_policy'),
    'mmio': ('poll_limit', 'shared_handshake', 'dsp_init_completion', 'native_audio_worker'),
    'display': ('scale', 'width', 'height', 'bpp'),
    'nvram': ('fresh', 'read_only'),
    'audio': ('enabled', 'playback'),
}


def _settings(values, names):
    # Only selected scalar options belong in a shareable report.
    settings = {}
    for name in names:
        value = values.get(name)
        if type(value) in (bool, int, str):
            settings[name] = value[:120] if isinstance(value, str) else value
    return settings


def crash_reporter(machine_id, args):
    launch = _settings(vars(args), _LAUNCH_OPTIONS)
    for name in ('load_state', 'input_script', 'wap_udp_adapter', 'wap_udp_replay'):
        if getattr(args, name, None):
            launch[f'{name}_supplied'] = True
    return partial(save_crash_report, machine_id, firmware=args.firmware, launch=launch)


def report_directory():
    root = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path.cwd()
    return root / 'crashreports'


def _recent_context(rows):
    # Keep structural context, leaving out free-form messages, input and payload fields.
    return [dict(
        {name: row[name] for name in _CONTEXT_NUMBERS
         if type(row.get(name)) in (int, bool) or name == 'value' and name in row and row[name] is None},
        **{name: row[name][:80] for name in _CONTEXT_LABELS if isinstance(row.get(name), str)})
        for row in deque(rows, maxlen=32) if isinstance(row, dict)]


def _collect(context, name, read):
    try:
        value = read()
    except Exception as error:
        context.setdefault('unavailable', {})[name] = type(error).__name__
    else:
        if value:
            context[name] = value


def _registers(cpu):
    snapshot = cpu.snapshot()
    names = [*(f'r{index}' for index in range(13)), 'sp', 'lr', 'pc']
    return dict(zip(names, snapshot['registers'], strict=True), cpsr=snapshot['cpsr'])


def _runtime(machine, cpu):
    profile = getattr(machine, 'profile', None)
    runtime = _settings(vars(profile) if profile is not None else {}, _PROFILE_OPTIONS)
    config = getattr(machine, 'config', {})
    for section, names in _LG_OPTIONS.items():
        if settings := _settings(config.get(section, {}), names):
            runtime[section] = settings
    flash = getattr(machine, 'flash', None)
    if type(read_only := getattr(flash, 'read_only', None)) is bool:
        runtime['storage_read_only'] = read_only
        runtime['storage_backed'] = getattr(flash, 'path', None) is not None
    sim = getattr(machine, 'sim_card', None) or getattr(getattr(machine, 'sim', None), 'card', None)
    if type(inserted := getattr(sim, 'inserted', None)) is bool:
        runtime['sim_inserted'] = inserted
    for key, value in (('timing_mode', getattr(machine, 'timing_mode', None)),
                       ('cpu_model', getattr(getattr(cpu, 'model', None), 'backend_model', None))):
        if isinstance(value, str):
            runtime[key] = value
    hooks = getattr(cpu, 'native_hooks', None)
    if hooks is not None:
        _collect(runtime, 'native_hooks', lambda: _settings(hooks.snapshot(), (
            'requested', 'backend', 'abi', 'alignment', 'pending_code', 'sparse_code', 'cached_mmio')))
    return runtime


def _mmio_history(machine):
    board = getattr(machine, 'board', None)
    if board is not None:
        return getattr(board, 'transactions', getattr(board, 'accesses', ()))
    bus = getattr(machine, 'devices', None)
    if callable(getattr(bus, 'recorded_accesses', None)):
        return bus.recorded_accesses()
    return (dict(row, operation='write') for row in getattr(bus, 'writes', ()) if isinstance(row, dict))


def _guest_context(machine, trace):
    context = {}
    cpu = getattr(machine, 'cpu', None)
    if callable(getattr(cpu, 'snapshot', None)):
        _collect(context, 'cpu', lambda: _registers(cpu))
    if machine is not None:
        profile = getattr(machine, 'profile', None)
        variant = getattr(profile, 'variant', None)
        if isinstance(variant, str):
            context['variant'] = variant
        context['counters'] = {name: value for name in _COUNTERS
                               if type(value := getattr(machine, name, None)) is int}
        for method, name in (('instruction_clock', 'instruction_admissions'), ('device_clock', 'device_clock_ticks')):
            if callable(read := getattr(machine, method, None)):
                try:
                    context['counters'][name] = read()
                except Exception as error:
                    context.setdefault('unavailable', {})[name] = type(error).__name__
        context['milestones'] = {name: passed for name, passed in getattr(machine, 'milestones', {}).items()
                                 if type(passed) is bool}
        _collect(context, 'runtime', lambda: _runtime(machine, cpu))
        _collect(context, 'recent_blocks', lambda: [dict(address=address, size=size) for address, size in
                 deque(getattr(machine, 'recent_blocks', ()), maxlen=32)])
        _collect(context, 'recent_mmio', lambda: _recent_context(_mmio_history(machine)))
    trace = trace if trace is not None else getattr(machine, 'trace', None)
    _collect(context, 'recent_events', lambda: _recent_context(getattr(trace, 'recent', ())))
    return context


def _error_details(error):
    def describe(exception):
        frames = deque(walk_tb(getattr(exception, '__traceback__', None)), maxlen=24)
        return dict(type=type(exception).__name__ if isinstance(exception, BaseException) else None,
                    message=str(exception)[:4000],
                    stack=[dict(module=frame.f_globals.get('__name__'), file=Path(frame.f_code.co_filename).name,
                                line=line, function=frame.f_code.co_name) for frame, line in frames])

    result = describe(error)
    chain, seen = [], {id(error)}
    for _ in range(3):
        if not isinstance(error, BaseException):
            break
        cause = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
        if cause is None or id(cause) in seen:
            break
        chain.append(describe(cause))
        seen.add(id(cause))
        error = cause
    if chain:
        result['causes'] = chain
    return result


def _write_report(directory, filename, contents):
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / filename
    temporary = None
    try:
        with NamedTemporaryFile('w', encoding='utf8', errors='backslashreplace', newline='\n',
                                dir=directory, suffix='.tmp', delete=False) as file:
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


def save_crash_report(machine_id, error, *, machine=None, firmware=None, trace=None, phase='execution', launch=None):
    """Write one UTF-8 JSON report for a failure without changing emulator state."""
    try:
        now = datetime.now(timezone.utc)
        image = getattr(machine, 'firmware', None)
        image_path = getattr(image, 'path', None) or firmware
        fingerprint = getattr(machine, 'firmware_sha256', None) or getattr(image, 'sha256', None)
        firmware_details = dict(name=Path(image_path).name if image_path else None, sha256=fingerprint)
        for field in ('base', 'payload_offset', 'format'):
            if type(value := getattr(image, field, None)) in (str, int):
                firmware_details[field] = value
        keys = dict(
            schema_version=1, application=APP_NAME, version=__version__, created_utc=now.isoformat(),
            machine=machine_id, phase=phase,
            host=dict(os=platform.system(), architecture=platform.machine(), python=platform.python_version(),
                      packaged=bool(getattr(sys, 'frozen', False)),
                      unicorn=getattr(sys.modules.get('unicorn'), '__version__', None),
                      python_jit=bool(getattr(sys, '_jit', None) and sys._jit.is_enabled())),
            firmware=firmware_details,
            error=_error_details(error))
        if launch:
            keys['launch'] = launch
        _collect(keys, 'build', build_identity)
        _collect(keys, 'guest', lambda: _guest_context(machine, trace))
        contents = json.dumps(keys, indent='\t', separators=(',', ':'), ensure_ascii=False) + '\n'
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
