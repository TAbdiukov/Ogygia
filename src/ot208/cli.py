"""Diagnostic runner; authentic display/input are accepted only from firmware."""
import argparse
import json
import os
from pathlib import Path
import sys
import uuid
import time

from phoneemu.errors import Trap
from .machine import OT208Machine
from .profile import FIRMWARE_SHA256, load_profile


LOCKED_SUPPORT_LIMIT = 'Locked firmware: startup logo is the current support limit'


def build_parser():
    parser = argparse.ArgumentParser(description='Alcatel OT-208 original-firmware bring-up')
    parser.add_argument('firmware', type=Path, nargs='?')
    parser.add_argument('--profile', choices=('alcatel-ot208',))
    parser.add_argument('--at-list-channels', action='store_true')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--set', action='append', default=[], dest='overrides')
    parser.add_argument('--max-quanta', type=int)
    parser.add_argument('--output', type=Path, default=Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'w5200emu/ot208/latest')
    parser.add_argument('--trace', default='boot,mmio,assertion,cpu,lcd,input')
    parser.add_argument('--stop-at', choices=('first-frame', 'first_native_frame'))
    display = parser.add_mutually_exclusive_group()
    display.add_argument('--window', action='store_true')
    display.add_argument('--headless', action='store_true')
    parser.add_argument('--scale', type=int, default=4)
    parser.add_argument('--capture-limit', type=int, default=64)
    parser.add_argument('--exit-on-stop', action='store_true',
                        help='Close a window immediately at a diagnostic or milestone')
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.at_list_channels:
        print('No implemented AT channels for Alcatel OT-208.')
        return 0
    if args.firmware is None:
        parser.error('firmware is required unless --at-list-channels is used')
    if args.max_quanta is not None and args.max_quanta < 0:
        parser.error('--max-quanta must be zero (unlimited) or positive')
    if args.capture_limit < 0:
        parser.error('--capture-limit must be nonnegative')
    machine = None
    window = None
    try:
        profile = load_profile(args.config, args.overrides)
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
        if profile.otp_marker_policy == 'virtual-unprovisioned':
            print('Unlocked compatibility: explicit virtual provisioning marker; the factory value remains unknown.')
        if profile.sim_policy == 'virtual-no-atr':
            print('Unlocked compatibility: virtual silent SIM interface; command readback and response timing are test policies.')
        if profile.sim_shutdown_policy == 'virtual-completion':
            print('Unlocked compatibility: virtual SIM shutdown completion; physical timing remains unknown.')
        if profile.sim_retry_policy == 'virtual-no-response':
            print('Unlocked compatibility: bounded initial SIM retries use virtual no-response and shutdown events.')
        if profile.fm_serial_policy == 'virtual-no-ack':
            print('Unlocked compatibility: explicit serial-bus non-acknowledgment test input; FM hardware remains unknown.')
        args.output.mkdir(parents=True, exist_ok=True)
        frames_directory = args.output / 'frames' / uuid.uuid4().hex[:12]
        categories = set(args.trace.split(','))
        with (args.output / 'trace.jsonl').open('w', encoding='utf8') as stream:
            def trace(category, event, **fields):
                if not stream.closed and (category in categories or 'all' in categories):
                    stream.write(json.dumps(dict(category=category, event=event, **fields)) + '\n')
            machine = OT208Machine(args.firmware, profile, trace=trace,
                                   stop_at='first_native_frame' if args.stop_at else None)
            locked_logo_cap = (profile.variant == 'original' and
                               machine.firmware_sha256 == FIRMWARE_SHA256)
            if locked_logo_cap:
                # Launch policy only: direct machine callers retain strict bring-up.
                machine.stop_at = 'first_native_frame'
                print(LOCKED_SUPPORT_LIMIT)
                trace('boot', 'locked_logo_support_limit', message=LOCKED_SUPPORT_LIMIT,
                      automatic=args.stop_at is None)
            if args.window:
                from .window import OT208Window
                window = OT208Window(args.scale, on_contact=machine.set_contact,
                    on_key_event=lambda **fields: trace('input', 'host_scancode', **fields))
                if locked_logo_cap:
                    window.set_status(LOCKED_SUPPORT_LIMIT)
            saved_frames = 0
            def collect_frames():
                nonlocal saved_frames
                from PIL import Image
                for frame in machine.drain_frames():
                    if window:
                        window.displayRGBframe(frame.rgb, frame.width, frame.height)
                    frames_directory.mkdir(parents=True, exist_ok=True)
                    picture = Image.frombytes('RGB', (frame.width, frame.height), frame.rgb)
                    if saved_frames == 0:
                        picture.save(frames_directory / 'first-frame.png')
                        (frames_directory / 'first-frame.rgb565').write_bytes(frame.raw)
                        print(f'First firmware frame: {frame.width}x{frame.height}; {frames_directory}')
                    if saved_frames < args.capture_limit:
                        picture.save(frames_directory / f"frame-{frame.metadata['frame']:06d}.png")
                    picture.save(frames_directory / 'last-frame.png')
                    (frames_directory / 'last-frame.rgb565').write_bytes(frame.raw)
                    with (frames_directory / 'frames.jsonl').open('a', encoding='utf8') as frame_log:
                        frame_log.write(json.dumps(dict(firmware_sha256=machine.firmware_sha256,
                                                        **frame.metadata)) + '\n')
                    saved_frames += 1
            try:
                budget = args.max_quanta if args.max_quanta is not None else (0 if window else 1000)
                completed = 0
                result = 'budget_exhausted'
                while budget == 0 or completed < budget:
                    if window and not window.poll():
                        result = 'window_closed'
                        break
                    result = machine.run(1, quantum=profile.quantum)
                    completed += 1
                    collect_frames()
                    if result != 'budget_exhausted':
                        break
                diagnostic = machine.diagnostic(result)
                code = 2 if result == 'budget_exhausted' else 0
            except Trap as error:
                diagnostic = machine.diagnostic('diagnostic_stop', str(error))
                code = 1
            finally:
                collect_frames()
            diagnostic['frames_directory'] = str(frames_directory) if saved_frames else None
            diagnostic['support_limit'] = LOCKED_SUPPORT_LIMIT if locked_logo_cap else None
            diagnostic['automatic_logo_cap'] = locked_logo_cap and args.stop_at is None
            (args.output / 'diagnostic.json').write_text(json.dumps(diagnostic, indent=2) + '\n', encoding='utf8')
            (args.output / 'reset-window.bin').write_bytes(machine.diagnostic_memory_read(0, profile.boot_window_size))
            if machine.board.remap_state == 3:
                (args.output / 'low-ram.bin').write_bytes(machine.diagnostic_memory_read(0, profile.low_ram_size))
                (args.output / 'sram.bin').write_bytes(machine.diagnostic_memory_read(profile.ram_base, profile.ram_size))
            print(f"{diagnostic['result']}: pc={machine.cpu.reg(15):#010x}; {diagnostic.get('error') or ''}")
            print(f'Diagnostics: {args.output}')
            if window and not args.exit_on_stop and diagnostic['result'] != 'window_closed':
                window.set_status(LOCKED_SUPPORT_LIMIT if locked_logo_cap else
                    ('First frame captured' if code == 0 else 'Stopped; details saved with capture'))
                while window.poll():
                    time.sleep(0.02)
            if window:
                window.close()
            return code
    except (ValueError, OSError) as error:
        print(f'OT-208: {error}', file=sys.stderr)
        return 1
    finally:
        if window:
            window.close()


if __name__ == '__main__':
    raise SystemExit(main())
