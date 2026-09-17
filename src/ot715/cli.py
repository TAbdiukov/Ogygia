"""OT-715 source/runtime entry, selected with --machine alcatel-ot715."""
import argparse
import json
from dataclasses import replace
from pathlib import Path
from phoneemu.errors import Trap
from phoneemu.trace import Trace
from .machine import OT715Machine
from .display import OT715Window
from .profile import load_profile


def build_parser():
    parser = argparse.ArgumentParser(description='Alcatel OT-715 original ARM/Thumb firmware bring-up')
    parser.add_argument('firmware', help='External raw OT-715 .dat image')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--output', default='artifacts/ot715-latest')
    parser.add_argument('--profile', choices=['alcatel-ot715'], default='alcatel-ot715')
    parser.add_argument('--config', help='OT715 JSON profile (see profiles/alcatel-ot715.json)')
    parser.add_argument('--max-quanta', type=int, default=10000)
    parser.add_argument('--quantum', type=int)
    parser.add_argument('--nvram', help='Sparse NOR delta state; defaults to output/ot715.nv')
    parser.add_argument('--fresh-nvram', action='store_true', help='Start from supplied image without saved deltas')
    parser.add_argument('--read-only-nvram', action='store_true')
    parser.add_argument('--factory-resource-fallback', action='store_true',
                        help='Enable the guarded synthetic factory-resource compatibility path')
    parser.add_argument('--stop-at')
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,poll')
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    output = Path(args.output)
    trace = Trace(output, args.trace)
    machine = None
    ui = None
    result, status = 'initialization failed', 1
    try:
        profile = load_profile(args.config)
        if args.factory_resource_fallback:
            profile = replace(profile, factory_resource_fallback=True)
        machine = OT715Machine(args.firmware, trace=trace, stop_at=args.stop_at, output_dir=output,
                              profile=profile, nvram=args.nvram or output / 'ot715.nv',
                              fresh_nvram=args.fresh_nvram, read_only_nvram=args.read_only_nvram)
        if not args.headless:
            ui = OT715Window(machine.display, machine.keypad, scale=profile.scale)
        result = machine.run(args.max_quanta, quantum=args.quantum, ui=ui)
        status = 2 if result == 'budget_exhausted' else 0
    except (Trap, ValueError, OSError) as error:
        result = str(error)
        trace('cpu', 'trap', reason=result)
    except KeyboardInterrupt:
        result, status = 'interrupted', 130
    finally:
        errors = []
        cleanup = []
        if machine:
            cleanup.extend((('restore flash bus', machine.flash_bus.restore),
                            ('save NOR state', machine.flash.save),
                            ('capture display', lambda: machine.display.capture_if_dirty(machine.read))))
        if ui:
            cleanup.append(('close window', ui.close))
        try:
            for label, action in cleanup:
                try:
                    action()
                except Exception as error:
                    errors.append(f'{label}: {error}')
            summary = {'machine': 'alcatel-ot715'}
            if machine:
                try:
                    summary = machine.snapshot()
                except Exception as error:
                    errors.append(f'snapshot: {error}')
            if errors:
                result += '; cleanup failed: ' + '; '.join(errors)
                status = 1
            summary.update(result=result, exit_status=status)
            try:
                (output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf8')
            except OSError as error:
                result += '; summary write failed: ' + str(error)
                status = 1
        finally:
            trace.close()
    print(json.dumps(dict(result=result, milestones=summary.get('milestones', {}),
                          output_directory=str(output.resolve())), indent=2))
    return status
