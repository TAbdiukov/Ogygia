"""Run isolated fresh resets on a bounded CPU-work grid; never infer MHz."""
import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from ot715.timing_search import bracket_repeats, classify_repeats, summarize_repeats


def stage_samples(rows, name):
    """Only a clean child exit and verified unchanged source establish evidence."""
    return [(row['scale'], row['stages'].get(name, {}).get('guest_seconds')
             if row['measurement_valid'] else None) for row in rows]


def candidate_agrees_with_order(scale, value, existing, direction, resolution):
    """Check every measured point, including tolerated adjacent plateau drift."""
    for row in existing['repeats']:
        other = Fraction(row['scale'])
        if other == scale:
            continue
        difference = value - row['median_seconds']
        if other > scale:
            difference = -difference
        if ((direction == 'nonincreasing' and difference > resolution)
                or (direction == 'nondecreasing' and difference < -resolution)):
            return False
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', default=os.environ.get('OT715_FIRMWARE'))
    parser.add_argument('--output', required=True)
    parser.add_argument('--initial-nor', help='Identical native NOR delta source, copied for each fresh reset')
    parser.add_argument('--scales', default='1/4,1/2,1,2,4,8,16')
    parser.add_argument('--slice-divisors', default='1')
    parser.add_argument('--timing', choices=('realtime', 'deterministic'), default='deterministic')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--max-wall', type=float, default=90)
    parser.add_argument('--max-quanta', type=int, default=200000)
    parser.add_argument('--bisect-target', type=float, help='Optional guest boot seconds, only on a measured monotonic bracket')
    parser.add_argument('--bisect-steps', type=int, default=4)
    args = parser.parse_args(argv)
    scales = sorted(set(Fraction(value) for value in args.scales.split(',')))
    divisors = [int(value) for value in args.slice_divisors.split(',')]
    if (not args.firmware or not scales or not divisors or args.repeats <= 0
            or any(not 0 < value <= 64 for value in scales)
            or any(not 1 <= value <= 64 for value in divisors)
            or not 0 <= args.bisect_steps <= 8):
        parser.error('Supply firmware and bounded positive scales, divisors and repeats')
    output = Path(args.output).resolve()
    if Path(args.firmware).resolve().is_relative_to(output):
        parser.error('Output must not contain the external firmware')
    output.mkdir(parents=True, exist_ok=False)
    trials = []

    def trial(scale, divisor, repeat, label='grid'):
        directory = output / f'{label}-{len(trials):03d}'
        command = [sys.executable, '-X', 'utf8', '-O', str(ROOT / 'scripts/measure_ot715_boot.py'),
            '--firmware', args.firmware, '--output', str(directory), '--work-scale', str(scale),
            '--slice-divisor', str(divisor), '--timing', args.timing,
            '--max-wall', str(args.max_wall), '--max-quanta', str(args.max_quanta)]
        if args.initial_nor:
            command += ['--initial-nor', args.initial_nor]
        completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
        # An argument/import failure can precede the child's directory creation.
        # Retain that failed trial too, rather than aborting the grid recorder.
        directory.mkdir(exist_ok=True)
        (directory / 'stdout.txt').write_text(completed.stdout, encoding='utf8')
        (directory / 'stderr.txt').write_text(completed.stderr, encoding='utf8')
        path = directory / 'measurement.json'
        report = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
        events = (report.get('stages') or {}).get('events', {})
        invalid = []
        if completed.returncode != 0:
            invalid.append('child_exit_nonzero')
        if report.get('result') != 'native_boot_complete':
            invalid.append('native_boot_incomplete')
        if report.get('source_changed_during_run') is not False:
            invalid.append('source_changed_during_run' if report.get('source_changed_during_run')
                           else 'source_identity_unverified')
        row = dict(scale=str(scale), slice_divisor=divisor, repeat=repeat, label=label,
                   exit_code=completed.returncode, result=report.get('result'),
                   source_changed_during_run=report.get('source_changed_during_run'),
                   measurement_valid=not invalid, invalid_reasons=invalid,
                   stages=events, report=str(path.relative_to(output)))
        trials.append(row)
        (output / 'trials.json').write_text(json.dumps(trials, indent=2), encoding='utf8')
        print(json.dumps(row), flush=True)
        return row

    for divisor in divisors:
        for scale in scales:
            for repeat in range(args.repeats):
                trial(scale, divisor, repeat)
    analyses = {}
    for divisor in divisors:
        rows = [row for row in trials if row['slice_divisor'] == divisor]
        stage_analyses = {}
        for name in ('first_nonblank', 'startup_audio_begin', 'animation_end', 'home_visible'):
            samples = stage_samples(rows, name)
            stage_analyses[name] = classify_repeats(samples)
        analyses[str(divisor)] = stage_analyses
    bisection = dict(requested=args.bisect_target is not None, performed=False)
    if args.bisect_target is not None:
        rows = [row for row in trials if row['slice_divisor'] == divisors[0]]
        samples = stage_samples(rows, 'home_visible')
        limits = bracket_repeats(samples, args.bisect_target)
        if limits is None:
            bisection['reason'] = 'No demonstrated monotonic residual bracket; use grid/refinement'
        else:
            low, high = limits
            direction = classify_repeats(samples)['kind']
            bisection['candidates'] = []
            for step in range(args.bisect_steps):
                middle = (low + high) / 2
                candidates = [trial(middle, divisors[0], repeat, 'bisection')
                              for repeat in range(args.repeats)]
                candidate_samples = stage_samples(candidates, 'home_visible')
                summary = summarize_repeats(candidate_samples)
                bisection['candidates'].append(summary)
                if not summary['all_trials_valid'] or not summary['repeat_variance_within_resolution']:
                    bisection['reason'] = 'Candidate failed or varied beyond resolution; stop refinement'
                    break
                value = summary['repeats'][0]['median_seconds']
                existing = summarize_repeats(samples)
                endpoints = {Fraction(row['scale']): row['median_seconds']
                             for row in existing['repeats']}
                resolution = summary['resolution_seconds']
                expanded = classify_repeats(samples + candidate_samples)
                summary['all_sample_monotonicity'] = expanded['kind']
                if not min(endpoints[low], endpoints[high]) - resolution <= value <= max(endpoints[low], endpoints[high]) + resolution:
                    bisection.update(reason='Candidate contradicts endpoint bracket; stop refinement',
                                     stopped_on_contradiction=True)
                    break
                if (not expanded['bisection_valid'] or expanded['kind'] != direction
                        or not candidate_agrees_with_order(middle, value, existing,
                                                          direction, resolution)):
                    bisection.update(reason='Candidate contradicts measured monotonic residual; stop refinement',
                                     stopped_on_contradiction=True)
                    break
                samples += candidate_samples
                if (value > args.bisect_target) == (direction == 'nonincreasing'):
                    low = middle
                else:
                    high = middle
                bisection.update(performed=True, bracket=[str(low), str(high)])
    (output / 'search.json').write_text(json.dumps(dict(trials=trials, analyses=analyses,
        bisection=bisection, units='requested original instructions per board phase; not CPU cycles or MHz'), indent=2), encoding='utf8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
