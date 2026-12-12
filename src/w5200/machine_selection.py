"""Launcher routing; each phone keeps its own firmware loader and memory map."""
import argparse
import json
from pathlib import Path
import sys

from phoneemu.device_definition import device_ids, select_firmware_device


MACHINES = device_ids()


def _discovery_parser(parsers):
    # Learn token boundaries from the real CLI definitions. A selector with
    # only a firmware positional would mistake e.g. --output DIR's value for
    # the firmware when options precede it. Model parsers validate values later.
    parser = argparse.ArgumentParser(add_help=False)
    seen = set()
    for model_parser in parsers:
        for action in model_parser._actions:
            options = [option for option in action.option_strings if option not in seen]
            if not options:
                continue
            if action.nargs == 0:
                parser.add_argument(*options, dest=action.dest, action='store_true')
            else:
                parser.add_argument(*options, dest=action.dest, nargs=action.nargs)
            seen.update(options)
    parser.add_argument('firmware', nargs='?')
    return parser


def _config_machine(filename):
    if filename is None:
        return None
    path = Path(filename)
    try:
        content = path.read_text(encoding='utf8')
        if path.suffix.lower() == '.toml':
            import tomllib
            value = tomllib.loads(content)
        else:
            value = json.loads(content)
    except (ValueError, OSError):
        # Keep the selected model's existing config error and cleanup path.
        return None
    return value.get('machine') if isinstance(value, dict) else None


def select_machine(argv, parsers):
    """Return model, forwarded arguments and whether a detector selected it.

    Explicit machine/profile/config selectors must agree. With none, recognize
    registered detectors; other images keep the LG default. Optional exact
    image identities reject known foreign images without enabling detection.
    Model-specific options and argument order are forwarded unchanged.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    selector = argparse.ArgumentParser(add_help=False)
    selector.add_argument('--machine', choices=('auto', *MACHINES))
    selection, forwarded = selector.parse_known_args(argv)
    probe, _ = _discovery_parser(parsers).parse_known_args(forwarded)
    hints = [('--machine', selection.machine if selection.machine != 'auto' else None),
             ('--profile', probe.profile), ('config.machine', _config_machine(probe.config))]
    requested = []
    for source, machine in hints:
        if machine is None:
            continue
        if machine not in MACHINES:
            raise ValueError(f'Unsupported {source}: {machine!r}; choose {" or ".join(MACHINES)}')
        requested.append((source, machine))
    if len({machine for _, machine in requested}) > 1:
        raise ValueError('Conflicting machine selectors: ' + ', '.join(
            f'{source}={machine}' for source, machine in requested))
    selected, detected = select_firmware_device(
        probe.firmware, requested[0][1] if requested else None)
    return selected, forwarded, detected
