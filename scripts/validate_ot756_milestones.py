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
    parser.add_argument('--scenario', choices=('reset', 'cold-home', 'menus', 'game',
        'persistence', 'lifecycle', 'all-supported'), default='reset')
    parser.add_argument('--output', required=True)
    parser.add_argument('--max-quanta', type=int, default=10000)
    args = parser.parse_args(argv)
    output = Path(args.output)
    # Even NOT_RUN reports may not overwrite the external input through a
    # generated filename, symlink or hard link.
    image = load_ot756(args.firmware)
    target = output / 'milestone-report.json'
    for protected in (image.path, output / 'ot756.nv'):
        if protected.resolve() == target.resolve() or (
                target.exists() and protected.exists() and target.samefile(protected)):
            parser.exit(1, 'Milestone report aliases firmware or phone storage\n')
    report = dict(scenario=args.scenario, status='NOT_RUN',
                  scope='M1 original reset through verified relocation only')
    if args.scenario in ('reset', 'cold-home', 'all-supported'):
        arguments = [args.firmware, '--headless', '--fresh-nvram', '--output', str(output),
                     '--max-quanta', str(args.max_quanta)]
        if args.scenario != 'cold-home':
            arguments += ['--stop-at', 'RUNTIME_RELOCATION']
        status = launch(arguments)
        summary = json.loads((output / 'summary.json').read_text(encoding='utf8')) if (
            output / 'summary.json').is_file() else {}
        passed = status == 0 and summary.get('milestones', {}).get('RUNTIME_RELOCATION')
        report.update(status='PASS' if passed else 'BUDGET_EXHAUSTED' if status == 2 else 'FAIL',
                      exit_status=status, observed=summary.get('milestones', {}))
        if args.scenario == 'cold-home':
            report.update(status='BUDGET_EXHAUSTED' if status == 2 else 'FAIL', blocked_milestone='M2',
                          reason=summary.get('result', 'Native startup has not reached Home'))
        if args.scenario == 'all-supported':
            report['not_run'] = ['cold-home', 'menus', 'game', 'persistence', 'lifecycle']
    else:
        report['reason'] = 'Native route not implemented or validated; reset success cannot satisfy it'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'milestone-report.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps(report, indent=2))
    return 0 if report['status'] == 'PASS' else 2 if report['status'] == 'BUDGET_EXHAUSTED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
