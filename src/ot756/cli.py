"""OT-756 original-firmware launch with model-owned virtual startup inputs."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import time

from . import wap_udp

from phoneemu import APP_NAME
from phoneemu.artifacts import device_artifact_root
from phoneemu.crash_report import crash_reporter
from phoneemu.errors import Trap
from phoneemu.trace import Trace, is_console_milestone
from . import boot_progress, java_exceptions, startup_settings
from .file_transfer import DOCUMENT_IMPORT_DEFAULT
from .machine import MILESTONES, OT756Machine
from .profile import load_profile, load_runtime_profile


def build_parser():
    parser = argparse.ArgumentParser(description=f'{APP_NAME} runs original Alcatel OT-756 firmware')
    parser.add_argument('firmware', nargs='?')
    parser.add_argument('--profile', choices=['alcatel-ot756'], default='alcatel-ot756')
    parser.add_argument('--headless', action='store_true')
    wap_udp.add_arguments(parser)
    parser.add_argument('--play-midi', metavar='FILE',
                        help='With --headless, play external MIDI using OT756 voices and capture audio.wav; no guest boot')
    parser.add_argument('--config', help='JSON overrides for the OT756 virtual startup profile')
    parser.add_argument('--fast-nor', action=argparse.BooleanOptionalAction, default=None,
                        help='Complete eligible NOR operations at the writer status poll (default: enabled)')
    parser.add_argument('--large-java-heap', action=argparse.BooleanOptionalAction, default=None,
                        help='Give JBlend a dedicated 4 MiB launch buffer (default: disabled)')
    parser.add_argument('--extra-openwave-heap', action=argparse.BooleanOptionalAction, default=None,
                        help='Give Openwave an extra 1 MiB for browser allocations (default: disabled)')
    parser.add_argument('--experimental-document-import', action=argparse.BooleanOptionalAction,
                        default=DOCUMENT_IMPORT_DEFAULT,
                        help='Allow HTML documents in the windowed Send file action (default: enabled)')
    parser.add_argument('--host-config')
    parser.add_argument('--host-set', action='append', default=[])
    parser.add_argument('--output', default=str(device_artifact_root('alcatel-ot756') / 'latest'))
    parser.add_argument('--max-quanta', type=int, default=None,
                        help='Run budget; 0 is unlimited (default: window unlimited, headless 10000)')
    parser.add_argument('--quantum', type=int)
    parser.add_argument('--legacy-clock', action='store_true',
                        help='Use the legacy1024 frame grid, yield-based epochs, 32 raw ticks and 1000-instruction default; --quantum overrides it')
    parser.add_argument('--stop-at', choices=MILESTONES)
    parser.add_argument('--lcd-capture', action='store_true',
                        help='Export a complete native-written LCD GRAM plane using the documented virtual projection')
    parser.add_argument('--trace', default='bootstrap,assertion,cpu,mmio,rom_hle,serial_fifo')
    parser.add_argument('--dcc-log', action='store_true',
                        help='Show native OT756 debug-channel logs on stderr')
    parser.add_argument('--nvram')
    parser.add_argument('--fresh-nvram', action='store_true')
    parser.add_argument('--read-only-nvram', action='store_true')
    parser.add_argument('--sim', action=argparse.BooleanOptionalAction, default=None,
                        help='Start with the local test SIM (default: inserted). The card has no radio service.')
    parser.add_argument('--startup-settings', choices=startup_settings.MODES,
                        help='Override the saved startup optimization mode for this session')
    parser.add_argument('--mute', action='store_true')
    parser.add_argument('--volume', type=float)
    parser.add_argument('--operator-name')
    timing = parser.add_mutually_exclusive_group()
    timing.add_argument('--deterministic', action='store_true')
    timing.add_argument('--realtime', action='store_true')
    from phoneemu.at_interfaces import add_at_arguments
    add_at_arguments(parser, serial_aliases=True)
    return parser


def _run_headless(machine, max_quanta, observer=None, interfaces=None):
    """Keep unlimited host scheduling separate from ordinary guest work."""
    if observer is not None:
        return observer.run(max_quanta)
    if interfaces is None and max_quanta:
        return machine.run(max_quanta)
    used = 0
    while not max_quanta or used < max_quanta:
        if interfaces is not None: interfaces.poll()
        result = machine.run(1)
        used += 1
        if interfaces is not None:
            advance = getattr(interfaces,'after_run',None)
            if advance is not None: result = advance(result)
            interfaces.poll()
        if result != 'budget_exhausted':
            return result
    return 'budget_exhausted'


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


def validate_paths(firmware, output, nvram, config=None, host_config=None, *, capture=False, validation=False,
                   preferences=None, gateway_preferences=None):
    inputs = [Path(path) for path in (firmware, nvram, config, host_config, preferences, gateway_preferences)
              if path is not None]
    generated = [output / name for name in ('trace.jsonl', 'summary.json', 'run-manifest.json', 'audio.wav')]
    if capture:
        generated.append(output / 'lcd.png')
    if validation:
        generated += [output / 'native-m3-events.json', output / 'native-m3-report.json',
                      output / 'milestone-report.json']
        # A final report must not overwrite its own earlier evidence, including
        # through preexisting generated-file hardlinks or symlinks.
        for index,path in enumerate(generated):
            for other in generated[index+1:]:
                if path.resolve() == other.resolve() or (
                        path.exists() and other.exists() and path.samefile(other)):
                    raise ValueError('OT756 native-M3 output artifacts must be separate')
    for index, path in enumerate(inputs):
        for other in inputs[index+1:]:
            if path.resolve() == other.resolve() or path.exists() and other.exists() and path.samefile(other):
                raise ValueError('OT756 firmware/storage/configuration paths must be separate')
        for target in generated:
            if path.resolve() == target.resolve() or path.exists() and target.exists() and path.samefile(target):
                raise ValueError('OT756 generated output aliases an input or storage path')


def _main(argv=None, *, observer_factory=None, diagnostic_profile=False):
    parser = build_parser()
    args = parser.parse_args(argv)
    report_crash = crash_reporter('alcatel-ot756', args)
    from phoneemu.at_interfaces import ATInterfaceManager, at_requests, list_channels
    from phoneemu.device_definition import load_host_settings
    machine = trace = observer = interfaces = adapter = None
    phase = 'startup'
    host_window = None
    native_report = None
    observer_close_attempted = False
    status, result = 1, 'initialization failed'
    try:
        if args.play_midi is not None:
            from .host_media import play_midi
            return play_midi(args, observer_factory=observer_factory,
                             diagnostic_profile=diagnostic_profile)
        if type(diagnostic_profile) is not bool:
            raise ValueError('OT756 diagnostic_profile must be boolean')
        requests = at_requests(args, 'alcatel-ot756', headless=args.headless)
        if args.at_list_channels:
            print(list_channels('alcatel-ot756'), flush=True)
            return 0
        if observer_factory is not None and requests:
            raise ValueError('OT756 milestone observers do not service live serial endpoints')
        if args.firmware is None:
            raise ValueError('OT756 firmware is required')
        wap_configured = wap_udp.enabled(args)
        if args.headless and args.enable_internet:
            raise ValueError('--enable-internet requires a phone window. Use --wap-udp-adapter for headless runs.')
        if not args.headless and (args.wap_udp_replay is not None or args.wap_udp_trace is not None):
            raise ValueError('OT756 WAP replay and explicit trace paths require --headless')
        if args.wap_udp_adapter is not None:
            wap_udp.endpoint(args.wap_udp_adapter, args.allow_nonloopback)
        settings = load_host_settings('alcatel-ot756', args.host_config, args.host_set)
        if args.operator_name:
            raise ValueError('OT756 custom SIM operator names are unavailable')
        if args.realtime or settings['timing_mode'] == 'realtime':
            raise ValueError('OT756 realtime device clocks are unverified; use deterministic diagnostics')
        if args.volume is not None:
            from math import isfinite
            if not isfinite(args.volume) or not 0 <= args.volume <= 1:
                raise ValueError('Host audio volume must be finite from zero through one')
        if not args.headless and observer_factory is not None:
            raise ValueError('OT756 milestone validation requires --headless')
        max_quanta = args.max_quanta if args.max_quanta is not None else (10000 if args.headless else 0)
        if max_quanta < 0:
            raise ValueError('OT756 --max-quanta must be nonnegative; 0 is unlimited')
        if observer_factory is not None and max_quanta == 0:
            raise ValueError('OT756 milestone validation requires a positive --max-quanta budget')
        output = Path(args.output)
        nvram = Path(args.nvram) if args.nvram else output / 'ot756.nv'
        preferences = None if diagnostic_profile or observer_factory is not None else startup_settings.preference_path()
        gateway_preferences = None if args.headless or diagnostic_profile else wap_udp.gateway_preference_path()
        validate_paths(args.firmware, output, nvram, args.config, args.host_config,
                       capture=args.lcd_capture, validation=observer_factory is not None,
                       preferences=preferences, gateway_preferences=gateway_preferences)
        # Validate image and profile before creating output or touching storage.
        from .firmware import load_ot756
        image = load_ot756(args.firmware)
        profile_loader = load_profile if diagnostic_profile else load_runtime_profile
        profile_overrides = {}
        if args.legacy_clock:
            profile_overrides.update(virtual_frame_timebase='legacy1024',
                                     virtual_epoch_policy='legacy-yields', quantum=1000,
                                     counter_ticks_per_opportunity=32)
        if args.quantum is not None:
            profile_overrides['quantum'] = args.quantum
        if args.fast_nor is not None:
            profile_overrides['fast_nor'] = args.fast_nor
        if args.large_java_heap is not None:
            profile_overrides['large_java_heap'] = args.large_java_heap
        if args.extra_openwave_heap is not None:
            profile_overrides['large_openwave_heap'] = args.extra_openwave_heap
        profile = profile_loader(args.config, **profile_overrides)
        startup_mode = args.startup_settings or (
            startup_settings.load_preferences(preferences) if preferences is not None
            else startup_settings.DEFAULT_MODE)
        sim_inserted = args.sim if args.sim is not None else not diagnostic_profile
        identity = tree_identity()
        start_storage = dict(path=str(nvram), fresh_baseline=args.fresh_nvram,
            firmware_baseline=image.sha256, read_only=args.read_only_nvram,
            delta_sha256=(sha256(nvram.read_bytes()).hexdigest()
                          if nvram.is_file() and not args.fresh_nvram else None))
        started = datetime.now(timezone.utc).isoformat()
        host_start = time.monotonic()
        if args.dcc_log:
            from .debug_log import DebugLogTrace
            trace = DebugLogTrace(output, args.trace)
        else:
            trace = Trace(output, args.trace)
        machine = OT756Machine(image.path, profile, trace=trace, output=output,
            nvram=nvram, fresh=args.fresh_nvram, read_only=args.read_only_nvram,
            stop_at=args.stop_at, sim_inserted=sim_inserted,
            audio_config={'enabled': not args.mute, 'playback': not args.headless,
                          **({'volume': args.volume} if args.volume is not None else {})})
        if args.headless and wap_configured:
            adapter = wap_udp.WapUdp(args, output)
            adapter.attach(machine)
        if preferences is not None or args.startup_settings is not None:
            startup_settings.arm(machine, startup_mode)
        report_boot_progress = observer_factory is None and not diagnostic_profile
        if report_boot_progress:
            if args.headless:
                boot_progress.attach(machine)
            java_exceptions.attach(machine)
        interfaces = ATInterfaceManager(machine, settings)
        if observer_factory is not None:
            observer = observer_factory(machine)
        phase = 'execution'
        try:
            if not args.headless:
                from .session import run_windowed
                machine, result, status, host_window = run_windowed(machine, settings,
                    max_quanta=max_quanta,
                    protected_inputs=(args.config, args.host_config, preferences, gateway_preferences),
                    startup_preferences=preferences, startup_mode=startup_mode,
                    interfaces=interfaces, interface_requests=requests,
                    document_import=args.experimental_document_import,
                    wap_gateway=args.wap_udp_adapter, allow_nonloopback_wap=args.allow_nonloopback,
                    wap_gateway_preferences=gateway_preferences, enable_internet=args.enable_internet,
                    report_boot_progress=report_boot_progress, report_crash=report_crash)
            else:
                interfaces.start_requests(requests)
                result = _run_headless(machine, max_quanta, observer, interfaces if requests else None)
                status = 2 if result == 'budget_exhausted' else 0
        except KeyboardInterrupt:
            result, status = 'interrupted', 130
        except (Trap, ValueError, OSError) as error:
            report_crash(error, machine=machine, trace=trace)
            result, status = str(error), 1
            trace('cpu', 'trap', reason=result)
        except Exception as error:
            if observer is None:
                raise
            report_crash(error, machine=machine, trace=trace)
            observer.error('Unexpected validation/execution exception',
                           error_type=type(error).__name__, detail=str(error))
            result, status = 'unexpected validation/execution error: '+type(error).__name__+': '+str(error), 1
            trace('cpu', 'validation_error', reason=result)
        finally:
            if observer is not None:
                # Finalize the bounded evidence even if observation/execution failed.
                # The collector is a launcher local, never machine/archive state.
                observer_close_attempted = True
                cleanup_error = None
                try:
                    observer.close()
                except Exception as error:
                    cleanup_error = type(error).__name__+': '+str(error)
                actual_host_stop = status == 0 and result == 'native_m3_observed'
                execution = dict(
                    original_reset=True, run_result=result, run_exit_status=status,
                    validation_host_stop=actual_host_stop,
                    guest_result=None if actual_host_stop else result,
                    guest_exit_status=None if actual_host_stop else status,
                    observer_cleanup_error=cleanup_error,
                    code_fingerprint_before=identity.get('code_fingerprint'),
                    code_fingerprint_after=tree_identity().get('code_fingerprint'))
                try:
                    from .validation.m3_report import write_native_m3_reports
                    native_report = write_native_m3_reports(output, observer.report(), execution)
                except Exception as error:
                    native_report = dict(status='FAIL', complete_m3=False,
                        execution=execution, finalization_error=type(error).__name__+': '+str(error))
        phase = 'diagnostics'
        summary = dict(machine.summary(), result=result, exit_status=status,
                       serial_interfaces=interfaces.snapshot())
        if host_window is not None:
            summary['host_window'] = host_window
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
        if native_report is not None:
            summary['native_m3'] = native_report
        (output / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf8')
        observed = [name for name in MILESTONES if machine.milestones.get(name)]
        manifest = dict(schema_version=1, **identity, start_utc=started,
            host_elapsed_seconds=time.monotonic()-host_start,
            firmware=dict(sha256=image.sha256, size=len(image.data)),
            profile=profile.snapshot(), policy=summary['policy'],
            rom_library=summary['rom_library'],
            nor_byte_tail=summary['nor_byte_tail'],
            nor_property=summary['nor_property'],
            serial_fifo=summary['serial_fifo'], uart=summary.get('uart'),
            serial_interfaces=summary['serial_interfaces'],
            dsp_mailbox=summary['dsp_mailbox'],
            card_channel_config=summary['card_channel_config'],
            card_channel_transport=summary['card_channel_transport'],
            free_counter_alarm=summary['free_counter_alarm'],
            frame_clock=summary['frame_clock'],
            frame_snapshot=summary['frame_snapshot'],
            log_timestamp=summary['log_timestamp'],
            error_log_timestamp=summary['error_log_timestamp'],
            property_word=summary['property_word'],
            deadline_timer=summary['deadline_timer'],
            queued_timer=summary['queued_timer'],
            source0_timer=summary['source0_timer'],
            frame_power=summary['frame_power'],
            board_policy=summary['board_policy'], power=summary['power'], keypad=summary['keypad'],
            pwm=summary['pwm'], lcd=summary['lcd'], lcd_capture=capture,
            startup_contact_phase=summary['startup_contact_phase'],
            origin='original reset', start_storage=start_storage, storage=summary['storage'],
            input_script=(dict(kind='configured physical startup contact', logical_key=0x17,
                sense=4, drive=2, release='after original accepted-mask store at B48F5A',
                profile_path=args.config) if profile.hold_startup_contact else None),
            work_budget=dict(quanta=max_quanta, quantum=profile.quantum),
            work= {key:summary[key] for key in ('requested_instructions', 'instruction_entries',
                   'completed_instructions', 'board_time')},
            observed_milestones=observed, requested_stop=args.stop_at,
            status=('STOPPED' if status == 0 else 'BUDGET_EXHAUSTED' if status == 2
                    else 'STOPPED' if status == 130 else 'FAIL'), exit_status=status,
            evidence_paths=['trace.jsonl', 'summary.json'] + (['lcd.png'] if capture['status'] == 'CAPTURED' else []),
            limitations=['No reset-to-Home, interactive keypad, game or native settings persistence pass',
                         'LCD GRAM projection is virtual policy; physical panel orientation/color wiring unresolved'])
        if host_window is not None:
            manifest['host_window'] = host_window
        if native_report is not None:
            manifest['native_m3'] = native_report
            manifest['evidence_paths'] += ['native-m3-events.json', 'native-m3-report.json']
            if native_report.get('status') == 'PASS':
                manifest['limitations'][0] = ('Native M3 causal scenario only; focused IRQ contracts/G1 remain separate; '
                    'no reset-to-Home, interactive keypad, game or native settings persistence pass')
        (output / 'run-manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
        console_milestones = [name for name in observed if is_console_milestone(name)]
        print(json.dumps(dict(machine=machine.model_id, result=result, exit_status=status,
                              observed_milestones=console_milestones, output=str(output)), indent=2))
        if host_window is not None:
            from phoneemu.host_actions import launch_after_phone
            phase = 'window_handoff'
            launch_after_phone(host_window.get('open_firmware_path'), host_window.get('dashboard_requested'))
        return status
    except (ValueError, OSError, Trap) as error:
        report_crash(error, machine=machine, trace=trace, phase=phase)
        print(f'[{APP_NAME}] ' + str(error), flush=True)
        return 1
    except Exception as error:
        report_crash(error, machine=machine, trace=trace, phase=phase)
        raise
    finally:
        if adapter is not None:
            adapter.close()
        if machine is not None:
            boot_progress.detach(machine)
            java_exceptions.detach(machine)
            active_settings = getattr(machine, '_startup_settings', None)
            if active_settings is not None:
                active_settings.close()
        if observer is not None and not observer_close_attempted:
            try:
                observer.close()
            except Exception as error:
                if trace is not None:
                    trace('cpu','validation_cleanup_error',error_type=type(error).__name__,detail=str(error))
        try:
            if interfaces is not None:
                interfaces.close()
        finally:
            try:
                if machine is not None and getattr(getattr(machine, 'board', None), 'sound', None) is not None:
                    from .sound import close_host
                    close_host(machine)
            finally:
                if trace is not None:
                    trace.close()


def main(argv=None, *, observer_factory=None, diagnostic_profile=False):
    from phoneemu.at_stdio import stdio_output
    with stdio_output(argv):
        return _main(argv, observer_factory=observer_factory, diagnostic_profile=diagnostic_profile)
