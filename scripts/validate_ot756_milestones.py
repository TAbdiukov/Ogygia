"""Run evidenced OT-756 reset gates; later routes never inherit early success."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ot756.cli import main as launch
from ot756.firmware import load_ot756


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    parser.add_argument('--scenario', choices=('reset', 'startup-admission', 'lcd-startup', 'cold-off', 'cold-home', 'menus', 'game',
        'persistence', 'lifecycle', 'all-supported'), default='reset')
    parser.add_argument('--config', help='Explicit OT-756 input/policy profile')
    parser.add_argument('--output', required=True)
    parser.add_argument('--max-quanta', type=int, default=10000)
    args = parser.parse_args(argv)
    output = Path(args.output)
    # Even NOT_RUN reports may not overwrite the external input through a
    # generated filename, symlink or hard link.
    image = load_ot756(args.firmware)
    target = output / 'milestone-report.json'
    protected_paths = [image.path, output / 'ot756.nv']
    if args.config is not None:
        protected_paths.append(Path(args.config))
    for protected in protected_paths:
        if protected.resolve() == target.resolve() or (
                target.exists() and protected.exists() and target.samefile(protected)):
            parser.exit(1, 'Milestone report aliases a protected input or phone storage\n')
    report = dict(scenario=args.scenario, status='NOT_RUN',
                  scope='M1 original reset through verified relocation only')
    stops = {'reset': 'RUNTIME_RELOCATION', 'all-supported': 'RUNTIME_RELOCATION',
             'startup-admission': 'STARTUP_ADMISSION', 'lcd-startup': 'LCD_STARTUP_FRAME',
             'cold-off': 'POWER_OFF', 'cold-home': None}
    if args.scenario in stops:
        arguments = [args.firmware, '--headless', '--fresh-nvram', '--output', str(output),
                     '--max-quanta', str(args.max_quanta)]
        requested = stops[args.scenario]
        if requested is not None:
            arguments += ['--stop-at', requested]
        if args.config is not None:
            arguments += ['--config', args.config]
        if args.scenario == 'lcd-startup':
            arguments += ['--lcd-capture']
        summary_path = output / 'summary.json'
        previous_summary_time = summary_path.stat().st_mtime_ns if summary_path.is_file() else None
        status = launch(arguments)
        summary = json.loads(summary_path.read_text(encoding='utf8')) if (
            summary_path.is_file() and summary_path.stat().st_mtime_ns != previous_summary_time) else {}
        passed = status == 0 and requested is not None and summary.get('result') == requested and (
            summary.get('milestones', {}).get(requested) is True)
        report.update(status='PASS' if passed else 'BUDGET_EXHAUSTED' if status == 2
                      else 'STOPPED' if status == 130 else 'FAIL',
                      exit_status=status, requested_stop=requested, config=args.config,
                      observed=summary.get('milestones', {}))
        if args.scenario in ('startup-admission', 'cold-off'):
            report['scope'] = ('Native startup contact admission only; no Home/task-dispatch pass'
                if args.scenario == 'startup-admission' else
                'Native no-admitted-source cold shutdown only; no ordinary power-key shutdown claim')
            if not passed:
                report['reason'] = summary.get('result', 'Requested boundary not observed')
        if args.scenario == 'lcd-startup':
            captured = summary.get('lcd_capture', {}).get('status') == 'CAPTURED'
            report.update(scope='Original-reset LCD startup frame under virtual projection; no Home/task-dispatch pass',
                          status='PASS' if passed and captured else 'BUDGET_EXHAUSTED' if status == 2
                          else 'STOPPED' if status == 130 else 'FAIL',
                          capture=summary.get('lcd_capture'))
        if args.scenario == 'cold-home':
            report.update(status='BUDGET_EXHAUSTED' if status == 2 else 'STOPPED' if status == 130 else 'FAIL',
                          scope='Native startup/Home acceptance; Home is not yet validated', blocked_milestone='M2',
                          reason=summary.get('result', 'Native startup has not reached Home'))
        if args.scenario == 'all-supported':
            report['not_run'] = ['startup-admission', 'lcd-startup', 'cold-off', 'cold-home', 'menus', 'game', 'persistence', 'lifecycle']
    else:
        report['reason'] = 'Native route not implemented or validated; reset success cannot satisfy it'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'milestone-report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps(report, indent=2))
    return (0 if report['status'] == 'PASS' else 2 if report['status'] == 'BUDGET_EXHAUSTED'
            else 130 if report['status'] == 'STOPPED' else 1)


if __name__ == '__main__':
    raise SystemExit(main())
