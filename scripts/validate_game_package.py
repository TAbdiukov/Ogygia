"""Run an original game through a frozen executable's physical-key input path.

The firmware is an external runtime argument. This validator only supplies normal
keys and reads final diagnostics; it never changes guest RAM, PC, or handlers.
A finite quantum budget can end before startup or after a game-over transition;
those runs are reported as failures rather than claimed as active gameplay.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
GAMES = {
    'corsair': dict(menu_key='Numpad9', logical_id=3, phase_address=0x080165AA, active_phase=4),
    'stone-axe': dict(menu_key='Numpad4', logical_id=1, phase_address=0x08016548, active_phase=2),
}
MILESTONES = (
    'scatterload', 'vectors', 'reset_vector', 'stateful_rtos', 'task64_created',
    'task_count', 'gui_entry', 'gui_loop', 'first_frame', 'nonblank_frame',
    'native_audio_worker', 'timer_callback', 'key_event', 'key_received', 'frame_after_key',
)


def sha256(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--mode', choices=('debug', 'release'), default='release')
    parser.add_argument('--game', choices=tuple(GAMES), default='corsair')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--max-quanta', type=int, default=8500)
    parser.add_argument('--quanta-start', type=int, default=5600)
    parser.add_argument('--quanta-gap', type=int, default=300)
    parser.add_argument('--timeout', type=float, default=180)
    parser.add_argument('--window-loop', action='store_true',
                        help='Use the ordinary Pygame window loop with subprocess-local SDL dummy drivers')
    args = parser.parse_args()
    if args.max_quanta <= 0 or args.timeout <= 0 or args.quanta_start < 0 or args.quanta_gap <= 10:
        parser.error('Budgets must be positive, --quanta-start nonnegative, and --quanta-gap greater than 10')
    game = GAMES[args.game]
    output = (args.output or ROOT / 'artifacts' / 'devices' / 'lg-w5200' / f'game-package-{args.game}-{args.mode}').resolve()
    output.mkdir(parents=True, exist_ok=True)
    executable = ROOT / 'dist' / f'w5200emu-{args.mode}' / f'w5200emu-{args.mode}.exe'
    sequence = [(3000, 'F1'), (3300, 'Numpad1'), (3600, 'Numpad8'),
                (3900, game['menu_key']), (4200, 'Numpad7'),
                (4500, 'Enter'), (4800, 'Enter')]
    if args.game == 'corsair':
        sequence.append((5100, 'Enter'))
    # The guest must execute between menu keys. Host-time gaps alone can
    # queue an entire sequence while the native task is outside a safe point.
    # Conjunctive quantum minima retain normal guest execution and key input.
    events = [dict(tick=tick + delay,
                   quanta=args.quanta_start + index * args.quanta_gap + delay,
                   physical=key, action=action)
              for index, (tick, key) in enumerate(sequence)
              for delay, action in ((0, 1), (10, 0))]
    script = output / 'game-input.json'
    script.write_text(json.dumps(events, indent=2) + '\n', encoding='utf8')
    command = [str(executable), str(args.firmware.resolve()), '--realtime',
               '--sim', '--fresh-nvram', '--nvram', str(output / 'w5200.nv'),
               '--input-script', str(script), '--max-quanta', str(args.max_quanta),
               '--output', str(output)]
    environment = None
    if args.window_loop:
        environment = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    else:
        command.append('--headless')
    report = dict(mode=args.mode, game=args.game, command=command, window_loop=args.window_loop,
                  requested_key_events=events, checks={}, errors=[], passed=False,
                  scope='Original physical-key path and final active-game state; not an FPS benchmark')
    started_ns, started = time.time_ns(), time.monotonic()
    try:
        executable_hash = sha256(executable)
        report['executable_sha256'] = executable_hash
        report['firmware_sha256'] = sha256(args.firmware)
        with (output / 'process-output.txt').open('w', encoding='utf8') as log:
            result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=args.timeout, env=environment)
        report['returncode'] = result.returncode
        summary_path, trace_path = output / 'summary.json', output / 'trace.jsonl'
        if min(summary_path.stat().st_mtime_ns, trace_path.stat().st_mtime_ns) < started_ns:
            raise ValueError('Runtime summary/trace predates this subprocess; stale artifacts cannot validate it')
        summary = json.loads(summary_path.read_text(encoding='utf8'))
        ram = (output / 'ram-08000000.bin').read_bytes()
        transitions, frames, diagnostics, received_keys = [], [], [], []
        with trace_path.open(encoding='utf8') as log:
            for line in log:
                row = json.loads(line)
                if row.get('category') == 'key' and row.get('event') == 'host_transition':
                    transitions.append(row)
                if row.get('category') == 'key' and row.get('event') == 'gui_received_key':
                    received_keys.append(row)
                if (row.get('category') == 'lcd' and row.get('event') == 'frame'
                        and row.get('display') == 'main'):
                    frames.append(row)
                if ((row.get('category') == 'cpu' and row.get('event') in
                     {'trap', 'invalid', 'unaligned_trap', 'unconfirmed_page_padding'})
                        or row.get('category') == 'poll'):
                    diagnostics.append(row)
        logical_id = int.from_bytes(ram[0x16154:0x16158], 'little')
        phase = ram[game['phase_address'] - 0x08000000]
        last_input_seq = transitions[-1]['seq'] if transitions else -1
        changed = [row for row in frames if row.get('changed') and row['seq'] > last_input_seq]
        raw_path = output / 'main-latest.raw'
        raw_hash = sha256(raw_path)
        last_changed = next((row for row in reversed(frames) if row.get('changed')), None)
        numbered = output / f"main-{last_changed['number']:06d}.raw" if last_changed else None
        clock = summary['timing']['host_clock'] or {}
        callbacks = summary['callbacks']
        active = callbacks['active']
        checks = dict(
            bounded_run_without_crash=result.returncode == 2 and summary['result'] == 'budget_exhausted'
                and summary['quanta'] == args.max_quanta,
            current_executable_unchanged=sha256(executable) == executable_hash,
            realtime=summary['timing']['mode'] == 'realtime',
            exact_native_tick_rate=clock.get('tick_rate_numerator') == 650
                and clock.get('tick_rate_denominator') == 3,
            host_tick_accounting=clock.get('armed') is True and
                clock.get('due_ticks') == clock.get('elapsed_ns', -1) * 650 // 3_000_000_000,
            all_physical_transitions=[(row['physical'], row['action']) for row in transitions]
                == [(row['physical'], row['action']) for row in events],
            all_native_key_callbacks=callbacks['completed_key_callbacks'] == len(events)
                and not any(item['kind'] == 'key' for item in callbacks['pending'])
                and (active is None or active.get('kind') != 'key'),
            original_gui_received_keys=len(received_keys) == len(events),
            firmware_milestones=all(summary['milestone_status'].get(name) == 'PASS' for name in MILESTONES),
            native_backend=summary['native_hooks']['backend'] == 'native',
            sim_ready=summary['sim']['firmware_ready'] is True,
            no_cpu_or_poll_diagnostic=not diagnostics,
            original_game_selected=logical_id == game['logical_id'],
            original_game_active=phase == game['active_phase'],
            animation_after_all_keys=len({row['digest'] for row in changed}) >= 2,
            final_frame_from_current_trace=bool(last_changed and numbered and numbered.is_file()
                and frames[-1]['digest'] == last_changed['digest'] == raw_hash == sha256(numbered)
                and raw_path.stat().st_size == 4096 and numbered.stat().st_size == 4096),
        )
        report.update(checks=checks, quanta=summary['quanta'], ticks=summary['virtual_ticks'],
                      timing=summary['timing'], callbacks=callbacks,
                      observed_game=dict(logical_id=logical_id, phase=phase,
                          phase_address=hex(game['phase_address']), expected_active_phase=game['active_phase']),
                      key_transitions=transitions, original_gui_key_receives=len(received_keys),
                      changed_frames_after_keys=changed, main_flushes=len(frames),
                      diagnostics=diagnostics, frame_raw_sha256=raw_hash,
                      frame=str(output / 'main-latest.png'),
                      summary_sha256=sha256(summary_path), trace_sha256=sha256(trace_path),
                      passed=all(checks.values()))
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired) as error:
        report['errors'].append(f'{type(error).__name__}: {error}')
    report['seconds'] = time.monotonic() - started
    (output / 'validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    print(json.dumps({key: report[key] for key in
        ('mode', 'game', 'seconds', 'checks', 'errors', 'passed')}, indent=2), flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
