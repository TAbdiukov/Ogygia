"""Bounded original-firmware Cyberpoint direct-access and input validation.

Use the supported external raw image and a new output directory. Inputs are
physical keypad contacts. All diagnostic hooks observe original instructions;
only the emulator's explicit Cyberpoint policy changes native menu visibility.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import time

from validate_ot715_milestones import (
    BootMeasurement, Run, IMAGE_SHA256, digest, game_state, games_splash_ready,
    load_profile, source_hashes, write_json,
)
from ot715.machine import OT715Machine
from ot715.cyberpoint import expected_overlays
from ot715.session import restart_with_cyberpoint
from ot715.state import dispose


ENGINE = 0x030DA064
MENU_STATE = 0x0C
MISSION_STATE = 0x0D
ROUND_MENU_STATE = 0x10
BOARD_STATE = 0x12
CONFIRMATION_STATE = 0x13
EDITOR_STATE = 0x14
BOARD_BYTES = 0x030D9EE8
CALLBACKS = {
    0x03EEC564: ('launcher_init', 0x3E),
    0x03EEC5B4: ('launcher_input', 0x3E),
    0x03EEC614: ('launcher_render', 0x3E),
    0x03EE9B66: ('disabled_info_init', 0x0F),
    0x03EE9B7E: ('disabled_info_input', 0x0F),
    0x03EE9B80: ('disabled_info_render', 0x0F),
    0x03EE96E8: ('menu_init', MENU_STATE),
    0x03EE9718: ('menu_input', MENU_STATE),
    0x03EE9764: ('menu_render', MENU_STATE),
    0x03EE9796: ('mission_init', MISSION_STATE),
    0x03EE9830: ('mission_input', MISSION_STATE),
    0x03EE999E: ('mission_render', MISSION_STATE),
    0x03EE9BDE: ('round_menu_init', ROUND_MENU_STATE),
    0x03EE9C44: ('round_menu_input', ROUND_MENU_STATE),
    0x03EE9C66: ('round_menu_render', ROUND_MENU_STATE),
    0x03EE9E42: ('board_init', BOARD_STATE),
    0x03EE9ED6: ('board_input', BOARD_STATE),
    0x03EEA1CE: ('board_render', BOARD_STATE),
    0x03EEA206: ('confirmation_init', CONFIRMATION_STATE),
    0x03EEA21C: ('confirmation_input', CONFIRMATION_STATE),
    0x03EEA24A: ('confirmation_render', CONFIRMATION_STATE),
    0x03EEA29C: ('editor_init', EDITOR_STATE),
    0x03EEA31A: ('editor_input', EDITOR_STATE),
    0x03EEA738: ('editor_render', EDITOR_STATE),
    0x03EE3594: ('editor_renderer', EDITOR_STATE),
}


def native_state(machine):
    """Read original game identity, state row and bounded board cursor bytes."""
    state = game_state(machine)
    return dict(engine=machine.read(ENGINE, 1)[0], state=state,
                row=machine.read(0x030E4DD4 + 32 * state, 32).hex(),
                board_hex=machine.read(BOARD_BYTES, 0x40).hex(),
                menu_hex=machine.read(0x030DA3D0, 6).hex(),
                mission_hex=machine.read(0x030DA408, 6).hex(),
                round_menu_hex=machine.read(0x030DA438, 6).hex(),
                cyberpoint_banner_descriptor=machine.read(0x03F0B6FC, 8).hex(),
                cyberpoint_banner_string=machine.read(0x03EE3527, 11).hex())


class CyberpointProbe:
    """Original callback entries and task/stack-owned committed returns."""
    def __init__(self, machine):
        self.machine = machine
        self.events, self.counts, self.pending = [], Counter(), {}
        self.hooks, self.returns = [], {}
        overlays = expected_overlays(machine)
        for pc, (name, state) in CALLBACKS.items():
            expected = bytearray(machine.firmware.data[pc - 0x03A00000:pc - 0x03A00000 + 8])
            # The opt-in chooser intentionally executes a small, image-guarded
            # policy patch. Derive its view from the immutable policy rather
            # than accepting whatever code happens to be in guest memory.
            for address, data in overlays:
                start, end = max(pc, address), min(pc + 8, address + len(data))
                if start < end:
                    expected[start - pc:end - pc] = data[start - address:end - address]
            expected = bytes(expected)

            def entered(uc, address, size, data, name=name, state=state, expected=expected):
                m, cpu = self.machine, self.machine.cpu
                if (m.read(address, 8) != expected or cpu.cpsr & 0x3F != 0x33
                        or game_state(m) != state):
                    raise RuntimeError('Cyberpoint observer lost original Thumb/SVC callback provenance')
                lr = cpu.reg(14)
                callers = ((0x03EEA73F,) if name == 'editor_renderer'
                           else (0x03EE8889, 0x03EE8A05, 0x03EE8A41))
                if lr not in callers:
                    raise RuntimeError('Cyberpoint callback lacks its original framework caller')
                key = (cpu.reg(13), lr & ~1, m.u32(0x25D4))
                if key in self.pending:
                    raise RuntimeError('Cyberpoint callback ownership overlaps')
                entry = self.event(name, address=address, args=[cpu.reg(i) for i in range(4)])
                self.events.append(entry)
                self.counts[name] += 1
                self.pending[key] = dict(name=name, lr=lr, entry=deepcopy(entry))
                if key[1] not in self.returns:
                    self.returns[key[1]] = m._code_hook(self.returned, key[1])

            self.hooks.append(machine._code_hook(entered, pc))

    def event(self, name, **extra):
        m = self.machine
        return dict(name=name, time=m.time, quanta=m.quanta, pc=m.cpu.reg(15),
                    task=m.u32(0x25D4), sp=m.cpu.reg(13), cpsr=m.cpu.cpsr,
                    native=native_state(m), lcd_writes=m.display.lcd_writes,
                    changed=m.display.changed['main'], **extra)

    def returned(self, uc, address, size, data):
        m, cpu = self.machine, self.machine.cpu
        key = (cpu.reg(13), address, m.u32(0x25D4))
        call = self.pending.pop(key, None)
        if call is None:
            return  # The same framework return address owns other game callbacks.
        # BLs within original callbacks change LR. Restored SP/task and the
        # actual original caller PC establish the committed callback return.
        if cpu.cpsr & 0x3F != 0x33:
            raise RuntimeError('Cyberpoint callback return lost original Thumb/SVC context')
        name = call['name'] + '_return'
        self.counts[name] += 1
        self.events.append(self.event(name, result=cpu.reg(0), entry=call['entry']))

    def close(self):
        for hook in self.hooks + list(self.returns.values()):
            self.machine.uc.hook_del(hook)
        self.hooks.clear()
        self.returns.clear()


def profile_for(args, enabled):
    profile = replace(load_profile(args.config), sim_inserted=True,
                      enable_cyberpoint=enabled)
    if args.sound_diagnostics is not None:
        profile = replace(profile, sound_diagnostics=args.sound_diagnostics)
    if args.quantum is not None:
        profile = replace(profile, quantum=args.quantum)
    return profile


def open_run(args, output, *, enabled, reset_machine=None):
    local = argparse.Namespace(**vars(args))
    local.output, local.nvram = output, output / 'phone.nv'
    if reset_machine is not None:
        reset_machine.flash.path = local.nvram
        reset_machine.display.output_dir = output
    run = Run(local, output, machine=reset_machine,
              profile=profile_for(args, enabled))
    if reset_machine is not None:
        if (run.machine.cpu.reg(15), run.machine.time, run.machine.quanta) != (0, 0, 0):
            raise RuntimeError('Visibility reset did not return to the real reset vector')
        run.initial['cold_reset'] = True
        run.initial['storage_preserving_reset'] = True
        run.boot = BootMeasurement(run.machine)
        run.boot.activate()
    return run


def visible_callback(run, probe, name, state):
    m = run.machine
    engine = m.read(ENGINE, 1)[0]
    returned = next((event for event in reversed(probe.events)
                     if event['name'] == name + '_return'
                     and event['entry']['native']['engine'] == engine
                     and event['native']['engine'] == engine
                     and event['entry']['native']['state'] == state
                     and event['native']['state'] == state), None)
    return (returned is not None and game_state(m) == state
            and not probe.pending and probe.counts[name + '_return'] > 0
            and m.display.lcd_writes > returned['entry']['lcd_writes']
            and m.display.changed['main'] > returned['entry']['changed'])


def launch_games(run):
    run.boot_home()
    for index in range(5):
        run.contact('down', f'carousel-games-{index + 1}')
    run.contact('select', 'games-entry')
    run.until(lambda: games_splash_ready(run), 'games-splash-visible')
    run.contact('select', 'killer-launcher')
    run.until(lambda: game_state(run.machine) == 0x3E
              and run.machine.read(ENGINE, 1) == b'\0', 'killer-launcher-ready')


def disabled_selection(run, probe):
    launch_games(run)
    selected = [native_state(run.machine)]
    first = probe.counts['launcher_input_return']
    first_init = probe.counts['launcher_init_return']
    run.contact('down', 'choose-run-run-run')
    run.until(lambda: game_state(run.machine) == 0x3E
              and run.machine.read(ENGINE, 1) == b'\1'
              and probe.counts['launcher_input_return'] > first
              and probe.counts['launcher_init_return'] > first_init
              and visible_callback(run, probe, 'launcher_render', 0x3E),
              'runner-launcher-ready')
    selected.append(native_state(run.machine))
    second = probe.counts['launcher_input_return']
    second_init = probe.counts['launcher_init_return']
    run.contact('down', 'disabled-third-game-contact')
    run.until(lambda: probe.counts['launcher_input_return'] > second
              and (visible_callback(run, probe, 'disabled_info_render', 0x0F)
                   or probe.counts['launcher_init_return'] > second_init
                   or probe.counts['menu_init']), 'disabled-third-game-destination')
    until_tick = run.machine.time + 7000
    run.until(lambda: run.machine.time >= until_tick or probe.counts['menu_init'],
              'disabled-destination-dwell')
    # The native information state's 3000 ms timer reaches Cyberpoint even
    # without the hack. Require that original intermediate screen and delayed
    # route, rather than incorrectly claiming the game is completely disabled.
    run.until(lambda: visible_callback(run, probe, 'menu_render', MENU_STATE)
              and run.machine.read(ENGINE, 1) == b'\2', 'original-cyberpoint-menu-visible')
    selected.append(native_state(run.machine))
    if (not probe.counts['disabled_info_init_return']
            or not probe.counts['disabled_info_render_return']
            or probe.counts['board_init']):
        raise RuntimeError('Original route did not retain its Cyberpoint information screen')
    return selected


def enabled_editor(run, probe):
    launch_games(run)
    selected = [native_state(run.machine)]
    first = probe.counts['launcher_input_return']
    first_init = probe.counts['launcher_init_return']
    run.contact('down', 'choose-run-run-run')
    run.until(lambda: game_state(run.machine) == 0x3E
              and run.machine.read(ENGINE, 1) == b'\1'
              and probe.counts['launcher_input_return'] > first
              and probe.counts['launcher_init_return'] > first_init
              and visible_callback(run, probe, 'launcher_render', 0x3E),
              'runner-launcher-ready')
    selected.append(native_state(run.machine))
    run.contact('down', 'choose-cyberpoint')
    run.until(lambda: visible_callback(run, probe, 'launcher_render', 0x3E)
              and run.machine.read(ENGINE, 1) == b'\2', 'cyberpoint-launcher-visible')
    if (run.machine.u32(0x03F0B6FC), run.machine.u32(0x03F0B700)) != (1, 0x03EE3527):
        raise RuntimeError('Cyberpoint launcher lacks its native plain-text title descriptor')
    if run.machine.read(0x03EE3527, 11) != b'\x0acyberpoint':
        raise RuntimeError('Cyberpoint launcher lacks its bounded native title string')
    selected.append(native_state(run.machine))
    run.contact('select', 'open-cyberpoint')
    run.until(lambda: visible_callback(run, probe, 'menu_render', MENU_STATE)
              and run.machine.read(ENGINE, 1) == b'\2', 'cyberpoint-menu-visible')
    if probe.counts['disabled_info_init']:
        raise RuntimeError('Direct-access option did not bypass the original information screen')
    selected.append(native_state(run.machine))
    for label, state, render in (
            ('cyberpoint-team', MISSION_STATE, 'mission_render'),
            ('cyberpoint-first-profile', ROUND_MENU_STATE, 'round_menu_render')):
        run.contact('select', label)
        run.until(lambda state=state, render=render:
                  visible_callback(run, probe, render, state), label + '-visible')
    # Cyberpoint's native lists use actions2/3 (physical Right/Left), rather
    # than actions4/5 (Up/Down), even though their visible layout is vertical.
    run.contact('left', 'cyberpoint-editor-selected')
    run.until(lambda: run.machine.read(0x030DA43A, 1) == b'\1'
              and not probe.pending, 'cyberpoint-editor-selection-ready')
    run.contact('select', 'cyberpoint-editor')
    run.until(lambda: visible_callback(run, probe, 'editor_render', EDITOR_STATE)
              and probe.counts['editor_renderer_return'] > 0, 'cyberpoint-editor-visible')
    before = len(probe.events)
    lcd = run.machine.display.lcd_writes
    changed = run.machine.display.changed['main']
    run.contact('left', 'cyberpoint-editor-left')
    run.until(lambda: any(e['name'] == 'editor_input_return' and e['entry']['args'][0] == 3
                         for e in probe.events[before:])
              and run.machine.display.lcd_writes > lcd
              and run.machine.display.changed['main'] > changed,
              'cyberpoint-editor-input-visible')
    return selected


def phase(args, name, *, enabled, reset_machine=None):
    output = args.output / name
    run = open_run(args, output, enabled=enabled, reset_machine=reset_machine)
    probe = CyberpointProbe(run.machine)
    success, extra = False, {}
    try:
        extra['selection'] = (enabled_editor(run, probe) if enabled
                              else disabled_selection(run, probe))
        success = True
    except Exception as error:
        extra['error'] = f'{type(error).__name__}: {error}'
        print(name + ': ' + extra['error'], flush=True)
    finally:
        write_json(output / 'cyberpoint-events.json', probe.events)
        extra['cyberpoint_counts'] = dict(probe.counts)
        extra['pending_cyberpoint_callbacks'] = list(probe.pending.values())
        probe.close()
        report = run.close(success=success, extra=extra)
    print(f'{name}: success={success}, tick={report["final"]["time"]}', flush=True)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=('all', 'disabled', 'enabled'), default='all')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--host-config', type=Path)
    parser.add_argument('--host-set', action='append', default=['timing_mode=deterministic'])
    parser.add_argument('--sound-diagnostics', action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument('--quantum', type=int)
    parser.add_argument('--timeout', type=float, default=600)
    parser.add_argument('--max-quanta', type=int, default=60000)
    parser.add_argument('--trace', default='assertion,flash')
    args = parser.parse_args(argv)
    if (args.timeout <= 0 or args.max_quanta <= 0
            or args.quantum is not None and args.quantum <= 0):
        parser.error('Budgets and work quantum must be positive')
    if not args.firmware.is_file() or digest(args.firmware.read_bytes()) != IMAGE_SHA256:
        parser.error('Provide the supported external KK188451 raw firmware image')
    if args.output.exists():
        parser.error('Output must be a new directory; existing captures are preserved')
    try:
        profile_for(args, False)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    args.output.mkdir(parents=True)
    source_origin = source_hashes()
    validator_hash = digest(Path(__file__).read_bytes())
    origin = dict(firmware=str(args.firmware.resolve()), firmware_sha256=IMAGE_SHA256,
                  source_sha256=source_origin, validator_sha256=validator_hash,
                  config_sha256=digest(args.config.read_bytes()) if args.config else None,
                  host_config_sha256=digest(args.host_config.read_bytes()) if args.host_config else None,
                  policy='physical keypad contacts; original callback observers; fresh reset per case')
    write_json(args.output / 'origin.json', origin)
    started, reports, reset = time.monotonic(), {}, None
    if args.case in ('all', 'disabled'):
        reports['disabled'] = phase(args, 'disabled', enabled=False)
    if args.case in ('all', 'enabled') and all(r['success'] for r in reports.values()):
        reports['enabled'] = phase(args, 'enabled', enabled=True)
    if args.case == 'all' and all(r['success'] for r in reports.values()):
        # Reopen only committed NOR, then exercise the same reset API as the
        # host menu. This is a reset-at-PC-zero check, never a boot checkpoint.
        template = OT715Machine(args.firmware, profile=profile_for(args, True),
            nvram=args.output / 'enabled' / 'phone.nv',
            output_dir=args.output / 'reset-origin',
            audio_config={'enabled': True, 'playback': False})
        before = digest(bytes(template.flash.data))
        card_before = deepcopy(template.sim_card.files)
        replacement = restart_with_cyberpoint(template, False)
        try:
            reset = dict(before_nor_sha256=before,
                         after_nor_sha256=digest(bytes(replacement.flash.data)),
                         sim_files_retained=card_before == replacement.sim_card.files,
                         enable_cyberpoint=replacement.profile.enable_cyberpoint,
                         pc=replacement.cpu.reg(15), time=replacement.time,
                         quanta=replacement.quanta)
            if (reset['before_nor_sha256'] != reset['after_nor_sha256']
                    or not reset['sim_files_retained'] or reset['enable_cyberpoint']
                    or (reset['pc'], reset['time'], reset['quanta']) != (0, 0, 0)):
                raise RuntimeError('Disabling Cyberpoint did not preserve committed storage through reset')
            reports['disabled-after-reset'] = phase(args, 'disabled-after-reset', enabled=False,
                                                     reset_machine=replacement)
            replacement = None
        finally:
            if replacement is not None:
                dispose(replacement)
            dispose(template)
    firmware_unchanged = digest(args.firmware.read_bytes()) == IMAGE_SHA256
    source_unchanged = (source_hashes() == source_origin
                        and digest(Path(__file__).read_bytes()) == validator_hash)
    config_unchanged = ((digest(args.config.read_bytes()) if args.config else None)
                        == origin['config_sha256']
                        and (digest(args.host_config.read_bytes()) if args.host_config else None)
                        == origin['host_config_sha256'])
    success = all(report['success'] for report in reports.values())
    success = success and firmware_unchanged and source_unchanged and config_unchanged
    summary = dict(success=success, origin=origin, reset=reset,
                   elapsed_host_seconds=time.monotonic() - started,
                   firmware_unchanged=firmware_unchanged, source_unchanged=source_unchanged,
                   configuration_unchanged=config_unchanged,
                   cases={name: dict(success=report['success'],
                           error=report.get('error'), counts=report['cyberpoint_counts'],
                           selection=report.get('selection'), final_time=report['final']['time'])
                          for name, report in reports.items()})
    write_json(args.output / 'summary.json', summary)
    print(json.dumps(dict(success=success, cases=list(reports))), flush=True)
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
