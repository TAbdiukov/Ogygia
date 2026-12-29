"""OT-715 source/runtime entry, selected with --machine alcatel-ot715."""
import argparse
import gc
import json
import math
import os
import re
import stat
import time
from dataclasses import replace
from pathlib import Path
from phoneemu import APP_NAME
from phoneemu.display_transitions import DisplayTransitions
from phoneemu.errors import Trap
from phoneemu.host_actions import PHONE_OFF_REBOOT_STATUS, show_action_error
from phoneemu import startup_settings as startup_prefs
from phoneemu.trace import Trace, console_run_result, is_console_milestone
from phoneemu.crash_report import save_crash_report
from phoneemu.artifacts import device_artifact_root
from phoneemu import wap_udp as wap_transport
from .machine import OT715Machine
from .display import OT715Window
from .display_views import display_view
from .profile import load_profile
from . import startup_settings
from .wap_window import WindowInternet, gateway_preference_path


def _file_identity(path):
    """Follow aliases once, retaining the same identity used by samefile()."""
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino


def _capture_filename(name):
    if name.casefold() in ('main-latest.png', 'main-latest.raw'):
        return True
    match = re.fullmatch(r'main-(\d{6,})\.(png|raw|json)', name, re.IGNORECASE)
    return bool(match and int(match[1]) > 0 and match[1] == f'{int(match[1]):06d}')


def _validate_paths(firmware, nvram, output, config=None, host_config=None, startup_preferences=None,
                    gateway_preferences=None):
    """Reject destructive aliases before opening any generated output file."""
    inputs = [('firmware input', Path(firmware))]
    if config is not None:
        inputs.append(('profile input', Path(config)))
    if host_config is not None:
        inputs.append(('host settings input', Path(host_config)))
    for label, preferences in (('startup', startup_preferences),
                               ('WAP gateway', gateway_preferences)):
        if preferences is None:
            continue
        resolved, identity = preferences.resolve(), _file_identity(preferences)
        if any(path.resolve() == resolved or identity is not None and identity == _file_identity(path)
               for _, path in inputs):
            raise ValueError(f'OT715 {label} preferences must not replace a protected input')
        inputs.append((f'{label} preferences', preferences))
    nvram_resolved, nvram_identity = nvram.resolve(), _file_identity(nvram)
    protected_paths = {}
    protected_ids = {}
    for label, path in inputs:
        resolved, identity = path.resolve(), _file_identity(path)
        if (resolved == nvram_resolved
                or identity is not None and identity == nvram_identity):
            raise ValueError(f'OT715 NVRAM state must not replace the {label}')
        protected_paths.setdefault(resolved, (label, path))
        if identity is not None:
            protected_ids.setdefault(identity, (label, path))
    protected_paths.setdefault(nvram_resolved, ('NVRAM state', nvram))
    if nvram_identity is not None:
        protected_ids.setdefault(nvram_identity, ('NVRAM state', nvram))
    output_resolved = output.resolve()
    for resolved, (label, path) in protected_paths.items():
        if resolved.parent == output_resolved and _capture_filename(resolved.name):
            raise ValueError(f'OT715 {label} conflicts with generated display output: {path}')

    def reject_alias(resolved, identity):
        protected = protected_paths.get(resolved)
        if protected is None and identity is not None:
            protected = protected_ids.get(identity)
        if protected is not None:
            label, path = protected
            raise ValueError(f'OT715 {label} conflicts with generated output: {path}')

    for name in ('trace.jsonl', 'summary.json', 'main-latest.png', 'main-latest.raw',
                 'audio.wav', 'sound-errors.jsonl', 'sound-errors.jsonl.1',
                 'sound-errors.jsonl.2', 'sound-errors.jsonl.3', 'sound-errors.jsonl.4'):
        target = output / name
        reject_alias(target.resolve(), _file_identity(target))
    # Capture counters restart at one each run. Include existing generated
    # names so symlinks/hard links to inputs outside the output directory are
    # rejected too; retain ordinary firmware/NVRAM files in that directory.
    if not output.exists():
        return
    with os.scandir(output) as entries:
        for entry in entries:
            if not _capture_filename(entry.name):
                continue
            try:
                info = entry.stat(follow_symlinks=False)
            except FileNotFoundError:
                # A removed historical capture cannot overwrite an input.
                continue
            # Ordinary siblings already have the resolved output parent.
            # Windows reparse points (including junctions) and POSIX symlinks
            # still need canonical comparison, even when their target is absent.
            alias = (entry.is_symlink()
                     or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
            target = Path(entry.path)
            resolved = target.resolve() if alias else output_resolved / entry.name
            # Windows DirEntry.stat() can report zero file IDs from cached
            # directory metadata. Use a real stat for its hard-link check.
            identity = (_file_identity(target) if alias or os.name == 'nt'
                        else (info.st_dev, info.st_ino))
            reject_alias(resolved, identity)


def build_parser():
    parser = argparse.ArgumentParser(description=f'{APP_NAME} runs original Alcatel OT-715 firmware')
    parser.add_argument('firmware', nargs='?',
                        help='External raw OT-715 .dat image (required except for channel discovery)')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--mute', action='store_true', help='Disable host sound playback and capture')
    parser.add_argument('--volume', type=float, help='Host audio volume from 0 through 1 (default: 0.25)')
    parser.add_argument('--output', default=(device_artifact_root('alcatel-ot715') / 'latest').as_posix())
    parser.add_argument('--profile', choices=['alcatel-ot715'], default='alcatel-ot715')
    parser.add_argument('--config', help='OT715 JSON profile (see profiles/alcatel-ot715.json)')
    parser.add_argument('--host-config', help='Editable shared host settings JSON/TOML')
    parser.add_argument('--host-set', action='append', default=[], help='Shared host setting key=value')
    timing = parser.add_mutually_exclusive_group()
    timing.add_argument('--deterministic', action='store_true', help='Advance board time by CPU quanta')
    timing.add_argument('--realtime', action='store_true', help='Use bounded elapsed host board pacing')
    parser.add_argument('--max-quanta', type=int, default=None,
                        help='Run budget; 0 is unlimited (default: window unlimited, headless 10000)')
    parser.add_argument('--quantum', type=int)
    parser.add_argument('--nvram', help='Sparse NOR delta state; defaults to output/ot715.nv')
    parser.add_argument('--fresh-nvram', action='store_true', help='Start from supplied image without saved deltas')
    parser.add_argument('--read-only-nvram', action='store_true')
    parser.add_argument('--startup-settings', choices=startup_prefs.MODES,
                        help='Override the saved startup optimization mode for this session')
    parser.add_argument('--cyberpoint', action=argparse.BooleanOptionalAction, default=None,
                        help='Show Cyberpoint in the native Games menu')
    parser.add_argument('--factory-resource-fallback', action=argparse.BooleanOptionalAction,
                        default=None,
                        help='Use guarded factory-resource HLE (enabled by default for OT-715)')
    parser.add_argument('--stop-at')
    parser.add_argument('--auto-power-on', action=argparse.BooleanOptionalAction, default=None,
                        help='Press the virtual startup key automatically (OT compatibility mode only)')
    parser.add_argument('--sim', action=argparse.BooleanOptionalAction, default=None,
                        help='Insert the local test SIM at boot. The card is absent by default and has no radio service.')
    parser.add_argument('--operator-name', help='Override the local test SIM provider name')
    from phoneemu.at_interfaces import add_at_arguments
    add_at_arguments(parser)
    wap_transport.add_arguments(parser)
    parser.add_argument('--sound-diagnostics', action=argparse.BooleanOptionalAction, default=None,
                        help='Log and decline unsupported sound requests before DSP ownership (default: enabled)')
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,poll')
    return parser


def _wait_for_host_action(ui):
    """Keep a stopped phone visible; only host controls run until reset/close."""
    while ui.pump():
        action = ui.take_action()
        if action is not None:
            return action
        ui.present()
        time.sleep(0.016)
    return 'window_closed'


def main(argv=None):
    from phoneemu.at_stdio import stdio_output
    with stdio_output(argv):
        return _main(argv)


def _main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    from phoneemu.at_interfaces import ATInterfaceManager, at_requests, list_channels
    try:
        requests = at_requests(args, 'alcatel-ot715', headless=args.headless)
        wap_enabled = wap_transport.enabled(args)
        if args.headless and args.enable_internet:
            raise ValueError('--enable-internet requires a phone window. Use --wap-udp-adapter for headless runs.')
        if not args.headless and (args.wap_udp_replay is not None or args.wap_udp_trace is not None):
            raise ValueError('OT-715 WAP UDP replay and explicit trace options require --headless')
        if args.wap_udp_adapter is not None:
            wap_transport.endpoint(args.wap_udp_adapter, args.allow_nonloopback)
    except ValueError as error:
        parser.error(str(error))
    if args.at_list_channels:
        print(list_channels('alcatel-ot715'), flush=True)
        return 0
    if args.firmware is None:
        parser.error('firmware is required unless --at-list-channels is used')
    if args.max_quanta is not None and args.max_quanta < 0:
        parser.error('--max-quanta must be nonnegative; use 0 for an unlimited run')
    if args.volume is not None and (not math.isfinite(args.volume) or not 0 <= args.volume <= 1):
        parser.error('--volume must be a finite number from 0 through 1')
    budget = args.max_quanta if args.max_quanta is not None else (10000 if args.headless else 0)
    output = Path(args.output)
    nvram = Path(args.nvram) if args.nvram else output / 'ot715.nv'
    startup_preferences = startup_prefs.preference_path('ot715')
    gateway_preferences = None if args.headless else gateway_preference_path()
    protected_inputs = tuple(path for path in (args.config, args.host_config, startup_preferences,
                                              gateway_preferences) if path is not None)
    try:
        if wap_enabled and args.headless:
            wap_trace = (args.wap_udp_trace or output / 'wap-udp.jsonl').resolve()
            if (wap_trace in {nvram.resolve(), startup_preferences.resolve()}
                    or wap_trace.parent == output.resolve()
                    and (wap_trace.name.casefold() in {'summary.json', 'trace.jsonl', 'audio.wav',
                                                      'sound-errors.jsonl'}
                         or _capture_filename(wap_trace.name))):
                raise ValueError('OT-715 WAP UDP trace conflicts with another output')
        _validate_paths(args.firmware, nvram, output, args.config, args.host_config, startup_preferences,
                        gateway_preferences)
        trace = Trace(output, args.trace)
    except (ValueError, OSError) as error:
        save_crash_report('alcatel-ot715', error, firmware=args.firmware, phase='startup')
        print(f'[{APP_NAME}] ' + str(error), flush=True)
        return 1
    machine = None
    wap_adapter = None
    internet = None
    ui = None
    transfer = None
    interfaces = None
    result, status = 'initialization failed', 1
    sim_restarts = phone_restarts = 0
    stopped_reason = None
    powered_off = False
    closed_after_trap = False
    shutdown_succeeded = False
    phase = 'startup'
    try:
        startup_mode = args.startup_settings or startup_prefs.load_preferences(startup_preferences)
        profile = load_profile(args.config)
        from phoneemu.device_definition import load_host_settings
        host_settings = load_host_settings('alcatel-ot715', args.host_config, args.host_set)
        if args.realtime:
            host_settings['timing_mode'] = 'realtime'
        elif args.deterministic:
            host_settings['timing_mode'] = 'deterministic'
        overrides = {}
        if args.factory_resource_fallback is not None:
            overrides['factory_resource_fallback'] = args.factory_resource_fallback
        if args.auto_power_on is not None:
            overrides['auto_power_on'] = args.auto_power_on
        if args.cyberpoint is not None:
            overrides['enable_cyberpoint'] = args.cyberpoint
        if args.sim is not None:
            overrides['sim_inserted'] = args.sim
        if args.operator_name is not None:
            overrides['sim_operator_name'] = args.operator_name
        if args.sound_diagnostics is not None:
            overrides['sound_diagnostics'] = args.sound_diagnostics
        if any(channel == 'wired' for channel, *_ in requests):
            overrides['serial_cable'] = True
        profile = replace(profile, **overrides)
        machine = OT715Machine(args.firmware, trace=trace, stop_at=args.stop_at, output_dir=output,
                              profile=profile, nvram=args.nvram or output / 'ot715.nv',
                              fresh_nvram=args.fresh_nvram, read_only_nvram=args.read_only_nvram,
                              audio_config={'enabled': not args.mute, 'playback': not args.headless,
                                            **({'volume': args.volume} if args.volume is not None else {})})
        display = DisplayTransitions('OT715', display_view)

        def report_frame(fields):
            if fields['display'] == 'main' and fields['changed']:
                display.observe(machine, fields['digest'])

        trace.on_lcd_frame = report_frame
        startup_settings.arm(machine, startup_mode)
        machine.configure_host(host_settings)
        if wap_enabled and args.headless:
            from .wap_udp import WapUdp
            wap_adapter = WapUdp(args, output)
            wap_adapter.attach(machine)
        interfaces = ATInterfaceManager(machine, host_settings)
        from phoneemu.savestates import SlotStore
        states = SlotStore(machine, host_settings['save_state_directory'],
                           protected_inputs=protected_inputs)
        if not args.headless:
            ui = OT715Window(machine.display, machine.keypad, scale=profile.scale,
                             sim=machine.sim_card, host_settings=host_settings)
            ui.player_firmware = args.firmware
            internet = WindowInternet(machine, ui, output, gateway_preferences,
                                      gateway=args.wap_udp_adapter,
                                      allow_nonloopback=args.allow_nonloopback)
            if args.enable_internet:
                try:
                    internet.toggle()
                except (OSError, ValueError) as error:
                    ui.set_notice(f'Could not enable Internet: {error}')
            ui.set_cyberpoint_enabled(machine.profile.enable_cyberpoint)
            if startup_mode != startup_prefs.DEFAULT_MODE:
                ui.set_optimization_mode(startup_mode)
            ui.set_savestates(states)
            ui.set_at_interfaces(interfaces)
            from phoneemu.file_transfer import FileTransferSession
            from .file_transfer import NativeFileTransfer, success_notice
            transfer = FileTransferSession(ui, NativeFileTransfer, success_notice)
        interfaces.start_requests(requests)
        for channel, endpoint, *_ in requests:
            if endpoint == 'socket':
                address = interfaces.state(channel)['address']
                print(f'[{APP_NAME}] AT socket {channel}: {address[0]}:{address[1]}', flush=True)
        # Reuse the same machine across bounded internal slices. A windowed
        # phone session ends on close or a requested milestone. A firmware
        # diagnostic keeps its last screen visible while waiting for Reset.
        phase = 'execution'
        while True:
            if stopped_reason is not None or powered_off:
                result = _wait_for_host_action(ui)
                if result == 'window_closed':
                    result = stopped_reason if stopped_reason is not None else 'powered_off'
                    closed_after_trap = stopped_reason is not None
                    break
            else:
                try:
                    options = {'transfer_session': transfer} if transfer and transfer.busy else {}
                    result = machine.run(budget or 1000, quantum=args.quantum, ui=ui, **options)
                    if transfer is not None:
                        transfer.after_run(result)
                except Trap as error:
                    if ui is None:
                        raise
                    save_crash_report('alcatel-ot715', error, machine=machine)
                    stopped_reason = str(error)
                    trace('cpu', 'trap', reason=stopped_reason)
                    ui.set_status('Emulation stopped — reboot or close the window')
                    ui.set_notice(stopped_reason, timeout=None)
                    transfer.stop(stopped_reason)
                    continue
            if result == 'powered_off' and ui is not None:
                # Native shutdown is a normal stopped phone. Keep the host
                # window and its Reset/state controls available without
                # executing the firmware's terminal branch again.
                powered_off = True
                ui.set_status(PHONE_OFF_REBOOT_STATUS)
                transfer.stop('The phone is off.')
                continue
            if result == 'internet_toggle_requested' and internet is not None:
                try:
                    internet.toggle()
                except (OSError, ValueError) as error:
                    ui.set_notice(f'Could not enable Internet: {error}')
                continue
            if result == 'send_file_requested':
                reason = transfer.request(machine, stopped=stopped_reason is not None or powered_off)
                if reason is not None:
                    trace('host', 'window_action_failed', action=result, reason=reason)
                continue
            if result == 'cancel_file_transfer_requested':
                transfer.cancel()
                continue
            if result in ('save_state_requested', 'next_state_slot_requested', 'load_state_requested'):
                try:
                    if result == 'next_state_slot_requested':
                        states.cycle_slot()
                    elif result == 'save_state_requested':
                        if ui is not None: ui.release_state_inputs()
                        states.save()
                    else:
                        replacement = states.load()
                        from .state import dispose
                        old, machine = machine, replacement
                        machine.startup_optimization_mode = startup_mode
                        interfaces.rebind(machine)
                        machine.configure_host(host_settings)
                        if ui is not None:
                            transfer.reset()
                            ui.rebind(machine.display, machine.keypad, sim=machine.sim_card)
                            ui.set_cyberpoint_enabled(machine.profile.enable_cyberpoint)
                        frame = machine.display.frames.get('main')
                        if frame is not None:
                            display.observe(machine, frame.digest)
                        dispose(old)
                        if internet is not None:
                            internet.rebind(machine)
                        stopped_reason = None
                        powered_off = False
                        gc.collect()
                    if ui is not None:
                        ui.set_savestates(states)
                        operation = {'save_state_requested': 'Saved', 'load_state_requested': 'Loaded',
                                     'next_state_slot_requested': 'Selected'}[result]
                        ui.set_notice(f'{operation} state slot {states.slot}')
                except (ValueError, OSError) as error:
                    message = f'Save state failed: {error}'
                    if ui is not None:
                        show_action_error(ui, message, error)
                    print(f'[{APP_NAME}] ' + message, flush=True)
                continue
            if result == 'export_nvram_requested':
                from phoneemu.nvram import export_nvram
                try:
                    path = export_nvram(machine, ui.take_nvram_path(),
                                        protected_inputs=protected_inputs)
                    ui.set_notice(f'Exported NVRAM to {path}')
                except (Trap, ValueError, OSError) as error:
                    ui.set_notice(f'NVRAM export failed: {error}', timeout=None)
                continue
            if result in ('reset_requested', 'insert_sim_requested', 'eject_sim_requested',
                          'attach_at_cable_requested', 'detach_at_cable_requested',
                          'enable_cyberpoint_requested', 'disable_cyberpoint_requested',
                          'import_nvram_requested', 'delete_nvram_requested', 'optimization_apply_requested'):
                from .session import (restart_phone, restart_with_sim, restart_with_serial_cable,
                                      restart_without_serial_cable, restart_with_cyberpoint,
                                      restart_with_nvram)
                optimization = result == 'optimization_apply_requested'
                reset = result == 'reset_requested' or optimization
                attach_cable = result == 'attach_at_cable_requested'
                detach_cable = result == 'detach_at_cable_requested'
                inserted = result == 'insert_sim_requested'
                cyberpoint = result in ('enable_cyberpoint_requested', 'disable_cyberpoint_requested')
                nvram_action = result in ('import_nvram_requested', 'delete_nvram_requested')
                try:
                    if optimization:
                        selection = startup_prefs.validate_mode(ui.take_optimization_request())
                        if not startup_prefs.restarts_now(selection):
                            startup_prefs.save_preferences(startup_preferences, selection)
                            machine.startup_optimization_mode = startup_mode = selection
                            ui.set_optimization_mode(selection)
                            ui.set_notice('Saved optimization mode for future startups.')
                            continue
                        if machine.flash.read_only:
                            raise ValueError('Startup settings require writable NVRAM')
                        replacement = restart_phone(machine, startup_mode=selection,
                                                    startup_preferences=startup_preferences)
                        startup_mode = selection
                    elif nvram_action:
                        from phoneemu.nvram import read_nvram
                        path = ui.take_nvram_path() if result == 'import_nvram_requested' else None
                        if result == 'import_nvram_requested' and path is None:
                            raise ValueError('Choose an NVRAM file to import')
                        bundle = read_nvram(machine, path) if path is not None else None
                        replacement = restart_with_nvram(machine, bundle,
                            protected_inputs=(*protected_inputs, path))
                    else:
                        replacement = (restart_with_cyberpoint(machine, result == 'enable_cyberpoint_requested')
                                   if cyberpoint else restart_with_serial_cable(machine) if attach_cable else
                                   restart_without_serial_cable(machine) if detach_cable else
                                   restart_phone(machine) if reset else restart_with_sim(machine, inserted))
                except (Trap, ValueError, OSError) as error:
                    # Keep the current phone usable if saving or constructing
                    # its replacement fails. No new machine was committed.
                    if ui is None:
                        raise
                    message = f'Reboot failed: {error}'
                    trace('host', 'restart_refused', action=result, reason=str(error))
                    ui.set_notice(message, timeout=None)
                    print(f'[{APP_NAME}] ' + message, flush=True)
                    continue
                machine = replacement
                if getattr(machine, 'at_interfaces', None) is not interfaces:
                    interfaces.rebind(machine)
                machine.configure_host(host_settings)
                if internet is not None:
                    internet.rebind(machine)
                states.machine = machine
                stopped_reason = None
                powered_off = False
                profile = machine.profile
                if reset or attach_cable or detach_cable or cyberpoint or nvram_action:
                    phone_restarts += 1
                else:
                    sim_restarts += 1
                print(f'[{APP_NAME}] Rebooted OT-715. ' +
                      ('NVRAM imported.' if result == 'import_nvram_requested' else
                       'NVRAM reset.' if result == 'delete_nvram_requested' else
                       'Phone storage retained.'), flush=True)
                if ui:
                    transfer.reset()
                    ui.rebind(machine.display, machine.keypad, sim=machine.sim_card)
                    ui.set_cyberpoint_enabled(machine.profile.enable_cyberpoint)
                    ui.set_savestates(states)
                    ui.set_at_interfaces(interfaces)
                    if optimization:
                        ui.set_optimization_mode(startup_mode)
                    if nvram_action:
                        ui.set_notice('Imported NVRAM. Rebooting phone.'
                                      if result == 'import_nvram_requested' else
                                      'Local NVRAM reset. Rebooting phone.')
                    if cyberpoint:
                        ui.set_notice('Cyberpoint enabled — select Cyberpoint in Games.'
                                      if machine.profile.enable_cyberpoint else 'Cyberpoint disabled.')
                    # The retired CPU owns callback cycles and mapped storage.
                    # Release those after the old window drops its display.
                    gc.collect()
                continue
            if budget or result != 'budget_exhausted':
                if transfer is not None and result == 'budget_exhausted':
                    transfer.stop('The work budget was reached.')
                break
        status = 1 if closed_after_trap else 2 if result == 'budget_exhausted' else 0
    except (Trap, ValueError, OSError) as error:
        save_crash_report('alcatel-ot715', error, machine=machine, firmware=args.firmware,
                          trace=trace, phase=phase)
        result = str(error)
        trace('cpu', 'trap', reason=result)
    except KeyboardInterrupt:
        result, status = 'interrupted', 130
    except Exception as error:
        save_crash_report('alcatel-ot715', error, machine=machine, firmware=args.firmware,
                          trace=trace, phase=phase)
        raise
    finally:
        errors = []
        cleanup = []
        if internet is not None:
            cleanup.append(('close Internet', internet.close))
        if wap_adapter is not None:
            cleanup.append(('close WAP UDP transport', wap_adapter.close))
        if transfer is not None:
            cleanup.append(('close file transfer', transfer.close))
        if interfaces is not None:
            cleanup.append(('close AT interfaces', interfaces.close))
        if machine:
            cleanup.extend((('restore flash bus', machine.flash_bus.restore),
                            ('save NOR state', machine.flash.save),
                            ('capture display', lambda: machine.display.capture_if_dirty(machine.read))))
            if hasattr(machine, 'host_audio'):
                cleanup.append(('close audio', machine.host_audio.close))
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
                cleanup_reason = '; '.join(errors)
                save_crash_report('alcatel-ot715', cleanup_reason, machine=machine,
                                  firmware=args.firmware, trace=trace, phase='cleanup')
                result += '; cleanup failed: ' + cleanup_reason
                status = 1
            summary.update(result=result, exit_status=status)
            if transfer is not None:
                summary['file_transfers'] = transfer.receipts
            if sim_restarts:
                summary['sim_restarts'] = sim_restarts
            if phone_restarts:
                summary['phone_restarts'] = phone_restarts
            try:
                (output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf8')
            except OSError as error:
                save_crash_report('alcatel-ot715', error, machine=machine, firmware=args.firmware,
                                  trace=trace, phase='diagnostics')
                result += '; summary write failed: ' + str(error)
                status = 1
            else:
                shutdown_succeeded = not errors
        finally:
            trace.on_lcd_frame = None
            trace.close()
    console_milestones = {name: passed for name, passed in summary.get('milestones', {}).items()
                          if is_console_milestone(name)}
    print(json.dumps(dict(result=console_run_result(result), milestones=console_milestones,
                          output_directory=str(output.resolve())), indent=2))
    # Opening another ROM is a host action. Preserve the old guest's trap
    # result/status while allowing its requested replacement after clean shutdown.
    if shutdown_succeeded and ui:
        from phoneemu.host_actions import launch_after_phone
        try:
            launch_after_phone(getattr(ui, 'open_firmware_path', None),
                               getattr(ui, 'dashboard_requested', False))
        except (OSError, ValueError) as error:
            save_crash_report('alcatel-ot715', error, phase='window_handoff')
            print(f'[{APP_NAME}] Could not open the selected window: {error}', flush=True)
            return 1
    return status
