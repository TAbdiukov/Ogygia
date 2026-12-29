"""Launch a guarded, headless OT-756 ROM validation or acquisition."""

import argparse
from hashlib import file_digest, sha256
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp
from threading import Thread
import time

from ot756.firmware import IMAGE_SHA256, IMAGE_SIZE
from ot756_campaign.receipts import campaign_lock
from ot756_rom_acquire import FORMAT, PROFILES, save_json


PROTECTED_PROFILE = dict(virtual_boot_accessory='diagnostic-uart0', startup_latch=8,
                         hold_startup_contact=False, virtual_full_battery=False, virtual_voltage_adc=500,
                         reset_cause=0, virtual_nor_property='0900170810131b0f',
                         quantum=2000, counter_ticks_per_opportunity=4, virtual_frame_timebase='counter32768',
                         virtual_epoch_policy='instruction-budget', virtual_uart_clock_multiplier=16,
                         fast_nor=False)
MODES = dict(validation=dict(offset=0x800000, length=0x10000, wall_seconds=15000, quanta=700000),
             full=dict(offset=0, length=IMAGE_SIZE, wall_seconds=432000, quanta=20000000))


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def validate_firmware(path):
    if path.stat().st_size != IMAGE_SIZE:
        raise ValueError(f'Expected the {IMAGE_SIZE}-byte TH42V-3EALRU1 firmware image')
    with path.open('rb') as stream:
        if file_digest(stream, 'sha256').hexdigest() != IMAGE_SHA256:
            raise ValueError('Firmware SHA-256 differs from the supported TH42V-3EALRU1 image')


def verify_validation(directory, firmware):
    stop_path = directory / 'stop.json'
    image = directory / 'acquisition' / 'firmware.bin'
    try:
        stop = read_json(stop_path)
        receipt = read_json(image.with_name('firmware.bin.json'))
        validation = MODES['validation']
        ranges = PROFILES['ot756'].ranges(validation['offset'], validation['length'])
        with firmware.open('rb') as stream:
            stream.seek(validation['offset'])
            expected = stream.read(validation['length'])
        if (stop['mode'] != 'validation' or stop['firmware_sha256'] != IMAGE_SHA256 or
                stop['reason'] != 'client completed' or stop['client_rc'] != 0 or
                stop['attempted_nor_writes'] != [] or stop['completed_nor_operations'] != 0 or
                stop['checkpoint_error'] is not None or stop['cleanup_errors'] != [] or
                not (directory / 'end.ppst').is_file() or
                receipt['format'] != FORMAT or receipt['profile'] != 'ot756' or receipt['ranges'] != ranges or
                receipt['length'] != validation['length'] or receipt['reference_sha256'] != IMAGE_SHA256 or
                receipt['comparison']['status'] != 'MATCH' or receipt['sha256'] != sha256(expected).hexdigest() or
                image.stat().st_size != validation['length'] or image.read_bytes() != expected):
            raise ValueError('Evidence did not show a matching protected read with a usable checkpoint')
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ValueError(f'No passing protected validation in {directory}. Run Start-OT756RomValidation.ps1 first. '
                         f'({error})') from error


def relay_output(stream, log_path):
    with stream, log_path.open('x', encoding='utf-8', buffering=1) as log:
        for line in stream:
            log.write(line)
            print(line, end='', flush=True)


def stop_client(client, relay):
    if client is None:
        return None
    try:
        return client.wait(timeout=5)
    except subprocess.TimeoutExpired:
        client.kill()
        return client.wait(timeout=5)
    finally:
        if relay is not None and relay.ident is not None:
            relay.join(timeout=5)


def paste_back(evidence, acquisition, summary):
    log = evidence / 'client.log'
    result = summary['reason']
    if log.is_file():
        with log.open(encoding='utf-8') as stream:
            for line in stream:
                if line.startswith(('MATCH |', 'MISMATCH |', 'Acquisition failed:')):
                    result = line.strip()
    parts = [result, '\nstop.json', json.dumps(summary, indent=2)]
    receipt = acquisition / 'firmware.bin.json'
    if receipt.is_file():
        parts.extend(('\nfirmware.bin.json', receipt.read_text(encoding='utf-8').rstrip()))
    path = evidence / 'paste-back.txt'
    path.write_text('\n'.join(parts) + '\n', encoding='utf-8')
    print(f'Paste back {path}', flush=True)


def run_guest(args, limits, evidence):
    from ot756.machine import OT756Machine
    from ot756.profile import load_runtime_profile
    from ot756.state import dispose
    from phoneemu.at_interfaces import ATInterfaceManager
    from phoneemu.savestates import load_state, save_state

    started = time.monotonic()
    machine = interfaces = client = relay = None
    attempts = []
    origin = completed_before = 0
    armed = None
    checkpoint_error = None
    cleanup_errors = []
    checkpoint = evidence / 'end.ppst'
    acquisition = args.output / 'acquisition'
    reason = 'wall cap'
    rc = None
    attached_observer = False
    try:
        machine = OT756Machine(args.firmware, load_runtime_profile(**PROTECTED_PROFILE),
                               nvram=evidence / 'protected.nv', output=evidence, fresh=True,
                               read_only=True, sim_inserted=False, audio_config={'enabled': False})
        if args.checkpoint is not None:
            restored = load_state(machine, args.checkpoint)
            dispose(machine)
            machine = restored
        origin, completed_before = machine.quanta, machine.flash.completed_operations
        if (not machine.flash.read_only or machine.flash.sectors or machine.flash.pending is not None or
                completed_before != 0):
            raise ValueError('Require pristine, read-only reference NOR without pending operations')
        uart = machine.board.uart.ports[0]
        if args.checkpoint is not None and (uart['rx_consumed'] or uart['rx'] or uart['wire']):
            raise ValueError('Checkpoint already contains received UART data. Supply a pre-negotiation checkpoint')
        begin = machine.flash._begin

        def observe(kind, address, value=None):
            attempts.append(dict(kind=kind, address=address, quantum=machine.quanta, **machine.context()))
            return begin(kind, address, value)

        machine.flash._begin = observe
        attached_observer = True
        interfaces = ATInterfaceManager(machine)
        host = f'127.0.0.1:{args.port}'
        interfaces.enable_socket('uart0', '127.0.0.1', args.port)
        print(f'Waiting for native diagnostic UART at {host}. NOR is read-only.', flush=True)
        next_notice = started + 60
        while machine.quanta - origin < limits['quanta']:
            if time.monotonic() - started >= limits['wall_seconds']:
                break
            if client is not None and client.poll() is not None:
                reason = 'client completed' if client.returncode == 0 else 'client stopped'
                break
            interfaces.poll()
            step = machine.run(1)
            interfaces.poll()
            if attempts or machine.flash.completed_operations != completed_before:
                reason = 'native NOR program or erase attempt'
                break
            if step != 'budget_exhausted':
                reason = str(step)
                break
            if armed is None and machine.board.uart.ports[0]['armed']:
                armed = machine.quanta
            if armed is not None and client is None and machine.quanta >= armed + 200:
                budget = limits['wall_seconds'] - (time.monotonic() - started)
                if budget <= 0:
                    break
                command = [sys.executable, '-u', str(Path(__file__).with_name('ot756_rom_acquire.py')),
                           '--reference', str(args.firmware), '--output', str(acquisition), '--tcp', host,
                           '--offset', str(limits['offset']), '--length', str(limits['length']),
                           '--timeout', '900', '--wall-seconds', str(budget)]
                if args.resume:
                    command.append('--resume')
                client = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                          encoding='utf-8', errors='replace',
                                          env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
                relay = Thread(target=relay_output, args=(client.stdout, evidence / 'client.log'), daemon=True)
                relay.start()
            if client is None and time.monotonic() >= next_notice:
                print(f'Waiting for UART | {machine.quanta - origin} quanta', flush=True)
                next_notice = time.monotonic() + 60
        else:
            reason = 'quantum cap'
    except KeyboardInterrupt:
        reason = 'interrupted'
    except Exception as error:
        reason = f'{type(error).__name__}: {error}'
    finally:
        try:
            if interfaces is not None:
                interfaces.close()
        except Exception as error:
            cleanup_errors.append(f'UART close: {type(error).__name__}: {error}')
        try:
            rc = stop_client(client, relay)
        except Exception as error:
            cleanup_errors.append(f'Client close: {type(error).__name__}: {error}')
        completed = 0
        if machine is not None:
            completed = machine.flash.completed_operations - completed_before
            if attached_observer:
                del machine.flash._begin
            # Finish the state archive after stopping guest execution.
            try:
                save_state(machine, checkpoint, protected_inputs=(args.checkpoint,))
            except Exception as error:
                checkpoint_error = f'{type(error).__name__}: {error}'
        summary = dict(mode=args.mode, firmware_sha256=IMAGE_SHA256, reason=reason, client_rc=rc,
                       elapsed_seconds=time.monotonic() - started, limits=limits,
                       run_quanta=0 if machine is None else machine.quanta - origin,
                       attempted_nor_writes=attempts, completed_nor_operations=completed,
                       checkpoint=str(checkpoint) if checkpoint.is_file() else None,
                       checkpoint_error=checkpoint_error, cleanup_errors=cleanup_errors)
        save_json(evidence / 'stop.json', summary)
        paste_back(evidence, acquisition, summary)
        if machine is not None:
            dispose(machine)
    succeeded = reason == 'client completed' and rc == 0 and not attempts and completed == 0
    return 0 if succeeded and checkpoint.is_file() and not cleanup_errors else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=MODES)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--validation-directory', type=Path)
    parser.add_argument('--checkpoint', type=Path)
    parser.add_argument('--port', type=int, default=19568)
    parser.add_argument('--wall-seconds', type=float)
    parser.add_argument('--quanta', type=int)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--plan', action='store_true')
    args = parser.parse_args(argv)
    limits = dict(MODES[args.mode])
    for key in ('wall_seconds', 'quanta'):
        if getattr(args, key) is not None:
            limits[key] = getattr(args, key)
    if not (0 < args.port < 65536 and math.isfinite(limits['wall_seconds']) and
            limits['wall_seconds'] > 0 and limits['quanta'] > 0):
        parser.error('Require a valid port and finite, positive wall and quantum caps')
    if args.resume and args.mode != 'full':
        parser.error('--resume applies to the full acquisition')
    try:
        validate_firmware(args.firmware)
        if args.plan:
            print(json.dumps(dict(mode=args.mode, firmware=str(args.firmware), output=str(args.output),
                                  firmware_sha256=IMAGE_SHA256, endpoint=f'127.0.0.1:{args.port}',
                                  limits=limits, read_only_nor=True, resume=args.resume,
                                  validation_directory=str(args.validation_directory)), indent=2))
            return 0
        if args.mode == 'full':
            if args.validation_directory is None:
                raise ValueError('Full acquisition requires --validation-directory')
            verify_validation(args.validation_directory, args.firmware)
        if args.resume:
            if not (args.output / 'acquisition' / 'resume.json').is_file():
                raise ValueError('No resume.json found in this acquisition directory')
        else:
            args.output.mkdir(parents=True)
        with campaign_lock(args.output):
            evidence = Path(mkdtemp(prefix='resume-', dir=args.output)) if args.resume else args.output
            return run_guest(args, limits, evidence)
    except (OSError, ValueError, RuntimeError, ImportError) as error:
        print(f'OT-756 run stopped: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
