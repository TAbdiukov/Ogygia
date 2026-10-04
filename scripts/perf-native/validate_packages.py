"""Run deterministic firmware and AT checks against the final native packages."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    args = parser.parse_args()
    results = []
    for mode in ('debug', 'release'):
        executable = ROOT / 'dist' / f'w5200emu-{mode}' / f'w5200emu-{mode}.exe'
        for task in ('interactive', 'at'):
            output = ROOT / 'artifacts' / 'devices' / 'lg-w5200' / f'{mode}-{task}'
            output.mkdir(parents=True, exist_ok=True)
            command = [str(executable), str(args.firmware), '--headless', '--deterministic',
                       '--fresh-nvram', '--nvram', str(output / 'phone.nv'),
                       '--max-quanta', '400', '--output', str(output)]
            if task == 'interactive':
                command += ['--input-script', str(ROOT / 'examples' / 'dial-1.json')]
            else:
                command += ['--at-script', str(ROOT / 'examples' / 'at-basic.txt')]
            start = time.perf_counter()
            with (output / 'process-output.txt').open('w') as stream:
                result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            elapsed = time.perf_counter() - start
            summary = json.loads((output / 'summary.json').read_text())
            assert result.returncode == 2, (mode, task, result.returncode)
            assert summary['result'] == 'budget_exhausted'
            assert summary['quanta'] == 400
            assert summary['timing']['mode'] == 'deterministic'
            hooks = summary['native_hooks']
            assert hooks['backend'] == hooks['alignment'] == hooks['block_history'] == 'native', hooks
            if task == 'interactive':
                assert all(value == 'PASS' for value in summary['milestone_status'].values()), summary['milestone_status']
                assert summary['callbacks']['completed_key_callbacks'] == 2
                assert summary['callbacks']['active'] is None
            else:
                assert summary['at']['completed'] == 5
                assert summary['at']['active'] is None
                assert summary['at']['waiting'] is None
                assert not summary['at']['queued']
            frame = output / 'main-latest.raw'
            record = {'mode': mode, 'task': task, 'seconds': elapsed,
                      'timing_scope': 'whole subprocess including startup, shutdown, and snapshot output',
                      'returncode': result.returncode, 'native_hooks': hooks,
                      'quanta': summary['quanta'], 'virtual_ticks': summary['virtual_ticks'],
                      'frame_sha256': hashlib.sha256(frame.read_bytes()).hexdigest(),
                      'executable_sha256': hashlib.sha256(executable.read_bytes()).hexdigest()}
            results.append(record)
            print(json.dumps(record), flush=True)
    path = ROOT / 'artifacts' / 'shared' / 'perf-native-final-validation.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2) + '\n')
    print(path)


if __name__ == '__main__':
    main()
