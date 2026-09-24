"""OT-715 source/runtime entry, selected with --machine alcatel-ot715."""
import argparse
import json
import re
from dataclasses import replace
from pathlib import Path
from phoneemu.errors import Trap
from phoneemu.trace import Trace
from .machine import OT715Machine
from .display import OT715Window
from .profile import load_profile


def _same_path(left, right):
    if left.resolve() == right.resolve():
        return True
    try:
        return left.samefile(right)  # Existing hard links need identity checks.
    except FileNotFoundError:
        return False


def _capture_filename(name):
    if name.casefold() in ('main-latest.png', 'main-latest.raw'):
        return True
    match = re.fullmatch(r'main-(\d{6,})\.(png|raw|json)', name, re.IGNORECASE)
    return bool(match and int(match[1]) > 0 and match[1] == f'{int(match[1]):06d}')


def _validate_paths(firmware, nvram, output, config=None):
    """Reject destructive aliases before opening any generated output file."""
    inputs = [('firmware input', Path(firmware))]
    if config is not None:
        inputs.append(('profile input', Path(config)))
    for label, path in inputs:
        if _same_path(path, nvram):
            raise ValueError(f'OT715 NVRAM state must not replace the {label}')
    protected = [*inputs, ('NVRAM state', nvram)]
    generated = [output / name for name in ('trace.jsonl', 'summary.json',
                                           'main-latest.png', 'main-latest.raw')]
    # Capture counters restart at one each run. Include existing generated
    # names so symlinks/hard links to inputs outside the output directory are
    # rejected too; retain ordinary firmware/NVRAM files in that directory.
    if output.exists():
        generated.extend(path for path in output.iterdir() if _capture_filename(path.name))
    for label, path in protected:
        resolved = path.resolve()
        if resolved.parent == output.resolve() and _capture_filename(resolved.name):
            raise ValueError(f'OT715 {label} conflicts with generated display output: {path}')
        if any(_same_path(path, target) for target in generated):
            raise ValueError(f'OT715 {label} conflicts with generated output: {path}')


def build_parser():
    parser = argparse.ArgumentParser(description='Alcatel OT-715 original ARM/Thumb firmware bring-up')
    parser.add_argument('firmware', help='External raw OT-715 .dat image')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--output', default='artifacts/ot715-latest')
    parser.add_argument('--profile', choices=['alcatel-ot715'], default='alcatel-ot715')
    parser.add_argument('--config', help='OT715 JSON profile (see profiles/alcatel-ot715.json)')
    parser.add_argument('--max-quanta', type=int, default=None,
                        help='Run budget; 0 is unlimited (default: window unlimited, headless 10000)')
    parser.add_argument('--quantum', type=int)
    parser.add_argument('--nvram', help='Sparse NOR delta state; defaults to output/ot715.nv')
    parser.add_argument('--fresh-nvram', action='store_true', help='Start from supplied image without saved deltas')
    parser.add_argument('--read-only-nvram', action='store_true')
    parser.add_argument('--factory-resource-fallback', action=argparse.BooleanOptionalAction,
                        default=None,
                        help='Use guarded factory-resource HLE (enabled by default for OT-715)')
    parser.add_argument('--stop-at')
    parser.add_argument('--auto-power-on', action=argparse.BooleanOptionalAction, default=None,
                        help='Press the virtual startup key automatically (OT compatibility mode only)')
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,poll')
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_quanta is not None and args.max_quanta < 0:
        parser.error('--max-quanta must be nonnegative; use 0 for an unlimited run')
    budget = args.max_quanta if args.max_quanta is not None else (10000 if args.headless else 0)
    output = Path(args.output)
    nvram = Path(args.nvram) if args.nvram else output / 'ot715.nv'
    try:
        _validate_paths(args.firmware, nvram, output, args.config)
        trace = Trace(output, args.trace)
    except (ValueError, OSError) as error:
        # There may be no safe diagnostics path, so leave files untouched and
        # report this preflight error only on the host console.
        print('[emulator] ' + str(error), flush=True)
        return 1
    machine = None
    ui = None
    result, status = 'initialization failed', 1
    try:
        profile = load_profile(args.config)
        if args.factory_resource_fallback is not None:
            profile = replace(profile, factory_resource_fallback=args.factory_resource_fallback)
        if args.auto_power_on is not None:
            profile = replace(profile, auto_power_on=args.auto_power_on)
        machine = OT715Machine(args.firmware, trace=trace, stop_at=args.stop_at, output_dir=output,
                              profile=profile, nvram=args.nvram or output / 'ot715.nv',
                              fresh_nvram=args.fresh_nvram, read_only_nvram=args.read_only_nvram)
        if not args.headless:
            ui = OT715Window(machine.display, machine.keypad, scale=profile.scale)
        # Reuse the same machine across bounded internal slices. A windowed
        # phone session ends on close, a requested milestone or a diagnostic,
        # rather than expiring soon after its lengthy native startup.
        while True:
            result = machine.run(budget or 1000, quantum=args.quantum, ui=ui)
            if budget or result != 'budget_exhausted':
                break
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
