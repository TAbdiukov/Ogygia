"""Reproducible fresh OT boot stages, optionally instrumented; external image only.

Use a new output directory. Work scales are instruction-budget experiments,
not MHz hypotheses. Every trial starts at PC/time0 with external firmware and
either its original NOR baseline or an isolated copy of native saved deltas.
"""
from __future__ import annotations
import argparse
import cProfile
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def source_identity():
    """Hash inputs before import/run, and check them again after measurement."""
    revision = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True,
                              capture_output=True, check=True).stdout.strip()
    dirty = subprocess.run(['git', 'diff', '--', 'src', 'devices', 'profiles', 'scripts'], cwd=ROOT,
                           capture_output=True, check=True).stdout
    files = sorted([*ROOT.glob('src/**/*.py'), *ROOT.glob('src/**/*.c'),
                    *ROOT.glob('devices/**/*.json'), *ROOT.glob('profiles/**/*.json'),
                    *ROOT.glob('scripts/*.py')])
    tree = hashlib.sha256()
    for path in files:
        tree.update(path.relative_to(ROOT).as_posix().encode() + b'\0')
        tree.update(path.read_bytes())
    native = ROOT / 'build/native/w5200_native.dll'
    return dict(source_revision=revision, source_diff_sha256=hashlib.sha256(dirty).hexdigest(),
                source_tree_sha256=tree.hexdigest(),
                native_helper_sha256=hashlib.sha256(native.read_bytes()).hexdigest() if native.exists() else None)


def parser():
    from ot715.profile import OT715Profile
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--firmware', default=os.environ.get('OT715_FIRMWARE'))
    result.add_argument('--output', required=True)
    result.add_argument('--initial-nor', help='Copy native saved NOR deltas into an isolated cold reset; no checkpoint restoration')
    result.add_argument('--work-scale', default=str(OT715Profile().cpu_work_scale))
    result.add_argument('--slice-divisor', type=int, default=1)
    result.add_argument('--quantum', type=int, default=1000)
    result.add_argument('--timing', choices=('realtime', 'deterministic'), default='realtime')
    result.add_argument('--sim', action=argparse.BooleanOptionalAction, default=True)
    result.add_argument('--timer0-board-clock', action=argparse.BooleanOptionalAction, default=True,
                        help='Independent OT timer0 domain (default on); not a physical rate or MHz')
    result.add_argument('--sound-diagnostics', action=argparse.BooleanOptionalAction, default=True,
                        help='Diagnostic sound request HLE; disable for strict native sound lifecycle trials')
    result.add_argument('--nor-deadline-clock', action=argparse.BooleanOptionalAction, default=False,
                        help='Experimental deadline-only NOR with provisional two-phase latency; not the release default')
    result.add_argument('--window', action='store_true')
    result.add_argument('--meter', action='store_true', help='Instrumented committed work; separate from release wall benchmarks')
    result.add_argument('--causal', action='store_true', help='Passive sampled device timeline and complete event/wait counts; use deterministic mode for repeatable attribution')
    result.add_argument('--legacy-observers', action='store_true')
    result.add_argument('--elapsed-work-pacing', action=argparse.BooleanOptionalAction, default=True,
                        help='Bound normal elapsed advancement by CPU phase opportunities (default on); disable only for legacy A/B diagnosis')
    result.add_argument('--native-irq-gate', action=argparse.BooleanOptionalAction, default=True,
                        help='Original IRQ-gate callback batching (default on; disable for reference measurements)')
    result.add_argument('--native-repeat-writes', action=argparse.BooleanOptionalAction, default=True,
                        help='Proved no-effect store batching (default on); disable for reference measurements')
    result.add_argument('--max-wall', type=float, default=120)
    result.add_argument('--max-quanta', type=int, default=200000)
    result.add_argument('--profile-stage', choices=('all', 'after_animation'), help='Expensive attribution run, excluded from speed benchmarks')
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    if not args.firmware:
        raise ValueError('Supply --firmware or OT715_FIRMWARE')
    if min(args.max_wall, args.max_quanta, args.quantum) <= 0:
        raise ValueError('Wall, quanta and work budgets must be positive')
    output = Path(args.output).resolve()
    if Path(args.firmware).resolve().is_relative_to(output):
        raise ValueError('Measurement output must not contain the external firmware')
    output.mkdir(parents=True, exist_ok=False)
    if not args.window:
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
    source_before = source_identity()
    from ot715.machine import OT715Machine
    from ot715.profile import OT715Profile
    from ot715.state import dispose
    from ot715.boot_measurement import BootMeasurement
    from phoneemu.work_meter import WorkMeter
    profile = OT715Profile(sim_inserted=args.sim, quantum=args.quantum,
                           cpu_work_scale=args.work_scale, cpu_slice_divisor=args.slice_divisor,
                           timer0_board_clock=args.timer0_board_clock,
                           nor_deadline_clock=args.nor_deadline_clock,
                           sound_diagnostics=args.sound_diagnostics)
    initial_nor_sha256 = None
    if args.initial_nor:
        initial_nor = Path(args.initial_nor).resolve(strict=True)
        if initial_nor == Path(args.firmware).resolve():
            raise ValueError('Initial NOR deltas must be separate from the firmware')
        initial_nor_sha256 = hashlib.sha256(initial_nor.read_bytes()).hexdigest()
        shutil.copyfile(initial_nor, output / 'isolated.nv')
    machine = ui = measure = meter = profiler = audit = None
    result, failure = 'not_started', None
    loading_started = time.perf_counter()
    try:
        if args.causal:
            from ot715.causal_audit import CausalAudit
            audit = CausalAudit(output / 'causal.jsonl')
        machine = OT715Machine(args.firmware, output_dir=output, profile=profile,
            trace=audit,
            nvram=output / 'isolated.nv', fresh_nvram=not bool(args.initial_nor),
            audio_config={'playback': args.window}, sparse_code_hooks=not args.legacy_observers,
            elapsed_work_pacing=args.elapsed_work_pacing, native_irq_gate=args.native_irq_gate,
            native_repeat_writes=args.native_repeat_writes)
        loaded_native_path = machine.cpu.native_hooks.path
        loaded_native = dict(features=machine.cpu.native_hooks.snapshot(),
            path=None if loaded_native_path is None else str(loaded_native_path),
            sha256=None if loaded_native_path is None else hashlib.sha256(Path(loaded_native_path).read_bytes()).hexdigest())
        loading_seconds = time.perf_counter() - loading_started
        if audit is not None:
            audit.bind(machine)
        machine.display.dump_frames = False
        machine.configure_host({'timing_mode': args.timing, 'native_poll_cache': True})
        if args.window:
            from ot715.display import OT715Window
            ui = OT715Window(machine.display, machine.keypad, scale=profile.scale, sim=machine.sim_card)
        if args.meter:
            meter = WorkMeter(machine.cpu)
            machine.cpu.work_meter = meter
        measure = BootMeasurement(machine)
        measure.activate()
        if args.profile_stage == 'all':
            profiler = cProfile.Profile()
            profiler.enable()
        selector_work = {}
        while machine.quanta < args.max_quanta:
            if (time.perf_counter_ns() - measure.wall_origin) / 1e9 >= args.max_wall:
                result = 'wall_budget_exhausted'
                break
            selector = machine.system.clock_control & 0x70
            before = (time.perf_counter_ns(), time.process_time_ns(), machine.time,
                      0 if meter is None else meter.requested, 0 if meter is None else meter.committed)
            result = machine.run(1, ui=ui)
            measure.observe()
            if (args.profile_stage == 'after_animation' and profiler is None
                    and 'animation_end' in measure.events):
                profiler = cProfile.Profile()
                profiler.enable()
            row = selector_work.setdefault(str(selector), dict(slices=0, wall_seconds=0,
                process_cpu_seconds=0, guest_ticks=0, requested=None if meter is None else 0,
                committed=None if meter is None else 0))
            row['slices'] += 1
            row['wall_seconds'] += (time.perf_counter_ns() - before[0]) / 1e9
            row['process_cpu_seconds'] += (time.process_time_ns() - before[1]) / 1e9
            row['guest_ticks'] += machine.time - before[2]
            if meter is not None:
                row['requested'] += meter.requested - before[3]
                row['committed'] += meter.committed - before[4]
            if result != 'budget_exhausted':
                break
            endpoint = machine.dsp_mailbox.guard.sound_endpoint
            if ('home_visible' in measure.events and 'startup_audio_end' in measure.events
                    and endpoint.acknowledgements == 1
                    and machine.dsp_mailbox.sound_cleanup_completions == 1
                    and machine.dsp_mailbox.stream_release_completions == 1):
                result = 'native_boot_complete'
                break
    except Exception as error:
        failure = f'{type(error).__name__}: {error}'
        result = 'failed'
    finally:
        if profiler is not None:
            profiler.disable()
            profiler.dump_stats(str(output / 'profile.prof'))
        if machine is not None and result == 'native_boot_complete':
            machine.flash_bus.restore()
            machine.flash.save()
        guest_identity = None
        if machine is not None:
            # Private CPU banks and plain mapped memory only: do not read MMIO
            # or invent firmware state for a performance comparison.
            from phoneemu.savestates import export_context
            guest_identity = dict(cpu=export_context(machine.cpu.save()),
                memory_sha256={str(region.base): hashlib.sha256(
                    machine.read(region.base, region.size)).hexdigest()
                    for region in machine.memory.descriptors},
                nor_sha256=hashlib.sha256(machine.flash.data).hexdigest())
        source_after = source_identity()
        report = dict(schema_version=2, **source_before,
            source_changed_during_run=source_before != source_after, source_after_run=source_after,
            firmware_sha256=None if machine is None else machine.firmware.sha256,
            host=dict(platform=platform.platform(), python=sys.version, logical_cpus=os.cpu_count(),
                      processor=platform.processor(), optimized=bool(sys.flags.optimize)),
            configuration=dict(profile=profile.snapshot(), timing_mode=args.timing,
                window=args.window, legacy_observers=args.legacy_observers, meter=args.meter,
                elapsed_work_pacing=args.elapsed_work_pacing,
                native_irq_gate=args.native_irq_gate,
                native_repeat_writes=args.native_repeat_writes,
                profile_stage=args.profile_stage,
                trace=args.causal, dump_frames=False, fresh_nor=not bool(args.initial_nor),
                initial_nor_sha256=initial_nor_sha256, input_sequence=[]),
            result=result, failure=failure, loading_seconds=locals().get('loading_seconds'),
            loaded_native_helper=locals().get('loaded_native'),
            stages=None if measure is None or not measure.active else measure.snapshot(),
            selector_work=locals().get('selector_work'),
            committed_work=None if meter is None else meter.snapshot(),
            causal=None if audit is None else audit.snapshot(),
            guest_identity=guest_identity,
            final_state=None if machine is None else machine.snapshot())
        (output / 'measurement.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        if measure is not None: measure.close()
        if meter is not None: meter.close()
        if audit is not None: audit.close()
        if failure is not None and machine is not None:
            (output / 'failure-low-ram.bin').write_bytes(machine.read(0, 0x60000))
            (output / 'failure-initialized-ram.bin').write_bytes(machine.read(0x03000000, 0x200000))
            try:
                from phoneemu.savestates import save_state
                save_state(machine, output / 'failure.ppst')
            except Exception as error:
                (output / 'state-capture-error.txt').write_text(str(error), encoding='utf8')
        if ui is not None: ui.close()
        if machine is not None: dispose(machine)
    print(json.dumps(dict(result=result, failure=failure, report=str(output / 'measurement.json')), indent=2))
    return 0 if result == 'native_boot_complete' else 1


if __name__ == '__main__':
    raise SystemExit(main())
