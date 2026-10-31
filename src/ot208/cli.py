"""Diagnostic runner; authentic display/input are accepted only from firmware."""
import argparse
import json
import os
from pathlib import Path
import sys

from phoneemu.errors import Trap
from .machine import OT208Machine
from .profile import load_profile


def build_parser():
    parser = argparse.ArgumentParser(description='Alcatel OT-208 original-firmware bring-up')
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--set', action='append', default=[], dest='overrides')
    parser.add_argument('--max-quanta', type=int, default=10)
    parser.add_argument('--output', type=Path, default=Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'w5200emu/ot208/latest')
    parser.add_argument('--trace', default='boot,mmio,assertion,cpu')
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.max_quanta <= 0:
        parser.error('--max-quanta must be positive')
    machine = None
    try:
        profile = load_profile(args.config, args.overrides)
        args.output.mkdir(parents=True, exist_ok=True)
        categories = set(args.trace.split(','))
        with (args.output / 'trace.jsonl').open('w', encoding='utf8') as stream:
            def trace(category, event, **fields):
                if category in categories or 'all' in categories:
                    stream.write(json.dumps(dict(category=category, event=event, **fields)) + '\n')
            machine = OT208Machine(args.firmware, profile, trace=trace)
            try:
                result = machine.run(args.max_quanta, quantum=profile.quantum)
                diagnostic = machine.diagnostic(result)
                code = 2 if result == 'budget_exhausted' else 0
            except Trap as error:
                diagnostic = machine.diagnostic('diagnostic_stop', str(error))
                code = 1
            (args.output / 'diagnostic.json').write_text(json.dumps(diagnostic, indent=2) + '\n', encoding='utf8')
            (args.output / 'reset-window.bin').write_bytes(machine.read(0, profile.boot_window_size))
            if machine.board.remap_state == 3:
                (args.output / 'low-ram.bin').write_bytes(machine.read(0, profile.low_ram_size))
                (args.output / 'sram.bin').write_bytes(machine.read(profile.ram_base, profile.ram_size))
            print(f"{diagnostic['result']}: pc={machine.cpu.reg(15):#010x}; {diagnostic.get('error') or ''}")
            print(f'Diagnostics: {args.output}')
            return code
    except (ValueError, OSError) as error:
        print(f'OT-208: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
