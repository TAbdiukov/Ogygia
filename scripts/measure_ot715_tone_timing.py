"""Measure original IAL register events and actual host clip submission.

Uses trace_ot715_ringtone_preview's physical-key route. A restored Sounds state
is a post-init experiment, not proof of a fresh boot. No guest result, register,
note or deadline is supplied by this observer. Private outputs are not assets.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
import time


class ToneTiming:
    def __init__(self, *, monotonic=time.perf_counter_ns):
        self.monotonic = monotonic
        self.origin = monotonic()
        self.events = []

    def emit(self, tone, original, value, ticks, *, elapsed_ticks=0):
        machine, audio = tone.machine, tone.machine.host_audio
        from ot715.tone import CHANNEL
        now = self.monotonic()
        previous = audio.channels.get(CHANNEL)
        previous_row = audio.recent[-1] if audio.recent else None
        meter = getattr(machine.cpu, 'work_meter', None)
        row = dict(host_seconds=(now-self.origin)/1e9, guest_ticks=machine.time,
            pc=machine.cpu.reg(15), control=value, duration_ticks=ticks,
            elapsed_ticks=elapsed_ticks,
            descriptor=None if tone.descriptor is None else tone.descriptor.hex(),
            previous_host_clip_busy=bool(previous and previous[0].get_busy()
                                         and previous[0].get_sound() is previous[1]),
            requested=None if meter is None else meter.requested,
            committed=None if meter is None else meter.committed)
        result = original(tone, value, ticks, elapsed_ticks=elapsed_ticks)
        submitted = audio.recent[-1] if audio.recent else None
        if submitted is previous_row:
            submitted = None
        row.update(submit_host_seconds=(self.monotonic()-now)/1e9,
            frames=None if submitted is None else submitted['frames'],
            host_playback=None if submitted is None else submitted.get('host_playback', 'finite_clip'),
            sample_rate=audio.sample_rate, output_error=tone.output_error)
        self.events.append(row)
        return result

    def snapshot(self):
        intervals = []
        for left, right in zip(self.events, self.events[1:]):
            if left['descriptor'] != right['descriptor'] or right['elapsed_ticks']:
                continue
            host = right['host_seconds']-left['host_seconds']
            duration = (None if left['frames'] is None else
                        left['frames']/left['sample_rate'])
            intervals.append(dict(descriptor=left['descriptor'], control=left['control'],
                guest_seconds=(right['guest_ticks']-left['guest_ticks'])*3/5200,
                host_seconds=host, clip_seconds=duration,
                host_overrun_seconds=None if duration is None else host-duration,
                host_gap_seconds=(None if duration is None or
                    left.get('host_playback') == 'held_oscillator' else host-duration),
                previous_host_clip_busy=right['previous_host_clip_busy']))
        return dict(events=self.events, intervals=intervals,
            scope='Original register writes; predicted clip extent versus live channel ownership; no guest timing mutation')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path)
    parser.add_argument('--checkpoint-stage', choices=('home', 'sounds'), default='home')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--legacy-pacing', action='store_true',
                        help='Explicitly load/run the older unbounded timing policy')
    parser.add_argument('--experiment-work-scale',
                        help='Diagnostic rate change AFTER a valid checkpoint load; never MHz')
    parser.add_argument('--selection-steps', default='-5,2',
                        help='Existing Sounds checkpoint: Up5 Film, Down2 Mozart')
    parser.add_argument('--dwell-phases', type=int, default=8000)
    parser.add_argument('--timing-mode', choices=('realtime', 'deterministic'), default='realtime')
    parser.add_argument('--playback', action='store_true')
    parser.add_argument('--meter', action='store_true', help='Instrumented run, not a release benchmark')
    parser.add_argument('--native-repeat-writes', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--timeout', type=float, default=600)
    args = parser.parse_args(argv)
    if args.experiment_work_scale and not args.checkpoint:
        parser.error('Fresh reset rates belong in --config; the experiment option requires a checkpoint')
    root = Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root/'src'), str(root/'scripts')]
    import trace_ot715_ringtone_preview as preview
    from measure_ot715_boot import source_identity
    from ot715.clock import VirtualClock
    from ot715.tone import IALTone
    from phoneemu.work_meter import WorkMeter
    # Validate an explicit rate before loading any source or state.
    if args.experiment_work_scale:
        VirtualClock(work_scale=args.experiment_work_scale)
    before = source_identity()
    observer, meter = ToneTiming(), None
    original_machine, original_init = preview.OT715Machine, preview.Run.__init__
    original_close, original_emit = preview.Run.close, IALTone._emit

    def machine_loader(*a, **kw):
        kw['elapsed_work_pacing'] = not args.legacy_pacing
        kw['native_repeat_writes'] = args.native_repeat_writes
        return original_machine(*a, **kw)

    def initialize(run, *a, **kw):
        nonlocal meter
        original_init(run, *a, **kw)
        machine = run.machine
        if args.experiment_work_scale:
            old = machine.virtual_clock
            clock = VirtualClock(work_scale=args.experiment_work_scale,
                                 slice_divisor=old.slice_divisor)
            clock.phase_remainder = old.phase_remainder
            machine.profile = replace(machine.profile, cpu_work_scale=args.experiment_work_scale)
            machine.virtual_clock = clock
            # A legacy archive can be used only with explicit experiment flags.
            machine.elapsed_work_pacing = True
        machine.host_audio.config.update(playback=args.playback, wav_dump=True)
        if args.meter:
            meter = WorkMeter(machine.cpu)
            machine.cpu.work_meter = meter

    work = None
    def close(run, *a, **kw):
        nonlocal work
        if meter is not None:
            work = meter.snapshot()
            meter.close()
        return original_close(run, *a, **kw)

    def emit(tone, value, ticks, *, elapsed_ticks=0):
        return observer.emit(tone, original_emit, value, ticks, elapsed_ticks=elapsed_ticks)

    preview.OT715Machine, preview.Run.__init__ = machine_loader, initialize
    preview.Run.close, IALTone._emit = close, emit
    previous_argv = sys.argv
    forwarded = [str(args.firmware), '--output', str(args.output), '--no-probes',
        '--selection-steps='+args.selection_steps, '--dwell-phases', str(args.dwell_phases),
        '--timing-mode', args.timing_mode, '--timeout', str(args.timeout),
        '--close-menu', '--trace', 'cpu']
    if args.config: forwarded += ['--config', str(args.config)]
    if args.checkpoint:
        forwarded += ['--checkpoint', str(args.checkpoint), '--checkpoint-stage', args.checkpoint_stage]
    result = None
    try:
        sys.argv = ['trace_ot715_ringtone_preview.py', *forwarded]
        result = preview.main()
        return result
    finally:
        preview.OT715Machine, preview.Run.__init__ = original_machine, original_init
        preview.Run.close, IALTone._emit = original_close, original_emit
        sys.argv = previous_argv
        if args.output.is_dir():
            after = source_identity()
            report = dict(**observer.snapshot(), source=before,
                source_changed_during_run=before != after, result=result,
                configuration={k: str(v) if isinstance(v, Path) else v for k,v in vars(args).items()},
                work=work)
            (args.output/'tone-timing.json').write_text(json.dumps(report, indent=2), encoding='utf8')


if __name__ == '__main__':
    raise SystemExit(main())
