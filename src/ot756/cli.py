"""Explicit OT-756 diagnostic launch; native handset UI is still being brought up."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from phoneemu.artifacts import device_artifact_root
from phoneemu.errors import Trap
from phoneemu.trace import Trace
from .machine import MILESTONES, OT756Machine
from .profile import load_profile


def build_parser():
    parser = argparse.ArgumentParser(description='Alcatel OT-756 original reset diagnostic')
    parser.add_argument('firmware', nargs='?')
    parser.add_argument('--profile', choices=['alcatel-ot756'], default='alcatel-ot756')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--config')
    parser.add_argument('--host-config')
    parser.add_argument('--host-set', action='append', default=[])
    parser.add_argument('--output', default=str(device_artifact_root('alcatel-ot756') / 'latest'))
    parser.add_argument('--max-quanta', type=int, default=10000)
    parser.add_argument('--quantum', type=int)
    parser.add_argument('--stop-at', choices=MILESTONES)
    parser.add_argument('--lcd-capture', action='store_true',
                        help='Export a complete native-written LCD GRAM plane using the documented virtual projection')
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,mmio,rom_hle,serial_fifo')
    parser.add_argument('--nvram')
    parser.add_argument('--fresh-nvram', action='store_true')
    parser.add_argument('--read-only-nvram', action='store_true')
    parser.add_argument('--sim', action='store_true')
    parser.add_argument('--mute', action='store_true')
    parser.add_argument('--volume', type=float)
    parser.add_argument('--operator-name')
    timing = parser.add_mutually_exclusive_group()
    timing.add_argument('--deterministic', action='store_true')
    timing.add_argument('--realtime', action='store_true')
    from phoneemu.at_interfaces import add_at_arguments
    add_at_arguments(parser)
    return parser


def tree_identity():
    root = Path(__file__).resolve().parents[2]
    def git(*arguments):
        try:
            result = subprocess.run(['git', *arguments], cwd=root, capture_output=True, text=True)
        except OSError:
            return None
        return result.stdout.strip() if result.returncode == 0 else None
    files = sorted(path for folder in ('src', 'devices', 'profiles', 'tests', 'scripts')
                   for path in (root / folder).rglob('*')
                   if path.is_file() and '__pycache__' not in path.parts
                   and path.suffix in ('.py', '.json', '.ps1'))
    digest = sha256()
    project = root / 'pyproject.toml'
    if not project.is_file():
        from phoneemu import __version__
        return dict(revision=None, dirty=None, code_fingerprint=None,
                    package_version=__version__, fingerprint_scope='source tree unavailable in installed package')
    for path in [*files, project]:
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b'\0' + path.read_bytes() + b'\0')
    return dict(revision=git('rev-parse', 'HEAD'), dirty=git('status', '--porcelain'),
                code_fingerprint=digest.hexdigest())


def validate_paths(firmware, output, nvram, config=None, host_config=None, *, capture=False):
    inputs = [Path(path) for path in (firmware, nvram, config, host_config) if path is not None]
    generated = [output / name for name in ('trace.jsonl', 'summary.json', 'run-manifest.json')]
    if capture:
        generated.append(output / 'lcd.png')
    for index, path in enumerate(inputs):
        for other in inputs[index+1:]:
            if path.resolve() == other.resolve() or path.exists() and other.exists() and path.samefile(other):
                raise ValueError('OT756 firmware/storage/configuration paths must be separate')
        for target in generated:
            if path.resolve() == target.resolve() or path.exists() and target.exists() and path.samefile(target):
                raise ValueError('OT756 generated output aliases an input or storage path')


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    from phoneemu.at_interfaces import at_requests, list_channels
    from phoneemu.device_definition import load_host_settings
    machine = trace = None
    status, result = 1, 'initialization failed'
    try:
        at_requests(args, 'alcatel-ot756', headless=args.headless)
        if args.at_list_channels:
            print(list_channels('alcatel-ot756'), flush=True)
            return 0
        if args.firmware is None:
            raise ValueError('OT756 firmware is required')
        settings = load_host_settings('alcatel-ot756', args.host_config, args.host_set)
        if args.sim or args.operator_name:
            raise ValueError('OT756 SIM transport is unavailable')
        if settings['allow_any_input']:
            raise ValueError('OT756 direct typing is unavailable')
        if args.realtime or settings['timing_mode'] == 'realtime':
            raise ValueError('OT756 realtime device clocks are unverified; use deterministic diagnostics')
        if args.volume is not None:
            raise ValueError('OT756 audio output is unavailable')
        if not args.headless:
            raise ValueError('OT756 currently supports --headless diagnostics; LCD/host controls are unavailable')
        if args.max_quanta <= 0:
            raise ValueError('OT756 diagnostics require a positive --max-quanta budget')
        output = Path(args.output)
        nvram = Path(args.nvram) if args.nvram else output / 'ot756.nv'
        validate_paths(args.firmware, output, nvram, args.config, args.host_config, capture=args.lcd_capture)
        # Validate image and profile before creating output or touching storage.
        from .firmware import load_ot756
        image = load_ot756(args.firmware)
        profile = load_profile(args.config, quantum=args.quantum)
        identity = tree_identity()
        start_storage = dict(path=str(nvram), fresh_baseline=args.fresh_nvram,
            firmware_baseline=image.sha256, read_only=args.read_only_nvram,
            delta_sha256=(sha256(nvram.read_bytes()).hexdigest()
                          if nvram.is_file() and not args.fresh_nvram else None))
        started = datetime.now(timezone.utc).isoformat()
        host_start = time.monotonic()
        trace = Trace(output, args.trace)
        machine = OT756Machine(image.path, profile, trace=trace, output=output,
            nvram=nvram, fresh=args.fresh_nvram, read_only=args.read_only_nvram, stop_at=args.stop_at)
        try:
            result = machine.run(args.max_quanta)
            status = 2 if result == 'budget_exhausted' else 0
        except KeyboardInterrupt:
            result, status = 'interrupted', 130
        except (Trap, ValueError, OSError) as error:
            result, status = str(error), 1
            trace('cpu', 'trap', reason=result)
        summary = dict(machine.summary(), result=result, exit_status=status)
        capture = dict(requested=args.lcd_capture, status='NOT_REQUESTED')
        if args.lcd_capture:
            projection = machine.board.lcd.projection()
            capture.update({key:value for key,value in projection.items() if key != 'rgb'})
            capture['status'] = 'CAPTURED' if projection['available'] else 'UNAVAILABLE'
            target = output / 'lcd.png'
            if projection['available']:
                from PIL import Image
                Image.frombytes('RGB', (projection['width'], projection['height']), projection['rgb']).save(target)
                capture.update(path=target.name, sha256=sha256(target.read_bytes()).hexdigest(),
                               scope='Native-written GRAM under virtual projection; no Home milestone claim')
            else:
                # The output directory can be reused; a preceding session's
                # image must not appear to be this run's withheld projection.
                target.unlink(missing_ok=True)
        summary['lcd_capture'] = capture
        (output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf8')
        observed = [name for name in MILESTONES if machine.milestones.get(name)]
        manifest = dict(schema_version=1, **identity, start_utc=started,
            host_elapsed_seconds=time.monotonic()-host_start,
            firmware=dict(sha256=image.sha256, size=len(image.data)),
            profile=profile.snapshot(), policy=summary['policy'],
            rom_library=summary['rom_library'],
            nor_byte_tail=summary['nor_byte_tail'],
            serial_fifo=summary['serial_fifo'],
            free_counter_alarm=summary['free_counter_alarm'],
            frame_clock=summary['frame_clock'],
            frame_snapshot=summary['frame_snapshot'],
            board_policy=summary['board_policy'], power=summary['power'], keypad=summary['keypad'],
            pwm=summary['pwm'], lcd=summary['lcd'], lcd_capture=capture,
            startup_contact_phase=summary['startup_contact_phase'],
            origin='original reset', start_storage=start_storage, storage=summary['storage'],
            input_script=(dict(kind='configured physical startup contact', logical_key=0x17,
                sense=4, drive=2, release='after original accepted-mask store at B48F5A',
                profile_path=args.config) if profile.hold_startup_contact else None),
            work_budget=dict(quanta=args.max_quanta, quantum=profile.quantum),
            work= {key:summary[key] for key in ('requested_instructions', 'instruction_entries',
                   'completed_instructions', 'board_time')},
            observed_milestones=observed, requested_stop=args.stop_at,
            status=('STOPPED' if status == 0 else 'BUDGET_EXHAUSTED' if status == 2
                    else 'STOPPED' if status == 130 else 'FAIL'), exit_status=status,
            evidence_paths=['trace.jsonl', 'summary.json'] + (['lcd.png'] if capture['status'] == 'CAPTURED' else []),
            limitations=['No reset-to-Home, task dispatch, interactive keypad, game or native settings persistence pass',
                         'LCD GRAM projection is virtual policy; physical panel orientation/color wiring unresolved'])
        (output / 'run-manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
        print(json.dumps(dict(machine=machine.model_id, result=result, exit_status=status,
                              observed_milestones=observed, output=str(output)), indent=2))
        return status
    except (ValueError, OSError, Trap) as error:
        print('[emulator] ' + str(error), flush=True)
        return 1
    finally:
        if trace is not None:
            trace.close()
