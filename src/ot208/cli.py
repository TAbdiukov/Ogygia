"""Diagnostic runner; authentic display/input are accepted only from firmware."""
import argparse
from collections import deque
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import replace
import json
import math
from pathlib import Path
import sys
import uuid
import time

from phoneemu import APP_NAME
from phoneemu import startup_settings as startup_prefs
from phoneemu.artifacts import user_data_root
from phoneemu.crash_report import crash_reporter, save_crash_report
from phoneemu.display_transitions import DisplayTransitions
from phoneemu.errors import SaveStateIdentityError, Trap
from phoneemu.device_definition import definition_directory, load_host_settings
from phoneemu.host_actions import PHONE_OFF_REBOOT_STATUS, show_action_error
from phoneemu.nvram import export_nvram, read_nvram
from phoneemu.savestates import SlotStore, load_state, save_state
from phoneemu.at_interfaces import add_at_arguments, at_requests, ATInterfaceManager, list_channels
from phoneemu.trace import print_trace_event
from . import persistence, startup_settings
from .display_views import display_view
from .firmware import is_original
from .machine import OT208Machine
from .persistence import OT208StorageImage, supports_storage
from .profile import FIRMWARE_SHA256, load_profile, select_sim
from .variant import UNLOCKED_VARIANT, is_unlocked


LOCKED_FIRMWARE = 'Locked Alcatel OT-208 firmware supplied'
LOCKED_SUPPORT_LIMIT = 'Locked firmware: startup logo is the current support limit'
LOCKED_WINDOW_STATUS = 'Locked: startup logo is the support limit'
STARTING_WINDOW_STATUS = 'Starting original firmware'
POWER_OFF_WINDOW_STATUS = PHONE_OFF_REBOOT_STATUS
INTERACTIVE_QUANTUM = 512
OPTIMIZED_WINDOW_QUANTA = 4
OPTIMIZED_WINDOW_SLICE = 0.016


def _poll_interfaces(interfaces, machine):
    if getattr(machine, 'powered_off', False) is not True:
        interfaces.poll()


def _run_window_batch(machine, interfaces, quantum):
    """Amortize host window work without changing individual VM steps."""
    deadline = time.monotonic() + OPTIMIZED_WINDOW_SLICE
    for _ in range(OPTIMIZED_WINDOW_QUANTA - 1):
        result = machine.run(1, quantum=quantum)
        if result != 'budget_exhausted' or time.monotonic() >= deadline:
            return result
        _poll_interfaces(interfaces, machine)
    return machine.run(1, quantum=quantum)


def _stopped_window_status(locked_logo_cap, result):
    if locked_logo_cap:
        return LOCKED_WINDOW_STATUS if result == 'first_native_frame' else 'Locked firmware stopped — reboot or close'
    return POWER_OFF_WINDOW_STATUS if result == 'POWER_OFF' else 'Emulation stopped — reboot or close'


def _scale(value):
    if value == 'auto':
        return value
    try:
        result = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError('scale must be auto or an integer in 1..12') from error
    if not 1 <= result <= 12:
        raise argparse.ArgumentTypeError('scale must be auto or an integer in 1..12')
    return result


def build_parser():
    parser = argparse.ArgumentParser(description=f'{APP_NAME} runs original Alcatel OT-208 firmware')
    parser.add_argument('firmware', type=Path, nargs='?')
    parser.add_argument('--profile', choices=('alcatel-ot208',))
    add_at_arguments(parser, serial_aliases=True)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--set', action='append', default=[], dest='overrides')
    parser.add_argument('--sim', action=argparse.BooleanOptionalAction, default=None,
                        help='Insert the configured local test SIM at boot (unlocked firmware, default profile NTS)')
    parser.add_argument('--operator-name', help='Set the local SIM operator name (unlocked firmware)')
    parser.add_argument('--host-config', type=Path, help='Editable shared host settings JSON/TOML')
    parser.add_argument('--host-set', action='append', default=[], help='Shared host setting key=value')
    parser.add_argument('--mute', action='store_true', help='Disable host sound playback')
    parser.add_argument('--volume', type=float, help='Host sound volume from 0 through 1 (default: 0.25)')
    parser.add_argument('--play-midi', type=Path, metavar='FILE',
        help='With --headless, play a local MIDI through the OT-208 host renderer and capture audio.wav')
    parser.add_argument('--load-state', type=Path, help='Resume a complete compatible state; external firmware is still required')
    parser.add_argument('--save-state', type=Path, help='Save a complete state when this run stops at a supported boundary')
    storage = parser.add_mutually_exclusive_group()
    storage.add_argument('--storage', '--nvram', type=Path,
        help='Local NVRAM path (unlocked only, defaults to ot208/ot208.nv in Ogygia user data)')
    storage.add_argument('--no-storage', action='store_true',
        help='Keep phone data in memory for this session')
    parser.add_argument('--storage-read-only', '--read-only-nvram', action='store_true',
        help='Load durable storage without committing changes')
    parser.add_argument('--startup-settings', choices=startup_prefs.MODES,
                        help='Override the saved startup optimization mode for this session')
    parser.add_argument('--max-quanta', type=int)
    parser.add_argument('--output', type=Path, default=user_data_root() / 'ot208' / 'latest')
    parser.add_argument('--trace', default='boot,mmio,assertion,cpu,lcd,input')
    parser.add_argument('--stop-at', choices=('first-frame', 'first_native_frame', 'no-sim-ready'))
    display = parser.add_mutually_exclusive_group()
    display.add_argument('--headless', action='store_true', help='Run without the shared phone window')
    display.add_argument('--window', action='store_false', dest='headless',
                         help='Open the shared phone window (default)')
    parser.add_argument('--scale', type=_scale, default='auto')
    parser.add_argument('--capture-limit', type=int, default=64)
    parser.add_argument('--exit-on-stop', action='store_true',
                        help='Close a window immediately at a diagnostic or milestone')
    return parser


def _ignore_locked_options(args):
    """Drop launch options that cannot take effect before the locked logo cap."""
    ignored = tuple(option for option in (
        ('--sim' if args.sim else '--no-sim') if args.sim is not None else None,
        '--operator-name' if args.operator_name is not None else None,
        '--storage/--nvram' if args.storage is not None else None,
        '--storage-read-only/--read-only-nvram' if args.storage_read_only else None,
        '--stop-at no-sim-ready' if args.stop_at == 'no-sim-ready' else None,
        '--startup-settings' if args.startup_settings is not None else None,
    ) if option is not None)
    if not ignored or not is_original(args.firmware):
        return ()
    args.sim = args.operator_name = args.storage = args.startup_settings = None
    args.storage_read_only = False
    if args.stop_at == 'no-sim-ready':
        args.stop_at = None
    return ignored


def _save_diagnostic(machine, diagnostic, output, profile):
    output.mkdir(parents=True, exist_ok=True)
    (output / 'diagnostic.json').write_text(json.dumps(diagnostic, separators=(',', ':')) + '\n',
                                           encoding='utf8')
    (output / 'reset-window.bin').write_bytes(machine.diagnostic_memory_read(0, profile.boot_window_size))
    if machine.board.remap_state == 3:
        (output / 'low-ram.bin').write_bytes(machine.diagnostic_memory_read(0, profile.low_ram_size))
        (output / 'sram.bin').write_bytes(machine.diagnostic_memory_read(profile.ram_base, profile.ram_size))


def _select_launch_receive_policy(profile, automatic_profiles, *, enabled):
    if (enabled and profile.variant == UNLOCKED_VARIANT and profile.mode == 'ui-first'
            and profile.sim_policy == 'virtual-no-atr' and profile.receive_job_policy == 'virtual-underflow'
            and profile.receive_job2_policy == 'strict'):
        # A persisted boot can replace its cancelled first job before Home.
        # Keep the earlier launch identities available for existing archives.
        previous_profiles = automatic_profiles or (profile,)
        return replace(profile, receive_job2_policy='virtual-underflow-job2'), previous_profiles
    return profile, automatic_profiles


def _load_state_with_launch_profiles(machine, path, automatic_profiles):
    try:
        return load_state(machine, path)
    except SaveStateIdentityError:
        from .state import dispose
        for alternate in automatic_profiles:
            if alternate == machine.profile:
                continue
            candidate = OT208Machine(machine.firmware.path, alternate, trace=machine.trace, stop_at=machine.stop_at)
            try:
                if candidate.firmware.sha256 != machine.firmware.sha256:
                    raise
                try:
                    return load_state(candidate, path)
                except SaveStateIdentityError:
                    continue
            finally:
                dispose(candidate)
        raise


def _protected_state_inputs(machine, args):
    metadata = getattr(machine, 'variant_metadata', None) or {}
    return tuple(path for path in (args.firmware, args.config, args.host_config,
        getattr(args, 'storage', None),
        metadata.get('scatter_path'), *(item['path'] for item in metadata.get('inputs', ())))
        if path is not None)


def _same_path(first, second):
    first, second = Path(first), Path(second)
    return first.resolve() == second.resolve() or (
        first.exists() and second.exists() and first.samefile(second))


def _validate_capture_paths(args):
    inputs = tuple(path for path in (args.firmware, args.config, args.host_config, args.load_state,
                   getattr(args, 'storage', None))
                   if path is not None)
    reserved = tuple(args.output / name for name in
                     ('trace.jsonl', 'diagnostic.json', 'reset-window.bin', 'low-ram.bin', 'sram.bin'))
    for path in (*inputs, *((args.save_state,) if args.save_state is not None else ())):
        if any(_same_path(path, target) for target in reserved):
            raise ValueError('A firmware, configuration or state path aliases a capture output')
        if args.load_state == path or args.save_state == path or getattr(args, 'storage', None) == path:
            if any(path.resolve().is_relative_to((args.output / name).resolve()) for name in ('frames', 'sessions')):
                raise ValueError('State/storage files must stay outside reserved frame/session capture directories')
    if args.firmware.is_dir() and args.output.resolve().is_relative_to(args.firmware.resolve()):
        raise ValueError('Capture output must stay outside the external firmware package')
    if args.save_state is not None:
        if args.save_state.is_symlink() or any(_same_path(args.save_state, path)
                for path in (args.firmware, args.config, args.host_config) if path is not None):
            raise ValueError('State output aliases a protected firmware/configuration input')
        if args.firmware.is_dir() and args.save_state.resolve().is_relative_to(args.firmware.resolve()):
            raise ValueError('State output must stay outside the external firmware package')
    storage = getattr(args, 'storage', None)
    if storage is not None:
        if args.output.resolve().is_relative_to(storage.resolve()):
            raise ValueError('The NVRAM file cannot contain the capture output directory')
        if any(_same_path(storage, path) for path in
                (args.firmware, args.config, args.host_config, args.load_state, args.save_state) if path is not None):
            raise ValueError('Persistent storage aliases firmware, configuration or a state archive')


def _rebind_window(window, machine):
    """The validated phone is adopted even if host presentation subsequently fails."""
    try:
        window.rebind(machine)
        return None
    except (ValueError, OSError, RuntimeError) as error:
        save_crash_report('alcatel-ot208', error, machine=machine, phase='presentation')
        window.machine = machine
        window.set_input_enabled(False)
        return f'Phone loaded, but its display could not be refreshed: {error}'


def _save_state_result(machine, path, diagnostic, protected_inputs, window=None):
    try:
        if window is not None and window.has_held_host_contacts:
            raise ValueError('Host keys were held at the stopped boundary. Save while running or reboot the phone.')
        save_state(machine, path, protected_inputs=protected_inputs)
        diagnostic['saved_state'] = str(path.resolve())
        print(f'Saved complete phone state: {path}')
        return True
    except (ValueError, OSError, Trap) as error:
        save_crash_report('alcatel-ot208', error, machine=machine, phase='save_state')
        diagnostic['save_state_error'] = str(error)
        print(f'Save state failed: {error}')
        return False


def _main(argv=None, *, retain_machine=None):
    """Run the phone; an optional development observer may retain live objects."""
    if retain_machine is not None and not callable(retain_machine):
        raise ValueError('retain_machine must be a callable development observer')
    parser = build_parser()
    args = parser.parse_args(argv)
    report_crash = crash_reporter('alcatel-ot208', args)
    if args.play_midi is not None:
        from .host_midi import play_midi
        try:
            return play_midi(args, retain_machine=retain_machine)
        except (ValueError, OSError) as error:
            print(f'OT-208 MIDI: {error}', file=sys.stderr)
            return 1
    if args.at_list_channels:
        print(list_channels('alcatel-ot208'))
        return 0
    if args.firmware is None:
        parser.error('firmware is required unless --at-list-channels is used')
    if args.max_quanta is not None and args.max_quanta < 0:
        parser.error('--max-quanta must be zero (unlimited) or positive')
    if args.capture_limit < 0:
        parser.error('--capture-limit must be nonnegative')
    machine = None
    trace = None
    window = None
    storage = None
    interfaces = None
    checkpoint = None
    phase = 'startup'
    try:
        explicit_fields = {item.partition('=')[0] for item in args.overrides}
        automatic_unlocked = args.config is None and 'variant' not in explicit_fields and is_unlocked(args.firmware)
        if automatic_unlocked:
            args.config = definition_directory().parent / 'profiles' / 'ot208-unlocked.toml'
        _validate_capture_paths(args)
        ignored_locked_options = _ignore_locked_options(args)
        profile = load_profile(args.config, args.overrides,
                               sim_inserted=args.sim, operator_name=args.operator_name)
        automatic_profiles = ()
        if (automatic_unlocked and 'audio_cycle_policy' not in explicit_fields
                and profile.keytone_cycle_policy == 'virtual-cycle3-start'):
            interactive = replace(profile, audio_cycle_policy='virtual-request-cycles')
            automatic_profiles = (profile, interactive)
            profile = interactive
        launch_profile, launch_automatic_profiles = profile, automatic_profiles
        automatic_receive = automatic_unlocked and 'receive_job2_policy' not in explicit_fields
        profile, automatic_profiles = _select_launch_receive_policy(
            profile, automatic_profiles, enabled=automatic_receive)
        if args.volume is not None and (not math.isfinite(args.volume) or not 0 <= args.volume <= 1):
            raise ValueError('--volume must be a finite number from 0 through 1')
        interface_requests = at_requests(args, 'alcatel-ot208', headless=args.headless)
        storage_available = (profile.variant == 'alnl1-unlocked'
                             and profile.nvram_policy == 'virtual' and profile.nor_identification)
        if args.storage_read_only and args.no_storage:
            raise ValueError('--storage-read-only cannot be used with --no-storage')
        if (args.storage is not None or args.storage_read_only) and not storage_available:
            raise ValueError('Durable storage requires the unlocked virtual-NVRAM profile with NOR enabled')
        if storage_available and not args.no_storage and args.storage is None:
            args.storage = user_data_root() / 'ot208' / 'ot208.nv'
            _validate_capture_paths(args)
        frame_stop = args.stop_at in ('first-frame', 'first_native_frame')
        if args.stop_at == 'no-sim-ready' and profile.variant != 'alnl1-unlocked':
            raise ValueError('The no-SIM-ready checkpoint requires the explicitly selected unlocked profile')
        host_settings = load_host_settings('alcatel-ot208', args.host_config, args.host_set)
        audio_settings = dict(enabled=not args.mute)
        if args.volume is not None:
            audio_settings['volume'] = args.volume
        host_settings = dict(host_settings, audio=audio_settings)
        if profile.secro_policy == 'provided-clear':
            print('Unlocked compatibility: supplied provisioning data' +
                  (' and virtual runtime storage.' if profile.nvram_policy == 'virtual' else '.'))
        if profile.security_replay:
            print('UI-first: explicit external Security Engine replay; cipher and plaintext authenticity are unverified.')
        if profile.dsp_policy == 'boot-peer':
            print('Unlocked compatibility: virtual DSP boot-control peer; DSP execution and algorithms are unsupported.')
        if profile.analog_revision is not None:
            print(f'Explicit virtual analog revision: {profile.analog_revision:#06x}; physical handset revision is unknown.')
        if profile.calibration_policy == 'virtual-failure':
            print('Unlocked compatibility: explicit virtual calibration-failure inputs; real measurements remain unknown.')
        if profile.frame_control_policy == 'virtual-input':
            print('Unlocked compatibility: explicit virtual frame-control input; real DSP completion remains unknown.')
        if profile.adc_policy == 'virtual-battery':
            print('Unlocked compatibility: virtual battery/temperature inputs; physical analog accuracy remains unknown.')
        if profile.headset_adc_policy == 'virtual-headset-raw400':
            print('Unlocked compatibility: one explicit virtual headset sensor input, raw400; physical accessory measurements remain unknown.')
        if profile.otp_marker_policy == 'virtual-unprovisioned':
            print('Unlocked compatibility: explicit virtual provisioning marker; the factory value remains unknown.')
        if profile.sim_policy == 'virtual-no-atr':
            print('Unlocked compatibility: virtual silent SIM interface; command readback and response timing are test policies.')
        if profile.sim_policy == 'virtual-card' and profile.sim is not None:
            print(f'Local SIM profile: {profile.sim.operator_name}')
        if profile.sim_shutdown_policy == 'virtual-completion':
            print('Unlocked compatibility: virtual SIM shutdown completion; physical timing remains unknown.')
        if profile.sim_retry_policy == 'virtual-no-response':
            print('Unlocked compatibility: bounded initial SIM retries use virtual no-response and shutdown events.')
        if profile.fm_serial_policy == 'virtual-no-ack':
            print('Unlocked compatibility: explicit serial-bus non-acknowledgment test input; FM hardware remains unknown.')
        args.output.mkdir(parents=True, exist_ok=True)
        frames_directory = args.output / 'frames' / uuid.uuid4().hex[:12]
        categories = set(args.trace.split(','))
        display = DisplayTransitions('OT208', display_view)
        with (args.output / 'trace.jsonl').open('w', encoding='utf8') as stream:
            recent = deque(maxlen=32)

            def trace(category, event, **fields):
                if category in ('boot', 'assertion', 'poll', 'cpu', 'irq', 'host'):
                    recent.append(dict(category=category, event=event, **fields))
                if category == 'lcd' and event == 'native_frame':
                    display.observe(machine, fields['canvas_sha256'])
                if not stream.closed and (category in categories or 'all' in categories):
                    stream.write(json.dumps(dict(category=category, event=event, **fields)) + '\n')
                    if category == 'assertion' and event == 'native_two_task_message_exchange':
                        print(f"[OT-208 queue transfer] {fields['send_sequence']:06d} {fields['sha256']}",
                              flush=True)
                    elif category == 'assertion' and (
                        event != 'native_key_callback_table' or fields.get('passed') is not True
                    ):
                        print_trace_event(category, event, fields)
            trace.recent = recent
            machine = OT208Machine(args.firmware, profile, trace=trace,
                                   stop_at='first_native_frame' if frame_stop else None)
            if getattr(machine, 'variant_metadata', None) is not None:
                print(f'Verified Alcatel OT-208 unlocked firmware SHA-256 {machine.firmware_sha256}')
            locked_logo_cap = (profile.variant == 'original' and
                               machine.firmware_sha256 == FIRMWARE_SHA256)
            if locked_logo_cap:
                # Launch policy only: direct machine callers retain strict bring-up.
                machine.stop_at = 'first_native_frame'
                print(LOCKED_FIRMWARE, flush=True)
                if ignored_locked_options:
                    print('Ignored for locked OT-208 firmware: ' + ', '.join(ignored_locked_options)
                          + '. The locked image stops at its startup logo.', flush=True)
                trace('boot', 'locked_firmware', message=LOCKED_FIRMWARE,
                      automatic=args.stop_at is None, ignored_options=ignored_locked_options)
            def report_locked_logo():
                print(LOCKED_SUPPORT_LIMIT, flush=True)
                trace('boot', 'locked_logo_support_limit', message=LOCKED_SUPPORT_LIMIT,
                      automatic=args.stop_at is None)
            startup_mode = 'no-action'
            preference_file = None
            if startup_settings.available(machine):
                preference_file = startup_prefs.preference_path('ot208')
                if args.startup_settings is not None:
                    startup_mode = args.startup_settings
                elif not args.headless:
                    startup_mode = startup_prefs.load_preferences(preference_file)
            elif args.startup_settings not in (None, 'no-action'):
                raise ValueError('Startup optimizations require the verified ALNL1 unlocked profile')
            protected_inputs = _protected_state_inputs(machine, args)
            if args.storage is not None:
                storage = persistence.OT208PersistentStorage(machine.firmware.data, args.storage,
                    protected_inputs=(*(path for path in protected_inputs if not _same_path(path, args.storage)),
                                      args.load_state, args.save_state, preference_file),
                    firmware_root=args.firmware,
                    read_only=args.storage_read_only)
                if args.load_state is None:
                    storage.restore(machine)
                print(f'Durable phone storage: {storage.path}')
            states = SlotStore(machine, host_settings['save_state_directory'], protected_inputs=protected_inputs)
            loaded_state = args.load_state is not None
            if not loaded_state:
                startup_settings.arm(machine, startup_mode,
                                     existing_storage=storage is not None and storage.loaded)
            if loaded_state:
                replacement = _load_state_with_launch_profiles(machine, args.load_state, automatic_profiles)
                from .state import dispose
                previous_machine, machine = machine, replacement
                states.machine = machine
                dispose(previous_machine)
                # A saved logo must not resume the shelved original-image boot.
                if locked_logo_cap:
                    machine.stop_at = 'first_native_frame'
                frame = machine.display.last_frame
                if frame is not None:
                    display.observe(machine, frame.metadata['canvas_sha256'])
                trace('boot', 'host_state_loaded', path=str(args.load_state), startup=True)
            storage_error = None
            last_storage_flush = time.monotonic()
            def flush_storage(*, required=False, diagnostic=None):
                nonlocal storage_error, last_storage_flush
                if storage is None:
                    return True
                previous_error = storage_error
                try:
                    storage.flush(machine)
                    if storage.last_flush_deferred:
                        if required:
                            raise ValueError('Storage has unfinished native NOR/cipher work; wait before resetting or saving durable data')
                    else:
                        storage_error = None
                except (ValueError, OSError, Trap) as error:
                    storage_error = str(error)
                    if storage_error != previous_error:
                        report_crash(error, machine=machine, phase='storage')
                last_storage_flush = time.monotonic()
                if diagnostic is not None:
                    diagnostic['persistent_storage'] = storage.snapshot()
                    if storage_error:
                        diagnostic['storage_error'] = storage_error
                if storage_error and storage_error != previous_error:
                    print('Phone storage: ' + storage_error, file=sys.stderr)
                    if window:
                        window.set_notice('Phone storage: ' + storage_error, timeout=None)
                return storage_error is None
            # Host endpoint handles never enter the coherent phone state.
            interfaces = ATInterfaceManager(machine, host_settings)
            if args.stop_at == 'no-sim-ready':
                from .checkpoints import NoSIMReadyCheckpoint
                if machine.profile.sim_policy != 'virtual-card':
                    checkpoint = NoSIMReadyCheckpoint(machine)
            if retain_machine is not None:
                retain_machine(machine)
            if not args.headless:
                from .shared_window import OT208SharedWindow
                window = OT208SharedWindow(machine, scale=args.scale, host_settings=host_settings,
                    output_dir=args.output,
                    on_key_event=lambda **fields: trace('input', 'host_scancode', **fields))
                window.player_firmware = args.firmware
                window.set_keypad_clock(lambda: window.machine.device_clock() * 12 /
                    (window.machine.profile.tdma_divisor * 13_000_000), owner=window)
                window.set_savestates(states)
                window.set_at_interfaces(interfaces)
                if preference_file is not None and startup_mode != startup_prefs.DEFAULT_MODE:
                    window.set_optimization_mode(startup_mode)
                if locked_logo_cap:
                    window.set_status(STARTING_WINDOW_STATUS)
            interfaces.start_requests(interface_requests)
            saved_frames = 0
            def collect_frames():
                nonlocal saved_frames
                from PIL import Image
                for frame in machine.drain_frames():
                    frames_directory.mkdir(parents=True, exist_ok=True)
                    picture = Image.frombytes('RGB', (frame.width, frame.height), frame.rgb)
                    number = frame.metadata['frame']
                    if number == 1:
                        picture.save(frames_directory / 'first-frame.png')
                        (frames_directory / 'first-frame.rgb565').write_bytes(frame.raw)
                        print(f'First firmware frame: {frame.width}x{frame.height}; {frames_directory}')
                    if saved_frames < args.capture_limit:
                        picture.save(frames_directory / f"frame-{number:06d}.png")
                    picture.save(frames_directory / 'last-frame.png')
                    (frames_directory / 'last-frame.rgb565').write_bytes(frame.raw)
                    with (frames_directory / 'frames.jsonl').open('a', encoding='utf8') as frame_log:
                        frame_log.write(json.dumps(dict(firmware_sha256=machine.firmware_sha256,
                                                        **frame.metadata)) + '\n')
                    saved_frames += 1
            budget = args.max_quanta if args.max_quanta is not None else (0 if window else 1000)
            unbounded_window = window is not None and not budget
            quantum = min(profile.quantum, INTERACTIVE_QUANTUM) if unbounded_window else profile.quantum
            completed = resets = 0
            stopped = False
            diagnostic = None
            code = 0
            def retain_off_phone():
                nonlocal stopped, diagnostic, code
                if getattr(machine, 'powered_off', False) is not True:
                    return False
                collect_frames()
                diagnostic = machine.diagnostic('POWER_OFF')
                diagnostic.update(frames_directory=str(frames_directory) if saved_frames else None,
                    support_limit=None, automatic_logo_cap=False)
                if not flush_storage(required=True, diagnostic=diagnostic):
                    code = 1
                if args.save_state is not None and not _save_state_result(machine, args.save_state, diagnostic, protected_inputs, window):
                    code = 1
                if window:
                    window.set_input_enabled(False)
                    window.set_status(POWER_OFF_WINDOW_STATUS)
                _save_diagnostic(machine, diagnostic, args.output, profile)
                stopped = True
                return True
            if loaded_state and locked_logo_cap and machine.display.last_frame is not None:
                diagnostic = machine.diagnostic('first_native_frame')
                diagnostic.update(frames_directory=None, support_limit=LOCKED_SUPPORT_LIMIT, automatic_logo_cap=args.stop_at is None,
                                  loaded_state=str(args.load_state))
                if args.save_state is not None and not _save_state_result(machine, args.save_state, diagnostic, protected_inputs, window):
                    code = 1
                _save_diagnostic(machine, diagnostic, args.output, profile)
                stopped = True
                report_locked_logo()
                if window:
                    window.set_input_enabled(False)
                    window.set_status(LOCKED_WINDOW_STATUS)
                    window.present()
            if not locked_logo_cap:
                retain_off_phone()
            while True:
                _poll_interfaces(interfaces, machine)
                if stopped and (not window or args.exit_on_stop):
                    break
                if window:
                    if not window.pump():
                        if not stopped:
                            diagnostic = machine.diagnostic('window_closed')
                        break
                    action = window.take_action()
                    if action == 'export_nvram_requested':
                        try:
                            path = window.take_nvram_path()
                            if path is None:
                                raise ValueError('Choose a destination for the NVRAM export')
                            captures = (args.output / name for name in ('trace.jsonl', 'diagnostic.json',
                                'reset-window.bin', 'low-ram.bin', 'sram.bin', 'frames', 'sessions'))
                            slots = (states.path.with_name(f'slot{slot}.ppst') for slot in range(1, 6))
                            path = export_nvram(machine, path, protected_inputs=(
                                *protected_inputs, args.load_state, args.save_state, preference_file,
                                *captures, *slots))
                            window.set_notice(f'Exported NVRAM to {path}')
                        except (ValueError, OSError, Trap) as error:
                            show_action_error(window, f'NVRAM export failed: {error}', error)
                        continue
                    if action in ('save_state_requested', 'next_state_slot_requested', 'load_state_requested'):
                        try:
                            if action == 'next_state_slot_requested':
                                states.cycle_slot()
                                operation = 'Selected'
                            elif action == 'save_state_requested':
                                window.release_state_inputs()
                                states.save()
                                operation = 'Saved'
                            else:
                                # Validate a fresh whole phone before touching the live one.
                                replacement = _load_state_with_launch_profiles(machine, states.path, automatic_profiles)
                                if not flush_storage(required=True):
                                    from .state import dispose
                                    dispose(replacement)
                                    raise ValueError(storage_error)
                                collect_frames()
                                previous = diagnostic if stopped else machine.diagnostic('host_state_load')
                                previous['frames_directory'] = str(frames_directory) if saved_frames else None
                                archive = args.output / 'sessions' / uuid.uuid4().hex[:12]
                                _save_diagnostic(machine, previous, archive, profile)
                                if checkpoint is not None:
                                    checkpoint.close()
                                from .state import dispose
                                previous_machine, machine = machine, replacement
                                interfaces.rebind(machine)
                                states.machine = machine
                                if locked_logo_cap:
                                    machine.stop_at = 'first_native_frame'
                                if retain_machine is not None:
                                    retain_machine(machine)
                                presentation_error = _rebind_window(window, machine)
                                dispose(previous_machine)
                                frames_directory = args.output / 'frames' / uuid.uuid4().hex[:12]
                                saved_frames = completed = 0
                                stopped, diagnostic, code = False, None, 0
                                if args.stop_at == 'no-sim-ready':
                                    checkpoint = (NoSIMReadyCheckpoint(machine)
                                                  if machine.profile.sim_policy != 'virtual-card' else None)
                                if presentation_error is not None:
                                    stopped, code = True, 1
                                    diagnostic = machine.diagnostic('host_presentation_failed', presentation_error)
                                    diagnostic['frames_directory'] = None
                                    _save_diagnostic(machine, diagnostic, args.output, profile)
                                    window.set_savestates(states)
                                    window.set_status('Phone paused — display refresh failed')
                                    window.set_notice(presentation_error, timeout=None)
                                    print(presentation_error)
                                    continue
                                if locked_logo_cap:
                                    machine.stop_at = 'first_native_frame'
                                    if machine.display.last_frame is not None:
                                        stopped = True
                                        diagnostic = machine.diagnostic('first_native_frame')
                                        diagnostic.update(frames_directory=None, support_limit=LOCKED_SUPPORT_LIMIT, automatic_logo_cap=args.stop_at is None)
                                        window.set_input_enabled(False)
                                        _save_diagnostic(machine, diagnostic, args.output, profile)
                                        report_locked_logo()
                                frame = machine.display.last_frame
                                if frame is not None:
                                    display.observe(machine, frame.metadata['canvas_sha256'])
                                trace('boot', 'host_state_loaded', path=str(states.path), startup=False)
                                if locked_logo_cap:
                                    window.set_status(LOCKED_WINDOW_STATUS if stopped else STARTING_WINDOW_STATUS)
                                elif not retain_off_phone():
                                    window.set_status('Resumed saved phone state')
                                operation = 'Loaded'
                            window.set_savestates(states)
                            window.set_notice(f'{operation} state slot {states.slot}')
                        except (ValueError, OSError, Trap) as error:
                            show_action_error(window, f'Save state failed: {error}', error)
                            print(f'Save state failed: {error}')
                        continue
                    selection = None
                    if action == 'optimization_apply_requested':
                        selection = startup_prefs.validate_mode(window.take_optimization_request())
                        if not startup_prefs.restarts_now(selection):
                            try:
                                startup_prefs.save_preferences(preference_file, selection)
                            except OSError as error:
                                show_action_error(window, f'Could not save optimization mode: {error}', error)
                            else:
                                startup_mode = selection
                                window.set_optimization_mode(selection)
                                window.set_notice('Saved optimization mode for future startups.')
                            continue
                    sim_toggle = action == 'sim_toggle_requested'
                    nvram_import = action == 'import_nvram_requested'
                    nvram_reset = action == 'delete_nvram_requested'
                    if action == 'reset_requested' or selection is not None or sim_toggle or nvram_import or nvram_reset:
                        changing_nvram = nvram_import or nvram_reset
                        if not changing_nvram and not flush_storage(required=True):
                            continue
                        next_mode = startup_mode if selection is None else selection
                        next_profile = machine.profile if changing_nvram else profile
                        next_automatic_profiles = automatic_profiles
                        replacement = None
                        from .state import dispose
                        try:
                            payload = None
                            if changing_nvram:
                                path = window.take_nvram_path() if nvram_import else None
                                if not supports_storage(machine):
                                    raise ValueError('NVRAM requires the unlocked OT-208 virtual storage profile')
                                if storage is not None:
                                    storage.check_writable(machine)
                                if nvram_import:
                                    if path is None:
                                        raise ValueError('Choose an NVRAM file to import')
                                    if storage is not None and _same_path(path, storage.path):
                                        raise ValueError('Choose a portable archive separate from local NVRAM')
                                    payload = read_nvram(machine, path).data
                            elif storage is None and supports_storage(machine):
                                payload = OT208StorageImage(machine.firmware.data).capture(machine)
                            if sim_toggle:
                                inserted = machine.profile.sim_policy != 'virtual-card'
                                next_profile = select_sim(launch_profile, inserted)
                                next_automatic_profiles = tuple(select_sim(candidate, inserted)
                                    for candidate in launch_automatic_profiles)
                                next_profile, next_automatic_profiles = _select_launch_receive_policy(
                                    next_profile, next_automatic_profiles, enabled=automatic_receive)
                            replacement = OT208Machine(args.firmware, next_profile, trace=trace,
                                stop_at='first_native_frame' if frame_stop or locked_logo_cap else None)
                            if replacement.firmware_sha256 != machine.firmware_sha256:
                                raise ValueError('External firmware changed; launch it as a new session')
                            existing_storage = nvram_import
                            if payload is not None:
                                _, sectors, blocks = OT208StorageImage(replacement.firmware.data).restore_payload(
                                    replacement, payload)
                                existing_storage = existing_storage or bool(sectors or blocks)
                            elif storage is not None and not nvram_reset:
                                existing_storage = storage.restore(replacement)
                            old_sim = getattr(machine, 'virtual_sim_card', None)
                            new_sim = getattr(replacement, 'virtual_sim_card', None)
                            if old_sim is not None and new_sim is not None:
                                for field in ('files', 'invalidated', 'pin', 'pin_required', 'retries'):
                                    setattr(new_sim.card, field, deepcopy(getattr(old_sim.card, field)))
                                new_sim.card.pin_verified = not new_sim.card.pin_required
                            startup_settings.arm(replacement, next_mode, existing_storage=existing_storage)
                            # Keep diagnostics for the outgoing phone before committing a storage change.
                            collect_frames()
                            previous = diagnostic if stopped else machine.diagnostic('host_reset')
                            previous.update(frames_directory=str(frames_directory) if saved_frames else None,
                                support_limit=LOCKED_SUPPORT_LIMIT if locked_logo_cap else None,
                                automatic_logo_cap=locked_logo_cap and args.stop_at is None)
                            archive = args.output / 'sessions' / uuid.uuid4().hex[:12]
                            _save_diagnostic(machine, previous, archive, profile)
                            if selection is not None:
                                startup_prefs.save_preferences(preference_file, selection)
                            if storage is not None and changing_nvram:
                                if nvram_import:
                                    storage.save_import(replacement)
                                else:
                                    storage.reset(replacement)
                                storage_error = None
                                last_storage_flush = time.monotonic()
                        except (ValueError, OSError, Trap) as error:
                            if replacement is not None:
                                dispose(replacement)
                            operation = 'NVRAM import' if nvram_import else 'NVRAM reset' if nvram_reset else 'Reboot'
                            show_action_error(window, f'{operation} failed: {error}', error)
                            continue
                        profile, automatic_profiles = next_profile, next_automatic_profiles
                        startup_mode = next_mode
                        if selection is not None:
                            window.set_optimization_mode(startup_mode)
                        previous_machine = machine
                        machine = replacement
                        interfaces.rebind(machine)
                        if retain_machine is not None:
                            retain_machine(machine)
                        states.machine = machine
                        presentation_error = _rebind_window(window, machine)
                        window.set_savestates(states)
                        if checkpoint is not None:
                            checkpoint.close()
                        if args.stop_at == 'no-sim-ready':
                            checkpoint = (NoSIMReadyCheckpoint(machine)
                                          if profile.sim_policy != 'virtual-card' else None)
                        resets += 1
                        frames_directory = args.output / 'frames' / uuid.uuid4().hex[:12]
                        saved_frames = completed = 0
                        stopped, diagnostic, code = False, None, 0
                        dispose(previous_machine)
                        if presentation_error is not None:
                            stopped, code = True, 1
                            diagnostic = machine.diagnostic('host_presentation_failed', presentation_error)
                            diagnostic['frames_directory'] = None
                            _save_diagnostic(machine, diagnostic, args.output, profile)
                            window.set_status('Phone paused — display refresh failed')
                            window.set_notice(presentation_error, timeout=None)
                            print(presentation_error)
                            continue
                        trace('boot', 'host_reset', generation=resets,
                              action=action, existing_storage=existing_storage)
                        if changing_nvram:
                            window.set_notice('Imported NVRAM. Rebooting phone.' if nvram_import else
                                              'Local NVRAM reset. Rebooting phone.')
                        if sim_toggle:
                            trace('boot', 'host_sim_selected', inserted=inserted, generation=resets)
                            card_action = 'inserted' if inserted else 'ejected'
                            window.set_notice(f'Local test SIM {card_action}. Rebooting phone.')
                        window.set_status(STARTING_WINDOW_STATUS)
                    if stopped:
                        time.sleep(0.02)
                        continue
                phase = 'execution'
                try:
                    if unbounded_window and not window.has_held_host_contacts:
                        result = _run_window_batch(machine, interfaces, quantum)
                    else:
                        result = machine.run(1, quantum=quantum)
                    _poll_interfaces(interfaces, machine)
                    if storage is not None and time.monotonic() - last_storage_flush >= 1.0:
                        flush_storage()
                    completed += 1
                    collect_frames()
                    if window:
                        window.present()
                    if result == 'budget_exhausted' and (budget == 0 or completed < budget):
                        continue
                    diagnostic = machine.diagnostic(result)
                    code = 2 if result == 'budget_exhausted' else 0
                except Trap as error:
                    report_crash(error, machine=machine)
                    diagnostic = machine.diagnostic('diagnostic_stop', str(error))
                    code = 1
                finally:
                    collect_frames()
                diagnostic.update(frames_directory=str(frames_directory) if saved_frames else None,
                    support_limit=LOCKED_SUPPORT_LIMIT if locked_logo_cap else None,
                    automatic_logo_cap=locked_logo_cap and args.stop_at is None)
                if checkpoint is not None:
                    diagnostic['no_sim_checkpoint'] = checkpoint.snapshot()
                if not flush_storage(required=True, diagnostic=diagnostic):
                    code = 1
                if args.save_state is not None and not _save_state_result(machine, args.save_state, diagnostic, protected_inputs, window):
                    code = 1
                if resets:
                    diagnostic['host_reset_count'] = resets
                # Present the stop before writing the complete diagnostic archive.
                if window:
                    window.set_input_enabled(False)
                    window.set_status(_stopped_window_status(locked_logo_cap, diagnostic['result']))
                    if diagnostic.get('error'):
                        window.set_notice(diagnostic['error'], timeout=None)
                    window.present()
                _save_diagnostic(machine, diagnostic, args.output, profile)
                result = diagnostic['result']
                label = '[trap]' if result == 'diagnostic_stop' else f'{result}:'
                print(f"{label} pc={machine.cpu.reg(15):#010x}; {diagnostic.get('error') or ''}", flush=True)
                if locked_logo_cap and diagnostic['result'] == 'first_native_frame':
                    report_locked_logo()
                print(f'Diagnostics: {args.output}')
                stopped = True
                if not window or args.exit_on_stop:
                    break
            if diagnostic is not None and not stopped:
                collect_frames()
                diagnostic.update(frames_directory=str(frames_directory) if saved_frames else None,
                    support_limit=LOCKED_SUPPORT_LIMIT if locked_logo_cap else None,
                    automatic_logo_cap=locked_logo_cap and args.stop_at is None)
                if not flush_storage(required=True, diagnostic=diagnostic):
                    code = 1
                if args.save_state is not None and not _save_state_result(machine, args.save_state, diagnostic, protected_inputs, window):
                    code = 1
                _save_diagnostic(machine, diagnostic, args.output, profile)
            if window is not None and getattr(window, 'dashboard_requested', False) and storage_error is None:
                window.close()
                from phoneemu.host_actions import launch_dashboard
                launch_dashboard()
            return code
    except (ValueError, OSError) as error:
        report_crash(error, machine=machine, trace=trace, phase=phase)
        print(f'OT-208: {error}', file=sys.stderr)
        return 1
    except Exception as error:
        report_crash(error, machine=machine, trace=trace, phase=phase)
        raise
    finally:
        with ExitStack() as cleanup:
            if window is not None:
                cleanup.callback(window.close)
            if interfaces is not None:
                cleanup.callback(interfaces.close)
            if checkpoint is not None:
                cleanup.callback(checkpoint.close)


def main(argv=None, *, retain_machine=None):
    from phoneemu.at_stdio import stdio_output
    try:
        with stdio_output(argv):
            return _main(argv, retain_machine=retain_machine)
    except KeyboardInterrupt:
        print('OT-208 interrupted.', file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
