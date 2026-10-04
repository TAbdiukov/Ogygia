"""Run the normal language-menu sequence through a frozen executable.

The input script uses public physical-key bindings. It performs no guest writes
or direct function calls. All state checks inspect final runtime artifacts.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
SEQUENCE = [
    (1800, 'F1'), (2000, 'Numpad4'), (2200, 'Numpad9'),
    (2400, 'Numpad4'), (2600, 'ArrowDown'), (2800, 'Enter'),
    (3800, 'Backspace'), (4000, 'Backspace'),
]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--mode', choices=['debug', 'release'], default='release')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--max-quanta', type=int, default=8000)
    parser.add_argument('--set', action='append', default=[])
    parser.add_argument('--timeout', type=float, default=180)
    args = parser.parse_args()
    output = (args.output or ROOT / 'artifacts' / 'devices' / 'lg-w5200' / ('language-package-' + args.mode)).resolve()
    output.mkdir(parents=True, exist_ok=True)
    executable = ROOT / 'dist' / ('w5200emu-' + args.mode) / ('w5200emu-' + args.mode + '.exe')
    events = [dict(tick=tick + delay, physical=key, action=action)
              for tick, key in SEQUENCE for delay, action in [(0, 1), (10, 0)]]
    script = output / 'physical-language-input.json'
    script.write_text(json.dumps(events, indent=2) + '\n', encoding='utf-8')
    command = [str(executable), str(args.firmware.resolve()), '--headless', '--realtime',
               '--sim', '--fresh-nvram', '--nvram', str(output / 'phone.nv'),
               '--input-script', str(script), '--max-quanta', str(args.max_quanta),
               '--output', str(output)]
    for override in args.set:
        command.extend(['--set', override])
    start = time.monotonic()
    with (output / 'process-output.txt').open('w', encoding='utf-8') as stream:
        completed = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, timeout=args.timeout)
    elapsed = time.monotonic() - start
    summary = json.loads((output / 'summary.json').read_text(encoding='utf-8'))
    ram = (output / 'ram-08000000.bin').read_bytes()
    transitions = []
    failures = []
    with (output / 'trace.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            if row.get('event') == 'host_transition':
                transitions.append(row)
            if row.get('event') == 'unsupported_score_start_failed':
                failures.append(row)
    actual = [(row['physical'], row['action']) for row in transitions]
    expected = [(row['physical'], row['action']) for row in events]
    language = ram[0x081325BA - 0x08000000]
    language_mirror = ram[0x080D7A55 - 0x08000000]
    policy = summary['audio']['start_policy']
    checks = {
        'bounded_run_without_crash': completed.returncode == 2 and summary['result'] == 'budget_exhausted',
        'realtime': summary['timing']['mode'] == 'realtime',
        'all_physical_transitions': actual == expected,
        'all_native_key_callbacks': summary['callbacks']['completed_key_callbacks'] == len(events),
        'language_english': language == language_mirror == 1,
        'unsupported_score_failure_path': policy['counts'].get('unsupported_score_failures', 0) >= 2,
        'sim_ready': summary['sim']['firmware_ready'],
        'native_backend': summary['native_hooks']['backend'] == 'native',
        'firmware_milestones': all(value == 'PASS' for value in summary['milestone_status'].values()),
    }
    report = dict(mode=args.mode, command=command, returncode=completed.returncode,
                  seconds=elapsed, quanta=summary['quanta'], ticks=summary['virtual_ticks'],
                  language=language, language_mirror=language_mirror, key_transitions=transitions,
                  completed_key_callbacks=summary['callbacks']['completed_key_callbacks'],
                  unsupported_score_policy=policy, failure_trace=failures,
                  executable_sha256=sha256(executable), frame=str(output / 'main-latest.png'),
                  frame_raw_sha256=sha256(output / 'main-latest.raw'), checks=checks,
                  passed=all(checks.values()))
    (output / 'package-language-verification.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('mode', 'seconds', 'quanta', 'ticks', 'language',
                     'language_mirror', 'completed_key_callbacks', 'checks', 'passed')}, indent=2), flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
