"""Original-contact VOX throughput, exact-state and SDL continuity evidence.

Supply the external supported firmware and an original Sounds save state. A
copied runtime may be selected for honest before/after runs; its actual source
and libraries are hashed, never substituted or exempted from codec provenance.
Outputs, compiled observer and captures belong under ignored artifacts/.
"""
from __future__ import annotations

import argparse
import cProfile
from collections import Counter, deque
import ctypes
import hashlib
import json
import io
import os
from pathlib import Path
import statistics
import pstats
import subprocess
import sys
import time
from types import SimpleNamespace
import wave

ROOT = Path(__file__).resolve().parents[1]
CAPTURE_C = r'''
#include <stdint.h>
#include <string.h>
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif
typedef struct { unsigned char *data; uint64_t capacity;
    volatile uint64_t used; volatile uint32_t overflow; } capture_state;
API void postmix_capture(void *userdata, unsigned char *stream, int length) {
    capture_state *s = userdata;
    if (!s || length <= 0) return;
    uint64_t at = s->used;
    if ((uint64_t)length > s->capacity-at) { s->overflow=1; return; }
    memcpy(s->data+at, stream, (size_t)length); s->used=at+(uint64_t)length;
}
'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fast_counters(machine):
    """Diagnostic-only counts, excluded from the architectural contract."""
    counts = {f'{name}.{field}': int(getattr(obj, field))
        for name in ('irq_gate_reads', 'dsp_read_cache', 'mailbox_reads', 'lcd_writes',
                     'repeat_writes', 'poll_reads', 'snapshot_latch')
        if (obj := getattr(machine, name, None)) is not None
        for field in ('fast_reads', 'status_fast_reads', 'fast_writes', 'bulk_writes',
                      'cooperative_yields', 'native_reads') if hasattr(obj, field)}
    cache = getattr(getattr(machine, 'poll_reads', None), 'cache', None)
    fragment = getattr(cache, '_fragment_transport', None)
    if fragment is not None:
        counts['mmio_cache.fragment_consumed'] = int(fragment[0].consumed)
    gui = getattr(getattr(machine, 'display', None), '_gui_write_counter', None)
    if gui is not None:
        counts['gui_writes.native_writes'] = int(gui.accepted)
    return counts


def lcd_identity(machine):
    """Include complete LCD observation state beside the historical CPU contract."""
    bus, display = machine.lcd_bus, machine.display
    return dict(bus=bus.snapshot(), partial=dict(bus._partial),
        gram_sha256=digest(canonical(sorted(bus.gram.items()))),
        packed_pixels_sha256=digest(bytes(display.lcd_raw)),
        pixel_coverage_sha256=digest(canonical(sorted(display.lcd_written_pixels))),
        dirty_rows=sorted(display.dirty_rows), display=display.snapshot())


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def lcd_contract_digest(value):
    """Preserve the numeric-key snapshot ordering across JSON round trips."""
    restored = dict(value)
    if isinstance(value.get('bus'), dict):
        bus = restored['bus'] = dict(value['bus'])
        for field in ('registers', 'widths'):
            if isinstance(bus.get(field), dict):
                bus[field] = {int(key) if type(key) is str and key.isdecimal()
                    and str(int(key)) == key else key: item for key, item in bus[field].items()}
    return digest(canonical(restored))


def runtime_identity(root):
    paths = [*sorted((root/'src').rglob('*.py')),
             *sorted((root/'src').rglob('*.c')), *sorted((root/'src').rglob('*.h')),
             *sorted((root/'scripts').glob('*.py'))]
    for directory in (root/'devices', root/'profiles'):
        paths.extend(sorted(directory.rglob('*.json')))
        paths.extend(sorted(directory.rglob('*.toml')))
    for directory in (root/'build/native', root/'build/ot715-vox', root/'build/ot715-lcd',
                      root/'src/phoneemu/native', root/'src/w5200/native',
                      root/'src/ot715/native'):
        for pattern in ('*.dll', '*.so', '*.dylib', 'build.json', 'lcd-observer-build.json'):
            paths.extend(sorted(directory.glob(pattern)))
    return {str(p.relative_to(root)): digest(p.read_bytes()) for p in paths}


def compare_contracts(before, after):
    keys = before.keys() | after.keys()
    changed = sorted(k for k in keys if before.get(k) != after.get(k))
    return dict(equal=not changed, changed_fields=changed)


def media_passed(media, *, complete):
    prefix = (media.get('accepted_native_frames', 0) > 0 and media.get('correct_resource')
        and media.get('correct_prefix') and media.get('correct_sample_rate') and not media.get('errors')
        and media.get('output_error') is None and media.get('cancellations') == 0)
    return bool(prefix and (not complete or media.get('complete_resource')
        and media.get('starts') == 1 and media.get('eof') and media.get('phase') == 'idle'))


def producer_timing(deliveries, sample_rate, buffer_frames):
    if len(deliveries) < 2:
        return dict(keeps_realtime=False)
    first, last = deliveries[0], deliveries[-1]
    board = (last['board']-first['board'])*3/5200
    wall = last['wall']-first['wall']
    # This is a measurement tolerance, not added playback buffering or a
    # changed emulated deadline. Exclude startup and allow two host callbacks.
    slack = 2*buffer_frames/sample_rate
    return dict(board_seconds=board, wall_seconds=wall,
        process_seconds=last['process']-first['process'],
        median_interval_seconds=statistics.median(b['wall']-a['wall'] for a,b in zip(deliveries,deliveries[1:])),
        boundary_slack_seconds=slack, keeps_realtime=wall <= board+slack)


def continuity(actual, chunks):
    """Exclude startup padding; require the entire submitted stream unchanged.

    Exact full-stream matching handles genuine source silence without guessing
    that every zero sample is an underrun. Fragment positions are diagnostic
    only when the complete expected stream cannot be found contiguously.
    """
    expected = b''.join(chunks)
    start = actual.find(expected) if expected else -1
    clean = (start >= 0 and not any(actual[:start])
             and not any(actual[start+len(expected):]))
    positions, gaps, cursor, previous = [], [], 0, None
    for index, chunk in enumerate(chunks):
        if not any(chunk):
            positions.append(None)  # Silence has no unique acoustic position.
            continue
        position = actual.find(chunk, cursor)
        positions.append(None if position < 0 else position//2)
        if position < 0:
            continue
        if previous is not None:
            prior_index, prior_position = previous
            expected_distance = sum(len(c) for c in chunks[prior_index:index])
            gaps.append((position-prior_position-expected_distance)//2)
        previous, cursor = (index, position), position+len(chunk)
    positive = [g for g in gaps if g > 0]
    initial_pad = start//2 if clean else None
    if initial_pad is None:
        first = next(((i, p) for i, p in enumerate(positions) if p is not None), None)
        if first is not None:
            index, position = first
            candidate = max(0, position-sum(len(c)//2 for c in chunks[:index]))
            if not any(actual[:candidate*2]):
                initial_pad = candidate
    return dict(complete_contiguous=clean,
                initial_pad_samples=initial_pad,
                expected_samples=len(expected)//2, actual_samples=len(actual)//2,
                expected_sha256=digest(expected), actual_sha256=digest(actual),
                ongoing_gap_count=0 if clean else len(positive),
                ongoing_gap_samples=0 if clean else sum(positive),
                max_ongoing_gap_samples=0 if clean else max(positive, default=0),
                exact_nonsilent_chunks_found=sum(p is not None for p in positions),
                nonsilent_chunks=sum(any(c) for c in chunks),
                fragment_positions=positions)


class QuietTrace:
    categories = frozenset()
    deferred_events = True  # Explicit passive contract: this sink has no effects.

    def __init__(self, *args, **kwargs):
        self.recent = deque(maxlen=0)

    def __call__(self, *args, **kwargs):
        pass

    def close(self):
        pass


class PhaseClock:
    """Reproducible host-clock input for elapsed-policy equivalence only."""
    def __init__(self):
        self.calls = 0

    def __call__(self):
        index = self.calls
        self.calls += 1
        return (index*3_000_000_000+5199)//5200


class NativeCapture:
    class State(ctypes.Structure):
        _fields_ = [('data', ctypes.c_void_p), ('capacity', ctypes.c_uint64),
                    ('used', ctypes.c_uint64), ('overflow', ctypes.c_uint32)]

    def __init__(self, audio, directory, zig):
        import pygame
        audio._open_mixer()
        mixer_format = audio._mixer.get_init()
        if mixer_format != (audio.sample_rate, -16, 1):
            raise RuntimeError(f'Postmix requires mono signed16 at {audio.sample_rate} Hz, got {mixer_format}')
        source, library = directory/'postmix-capture.c', directory/'postmix-capture.dll'
        source.write_text(CAPTURE_C)
        target = ['-target', 'x86_64-windows-gnu'] if sys.platform == 'win32' else []
        subprocess.run([str(zig), 'cc', *target, '-O2', '-shared', str(source), '-o', str(library)], check=True)
        self.library = ctypes.CDLL(str(library))
        self.buffer = ctypes.create_string_buffer(audio.sample_rate*2*240)
        self.state = self.State(ctypes.addressof(self.buffer), len(self.buffer), 0, 0)
        self.callback_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)
        self.callback = ctypes.cast(self.library.postmix_capture, self.callback_type)
        self.mixer = ctypes.CDLL(str(Path(pygame.__file__).parent/'SDL2_mixer.dll'))
        self.mixer.Mix_SetPostMix.argtypes = [self.callback_type, ctypes.c_void_p]
        self.mixer.Mix_SetPostMix(self.callback, ctypes.byref(self.state))
        self.identity = dict(source_sha256=digest(CAPTURE_C.encode()),
            library_sha256=digest(library.read_bytes()), mixer_format=mixer_format)

    def close(self):
        self.mixer.Mix_SetPostMix(self.callback_type(), None)
        if self.state.overflow:
            raise RuntimeError('Native postmix capture overflowed')
        return self.buffer.raw[:self.state.used]


def open_window(machine, settings):
    """Exercise the real product window, including normal capture defaults."""
    from ot715.window import OT715Window
    window = OT715Window(machine.display, machine.keypad, scale=machine.profile.scale,
        sim=machine.sim_card, host_settings=settings)
    try:
        backend = window.pg.display.get_driver()
        if backend in ('dummy', 'offscreen'):
            raise RuntimeError('Window validation requires an actual display backend')
        window.set_cyberpoint_enabled(machine.profile.enable_cyberpoint)
        machine.display.dump_frames = True
        return window, dict(type=type(window).__qualname__, backend=backend,
            dump_frames=machine.display.dump_frames)
    except BaseException:
        window.close()
        raise


def capture(args):
    tool_identity = digest(Path(__file__).read_bytes())
    args.output, args.firmware, args.checkpoint = (p.resolve() for p in
        (args.output, args.firmware, args.checkpoint))
    runtime = args.runtime_root.resolve()
    for name in ('validate_ot715_milestones.py','trace_ot715_ringtone_preview.py','inspect_ot715_ringtones.py'):
        if not (runtime/'scripts'/name).is_file():
            raise ValueError(f'Copied runtime lacks required original helper: {name}')
    sys.path[:0] = [str(runtime/'src'), str(runtime/'scripts')]
    requested_video_driver = os.environ.get('SDL_VIDEODRIVER')
    from dataclasses import replace
    import validate_ot715_milestones as milestones
    from trace_ot715_ringtone_preview import selected_ringtone, route_capture
    from inspect_ot715_ringtones import inventory
    from ot715.machine import OT715Machine
    from ot715.profile import load_profile
    from ot715.state import dispose
    from phoneemu.savestates import load_state
    # The original contact helper defaults to a dummy display. Window runs
    # retain an explicit caller choice or let SDL select the actual desktop.
    if args.window and requested_video_driver is None:
        os.environ.pop('SDL_VIDEODRIVER', None)
    origins = {name: str(Path(module.__file__).resolve()) for name, module in sys.modules.items()
        if module is not None and getattr(module, '__file__', None)
        and (name.split('.')[0] in ('ot715','phoneemu') or name in
             ('validate_ot715_milestones','trace_ot715_ringtone_preview','inspect_ot715_ringtones'))}
    if any(not Path(path).is_relative_to(runtime) for path in origins.values()):
        raise RuntimeError('A runtime dependency was imported outside the selected runtime')

    if args.output.exists():
        raise ValueError('Preserve previous evidence: output must be a new directory')
    identity = runtime_identity(runtime)
    profile = replace(load_profile(None), sim_inserted=True)
    if args.trace is None:
        quiet = QuietTrace()
    else:
        from phoneemu.trace import Trace
        quiet = Trace(args.output, args.trace)
    template = OT715Machine(args.firmware, trace=quiet, profile=profile,
        output_dir=args.output.parent/(args.output.name+'-loader'), fresh_nvram=True,
        audio_config={'enabled': True, 'playback': False})
    try:
        machine = load_state(template, args.checkpoint)
    finally:
        dispose(template)
    machine.flash.path, machine.display.output_dir = args.output/'phone.nv', args.output
    route_capture(machine.host_audio, args.output)
    milestones.Trace = lambda *unused, **ignored: quiet
    options = SimpleNamespace(firmware=args.firmware, config=None, sound_diagnostics=None,
        quantum=None, host_config=None, host_set=['timing_mode=deterministic', 'native_poll_cache=true'],
        nvram=machine.flash.path, trace=args.trace or '', timeout=args.timeout, max_quanta=500000)
    # The production tracer has already created the case directory. Contact
    # instrumentation owns a separate new directory in that mode.
    contact_output = args.output if args.trace is None else args.output/'contacts'
    run = milestones.Run(options, contact_output, profile=profile, machine=machine)
    for obj in (machine, *vars(machine).values()):
        if hasattr(obj, 'trace'):
            obj.trace = quiet
    # Contact observers are needed only for native press/release consumption.
    # Their screenshots are outside the timed playback interval.
    catalogue = inventory(args.firmware.read_bytes())
    wanted = args.ringtone+'.VOX'
    target = next(i for i, r in enumerate(catalogue['resources']) if r['filename'] == wanted)
    current = selected_ringtone(machine, catalogue)['index']
    count = target-current
    for index in range(abs(count)):
        run.contact('down' if count > 0 else 'up', f'contact-{index+1}')
    if selected_ringtone(machine, catalogue)['filename'] != wanted:
        raise RuntimeError('Original physical selection differs')
    for name in ('hooks', 'return_hooks', 'home_return_hooks', 'release_return_hooks',
                 'splash_return_hooks', 'language_return_hooks', 'language_init_return_hooks'):
        group = getattr(run, name)
        for hook in list(group.values()) if isinstance(group, dict) else list(group):
            machine.uc.hook_del(hook)
        group.clear()
    audio = machine.host_audio
    audio.config.update(playback=args.mode == 'realtime', wav_dump=False)
    controlled_clock = None
    if args.mode == 'policy-equivalence':
        from phoneemu.timing import HostTickClock
        if machine.host_clock is not None and machine.host_clock.armed or machine._board_tick_debt:
            raise ValueError('Elapsed-policy equivalence requires an unanchored deterministic checkpoint')
        controlled_clock = PhaseClock()
        machine.host_clock = HostTickClock('5200/3', clock_ns=controlled_clock)
    machine.configure_host(dict(run.settings,
        timing_mode='realtime' if args.mode == 'policy-equivalence' else args.mode))
    native = NativeCapture(audio, args.output, args.zig) if args.mode == 'realtime' else None
    window, window_identity = open_window(machine, run.settings) if args.window else (None, None)
    raw_chunks, host_chunks, deliveries = [], [], []
    profiler = cProfile.Profile() if args.profile_attribution else None
    profile_started = False
    # Method identity is part of native MMIO admission. Wrapping read/write to
    # count slow accesses would disable the paths being profiled, so retain the
    # product's original callbacks and use cProfile alone for attribution.
    append, emit = audio.firmware_pcm_append, audio._emit
    counter_window = {}
    origin, process_origin = time.perf_counter(), time.process_time()

    def observe_append(pcm, sample_rate, **kwargs):
        nonlocal profile_started
        if kwargs['channel'] == 'ot715-vox':
            if profiler is not None and not profile_started:
                profiler.enable()
                profile_started = True
            raw_chunks.append(bytes(pcm))
            deliveries.append(dict(board=machine.time, wall=time.perf_counter()-origin,
                process=time.process_time()-process_origin, frames=len(pcm)//2, sample_rate=sample_rate,
                postmix_cursor=None if native is None else native.state.used//2))
        result = append(pcm, sample_rate, **kwargs)
        if kwargs['channel'] == 'ot715-vox':
            counts = fast_counters(machine)
            counter_window.setdefault('first', counts)
            counter_window['last'] = counts
        if profiler is not None and kwargs['channel'] == 'ot715-vox' and stream.eof:
            profiler.disable()
        return result

    def observe_emit(pcm, **kwargs):
        if kwargs['channel'] == 'ot715-vox':
            host_chunks.append(bytes(pcm))
        return emit(pcm, **kwargs)

    audio.firmware_pcm_append, audio._emit = observe_append, observe_emit
    start_time = machine.time
    stream = machine.dsp_mailbox.guard.vox_stream
    initial_starts = stream.starts
    initial_cancelled = stream.cancelled
    success, error = False, None
    try:
        while True:
            if time.perf_counter()-origin > args.timeout:
                raise RuntimeError('Timed playback budget exhausted')
            if args.mode != 'realtime':
                if machine.time >= start_time+args.phases:
                    break
            elif stream.starts > initial_starts and stream.phase == 'idle' and stream.inflight is None and not audio._pcm_streams:
                break
            if machine.run(1, ui=window) != 'budget_exhausted':
                raise RuntimeError('Firmware stopped during bounded playback')
        success = True
    except Exception as exc:
        error = str(exc)
    finally:
        if window is not None:
            window.close()
    elapsed, process_elapsed = time.perf_counter()-origin, time.process_time()-process_origin
    if profiler is not None:
        profiler.disable()
        profiler.dump_stats(str(args.output/'attribution.prof'))
        buffer = io.StringIO()
        for order in ('cumulative', 'tottime'):
            pstats.Stats(profiler, stream=buffer).sort_stats(order).print_stats(80)
        (args.output/'attribution.txt').write_text(buffer.getvalue())
    contract = dict(guest=milestones.guest_identity(machine), dsp=machine.dsp_mailbox.snapshot(),
        raw_pcm_sha256=digest(b''.join(raw_chunks)), raw_pcm_samples=sum(map(len, raw_chunks))//2,
        host_pcm_sha256=digest(b''.join(host_chunks)), host_pcm_samples=sum(map(len, host_chunks))//2)
    if controlled_clock is not None:
        contract['controlled_elapsed_policy'] = dict(clock=machine.host_clock.snapshot(),
            clock_calls=controlled_clock.calls, board_tick_debt=machine._board_tick_debt,
            virtual_clock=machine.virtual_clock.snapshot())
    media = dict(accepted_native_frames=len(raw_chunks), correct_resource=False,
        correct_prefix=False, complete_resource=False, errors=list(audio.errors),
        input_sample_rates=sorted({row['sample_rate'] for row in deliveries}),
        correct_sample_rate=bool(deliveries) and all(row['sample_rate'] == 8000 for row in deliveries))
    if stream.descriptor is not None:
        from ot715.vox_codec import decode
        plan = stream.plan()
        full_pcm = decode(plan.encoded_frames, plan.frame_flags).pcm
        raw_pcm = b''.join(raw_chunks)
        media.update(filename=plan.filename, expected_frames=plan.frame_count,
            expected_samples=len(full_pcm)//2, expected_pcm_sha256=digest(full_pcm),
            correct_resource=plan.filename == wanted,
            correct_prefix=bool(raw_pcm) and raw_pcm == full_pcm[:len(raw_pcm)],
            complete_resource=raw_pcm == full_pcm,
            starts=stream.starts-initial_starts, cancellations=stream.cancelled-initial_cancelled,
            eof=stream.eof, phase=stream.phase, output_error=stream.output_error)
    actual = native.close() if native else b''
    if actual:
        with wave.open(str(args.output/'postmix.wav'), 'wb') as wav:
            wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(audio.sample_rate); wav.writeframes(actual)
    span = producer_timing(deliveries, audio.sample_rate, audio.config.get('buffer_frames', 512))
    report = dict(schema=1, success=success, error=error, mode=args.mode, ringtone=wanted,
        trace_categories=args.trace,
        runtime_root=str(runtime), source=identity, source_unchanged=identity == runtime_identity(runtime),
        attribution_only=args.profile_attribution,
        attribution_method='cprofile_original_callbacks' if profiler is not None else None,
        tool_sha256=tool_identity, tool_unchanged=tool_identity == digest(Path(__file__).read_bytes()),
        firmware_sha256=machine.firmware.sha256,
        checkpoint_sha256=digest(args.checkpoint.read_bytes()), native_helper=run.native_helper,
        loaded_module_origins=origins,
        measured_start_board=start_time, measured_end_board=machine.time,
        elapsed_wall_seconds=elapsed, elapsed_process_seconds=process_elapsed,
        delivery_span=span, deliveries=deliveries, contract=contract,
        contract_sha256=digest(canonical(contract)), media=media, vox=stream.snapshot(), audio=audio.snapshot(),
        continuity=continuity(actual, host_chunks) if native else None,
        native_capture=native.identity if native else None,
        window=window_identity,
        slow_mmio=[],  # Retained for schema1 readers; no callback instrumentation.
        scope='Original physical contacts; no guest writes. Deterministic and policy-equivalence modes '
            'compare a fixed guest interval and may capture a media prefix. Policy-equivalence uses a '
            'controlled monotonic host-clock input, not wall-time capacity evidence. Realtime mode '
            'requires complete native playback, actual wall-clock throughput and exact SDL continuity.')
    report['lcd_contract'] = lcd_identity(machine)
    report['lcd_contract_sha256'] = lcd_contract_digest(report['lcd_contract'])
    report['trace_observer'] = dict(type=type(quiet).__qualname__,
        module=type(quiet).__module__, categories=args.trace,
        events=getattr(quiet, 'seq', None))
    if args.trace is not None:
        category_counts = Counter()
        for key, count in quiet.counts.items():
            category_counts[key[0]] += count
        report['trace_observer']['category_counts'] = dict(category_counts)
    if native is not None and deliveries:
        first_cursor = deliveries[0]['postmix_cursor']
        padding = report['continuity']['initial_pad_samples']
        report['continuity'].update(native_startup_samples=first_cursor,
            initial_callback_pad_samples=None if padding is None else padding-first_cursor)
    report['performance_counters'] = {name: {field: getattr(obj, field)
        for field in ('enabled','supported','running','status_running','fast_reads',
                      'status_fast_reads','fast_writes','bulk_writes','cooperative_yields','native_reads')
        if hasattr(obj, field)}
        for name in ('irq_gate_reads','dsp_read_cache','mailbox_reads','lcd_writes',
                     'repeat_writes','poll_reads','snapshot_latch')
        if (obj := getattr(machine, name, None)) is not None}
    if counter_window:
        counter_window['delta'] = {name: value-counter_window['first'].get(name, 0)
            for name, value in counter_window['last'].items()}
    report['performance_counter_window'] = counter_window
    cache = machine.poll_reads.cache
    fragment = getattr(cache, '_fragment_transport', None)
    report['performance_counters']['mmio_cache'] = dict(
        type=type(cache).__name__, backend=cache.backend,
        scalar_reads_available=bool(getattr(cache, 'scalar_reads_available', False)),
        live_scalar_reads_available=bool(getattr(cache, 'live_scalar_reads_available', False)),
        fragment_transport_available=bool(getattr(cache, 'fragment_transport_available', False)),
        fragment_transport_installed=fragment is not None,
        fragment_consumed=0 if fragment is None else int(fragment[0].consumed),
        **{name: {field: int(getattr(state, field))
            for field in ('rule_count','poll_count','record_count') if hasattr(state, field)}
            for name in ('counter','scalar','repeated') if (state := getattr(cache, name, None)) is not None})
    hooks = machine.cpu.native_hooks
    report['performance_counters']['native_flags'] = {
        name: bool(getattr(hooks, name, False)) for name in ('available','cached_mmio_available',
            'counter_mmio_available','repeated_counter_available','scalar_mmio_available',
            'live_scalar_reads_available',
            'request_latch_available','fragment_transport_available','passive_writes_available',
            'sparse_code_hash_available')}
    if (lcd := getattr(machine, 'lcd_writes', None)) is not None:
        journal = getattr(lcd, 'journal', None)
        observer = getattr(lcd, '_observer', None)
        report['performance_counters']['lcd_writes'].update(
            journal_present=journal is not None,
            journal_accepted=0 if journal is None else int(journal.accepted),
            journal_pending=0 if journal is None else int(journal.pending),
            journal_active=False if journal is None else bool(journal.active))
        report['lcd_observer'] = dict(available=observer is not None,
            library=None if observer is None else str(observer.path),
            library_sha256=None if observer is None else digest(observer.path.read_bytes()),
            abi=None if observer is None else observer.metadata['abi'])
    report['performance_counters']['native_flags'].update(
        native_irq_gate=machine.native_irq_gate,
        native_repeat_writes=machine.native_repeat_writes,
        native_poll_cache_enabled=machine.native_poll_cache_enabled,
        sparse_hash_installed=getattr(getattr(hooks, 'sparse_code', None), '_buckets', None) is not None,
        batch_execution_position=hasattr(machine.cpu, '_position_ids'),
        shared_memory_regions=len(getattr(machine.memory, '_shared', {})))
    pcm_transport = getattr(audio, '_pcm_output', None)
    pcm_library = getattr(getattr(pcm_transport, 'native', None), '_name', None)
    report['host_pcm_transport'] = dict(
        checked=bool(getattr(audio, '_pcm_output_checked', False)),
        native_fifo=pcm_transport is not None,
        manager_type=None if pcm_transport is None else type(pcm_transport).__name__,
        library=None if pcm_library is None else str(pcm_library),
        library_sha256=None if pcm_library is None else digest(Path(pcm_library).read_bytes()))
    report['validation_passed'] = (success and not args.profile_attribution
        and report['source_unchanged'] and report['tool_unchanged']
        and media_passed(media, complete=native is not None)
        and (native is None or span['keeps_realtime'] and report['continuity']['complete_contiguous']))
    (args.output/'measurement.json').write_text(json.dumps(report, indent=2, sort_keys=True))
    dispose(machine)
    summary = {k: report[k] for k in ('success','validation_passed','error','source_unchanged','delivery_span','continuity')}
    if summary['continuity']:
        summary['continuity'] = {k:v for k,v in summary['continuity'].items() if k != 'fragment_positions'}
    print(json.dumps(summary, indent=2))
    return int(not report['validation_passed'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    measure = sub.add_parser('capture')
    measure.add_argument('firmware', type=Path)
    measure.add_argument('--checkpoint', type=Path, required=True)
    measure.add_argument('--output', type=Path, required=True)
    measure.add_argument('--runtime-root', type=Path, default=ROOT)
    measure.add_argument('--mode', choices=('deterministic', 'policy-equivalence', 'realtime'), default='deterministic')
    measure.add_argument('--ringtone', choices=('Cow','Cuckoo','Yeah','Bird'), default='Cow')
    measure.add_argument('--phases', type=int, default=8000)
    measure.add_argument('--timeout', type=float, default=180)
    measure.add_argument('--trace', metavar='CATEGORIES',
                         help='use the production tracer with these categories; omitted uses a quiet sink')
    measure.add_argument('--window', action='store_true',
        help='exercise the actual host window and normal frame dumps during realtime playback')
    measure.add_argument('--zig', type=Path)
    measure.add_argument('--profile-attribution', action='store_true',
        help='Profile only first-to-last native DATA output; timings are not performance validation')
    compare = sub.add_parser('compare')
    compare.add_argument('before', type=Path)
    compare.add_argument('after', type=Path)
    args = parser.parse_args(argv)
    if args.action == 'compare':
        before, after = (json.loads(p.read_text()) for p in (args.before,args.after))
        if any(not report.get(field) for report in (before,after) for field in
               ('success','validation_passed','source_unchanged','tool_unchanged')):
            parser.error('Compare only successful, provenance-stable validated measurements')
        if any(report.get('contract_sha256') != digest(canonical(report['contract']))
               for report in (before,after)):
            parser.error('Measurement contract integrity differs')
        if before.get('mode') not in ('deterministic','policy-equivalence') or any(before.get(k) != after.get(k) for k in ('mode','ringtone','checkpoint_sha256','firmware_sha256','measured_start_board','measured_end_board')):
            parser.error('Compare matching deterministic cases and guest intervals')
        result = compare_contracts(before['contract'], after['contract'])
        if any('lcd_contract' in report for report in (before, after)):
            if any('lcd_contract' not in report or report.get('lcd_contract_sha256') !=
                   lcd_contract_digest(report['lcd_contract']) for report in (before, after)):
                parser.error('Measurement LCD contract integrity differs')
            result['lcd'] = compare_contracts(before['lcd_contract'], after['lcd_contract'])
            result['equal'] = result['equal'] and result['lcd']['equal']
        print(json.dumps(result, indent=2))
        return int(not result['equal'])
    if args.phases <= 0 or args.timeout <= 0:
        parser.error('Budgets must be positive')
    if args.window and args.mode != 'realtime':
        parser.error('Window validation requires realtime mode')
    if args.mode == 'realtime' and (args.zig is None or not args.zig.is_file()):
        parser.error('Realtime capture requires an existing Zig compiler through --zig')
    return capture(args)


if __name__ == '__main__':
    raise SystemExit(main())
