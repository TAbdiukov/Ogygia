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
from phoneemu.device_definition import load_host_settings
from w5200.config import load_config
from w5200.display import PygameUI
from w5200.machine import Machine
from w5200.trace import Trace
from ui_validation_probe import NativeIdleProbe
from validate_language_ui import NativeMenuProbe


class NativeSmsEditorProbe:
    """Observe the original editor's render event and its later LCD flush."""
    HANDLER = 0x207219

    def __init__(self, machine):
        self.machine = machine
        self.serial = 0
        self.render = None
        address = machine.code_base + self.HANDLER - 1
        self.hook = machine.uc.hook_add(UC_HOOK_CODE, self._on_handler,
                                       begin=address, end=address)

    def _state(self):
        m = self.machine
        base = m.config['memory']['ram_base']
        end = base + m.config['memory']['ram_size']
        node = m.u32(0x08139958)
        if not base <= node <= end - 20:
            return None
        if m.u32(node) != m.code_base + self.HANDLER:
            return None
        return dict(handle=m.u32(node + 4), state=m.u32(node + 16))

    def _on_handler(self, uc, address, size, data=None):
        m = self.machine
        state = self._state()
        envelope = m.cpu.reg(0)
        if state is not None and m.read(m.u32(envelope), 2) == b'\x0b\x23':
            self.serial += 1
            self.render = dict(state, serial=self.serial,
                               frame_before=m.display.counts['main'])

    def ready_after(self, serial):
        m = self.machine
        state = self._state()
        if (state is None or self.render is None or self.render['serial'] <= serial
                or any(state[key] != self.render[key] for key in ('handle', 'state'))
                or m.display.counts['main'] <= self.render['frame_before']
                or m.read(0x08141962, 1) != b'\x00' or m.u32(0x08141A40) != 0):
            return None
        return dict(self.render, flushed_frame=m.display.counts['main'])

    def close(self):
        if self.hook is not None:
            self.machine.uc.hook_del(self.hook)
            self.hook = None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=50)
    parser.add_argument('--start-disabled', action='store_true',
                        help='Start with direct typing off, then enable it live in the SMS editor')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    config = load_config()
    config['sim']['inserted'] = True
    config['audio']['playback'] = False
    host_settings = load_host_settings('lg-w5200', overrides=[
        f'allow_any_input={str(not args.start_disabled).lower()}'])
    config['input']['allow_any'] = host_settings['allow_any_input']
    config['nvram'].update(path=str(args.output / 'phone.nv'), fresh=True)
    trace = Trace(args.output)
    machine = Machine(args.firmware, config, trace)
    ui = PygameUI(machine.display, config['input'], config, host_settings=host_settings)
    idle = NativeIdleProbe(machine)
    menu = NativeMenuProbe(machine)
    editor = NativeSmsEditorProbe(machine)
    received = []
    def dispatch(uc, address, size, data):
        envelope = machine.cpu.reg(0)
        descriptor, payload = machine.u32(envelope), machine.u32(envelope + 4)
        if machine.read(descriptor, 2) == b'\x09\x23':
            value = machine.read(payload, 3)
            received.append(dict(codepoint=int.from_bytes(value[:2], 'little'),
                                 action=value[2], tick=machine.virtual_ticks,
                                 frame_before=machine.display.counts['main']))
    hook = machine.uc.hook_add(UC_HOOK_CODE, dispatch,
        begin=machine.code_base+0x1428C0, end=machine.code_base+0x1428C0)
    started = time.monotonic()
    deadline = started + args.seconds
    idle_ready = editor_ready = None
    sequence = [('menu', ui.pg.KSCAN_F1), ('messages', ui.pg.KSCAN_KP7),
                ('write', ui.pg.KSCAN_KP7)]
    steps, pending, release = [], None, None
    error, reason, before = None, 'wall_budget', None
    sample = 'WwЖé!'
    posted = rest_posted = False
    disabled_probe = None
    disabled_result = None
    try:
        while time.monotonic() < deadline:
            machine.run(1, ui=ui, realtime=True)
            if release and machine.virtual_ticks >= release[1]:
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=release[0], key=ui.pg.K_z))
                release = None
            if idle_ready is None:
                idle_ready = idle.ready()
                if idle_ready is None:
                    continue
            if release:
                continue
            if pending is not None:
                if (machine.callbacks.completed_keys < pending['callbacks_before'] + 2
                        or machine.display.counts['main'] <= pending['frame_before']
                        or machine.display.frames['main'].digest == pending['digest_before']):
                    continue
                if pending['name'] in ('menu', 'messages'):
                    ready = menu.ready_after(pending['render_before'],
                                             8 if pending['name'] == 'menu' else 9)
                    if ready is None:
                        continue
                    pending['menu_after'] = ready
                else:
                    editor_ready = editor.ready_after(pending['editor_before'])
                    if editor_ready is None:
                        continue
                    pending['editor_after'] = editor_ready
                pending.update(callbacks_after=machine.callbacks.completed_keys,
                    digest_after=machine.display.frames['main'].digest,
                    observed_tick=machine.virtual_ticks)
                steps.append(pending)
                print('TEXT_STEP', json.dumps(pending), flush=True)
                pending = None
            if len(steps) < len(sequence):
                name, scan = sequence[len(steps)]
                pending = dict(name=name, tick=machine.virtual_ticks,
                    callbacks_before=machine.callbacks.completed_keys,
                    render_before=menu.serial, editor_before=editor.serial,
                    frame_before=machine.display.counts['main'],
                    digest_before=machine.display.frames['main'].digest)
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, scancode=scan, key=ui.pg.K_z, unicode='z'))
                release = (scan, machine.virtual_ticks + 10)
                continue
            if disabled_probe is None:
                # Exercise the same setting command emitted by the menu while
                # the original editor is active. Disabled SDL text must not
                # reach either the character producer or physical callback.
                disabled_probe = dict(tick=machine.virtual_ticks,
                    received_before=len(received),
                    counts_before={name: machine.text_input.counts[name]
                        for name in ('queued', 'completed', 'rejected', 'cancelled')},
                    callbacks_before=machine.callbacks.completed_keys)
                ui.set_option('input.allow_any', False)
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,
                    scancode=ui.pg.KSCAN_W, key=ui.pg.K_w, unicode='W'))
                ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text='W'))
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP,
                    scancode=ui.pg.KSCAN_W, key=ui.pg.K_w))
                continue
            if disabled_result is None:
                if machine.virtual_ticks < disabled_probe['tick'] + 5:
                    continue
                assert not ui.allow_any and not machine.config['input']['allow_any']
                assert len(received) == disabled_probe['received_before']
                counts_after = {name: machine.text_input.counts[name]
                                for name in disabled_probe['counts_before']}
                assert counts_after == disabled_probe['counts_before']
                assert machine.callbacks.completed_keys == disabled_probe['callbacks_before']
                assert not machine.text_input.pending and machine.text_input.active is None
                disabled_result = dict(disabled_probe, observed_tick=machine.virtual_ticks,
                    received_after=len(received), counts_after=counts_after,
                    callbacks_after=machine.callbacks.completed_keys)
                ui.set_option('input.allow_any', True)
                continue
            if not posted:
                assert ui.allow_any and machine.config['input']['allow_any']
                before = machine.display.frames['main'].digest
                machine.display.frames['main'].image.save(args.output/'before.png')
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,
                    scancode=ui.pg.KSCAN_W, key=ui.pg.K_w, unicode='W', mod=ui.pg.KMOD_SHIFT))
                ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text='W'))
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=ui.pg.KSCAN_W, key=ui.pg.K_w))
                posted = True
                continue
            completed = machine.text_input.counts['completed']
            if completed >= 1:
                if not rest_posted:
                    # Native producer completion can precede widget handling
                    # and drawing. Keep the existing wall budget as the bound.
                    first = next((row for row in received if row['codepoint'] == ord('W')), None)
                    if (first is None or machine.display.counts['main'] <= first['frame_before']
                            or machine.display.frames['main'].digest == before):
                        continue
                    machine.display.frames['main'].image.save(args.output/'W.png')
                    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,
                        scancode=ui.pg.KSCAN_W, key=ui.pg.K_w, unicode='w', mod=0))
                    ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text=sample[1:]))
                    ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=ui.pg.KSCAN_W, key=ui.pg.K_w))
                    rest_posted = True
                elif completed == len(sample):
                    delivered = [row for row in received if row['codepoint'] in set(map(ord, sample))]
                    semantic = [(row['codepoint'], row['action']) for row in delivered]
                    # The producer queues original events; its return does not
                    # imply the GUI has dispatched every queued character yet.
                    if len(semantic) < len(sample):
                        continue
                    assert semantic == [(ord(c), 1) for c in sample], semantic
                    if machine.display.counts['main'] <= delivered[-1]['frame_before']:
                        continue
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
        idle.close()
        menu.close()
        editor.close()
        machine.audio.close()
        machine.snapshot(reason)
        machine.flash.save()
        ui.close()
        trace.close()
        result = dict(reason=reason, error=error, text=sample, received=received,
            initial_allow_any=host_settings['allow_any_input'], disabled_probe=disabled_result,
            idle_ready=idle_ready, editor_ready=editor_ready, steps=steps, pending=pending,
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
