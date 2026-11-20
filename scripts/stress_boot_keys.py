"""Seeded overlapping SDL keyboard boot stress using external LG firmware.

The legacy diagnostic changes only queue_key to its pre-rollover implementation.
Both policies use the same boot and subsequent-input liveness checks. A legacy
ordering violation alone is not a reproduced freeze. Generated traces, NVRAM,
screens and reports belong in an ignored/external output directory.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import sys
import time
import types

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


NAVIGATION = ('ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'PageUp', 'PageDown')
MIXED = NAVIGATION + tuple(f'Numpad{i}' for i in range(10)) + (
    'Enter', 'NumpadEnter', 'NumpadMultiply', 'NumpadDecimal', 'F1', 'F11', 'F10')


def keyboard_schedule(seed, keyset='mixed', changes=64):
    """Balanced host contacts with an initial six-key chord and staggered churn."""
    rng = random.Random(seed)
    keys = NAVIGATION if keyset == 'navigation' else MIXED
    held = set()
    events = []
    serial = 0
    def add(ms, key, action):
        nonlocal serial
        events.append(dict(ms=ms, key=key, action=action, serial=serial))
        serial += 1
    for key in rng.sample(list(keys), 6):
        held.add(key)
        add(0, key, 1)
    ms = 0
    for _ in range(changes):
        ms += rng.randint(8, 45)
        if held and (len(held) >= 9 or rng.random() < .44):
            key = rng.choice(sorted(held))
            held.remove(key)
            add(ms, key, 0)
        else:
            available = sorted(set(keys) - held)
            if available:
                key = rng.choice(available)
                held.add(key)
                add(ms, key, 1)
    remaining = sorted(held)
    rng.shuffle(remaining)
    for key in remaining:
        ms += rng.randint(8, 45)
        add(ms, key, 0)
    return events


class StressTrace(Trace):
    def __init__(self, output):
        super().__init__(output, 'key,timer')
        self.keys = []
        self.logical_held = set()
        self.max_logical_held = 0

    def __call__(self, category, event, **fields):
        if event == 'gui_received_key':
            payload = bytes.fromhex(fields['message']['payload_prefix'])
            code, action = int.from_bytes(payload[:2], 'little'), payload[2]
            self.keys.append((code, action))
            if code < 30:
                if action:
                    self.logical_held.add(code)
                else:
                    self.logical_held.discard(code)
                self.max_logical_held = max(self.max_logical_held, len(self.logical_held))
        super().__call__(category, event, **fields)


def legacy_queue_key(self, code, action, physical=None):
    # Exact former logical-event admission; no altered timer/scheduler/guest RAM.
    if not isinstance(code, int) or not 0 <= code <= 0xffff:
        raise ValueError('Logical key code must fit u16')
    if action not in (0, 1):
        raise ValueError('Key action must be 0 (up) or 1 (down)')
    self.queue.append(dict(kind='key', code=code, action=action, physical=physical))


def has_key_resource(machine, code):
    # A nonzero word in poisoned RAM is not an installed key descriptor.
    if not machine.milestones.get('gui_loop'):
        return False
    pointer = machine.u32(0x08141a48 + 8 * code)
    base = machine.config['memory']['ram_base']
    end = base + machine.config['memory']['ram_size']
    image = machine.firmware
    in_image = image.base <= pointer <= image.base + len(image.data)-4
    return (base <= pointer <= end-4 or in_image) and machine.read(pointer, 2) == code.to_bytes(2, 'little')


def run_case(firmware, output, *, seed, phase='mapped', sim=True,
             keyset='mixed', policy='current', allow_any=False, seconds=60, changes=64,
             settle_seconds=30):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    config = load_config()
    config['sim']['inserted'] = sim
    config['input']['allow_any'] = allow_any
    config['display'].update(dump_frames=False, scale=1)
    config['audio'].update(playback=False, wav_dump=False)
    config['nvram'].update(path=str(output / 'w5200.nv'), fresh=True)
    trace = StressTrace(output)
    machine = Machine(firmware, config, trace)
    if policy == 'legacy':
        machine.callbacks.queue_key = types.MethodType(legacy_queue_key, machine.callbacks)
    host = load_host_settings('lg-w5200', overrides=[f'allow_any_input={str(allow_any).lower()}'])
    ui = PygameUI(machine.display, config['input'], config, host_settings=host)
    idle = NativeIdleProbe(machine)
    events = keyboard_schedule(seed, keyset, changes)
    scans = {binding.host_physical: scan for scan, binding in ui.keymap.by_scancode.items()}
    raw_held = []
    def processed(*args):
        raw_held.append(machine.read(0x08141962, 1)[0])
    address = machine.code_base + 0x1bfde4
    hook = machine.uc.hook_add(UC_HOOK_CODE, processed, begin=address, end=address)
    started = time.monotonic()
    anchor = None
    posted, timeline, probes, recovery = [], [], [], []
    index = 0
    stage = 'stress'
    quiet_since = None
    last_key_count = 0
    probe = None
    release = None
    next_sample = 0
    error = None
    reason = 'timeout'
    ready_evidence = None
    host_held = set()
    max_host_held = 0
    drained_at = None

    def post(key, action, label):
        nonlocal max_host_held
        scan = scans[key]
        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN if action else ui.pg.KEYUP,
            scancode=scan, key=ui.pg.K_z, unicode='z' if action else '', repeat=False))
        if action:
            host_held.add(key)
        else:
            host_held.discard(key)
        max_host_held = max(max_host_held, len(host_held))
        posted.append(dict(key=key, action=action, label=label,
            seconds=time.monotonic()-started, quanta=machine.quanta, tick=machine.virtual_ticks))

    def key_drained():
        callbacks = machine.callbacks
        return (not any(work['kind'] == 'key' for work in callbacks.queue)
                and (not callbacks.active or callbacks.active['kind'] != 'key')
                and len(trace.keys) == callbacks.completed_keys)

    def state():
        active = machine.callbacks.active
        native = machine.native.current()
        return dict(seconds=time.monotonic()-started, quanta=machine.quanta,
            ticks=machine.virtual_ticks, completed_ticks=machine.callbacks.ticks,
            completed_keys=machine.callbacks.completed_keys, received_keys=len(trace.keys),
            pending_keys=sum(work['kind'] == 'key' for work in machine.callbacks.queue),
            active={k: v for k, v in active.items() if k != 'saved_cpu'} if active else None,
            pc=machine.cpu.reg(15), task=native['logical_id'] if native else None,
            held=machine.read(0x08141962, 1)[0], gui=machine.u32(0x08131f20),
            frame=machine.display.counts['main'], home_active=machine.read(0x081320e4, 1)[0],
            sim_ready=machine.sim.firmware_ready, registered=machine.network.registered,
            services={name: getattr(machine, name).active for name in ('sim', 'network', 'at', 'audio_worker')},
            safe_point_probes=machine.safe_point_probes, stage=stage)

    try:
        while machine.quanta < 40000:
            # A burst can require hundreds of original callback/guest slices.
            # Give boot a complete quiet interval after those keys are consumed,
            # independently of the input-drain budget, with a finite total cap.
            elapsed = time.monotonic()-started
            deadline = max(seconds, drained_at + settle_seconds) if drained_at is not None else seconds
            if elapsed >= min(seconds + settle_seconds, deadline):
                break
            now = time.monotonic()
            if anchor is None:
                mapped = has_key_resource(machine, 21)
                trigger = (phase == 'cold' or phase == 'gui' and machine.milestones.get('gui_entry')
                           or phase == 'welcome' and machine.milestones.get('nonblank_frame')
                           or phase == 'mapped' and mapped)
                if trigger:
                    anchor = now
                    ready_evidence = dict(state(), home_render_before=idle.render)
            if anchor is not None:
                while index < len(events) and (now-anchor)*1000 >= events[index]['ms']:
                    event = events[index]
                    post(event['key'], event['action'], 'random')
                    # Exercise actual text commits, separately from mapped controls.
                    if allow_any and index % 11 == 0:
                        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN,
                            scancode=ui.pg.KSCAN_W, key=ui.pg.K_w, unicode='w'))
                        ui.pg.event.post(ui.pg.event.Event(ui.pg.TEXTINPUT, text='w'))
                        ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP,
                            scancode=ui.pg.KSCAN_W, key=ui.pg.K_w))
                    index += 1
            if release and now >= release['at']:
                post(release['key'], 0, release['label'])
                release = None
            machine.run(1, ui=ui, realtime=True)
            elapsed = time.monotonic()-started
            if elapsed >= next_sample:
                timeline.append(state())
                next_sample = elapsed + .5
            if index != len(events) or host_held or release or not key_drained():
                quiet_since = None
                continue
            if drained_at is None:
                drained_at = time.monotonic()-started
            if machine.callbacks.completed_keys != last_key_count:
                last_key_count = machine.callbacks.completed_keys
                quiet_since = time.monotonic()
            if quiet_since is None:
                quiet_since = time.monotonic()
            quiet = time.monotonic()-quiet_since
            if stage == 'stress':
                ready = idle.ready() if sim else (
                    dict(frame=machine.display.counts['main'])
                    if machine.milestones.get('nonblank_frame') and machine.u32(0x08131f20) == 0
                    and has_key_resource(machine, 6) else None)
                if ready and quiet >= .2 and machine.read(0x08141962, 1) == b'\x00':
                    ready_evidence['boot_ready'] = dict(state(), original_idle=ready)
                    stage = 'probe'
                elif quiet >= 2 and len(recovery) < 3 and (
                        not sim or machine.sim.firmware_ready and machine.network.registered):
                    # Random menu/digit input may intentionally leave Home. A
                    # short ordinary End key can close that UI; never reboot.
                    if not recovery or elapsed-recovery[-1]['seconds'] >= 3:
                        scans.setdefault('Escape', ui.pg.KSCAN_ESCAPE)
                        recovery.append(state())
                        post('Escape', 1, 'return_home')
                        release = dict(key='Escape', at=time.monotonic()+.04, label='return_home')
                continue
            if probe is None:
                if len(probes) == 2:
                    if machine.callbacks.ticks <= probes[0]['start']['completed_ticks']:
                        continue
                    if policy == 'current':
                        assert trace.max_logical_held <= 1, 'Concurrent logical GUI holds under corrected policy'
                        assert max(raw_held, default=0) <= 1, 'Concurrent native held-key entries under corrected policy'
                        assert not machine.callbacks.matrix_sources
                        assert machine.callbacks.matrix_selected is None
                    assert not ui.keymap.pressed
                    assert not machine.text_input.pending and machine.text_input.active is None
                    reason = 'responsive_after_random_boot'
                    break
                name = ('Numpad7', 'Numpad8')[len(probes)]
                code = ui.keymap.by_scancode[scans[name]].firmware_code
                probe = dict(key=name, code=code, start=state(), received_before=len(trace.keys),
                    held_before=len(raw_held), digest_before=machine.display.frames['main'].digest)
                post(name, 1, 'liveness')
                release = dict(key=name, at=time.monotonic()+.04, label='liveness')
            else:
                received = trace.keys[probe['received_before']:]
                if (received == [(probe['code'], 1), (probe['code'], 0)]
                        and machine.display.frames['main'].digest != probe['digest_before']
                        and machine.read(0x08141962, 1) == b'\x00'
                        and 1 in raw_held[probe['held_before']:] and quiet >= .1):
                    probe['finish'] = state()
                    probe['digest_after'] = machine.display.frames['main'].digest
                    probes.append(probe)
                    probe = None
    except Exception as exc:
        error, reason = str(exc), 'diagnostic'
    finally:
        if reason == 'timeout' and anchor is None:
            reason = 'trigger_not_reached'
        timeline.append(state())
        frame = machine.display.frames.get('main')
        if frame:
            frame.image.save(output/'final.png')
        if reason != 'responsive_after_random_boot':
            machine.snapshot(reason)
        machine.flash.save()
        machine.audio.close()
        idle.close()
        machine.uc.hook_del(hook)
        ui.close()
        trace.close()
    result = dict(seed=seed, phase=phase, sim=sim, keyset=keyset, policy=policy,
        allow_any=allow_any, reason=reason, error=error, passed=reason == 'responsive_after_random_boot',
        firmware_sha256=machine.firmware.sha256, seconds=time.monotonic()-started,
        drained_seconds=drained_at, settle_seconds=settle_seconds,
        quanta=machine.quanta, scheduled=events, posted=posted, max_host_held=max_host_held,
        max_logical_held=trace.max_logical_held, max_native_held=max(raw_held, default=0),
        raw_held=raw_held, received=trace.keys, ready=ready_evidence, recovery=recovery,
        probes=probes, pending_probe=probe, timeline=timeline,
        callbacks=machine.callbacks.snapshot(), text_input=machine.text_input.snapshot())
    (output/'validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--seeds', type=int, nargs='+', default=list(range(10)))
    parser.add_argument('--phase', choices=('cold', 'gui', 'welcome', 'mapped'), default='mapped')
    parser.add_argument('--no-sim', action='store_true')
    parser.add_argument('--allow-any', action='store_true',
                        help='Opt-in direct-typing hack stress, including SDL text commits during boot')
    parser.add_argument('--keyset', choices=('navigation', 'mixed'), default='mixed')
    parser.add_argument('--policy', choices=('current', 'legacy'), default='current')
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--settle-seconds', type=float, default=30,
                        help='Additional quiet boot/liveness interval after the random keys drain')
    parser.add_argument('--changes', type=int, default=64)
    args = parser.parse_args()
    if not args.firmware.is_file():
        parser.error('External firmware does not exist')
    if args.seconds <= 0 or args.settle_seconds <= 0 or args.changes < 0:
        parser.error('Seconds must be positive and changes nonnegative')
    args.output.mkdir(parents=True, exist_ok=True)
    reports = []
    for seed in args.seeds:
        result = run_case(args.firmware, args.output/f'seed-{seed}', seed=seed,
            phase=args.phase, sim=not args.no_sim, keyset=args.keyset, policy=args.policy,
            allow_any=args.allow_any, seconds=args.seconds, changes=args.changes,
            settle_seconds=args.settle_seconds)
        reports.append({k: result[k] for k in ('seed', 'passed', 'reason', 'error', 'seconds',
            'quanta', 'max_host_held', 'max_logical_held', 'max_native_held')})
        print('BOOT_STRESS', json.dumps(reports[-1]), flush=True)
    summary = dict(policy=args.policy, phase=args.phase, sim=not args.no_sim,
        keyset=args.keyset, allow_any=args.allow_any, cases=reports,
        counts=dict(Counter(row['reason'] for row in reports)),
        passed=all(row['passed'] for row in reports))
    (args.output/'validation.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return 0 if summary['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
