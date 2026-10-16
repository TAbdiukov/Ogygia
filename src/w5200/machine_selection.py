"""Launcher routing; each phone keeps its own firmware loader and memory map."""
import argparse
import json
from pathlib import Path
import sys

from phoneemu.device_definition import (device_ids, get_device_definition,
                                       load_device_entrypoint)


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
    identities = [machine for machine in MACHINES if probe.firmware is not None
                  if 'image_identity' in get_device_definition(machine).entrypoints
                  and load_device_entrypoint(machine, 'image_identity')(probe.firmware)]
    if len(identities) > 1:
        raise ValueError('Ambiguous firmware identity: ' + ', '.join(identities))
    if requested:
        selected = requested[0][1]
        if identities and selected != identities[0]:
            raise ValueError(f'Firmware belongs to {identities[0]}; '
                             f'the requested device is {selected}')
        return selected, forwarded, False
    if identities and 'detector' not in get_device_definition(identities[0]).entrypoints:
        raise ValueError(f'Firmware for {identities[0]} requires explicit '
                         f'--machine {identities[0]}; automatic detection is not enabled')
    detected = [machine for machine in MACHINES if probe.firmware is not None
                if 'detector' in get_device_definition(machine).entrypoints
                and load_device_entrypoint(machine, 'detector')(probe.firmware)]
    if len(detected) > 1:
        raise ValueError('Ambiguous firmware layout; select --machine explicitly: ' + ', '.join(detected))
    return (detected[0] if detected else 'lg-w5200'), forwarded, bool(detected)
