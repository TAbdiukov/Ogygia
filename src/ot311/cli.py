"""OT-311 source/runtime entry, selected with --machine alcatel-ot311."""
import argparse
import json
from pathlib import Path

from phoneemu import APP_NAME
from phoneemu.artifacts import device_artifact_root
from phoneemu.at_interfaces import add_at_arguments, at_requests, list_channels
from phoneemu.crash_report import crash_reporter
from phoneemu.device_definition import load_host_settings
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from phoneemu.trace import Trace

from .machine import OT311Machine
from .profile import load_profile


def build_parser():
    parser = argparse.ArgumentParser(description=f'{APP_NAME} runs original Alcatel OT-311 firmware')
    parser.add_argument('firmware', type=Path, nargs='?',
                        help='External OT-311 dump or 7z archive containing that dump')
    parser.add_argument('--profile', choices=('alcatel-ot311',))
    add_at_arguments(parser)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--set', action='append', default=[], dest='overrides')
    parser.add_argument('--host-config', type=Path)
    parser.add_argument('--host-set', action='append', default=[])
    parser.add_argument('--sim', action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument('--startup-settings', default=None)
    parser.add_argument('--mute', action='store_true')
    parser.add_argument('--volume', type=float)
    parser.add_argument('--nvram', type=Path)
    parser.add_argument('--fresh-nvram', action='store_true')
    parser.add_argument('--read-only-nvram', action='store_true')
    parser.add_argument('--max-quanta', type=int)
    parser.add_argument('--load-state', type=Path,
                        help='Resume a complete compatible state; external firmware is still required')
    parser.add_argument('--save-state', type=Path,
                        help='Save a complete state when this run stops at a supported boundary')
    parser.add_argument('--output', type=Path,
                        default=device_artifact_root('alcatel-ot311') / 'latest')
    parser.add_argument('--trace', default='boot,mmio,assertion,cpu,bootstrap')
    parser.add_argument('--stop-at')
    display = parser.add_mutually_exclusive_group()
    display.add_argument('--headless', action='store_true',
                         help='Run without a phone window')
    display.add_argument('--window', action='store_false', dest='headless',
                         help='Accepted for launcher compatibility; native display is not yet available')
    parser.add_argument('--exit-on-stop', action='store_true')
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    report_crash = crash_reporter('alcatel-ot311', args)
    try:
        at_requests(args, 'alcatel-ot311', headless=True)
    except ValueError as error:
        parser.error(str(error))
    if args.at_list_channels:
        print(list_channels('alcatel-ot311'))
        return 0
    if args.firmware is None:
        parser.error('firmware is required unless --at-list-channels is used')
    if args.max_quanta is not None and args.max_quanta < 0:
        parser.error('--max-quanta must be zero (unlimited) or positive')
    load_host_settings('alcatel-ot311', args.host_config, args.host_set)
    profile = load_profile(args.config, args.overrides)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    budget = args.max_quanta if args.max_quanta is not None else 10000
    if budget == 0:
        budget = 10**9
    trace = Trace(output, args.trace)
    machine = None
    result = 'startup'
    status = 1
    try:
        machine = OT311Machine(args.firmware, profile=profile, trace=trace, stop_at=args.stop_at)
        if args.load_state is not None:
            replacement = load_state(machine, args.load_state)
            machine = replacement
            trace('boot', 'host_state_loaded', path=str(args.load_state))
        result = machine.run(budget)
        status = 0 if result != 'budget_exhausted' else 2
        if args.save_state is not None:
            save_state(machine, args.save_state,
                       protected_inputs=tuple(path for path in (args.firmware, args.config,
                                                                args.load_state) if path is not None))
    except (Trap, ValueError, OSError) as error:
        result = str(error)
        status = 1
        print(f'[OT-311] {result}', flush=True)
        report_crash(error, machine=machine, phase='run')
    finally:
        summary = {'machine': 'alcatel-ot311', 'result': result, 'exit_status': status}
        if machine is not None:
            try:
                summary.update(machine.snapshot())
            except Exception as error:
                summary['snapshot_error'] = str(error)
        (output / 'summary.json').write_text(json.dumps(summary, indent=2, default=str) + '\n',
                                            encoding='utf8')
        trace.close()
    print(result, flush=True)
    return status
