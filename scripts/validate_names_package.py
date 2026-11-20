"""Validate Names > Search > Back > reopen through a standalone executable's input path."""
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
    output = (args.output or ROOT / 'artifacts' / 'devices' / 'lg-w5200' / ('names-package-' + args.mode)).resolve()
    output.mkdir(parents=True, exist_ok=True)
    executable = ROOT / 'dist' / ('w5200emu-' + args.mode) / ('w5200emu-' + args.mode + '.exe')
    # Keep original right-softkey semantics on F11; F3 now selects a state slot.
    sequence = [(5000, 'F11'), (5300, 'Enter'), (5600, 'F11'), (5900, 'F11'), (6200, 'F11')]
    events = [dict(tick=tick + delay, physical=key, action=action)
              for tick, key in sequence for delay, action in ((0, 1), (10, 0))]
    script = output / 'names-input.json'
    script.write_text(json.dumps(events, indent=2) + '\n', encoding='utf8')
    command = [str(executable), str(args.firmware.resolve()), '--headless', '--deterministic',
               '--set', 'timer.quanta_per_tick=1',
               '--sim', '--fresh-nvram', '--nvram', str(output / 'w5200.nv'),
               '--input-script', str(script), '--max-quanta', '6700', '--output', str(output)]
    started = time.monotonic()
    with (output / 'process-output.txt').open('w', encoding='utf8') as log:
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout)
    summary = json.loads((output / 'summary.json').read_text(encoding='utf8'))
    transitions = []
    with (output / 'trace.jsonl').open(encoding='utf8') as log:
        for line in log:
            row = json.loads(line)
            if row.get('event') == 'host_transition': transitions.append(row)
    checks = dict(
        bounded_run_without_crash=result.returncode == 2 and summary['result'] == 'budget_exhausted',
        deterministic=summary['timing']['mode'] == 'deterministic',
        all_native_key_callbacks=summary['callbacks']['completed_key_callbacks'] == len(events),
        all_physical_transitions=[(r['physical'], r['action']) for r in transitions]
            == [(r['physical'], r['action']) for r in events],
        names_uses_right_softkey=[r['code'] for r in transitions]
            == [21, 21, 24, 24, 21, 21, 21, 21, 21, 21],
        native_backend=summary['native_hooks']['backend'] == 'native',
        sim_ready=summary['sim']['firmware_ready'],
        firmware_milestones=all(v == 'PASS' for v in summary['milestone_status'].values()),
    )
    report = dict(mode=args.mode, command=command, seconds=time.monotonic()-started,
        ticks=summary['virtual_ticks'], quanta=summary['quanta'], returncode=result.returncode,
        completed_key_callbacks=summary['callbacks']['completed_key_callbacks'],
        transitions=transitions, checks=checks,
        executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
        frame_raw_sha256=hashlib.sha256((output/'main-latest.raw').read_bytes()).hexdigest(),
        passed=all(checks.values()))
    (output/'validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,indent=2),flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
