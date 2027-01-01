"""Exercise native game input through SDL without waiting for key admission.

External firmware and a compatible native game/Home state are required. Each
trial restores independently; mouse and numpad contacts enter the real keypad.
The legacy comparator intentionally retains the old elapsed board policy.
No firmware, RAM, queue, idle epoch or instruction result is patched.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
import time

import validate_ot715_milestones as native
from ot715.window import OT715Window
from phoneemu.controls import numpad_digit
import pygame

ENGINE = 0x030DA064
# Raw03EEE632's literal03EEE88C selects the original Run Run Run player.
RUNNER_PLAYER = 0x030E48FC
PROBES = {0x03C0A8CA: 'press_requested', 0x03C0A8EC: 'press_rejected',
          0x03C0A940: 'press_published', 0x03C255D6: 'idle_iteration',
          0x03EE8A9E: 'game_translate', 0x03EE519A: 'killer_input',
          0x03EEE620: 'runner_input', 0x03EEC6FA: 'killer_return',
          0x03EEC704: 'runner_return', 0x03EEC706: 'game_render',
          0x03EEE652: 'runner_face_right', 0x03EEE698: 'runner_face_left'}
GAME_ACTIONS = {'6': 15, '4': 13, '2': 11, '8': 17, '5': 14}
DIRECTION_STORES = {'runner_face_right': 1, 'runner_face_left': 0}


def native_direction_effect(events):
    """Check committed direction stores; the native handler may ignore a key."""
    stores = [event for event in events if event['name'] in DIRECTION_STORES]
    return (all(event.get('player') == RUNNER_PLAYER
                and event.get('facing') == DIRECTION_STORES[event['name']]
                for event in stores) if stores else None)


def keypad_event(window, key, source, pressed):
    """Use the actual shared UI; numpad arrangement is resolved by its policy."""
    if source == 'mouse':
        rect = next(rect for rect, name, _ in window.buttons if name == key)
        return pygame.event.Event(pygame.MOUSEBUTTONDOWN if pressed else pygame.MOUSEBUTTONUP,
                                  button=1, pos=rect.center)
    host_digit = next(number for number in range(10)
                      if str(numpad_digit(number, window.numpad_arrangement)) == key)
    return pygame.event.Event(pygame.KEYDOWN if pressed else pygame.KEYUP,
        key=getattr(pygame, f'K_KP{host_digit}'),
        scancode=getattr(pygame, f'KSCAN_KP{host_digit}'), unicode='', repeat=False)


def create_trial(args, output, timing, work):
    origin = args.checkpoint or args.home_checkpoint
    template = native.OT715Machine(args.firmware,
        profile=replace(native.load_profile(), sim_inserted=True),
        elapsed_work_pacing=args.checkpoint_work == 'bounded',
        output_dir=output/'loader', nvram=output/'loader/seed.nv', fresh_nvram=True,
        audio_config={'enabled': True, 'playback': False})
    try:
        machine = native.load_state(template, origin)
    finally:
        native.dispose(template)
    machine.flash.path = output/'phone/phone.nv'
    machine.display.output_dir = output/'phone'
    machine.host_audio.wav_path = output/'phone/audio.wav'
    machine.host_audio.transcript_path = output/'phone/audio.jsonl'
    if machine.sound_diagnostics is not None:
        machine.sound_diagnostics.log_path = output/'phone/sound-errors.jsonl'
    runargs = argparse.Namespace(firmware=args.firmware, config=None,
        sound_diagnostics=None, quantum=None, nvram=machine.flash.path,
        trace='cpu,assertion', host_config=None,
        host_set=[f'timing_mode={timing}', 'allow_any_input=false'],
        max_quanta=args.max_quanta, timeout=args.timeout)
    run = native.Run(runargs, output/'phone', machine=machine)
    machine._input_trace = run.trace
    # Selection is explicit after archive compatibility has been checked. This
    # changes host timing policy only; the restored guest image is untouched.
    machine.elapsed_work_pacing = work == 'bounded'
    if args.clear_host_debt:
        machine._board_tick_debt = 0
        machine.host_clock = None
    return run


def enter_game(run, game):
    """Original Home/Games route; pacing here only shortens setup iteration."""
    machine = run.machine
    if not native.home_fields(machine):
        raise RuntimeError('Home checkpoint is not at the original Home view')
    run.contact('select', 'carousel')
    for index in range(5):
        run.contact('down', f'games-carousel-{index + 1}')
    run.contact('select', 'games-entry')
    run.until(lambda: native.games_splash_ready(run), 'games-splash-visible')
    run.contact('select', 'game-launcher')
    run.until(lambda: native.game_state(machine) == 0x3E, 'game-launcher-ready')
    # Original launcher C5B4 handles action5/4: Down switches its engine byte
    # 0→1 (Run Run Run), Up switches1→0 (Killer), returning6 to redraw the menu.
    # Both games subsequently use framework state64; that byte alone is not ID.
    engine = machine.read(ENGINE, 1)[0]
    wanted = {'killer': 0, 'runner': 1}.get(game, engine)
    if engine not in (0, 1):
        raise RuntimeError('Original launcher engine selection is unknown')
    if engine != wanted:
        run.contact('down' if wanted == 1 else 'up', 'choose-native-game')
        run.until(lambda: machine.read(ENGINE, 1)[0] == wanted
                  and native.game_state(machine) == 0x3E, 'chosen-native-game')
    run.contact('left', 'new-game')
    run.contact('select', 'game-introduction')
    run.until(lambda: native.game_state(machine) == 0x5E, 'game-introduction-ready')
    run.contact('select', 'game-start')
    run.until(lambda: native.game_state(machine) == 0x40, 'game-ready')
    # This queue-draining step is setup, not the tested input sequence. Native
    # contact admission is never used once the timed responsiveness trial begins.
    run.advance(100)


def trial(args, output, timing, work):
    run = create_trial(args, output, timing, work)
    machine = run.machine
    hooks, events, contacts, samples = [], [], [], []
    counts, pending = Counter(), {}
    window = None
    success = False
    extra = {}
    started = time.monotonic()

    def observe(uc, address, size, data):
        name = PROBES[address]
        counts[name] += 1
        cpu = machine.cpu
        if name == 'idle_iteration' or name == 'game_render':
            return
        event = dict(name=name, pc=address, time=machine.time, quanta=machine.quanta,
            r0=cpu.reg(0), r1=cpu.reg(1), sp=cpu.reg(13), lr=cpu.reg(14),
            tcb=machine.u32(0x25D4), admission=native.native_contact_admission(machine))
        if name in DIRECTION_STORES:
            event['player'] = cpu.reg(6)
            event['facing'] = machine.read(RUNNER_PLAYER + 8, 1)[0]
        if name.endswith('_input'):
            key = (cpu.reg(13), machine.u32(0x25D4), cpu.reg(14) & ~1)
            pending[key] = event
            event['facing'] = machine.read(RUNNER_PLAYER + 8, 1)[0]
        if name.endswith('_return'):
            key = (cpu.reg(13), machine.u32(0x25D4), address)
            call = pending.pop(key, None)
            if call is not None:
                event['entered_at'] = call['time']
                event['action'] = call['r0']
                event['facing'] = machine.read(RUNNER_PLAYER + 8, 1)[0]
        events.append(event)

    def sample(label):
        value = dict(label=label, time=machine.time, quanta=machine.quanta,
            host_seconds=time.monotonic()-started,
            admission=native.native_contact_admission(machine),
            state=native.game_state(machine), engine=machine.read(ENGINE, 1)[0],
            home=native.home_fields(machine), pc=machine.cpu.reg(15),
            tcb=machine.u32(0x25D4), counts=dict(counts), keypad=machine.keypad.snapshot(),
            irq=machine.irq.snapshot(), frame_events=machine.frame_timer.frame_events,
            display_changed=dict(machine.display.changed),
            board_tick_debt=machine._board_tick_debt,
            host_clock=machine.host_clock.snapshot() if machine.host_clock else None)
        samples.append(value)
        native.write_json(output/'samples.json', samples)
        return value

    def step(quanta):
        for _ in range(quanta):
            if (machine.quanta-run.initial_quanta >= args.max_quanta
                    or time.monotonic()-started > args.timeout):
                raise RuntimeError('Responsiveness budget exhausted')
            result = machine.run(1, ui=window)
            if result != 'budget_exhausted':
                raise RuntimeError(f'Original firmware stopped: {result}')

    try:
        if args.home_checkpoint:
            enter_game(run, args.game)
        engine = machine.read(ENGINE, 1)[0]
        if native.game_state(machine) != 0x40 or engine not in (0, 1):
            raise RuntimeError('Use a native running Killer Expo or Run Run Run checkpoint')
        if args.game != 'any' and engine != {'killer': 0, 'runner': 1}[args.game]:
            raise RuntimeError('Running checkpoint is for a different native game')
        expected_input = 'killer_input' if engine == 0 else 'runner_input'
        expected_return = 'killer_return' if engine == 0 else 'runner_return'
        # Reusable new archive records the selected timing identity and native
        # game state before any of the fixed-duration test contacts.
        checkpoint = output/'native-game-origin.ppst'
        native.save_state(machine, checkpoint)
        extra['native_game_checkpoint'] = str(checkpoint)
        for pc in PROBES:
            hooks.append(machine._code_hook(observe, pc))
        window = OT715Window(machine.display, machine.keypad, scale=1,
                             sim=machine.sim_card, host_settings=run.settings)
        pygame.event.clear()
        sample('initial')
        run.capture('initial-game')
        for index in range(args.contacts):
            key = ('6', '4', '2', '8', '5')[index % 5]
            source = 'mouse' if index < args.contacts // 2 else 'numpad'
            before = len(events)
            pygame.event.post(keypad_event(window, key, source, True))
            step(args.hold)
            sample(f'{source}-{index}-{key}-held')
            pygame.event.post(keypad_event(window, key, source, False))
            step(args.release)
            observed = events[before:]
            contact = dict(index=index, key=key, source=source, expected_action=GAME_ACTIONS[key],
                events=observed, released=not machine.keypad.held_keys and not machine.keypad.pending_events,
                published=any(e['name']=='press_published' and e['r0']==int(key) for e in observed),
                translated=any(e['name']=='game_translate' and e['r0']==int(key) for e in observed),
                handled=any(e['name']==expected_input and e['r0']==GAME_ACTIONS[key] for e in observed),
                returned=any(e['name']==expected_return and e.get('action')==GAME_ACTIONS[key] for e in observed))
            # Original E640/E684 compare the action with the live game keymap.
            # Only their selected branches write facing at E650/E696. Check
            # immediately after those stores rather than assuming every 4/6
            # action must take them or retain that facing until handler return.
            contact['native_direction_effect'] = native_direction_effect(observed) if engine == 1 else None
            contacts.append(contact)
            sample(f'{source}-{index}-{key}-released')
        # Original long-C goes through UI long-press handling and can leave Home
        # while the inactive game-state byte still retains64. Check the actual
        # native Home structures instead of interpreting that stale byte as game.
        pygame.event.post(keypad_event(window, 'back', 'mouse', True))
        step(args.c_hold)
        sample('C-held')
        pygame.event.post(keypad_event(window, 'back', 'mouse', False))
        step(args.c_release)
        sample('C-released')
        run.capture('after-C')
        window.present()
        pygame.image.save(pygame.display.get_surface(), output/'window.png')
        extra.update(engine_name='Killer Expo' if engine == 0 else 'Run Run Run',
            raw_contacts=contacts, native_game_events=events, samples=samples,
            native_counts=dict(counts), pending_handler_returns=list(pending.values()),
            direct_typing_disabled=not window.allow_any and not machine.text_input.enabled,
            original_long_C_reached_Home=native.home_fields(machine),
            protected_nor_unchanged=bytes(machine.flash.data[native.PROTECTED_OFFSET:])
                                      == machine.firmware.data[native.PROTECTED_OFFSET:])
        directions = {DIRECTION_STORES[event['name']] for event in events
                      if event['name'] in DIRECTION_STORES and native_direction_effect([event])}
        extra['native_directions_observed'] = sorted(directions)
        success = (all(row['released'] and row['published'] and row['translated']
                       and row['handled'] and row['returned']
                       and row['native_direction_effect'] is not False for row in contacts)
                   and (engine != 1 or directions == {0, 1})
                   and counts['press_rejected'] == 0 and not pending
                   and samples[-1]['admission']['epoch'] != samples[0]['admission']['epoch']
                   and extra['direct_typing_disabled'] and extra['original_long_C_reached_Home']
                   and extra['protected_nor_unchanged'])
        if not success:
            extra['error'] = 'Native contacts, handler returns, idle progress or long-C Home transition failed'
    except Exception as error:
        extra.update(error=f'{type(error).__name__}: {error}', raw_contacts=contacts,
                     native_game_events=events, samples=samples, native_counts=dict(counts))
    finally:
        if window is not None:
            window.close()
        for hook in hooks:
            machine.uc.hook_del(hook)
        run.close(success=success, extra=extra)
    return dict(timing_mode=timing, work_mode=work, success=success,
                output=str(output), error=extra.get('error'), counts=dict(counts),
                home=extra.get('original_long_C_reached_Home'),
                elapsed_host_seconds=time.monotonic()-started)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    origin = parser.add_mutually_exclusive_group(required=True)
    origin.add_argument('--checkpoint', type=Path, help='External native running game state')
    origin.add_argument('--home-checkpoint', type=Path, help='External native Home; navigate original Games path')
    parser.add_argument('--checkpoint-work', choices=('legacy', 'bounded'), default='legacy',
                        help='Archive timing identity; checked before changing trial policy')
    parser.add_argument('--work-mode', choices=('legacy', 'bounded'), default='bounded')
    parser.add_argument('--game', choices=('runner', 'killer', 'any'), default='runner')
    parser.add_argument('--compare-legacy', action='store_true')
    parser.add_argument('--timing-modes', nargs='+', choices=('deterministic', 'realtime'),
                        default=['deterministic', 'realtime'])
    parser.add_argument('--contacts', type=int, default=12)
    # At the default one-board-phase allowance, 64 slices are only 37 ms.
    # Virtual contacts remain held for at least 100 ms and need a release gap;
    # each trial must finish both before attributing the next contact's events.
    parser.add_argument('--hold', type=int, default=320)
    parser.add_argument('--release', type=int, default=320)
    parser.add_argument('--c-hold', type=int, default=6000)
    parser.add_argument('--c-release', type=int, default=1000)
    parser.add_argument('--clear-host-debt', action='store_true',
                        help='Isolated host-clock experiment only; never alters guest memory')
    parser.add_argument('--max-quanta', type=int, default=30000)
    parser.add_argument('--timeout', type=float, default=240)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    if any(getattr(args, name) <= 0 for name in
           ('contacts', 'hold', 'release', 'c_hold', 'c_release', 'max_quanta', 'timeout')):
        parser.error('Budgets and contact counts must be positive')
    args.output.mkdir(parents=True, exist_ok=False)
    before_hash = native.digest(args.firmware.read_bytes())
    before_sources = native.source_hashes()
    modes = [args.work_mode]
    if args.compare_legacy and 'legacy' not in modes:
        modes.append('legacy')
    rows = [trial(args, args.output/f'{timing}-{work}', timing, work)
            for timing in args.timing_modes for work in modes]
    after_hash = native.digest(args.firmware.read_bytes())
    selected = [row for row in rows if row['work_mode'] == args.work_mode]
    result = dict(success=all(row['success'] for row in selected) and before_hash == after_hash,
        trials=rows, firmware_sha256=before_hash, external_firmware_unchanged=before_hash == after_hash,
        checkpoint=str((args.checkpoint or args.home_checkpoint).resolve()),
        checkpoint_sha256=native.digest((args.checkpoint or args.home_checkpoint).read_bytes()),
        source_revision=subprocess.check_output(['git', 'rev-parse', 'HEAD'],
                                                cwd=native.ROOT, text=True).strip(),
        source_hashes_before=before_sources, source_hashes_after=native.source_hashes(),
        validator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        configuration=vars(args) | {'firmware': str(args.firmware), 'checkpoint': str(args.checkpoint),
                                   'home_checkpoint': str(args.home_checkpoint), 'output': str(args.output)},
        evidence='Fixed-duration SDL mouse/numpad contacts; original keypad publication, game handler/caller return, idle epoch and long-C Home view')
    native.write_json(args.output/'summary.json', result)
    print(json.dumps({'success': result['success'], 'trials': rows}, indent=2))
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
