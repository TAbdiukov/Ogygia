"""Verify local operator registration and full battery in a frozen executable.

Only public CLI options are used. Any supplied NVRAM is copied into the output
directory; the source state is never modified. Final RAM and LCD captures are
read-only verification artifacts.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from phoneemu.sim_card import DEFAULT_OPERATOR_NAME

SEARCH_TIMERS = (0x080FC6FC, 0x080FC708, 0x080FC714, 0x080FC720)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--mode', choices=('debug', 'release'), default='release')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--nvram', type=Path)
    parser.add_argument('--operator-name', default=DEFAULT_OPERATOR_NAME)
    parser.add_argument('--max-quanta', type=int, default=6000)
    parser.add_argument('--timeout', type=float, default=150)
    args = parser.parse_args()
    output = (args.output or ROOT / 'artifacts' / 'devices' / 'lg-w5200' / ('package-local-' + args.mode)).resolve()
    output.mkdir(parents=True, exist_ok=True)
    executable = ROOT / 'dist' / ('w5200emu-' + args.mode) / ('w5200emu-' + args.mode + '.exe')
    state = output / 'w5200.nv'
    source_hash = None
    if args.nvram:
        source = args.nvram.resolve()
        if source == state:
            raise ValueError('Source NVRAM must differ from the isolated output state')
        source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        shutil.copy2(source, state)
    command = [str(executable), str(args.firmware.resolve()), '--headless', '--realtime',
               '--sim', '--operator-name', args.operator_name, '--nvram', str(state),
               '--max-quanta', str(args.max_quanta), '--output', str(output)]
    if not args.nvram:
        command.append('--fresh-nvram')
    start = time.monotonic()
    with (output / 'process-output.txt').open('w', encoding='utf-8') as stream:
        completed = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
                                   timeout=args.timeout)
    seconds = time.monotonic() - start
    summary = json.loads((output / 'summary.json').read_text(encoding='utf-8'))
    ram = (output / 'ram-08000000.bin').read_bytes()
    def memory(address, length):
        return ram[address - 0x08000000:address - 0x08000000 + length]
    operator_block = memory(0x0813918C, 92)
    operator = operator_block[1:49].split(b'\x00', 1)[0].decode('ascii')
    template = operator_block[64:92].split(b'\x00', 1)[0].decode('ascii')
    gauge = int.from_bytes(memory(0x081391F2, 2), 'little')
    timer_handles = [int.from_bytes(memory(address + 6, 2), 'little') for address in SEARCH_TIMERS]
    startup_dialog = int.from_bytes(memory(0x08131F20, 4), 'little')
    milestones = ('scatterload', 'vectors', 'reset_vector', 'stateful_rtos', 'task64_created',
                  'task_count', 'gui_entry', 'gui_loop', 'first_frame', 'nonblank_frame',
                  'native_audio_worker', 'timer_callback')
    checks = {
        'bounded_execution': completed.returncode == 2 and summary['result'] == 'budget_exhausted',
        'at_least_20_seconds': summary['virtual_ticks'] >= 2000,
        'realtime': summary['timing']['mode'] == 'realtime',
        'original_startup_closed': startup_dialog == 0,
        'sim_ready': summary['sim']['firmware_ready'],
        'registered': summary['network']['registered'],
        'network_work_completed': not summary['network']['pending'] and not summary['network']['active'],
        'configured_operator_in_guest_ram': operator == template == args.operator_name,
        'original_search_timers_stopped': timer_handles == [0x7fff] * 4,
        'full_battery_in_guest_ram': gauge == summary['battery']['native_gauge_level'] == 3,
        'native_backend': summary['native_hooks']['backend'] == 'native',
        'firmware_milestones': all(summary['milestone_status'][name] == 'PASS' for name in milestones),
        'source_nvram_preserved': not args.nvram or hashlib.sha256(args.nvram.read_bytes()).hexdigest() == source_hash,
    }
    report = dict(mode=args.mode, command=command, seconds=seconds, quanta=summary['quanta'],
                  ticks=summary['virtual_ticks'], operator=operator, native_battery_level=gauge,
                  startup_dialog=startup_dialog, search_timer_handles=timer_handles,
                  executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
                  source_nvram_sha256=source_hash, network=summary['network'], battery=summary['battery'],
                  frame=str(output / 'main-latest.png'),
                  frame_raw_sha256=hashlib.sha256((output / 'main-latest.raw').read_bytes()).hexdigest(),
                  checks=checks, passed=all(checks.values()))
    (output / 'package-local-verification.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('mode','seconds','quanta','ticks','operator',
                                               'native_battery_level','checks','passed')}, indent=2), flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
