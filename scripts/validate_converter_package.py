"""Reproduce Converter > digit 8 through a standalone executable's input path."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--mode', choices=('debug', 'release'), default='release')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--timeout', type=float, default=120)
    args = parser.parse_args()
    output = (args.output or ROOT / 'artifacts' / 'devices' / 'lg-w5200' / ('converter-package-' + args.mode)).resolve()
    output.mkdir(parents=True, exist_ok=True)
    executable = ROOT / 'dist' / ('w5200emu-' + args.mode) / ('w5200emu-' + args.mode + '.exe')
    sequence = [(1800, 'F1'), (2000, 'Numpad1'), (2200, 'Numpad5'), (2400, 'Numpad2')]
    events = [dict(tick=tick + delay, physical=key, action=action)
              for tick, key in sequence for delay, action in ((0, 1), (10, 0))]
    script = output / 'converter-input.json'
    script.write_text(json.dumps(events, indent=2) + '\n', encoding='utf8')
    command = [str(executable), str(args.firmware.resolve()), '--headless', '--realtime',
               '--sim', '--fresh-nvram', '--nvram', str(output / 'phone.nv'),
               '--input-script', str(script), '--max-quanta', '5000', '--output', str(output)]
    started = time.monotonic()
    with (output / 'process-output.txt').open('w', encoding='utf8') as log:
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout)
    summary = json.loads((output / 'summary.json').read_text(encoding='utf8'))
    transitions, branches = [], []
    with (output / 'trace.jsonl').open(encoding='utf8') as log:
        for line in log:
            row = json.loads(line)
            if row.get('event') == 'host_transition': transitions.append(row)
            if row.get('event') == 'scoped_thumb_bx_pc': branches.append(row)
    checks = dict(
        bounded_run_without_crash=result.returncode == 2 and summary['result'] == 'budget_exhausted',
        all_native_key_callbacks=summary['callbacks']['completed_key_callbacks'] == len(events),
        all_physical_transitions=[(r['physical'], r['action']) for r in transitions]
            == [(r['physical'], r['action']) for r in events],
        verified_numeric_transition=len(branches) >= 2 and all(r['pattern_verified'] for r in branches),
        transition_counter=summary['cpu_compatibility']['thumb_bx_pc_branches'] == len(branches),
        native_backend=summary['native_hooks']['backend'] == 'native',
        sim_ready=summary['sim']['firmware_ready'],
        firmware_milestones=all(v == 'PASS' for v in summary['milestone_status'].values()),
    )
    report = dict(mode=args.mode, command=command, seconds=time.monotonic()-started,
        ticks=summary['virtual_ticks'], quanta=summary['quanta'], returncode=result.returncode,
        completed_key_callbacks=summary['callbacks']['completed_key_callbacks'],
        compatibility=summary['cpu_compatibility'], branches=branches, checks=checks,
        executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
        frame_raw_sha256=hashlib.sha256((output/'main-latest.raw').read_bytes()).hexdigest(),
        passed=all(checks.values()))
    (output/'validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,indent=2),flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
