"""Validate opt-in SDL text in the original SMS editor using external firmware."""
import argparse
import json
import os
from pathlib import Path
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=50)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    config = load_config()
    config['sim']['inserted'] = True
    config['audio']['playback'] = False
    config['input']['allow_any'] = True
    config['nvram'].update(path=str(args.output / 'phone.nv'), fresh=True)
    trace = Trace(args.output)
    machine = Machine(args.firmware, config, trace)
    ui = PygameUI(machine.display, config['input'], config)
    received = []
    def dispatch(uc, address, size, data):
        envelope = machine.cpu.reg(0)
        descriptor, payload = machine.u32(envelope), machine.u32(envelope + 4)
        if machine.read(descriptor, 2) == b'\x09\x23':
            value = machine.read(payload, 3)
            received.append(dict(codepoint=int.from_bytes(value[:2], 'little'),
                                 action=value[2], tick=machine.virtual_ticks))
    hook = machine.uc.hook_add(UC_HOOK_CODE, dispatch,
        begin=machine.code_base+0x1428C0, end=machine.code_base+0x1428C0)
    started = time.monotonic()
    deadline = started + args.seconds
    ready = None
    sequence = [('menu', ui.pg.KSCAN_F1), ('messages', ui.pg.KSCAN_KP7),
                ('write', ui.pg.KSCAN_KP7)]
    phase, next_tick, release = 0, 0, None
    error, reason, before = None, 'wall_budget', None
    first_done = None
    sample = 'WwЖé!'
    posted = False
    try:
        while time.monotonic() < deadline:
            machine.run(1, ui=ui, realtime=True)
            if release and machine.virtual_ticks >= release[1]:
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=release[0], key=ui.pg.K_z))
                release = None
            if not phase:
                if not (machine.sim.firmware_ready and machine.u32(0x08131F20) == 0
                        and machine.milestones.get('nonblank_frame')):
                    continue
                if ready is None: ready = machine.virtual_ticks
                if machine.virtual_ticks - ready < 250: continue
                phase = 1
            if release or machine.virtual_ticks < next_tick: continue
            if phase <= len(sequence):
                name, scan = sequence[phase - 1]
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, scancode=scan, key=ui.pg.K_z, unicode='z'))
                release = (scan, machine.virtual_ticks + 10)
                next_tick = machine.virtual_ticks + 150
                phase += 1
                print('TEXT_STEP', name, machine.virtual_ticks, flush=True)
                continue
            if not posted:
                before = machine.display.frames['main'].digest
                machine.display.frames['main'].image.save(args.output/'before.png')
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,
                    scancode=ui.pg.KSCAN_W, key=ui.pg.K_w, unicode='W', mod=ui.pg.KMOD_SHIFT))
                ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text='W'))
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=ui.pg.KSCAN_W, key=ui.pg.K_w))
                posted = True
                continue
            completed = machine.text_input.counts['completed']
            if completed >= 1 and first_done is None:
                first_done = machine.virtual_ticks + 150
            if first_done is not None and machine.virtual_ticks >= first_done:
                if phase == len(sequence) + 1:
                    assert machine.display.frames['main'].digest != before, 'W did not change original LCD'
                    machine.display.frames['main'].image.save(args.output/'W.png')
                    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,
                        scancode=ui.pg.KSCAN_W, key=ui.pg.K_w, unicode='w', mod=0))
                    ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text=sample[1:]))
                    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=ui.pg.KSCAN_W, key=ui.pg.K_w))
                    phase += 1
                    next_tick = machine.virtual_ticks + 250
                elif completed == len(sample):
                    semantic = [(row['codepoint'], row['action']) for row in received
                                if row['codepoint'] in set(map(ord, sample))]
                    assert semantic == [(ord(c), 1) for c in sample], semantic
                    assert not machine.text_input.pending and machine.text_input.active is None
                    assert machine.callbacks.completed_keys == 6, 'Text was incorrectly converted to physical keys'
                    reason = 'original_editor_text_completed'
                    break
    except Exception as exc:
        error, reason = str(exc), 'diagnostic'
    finally:
        if 'main' in machine.display.frames:
            machine.display.frames['main'].image.save(args.output/'final.png')
            ui.pg.image.save(ui.screen, str(args.output/'window.png'))
        machine.uc.hook_del(hook)
        machine.audio.close()
        machine.snapshot(reason)
        machine.flash.save()
        ui.close()
        trace.close()
        result = dict(reason=reason, error=error, text=sample, received=received,
            text_input=machine.text_input.snapshot(), callbacks=machine.callbacks.snapshot(),
            quanta=machine.quanta, ticks=machine.virtual_ticks,
            elapsed_seconds=time.monotonic()-started, milestones=machine.milestones,
            input='simulated SDL KEYDOWN/TEXTINPUT/KEYUP through actual PygameUI',
            original_frame_changed=bool(before is not None and 'main' in machine.display.frames
                and machine.display.frames['main'].digest != before))
        (args.output/'validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print('TEXT_RESULT', json.dumps({k: result[k] for k in
            ('reason', 'error', 'quanta', 'ticks', 'elapsed_seconds')}), flush=True)
    return 0 if reason == 'original_editor_text_completed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
