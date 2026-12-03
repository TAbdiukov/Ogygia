"""Original Menu/Fun/My Folder/Ring-tone regression through normal SDL keys.

External firmware and optional saved NVRAM are development inputs. The saved
NVRAM is copied into the output directory; the caller's file remains unchanged.
The original empty-list banner temporarily removes every key descriptor. Wait
for the firmware to restore both My Folder and input before Back and reopen.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from unicorn import UC_HOOK_CODE
from w5200.config import load_config
from w5200.display import PygameUI
from w5200.machine import Machine
from w5200.trace import Trace
from ui_validation_probe import NativeIdleProbe
from validate_language_ui import NativeMenuProbe


MENU_COUNTS = {
    'menu': 8, 'fun_7': 7, 'my_folder_1': 5,
    'back_to_fun': 7, 'my_folder_reopen': 5, 'back_to_fun_again': 7,
}


class RingtoneTrace(Trace):
    def __init__(self, directory):
        self.tolerated = []
        super().__init__(directory)

    def __call__(self, category, event, **fields):
        super().__call__(category, event, **fields)
        if category == 'cpu' and event == 'null_ringtone_store_tolerated':
            self.tolerated.append(dict(sequence=self.seq, **fields))


class CleanupObserver:
    """Read-only proof that the original helper still sends its audio stop."""
    def __init__(self, machine, trace):
        self.machine, self.trace = machine, trace
        self.sent, self.received = [], []
        self.original_receive = machine.native_message_received
        machine.native_message_received = self.receive
        target = machine.code_base + 0x296D8
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self.send, begin=target, end=target)

    def send(self, uc, address, size, data):
        m = self.machine
        if m.cpu.reg(0) != 8 or m.cpu.reg(14) != m.code_base + 0x1D418B:
            return
        descriptor = m.u32(m.cpu.reg(1))
        message = m.native.message_info(descriptor - 10)
        assert message['source'] == 64 and message['event'] == 0x1A67
        assert message['payload_length'] == 4 and message['payload_prefix'].startswith('40')
        row = dict(tick=m.virtual_ticks, sequence=self.trace.seq,
                   tolerated_count=len(self.trace.tolerated), message=message)
        self.sent.append(row)

    def receive(self, task, message):
        if task == 8 and message and message['source'] == 64 and message['event'] == 0x1A67:
            self.received.append(dict(tick=self.machine.virtual_ticks,
                                     sequence=self.trace.seq, message=message))
        self.original_receive(task, message)

    def completed(self):
        return [sent for sent in self.sent if any(
            received['message']['pointer'] == sent['message']['pointer']
            and received['sequence'] > sent['sequence'] for received in self.received)]

    def close(self):
        self.machine.uc.hook_del(self.hook)
        self.machine.native_message_received = self.original_receive

    def snapshot(self):
        return dict(sent=self.sent, received=self.received, completed=len(self.completed()))


def ringtone_steps():
    return [dict(name=name, key=key, code=code) for name, key, code in [
        ('menu', 'F1', 23), ('fun_7', 'KP1', 8), ('my_folder_1', 'KP7', 6),
        ('ringtone_4', 'KP4', 7), ('back_to_fun', 'F11', 21),
        ('my_folder_reopen', 'KP7', 6), ('ringtone_reopen', 'KP4', 7),
        ('back_to_fun_again', 'F11', 21)]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--nvram', type=Path)
    parser.add_argument('--seconds', type=float, default=55)
    parser.add_argument('--strict', action='store_true',
                        help='Disable the compatibility policy and verify the original scoped diagnostic')
    args = parser.parse_args()
    config = load_config()
    config['sim']['inserted'] = True
    config['audio']['playback'] = False
    config['input']['numpad_arrangement'] = 'phone'
    if args.strict: config['mmio']['null_ringtone_store'] = False
    args.output.mkdir(parents=True, exist_ok=True)
    state = args.output / 'w5200.nv'
    if args.nvram:
        if args.nvram.resolve() == state.resolve():
            parser.error('--nvram must be a separate input file; choose another output directory')
        shutil.copy2(args.nvram, state)
    config['nvram'].update(path=str(state), fresh=not bool(args.nvram))
    trace = RingtoneTrace(args.output)
    machine = Machine(args.firmware, config, trace)
    observer = CleanupObserver(machine, trace)
    idle_probe = NativeIdleProbe(machine)
    menu_probe = NativeMenuProbe(machine)
    ui = PygameUI(machine.display, config['input'], config)
    sequence = ringtone_steps()
    started = time.monotonic()
    idle = pending = release = None
    descriptor_wait_start = None
    steps = []
    error, reason = None, 'wall_budget'

    def capture(name):
        frame = machine.display.frames['main']
        frame.image.save(args.output / (name + '.png'))
        (args.output / (name + '.raw')).write_bytes(frame.raw)
        return frame.digest

    try:
        while time.monotonic() - started < args.seconds:
            machine.run(1, ui=ui, realtime=True)
            if release and machine.virtual_ticks >= release[1]:
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP,
                    scancode=release[0], key=ui.pg.K_z, unicode=''))
                release = None
            if idle is None:
                idle = idle_probe.ready()
                if idle is None:
                    continue
            if release: continue
            if pending is not None:
                # Preserve the human-paced one-second pause at any clock rate.
                # Key callbacks can finish before menu dispatch/drawing settles.
                if (time.monotonic() - started < pending['host_seconds'] + 1.0
                        or machine.callbacks.completed_keys < pending['callbacks_before'] + 2):
                    continue
                if pending['name'] in MENU_COUNTS:
                    menu = menu_probe.ready_after(pending['render_before'], MENU_COUNTS[pending['name']])
                    if menu is None:
                        continue
                    pending['menu_after'] = menu
                if (pending.get('expected_digest') and machine.display.frames['main'].digest
                        != pending['expected_digest']):
                    continue
                # A completed key callback does not mean the firmware has
                # finished dispatching and drawing its destination screen.
                # Keep waiting within the existing wall budget for that frame.
                if machine.display.frames['main'].digest == pending['digest_before']:
                    continue
                if pending['name'].startswith('ringtone'):
                    # The firmware can draw an hourglass and finish the key
                    # callbacks before the file reply and native audio stop.
                    tolerated = len(trace.tolerated)
                    if (tolerated <= pending['tolerated_before']
                            or not any(sent['tolerated_count'] == tolerated
                                       for sent in observer.completed())):
                        continue
                pending.update(digest_after=capture(f'{len(steps)+1:02d}-'+pending['name']),
                    callbacks_after=machine.callbacks.completed_keys,
                    tolerated_after=len(trace.tolerated), cleanup_completed=observer.snapshot()['completed'])
                pending['changed'] = pending['digest_after'] != pending['digest_before']
                assert pending['callbacks_after'] == pending['callbacks_before'] + 2, pending
                assert pending['changed'], ('Original LCD did not change after input', pending)
                steps.append(pending)
                print('RINGTONE_STEP', json.dumps(pending), flush=True)
                pending = None
            if len(steps) == len(sequence):
                assert machine.callbacks.completed_keys == 2 * len(sequence)
                assert len(trace.tolerated) >= 2
                assert all(any(sent['tolerated_count'] == index for sent in observer.completed())
                           for index in range(1, len(trace.tolerated)+1))
                assert machine.display.frames['main'].digest == steps[1]['digest_after'], 'Back did not restore original Fun menu'
                reason = 'ringtone_sequence_completed'
                break
            item = sequence[len(steps)]
            # The Empty banner expires on the firmware's own timer. A key row
            # can reappear before its graph finishes; require the original
            # My Folder frame too before using Back to leave that menu.
            if (item['name'].startswith('back_to_fun') and
                    machine.display.frames['main'].digest != steps[2]['digest_after']):
                if descriptor_wait_start is None:
                    descriptor_wait_start = machine.virtual_ticks
                continue
            descriptor = machine.u32(0x08141A48 + 8 * item['code'])
            if not descriptor or machine.read(descriptor, 2) != item['code'].to_bytes(2, 'little'):
                if descriptor_wait_start is None:
                    descriptor_wait_start = machine.virtual_ticks
                continue
            if not steps: capture('00-idle')
            pending = dict(item, tick=machine.virtual_ticks,
                host_seconds=time.monotonic()-started,
                render_before=menu_probe.serial,
                digest_before=machine.display.frames['main'].digest,
                callbacks_before=machine.callbacks.completed_keys,
                descriptor_wait_ticks=(machine.virtual_ticks-descriptor_wait_start
                                       if descriptor_wait_start is not None else 0),
                tolerated_before=len(trace.tolerated))
            if item['name'].startswith('back_to_fun'):
                pending['expected_digest'] = steps[1]['digest_after']
            elif item['name'] == 'my_folder_reopen':
                pending['expected_digest'] = steps[2]['digest_after']
            elif item['name'] == 'ringtone_reopen':
                pending['expected_digest'] = steps[3]['digest_after']
            descriptor_wait_start = None
            scan = getattr(ui.pg, 'KSCAN_' + item['key'])
            ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,
                scancode=scan, key=ui.pg.K_z, unicode='z'))
            release = (scan, machine.virtual_ticks+10)
    except Exception as exc:
        error, reason = str(exc), 'diagnostic'
        if (args.strict and machine.cpu.reg(15) == machine.code_base + 0x1D4170
                and '0x0000040c' in error.lower() and not trace.tolerated
                and pending and pending['name'] == 'ringtone_4'):
            reason = 'strict_ringtone_diagnostic_confirmed'
    finally:
        if 'main' in machine.display.frames: capture('final')
        observer.close()
        idle_probe.close()
        menu_probe.close()
        machine.audio.close()
        machine.flash.save()
        machine.snapshot(reason)
        ui.close()
        trace.close()
        result = dict(reason=reason, error=error, strict=args.strict, idle=idle, steps=steps, pending=pending,
            expected_steps=len(sequence), quanta=machine.quanta, ticks=machine.virtual_ticks,
            tolerated_count=len(trace.tolerated), tolerated=trace.tolerated,
            cleanup=observer.snapshot(), cpu=machine.cpu.snapshot(), milestones=machine.milestones,
            callbacks=machine.callbacks.snapshot(), sim=machine.sim.snapshot(), audio=machine.audio.snapshot(),
            wall_seconds=time.monotonic()-started,
            input='simulated SDL keys; original matrix descriptor checked before each press')
        (args.output/'validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print('RINGTONE_RESULT', json.dumps({key: result[key] for key in
              ('reason', 'error', 'quanta', 'ticks', 'tolerated_count', 'wall_seconds')}), flush=True)
    wanted = 'strict_ringtone_diagnostic_confirmed' if args.strict else 'ringtone_sequence_completed'
    return 0 if reason == wanted else 1


if __name__ == '__main__':
    raise SystemExit(main())
