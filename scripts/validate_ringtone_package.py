"""Validate Fun > My Folder > Ring-tone through a standalone executable's input path."""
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
    output = (args.output or ROOT / 'artifacts' / 'devices' / 'lg-w5200' / ('ringtone-package-' + args.mode)).resolve()
    output.mkdir(parents=True, exist_ok=True)
    executable = ROOT / 'dist' / ('w5200emu-' + args.mode) / ('w5200emu-' + args.mode + '.exe')
    sequence = [(5000, 'F1'), (5300, 'Numpad1'), (5600, 'Numpad7'), (5900, 'Numpad4')]
    events = [dict(tick=tick + delay, physical=key, action=action)
              for tick, key in sequence for delay, action in ((0, 1), (10, 0))]
    script = output / 'ringtone-input.json'
    script.write_text(json.dumps(events, indent=2) + '\n', encoding='utf8')
    command = [str(executable), str(args.firmware.resolve()), '--headless', '--deterministic',
               '--set', 'timer.quanta_per_tick=1',
               '--sim', '--fresh-nvram', '--nvram', str(output / 'phone.nv'),
               '--input-script', str(script), '--max-quanta', '6500', '--output', str(output)]
    started = time.monotonic()
    with (output / 'process-output.txt').open('w', encoding='utf8') as log:
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout)
    summary = json.loads((output / 'summary.json').read_text(encoding='utf8'))
    transitions = []
    ringtone_stores = []
    empty_frames = []
    expected_frame = 'a472da4c4c61787bb38323b9d59bb3b18326bb842b3f7632e382a0e50c18fe85'
    with (output / 'trace.jsonl').open(encoding='utf8') as log:
        for line in log:
            row = json.loads(line)
            if row.get('event') == 'host_transition': transitions.append(row)
            if row.get('event') == 'null_ringtone_store_tolerated': ringtone_stores.append(row)
            if (row.get('category') == 'lcd' and row.get('event') == 'frame'
                    and row.get('display') == 'main' and row.get('changed')
                    and row.get('digest') == expected_frame):
                empty_frames.append(row)
    checks = dict(
        bounded_run_without_crash=result.returncode == 2 and summary['result'] == 'budget_exhausted',
        deterministic=summary['timing']['mode'] == 'deterministic',
        all_native_key_callbacks=summary['callbacks']['completed_key_callbacks'] == len(events),
        all_physical_transitions=[(r['physical'], r['action']) for r in transitions]
            == [(r['physical'], r['action']) for r in events],
        phone_menu_keys=[r['code'] for r in transitions] == [23, 23, 8, 8, 6, 6, 7, 7],
        exact_cleanup_write=len(ringtone_stores) == 1 and
            all((r['address'],r['width'],r['value'],r['task']) == (0x40C,1,0,64) for r in ringtone_stores),
        original_list_empty_frame=any(
            hashlib.sha256((output / f"main-{row['number']:06d}.raw").read_bytes()).hexdigest()
            == expected_frame for row in empty_frames),
        no_audio_errors=not summary['audio']['errors'],
        native_backend=summary['native_hooks']['backend'] == 'native',
        sim_ready=summary['sim']['firmware_ready'],
        firmware_milestones=all(v == 'PASS' for v in summary['milestone_status'].values()),
    )
    report = dict(mode=args.mode, command=command, seconds=time.monotonic()-started,
        ticks=summary['virtual_ticks'], quanta=summary['quanta'], returncode=result.returncode,
        completed_key_callbacks=summary['callbacks']['completed_key_callbacks'],
        transitions=transitions, ringtone_stores=ringtone_stores, empty_frames=empty_frames, checks=checks,
        executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
        frame_raw_sha256=hashlib.sha256((output/'main-latest.raw').read_bytes()).hexdigest(),
        passed=all(checks.values()))
    (output/'validation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print(json.dumps(report,indent=2),flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
