"""Exercise Composer Listen in a built EXE with external firmware and normal keys."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import wave

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--mode', choices=('debug', 'release'), default='release')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--max-quanta', type=int, default=10000)
    parser.add_argument('--timeout', type=float, default=180)
    args = parser.parse_args()
    output = (args.output or ROOT / 'artifacts' / 'devices' / 'lg-w5200' / ('composer-package-' + args.mode)).resolve()
    output.mkdir(parents=True, exist_ok=True)
    executable = ROOT / 'dist' / ('w5200emu-' + args.mode) / ('w5200emu-' + args.mode + '.exe')
    keys = ('F1', 'Numpad1', 'Numpad9', 'Enter', 'F1', 'Numpad7')
    events = [dict(quanta=5000 + index * 400 + delay, physical=key, action=action)
              for index, key in enumerate(keys) for delay, action in ((0, 1), (10, 0))]
    script = output / 'composer-input.json'
    script.write_text(json.dumps(events, indent=2) + '\n', encoding='utf-8')
    command = [str(executable), str(args.firmware.resolve()), '--deterministic',
               '--set', 'timer.quanta_per_tick=1', '--set', 'audio.keyclick_fallback=false',
               '--set', 'audio.playback=false', '--no-at-console', '--sim', '--fresh-nvram',
               '--nvram', str(output / 'phone.nv'), '--input-script', str(script),
               '--max-quanta', str(args.max_quanta), '--output', str(output)]
    report = dict(mode=args.mode, command=command, checks={}, errors=[], passed=False)
    started_ns, started = time.time_ns(), time.monotonic()
    try:
        executable_hash = digest(executable)
        with (output / 'process-output.txt').open('w', encoding='utf-8') as log:
            result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=args.timeout, env=dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy'))
        summary_path, trace_path = output / 'summary.json', output / 'trace.jsonl'
        if min(summary_path.stat().st_mtime_ns, trace_path.stat().st_mtime_ns) < started_ns:
            raise ValueError('Stale runtime summary or trace')
        summary = json.loads(summary_path.read_text(encoding='utf-8'))
        transitions, audio = [], []
        with trace_path.open(encoding='utf-8') as log:
            for line in log:
                row = json.loads(line)
                if row.get('category') == 'audio': audio.append(row)
                if row.get('category') == 'key' and row.get('event') == 'host_transition': transitions.append(row)
        starts = [r for r in audio if r['event'] == 'score_device_started' and r['repeat'] == 1]
        start = starts[-1] if starts else None
        pcm = [r for r in audio if r['event'] == 'pcm' and r.get('source') == 'firmware_score']
        completions = [r for r in audio if r['event'] == 'score_device_completion_returned' and r.get('result') == 0]
        completed = bool(start and any(r['seq'] > start['seq'] for r in completions))
        assets = [r for r in audio if r['event'] == 'firmware_asset' and r['format_id'] == 3 and r['repeat'] == 1]
        state = summary['audio']['score_device']
        ram = (output / 'ram-08000000.bin').read_bytes()
        def word(address): return int.from_bytes(ram[address - 0x08000000:address - 0x08000000 + 4], 'little')
        with wave.open(str(output / 'audio.wav'), 'rb') as stream:
            signal = stream.readframes(stream.getnframes())
            wav_frames = stream.getnframes()
        checks = dict(
            bounded_without_crash=result.returncode == 2 and summary['result'] == 'budget_exhausted',
            current_executable=digest(executable) == executable_hash,
            all_physical_keys=[(r['physical'], r['action']) for r in transitions] == [(r['physical'], r['action']) for r in events],
            all_key_callbacks=summary['callbacks']['completed_key_callbacks'] == len(events),
            all_milestones=all(v == 'PASS' for v in summary['milestone_status'].values()),
            composer_listen_asset=bool(assets), finite_score_started=bool(start), native_completion=completed,
            firmware_score_pcm=bool(pcm) and wav_frames > 0 and any(signal),
            no_host_key_fallback=summary['audio']['counts'].get('host_keyclick', 0) == 0,
            no_audio_error=not summary['audio']['errors'], no_contract_rejection=state['counts'].get('contract_rejected', 0) == 0,
            native_handles_freed=word(0x08016E2C) == word(0x08016E30) == 0,
            no_pending_score=state['active'] is None and state['playing'] is None,
        )
        report.update(checks=checks, passed=all(checks.values()), executable_sha256=executable_hash,
                      firmware_sha256=digest(args.firmware), returncode=result.returncode,
                      quanta=summary['quanta'], ticks=summary['virtual_ticks'], score_device=state,
                      wav_frames=wav_frames, score_pcm=pcm, starts=starts, completions=completions)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired, wave.Error) as error:
        report['errors'].append(str(error))
    report['seconds'] = time.monotonic() - started
    (output / 'validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: report[key] for key in ('mode', 'passed', 'checks', 'errors', 'seconds')}, indent=2), flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
