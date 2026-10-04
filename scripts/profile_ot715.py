"""Profile a headless original-firmware segment, after an optional warmup.

Example: python scripts/profile_ot715.py EXTERNAL.dat --sim --warmup 3500
         --quanta 150 --output artifacts/devices/alcatel-ot715/profile
Uses a fresh in-memory NOR image; never reads or saves the user's NVRAM.
Profiled host times include instrumentation overhead, not emulated seconds.
"""
import argparse
import cProfile
import hashlib
import io
import json
from pathlib import Path
import pstats
import time

from ot715.machine import OT715Machine
from ot715.profile import OT715Profile
from phoneemu.errors import Trap
from phoneemu.trace import Trace


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--warmup', type=int, default=0)
    parser.add_argument('--quanta', type=int, default=350)
    parser.add_argument('--sim', action='store_true')
    parser.add_argument('--no-frame-dumps', action='store_true')
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,poll')
    args = parser.parse_args(argv)
    if args.warmup < 0 or args.quanta <= 0:
        parser.error('warmup must be nonnegative and quanta must be positive')
    if args.output.exists():
        parser.error('output must be a new directory; preserve previous measurements')
    args.output.mkdir(parents=True)
    trace = Trace(args.output, args.trace)
    profiler = cProfile.Profile()
    measured = False
    result = 'not_started'
    machine = None
    summary = dict(warmup_quanta=args.warmup, requested_quanta=args.quanta,
                   headless=True, timing='host seconds, including profiler overhead')
    try:
        machine = OT715Machine(args.firmware, trace=trace, output_dir=args.output,
            profile=OT715Profile(sim_inserted=args.sim), fresh_nvram=True,
            audio_config={'playback': False})
        machine.display.dump_frames = not args.no_frame_dumps
        summary['native_hooks'] = machine.cpu.native_hooks.snapshot()
        root = Path(__file__).resolve().parents[1]
        summary['source_sha256'] = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((root/'src').rglob('*.py'))}
        warmup_start = time.perf_counter()
        if args.warmup:
            result = machine.run(args.warmup)
            if result != 'budget_exhausted':
                raise Trap(f'warmup stopped: {result}')
        summary.update(warmup_seconds=time.perf_counter() - warmup_start,
                       start_tick=machine.time, start_pc=machine.cpu.reg(15))
        start, cpu_start = time.perf_counter(), time.process_time()
        measured = True
        profiler.enable()
        result = machine.run(args.quanta)
    except Trap as error:
        result = str(error)
    finally:
        if measured:
            profiler.disable()
            summary.update(seconds=time.perf_counter() - start,
                           cpu_seconds=time.process_time() - cpu_start)
            profiler.dump_stats(str(args.output/'profile.prof'))
            report = io.StringIO()
            pstats.Stats(profiler, stream=report).sort_stats('cumulative').print_stats(50)
            (args.output/'profile.txt').write_text(report.getvalue(), encoding='utf8')
        if machine is not None:
            machine.host_audio.close()
            summary.update(result=result, machine=machine.snapshot())
        trace.close()
        (args.output/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf8')
    print(json.dumps(dict(result=result, seconds=summary.get('seconds'),
                         output=str(args.output.resolve())), indent=2))
    return 0 if result == 'budget_exhausted' else 1


if __name__ == '__main__':
    raise SystemExit(main())
