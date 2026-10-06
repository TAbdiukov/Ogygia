"""Read-only native Games sound tracing with an external OT-715 image.

Default execution starts at reset and uses only physical keypad contacts. The
existing sound policy is recorded, never replaced by this probe. Firmware,
checkpoint memory and raw diagnostic captures must stay in ignored artifacts.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
from copy import deepcopy
import os
from pathlib import Path
import subprocess

from validate_ot715_milestones import (
    Run, IMAGE_SHA256, digest, game_state, games_splash_ready, source_hashes, write_json,
    guest_identity,
)
from trace_ot715_ringtone_preview import PreviewProbe, ram_bytes, sound_state, route_capture
from phoneemu.savestates import load_state, save_state
from ot715.machine import OT715Machine
from ot715.profile import load_profile
from ot715.state import dispose


PROBES = {
    0x03EEDDF8: 'game_sound_load', 0x03EE8708: 'game_sound_resolve',
    0x03C17A72: 'file_name_resolve', 0x03EE875C: 'game_sound_request',
    0x03EF034C: 'game_event_publish',
    0x03EF0D34: 'game_sound_response', 0x03EF0CE2: 'game_response_classify',
    0x03EF0D04: 'game_response_type0', 0x03EF0D10: 'game_sound_close_gate',
    0x03EF0CA4: 'game_response_type4', 0x03EF0CC0: 'game_sound_rearm',
    0x03EE519A: 'killer_input', 0x03EE5110: 'killer_projectile',
    0x03EEE620: 'runner_input', 0x03EEC5B4: 'launcher_input',
    0x03EEE576: 'runner_state_transition', 0x03EEE5DE: 'runner_shoot_sound',
    0x03EEE60E: 'runner_effort_sound', 0x03EEE9F2: 'runner_jump_attempt',
    0x03EEEC12: 'runner_death_sound', 0x03EEEC3C: 'runner_turn_sound',
    0x03EEE9A4: 'runner_explosion_sound', 0x03EEF276: 'runner_bonus_sound',
    0x03EEF2D2: 'runner_checkpoint_sound', 0x03EEF320: 'runner_pawn_sound',
    0x03EE500E: 'killer_init',
    0x03D1920A: 'sound_request_dispatch', 0x03D199DC: 'stream_descriptor_builder',
    0x03D19516: 'tone_descriptor_builder', 0x03C0592E: 'stream_api',
    0x03C05934: 'stream_policy_boundary', 0x03C05952: 'stream_native_error',
    0x03C0580E: 'tone_api', 0x03C05896: 'tone_array_api',
    0x03C03F70: 'resource_parser', 0x03C03F9C: 'file_open_result',
    0x03C03FAC: 'file_header_read_result', 0x03C040F4: 'file_section_read_result',
    0x03C041A4: 'resource_parser_result', 0x03C041E6: 'sound_consumer',
    0x03CD8D0C: 'dsp_stream_setup', 0x03CD8B10: 'dsp_action7',
    0x03CD8D60: 'dsp_stream_setup_packed',
    0x03CD89BC: 'dsp_stream_control', 0x03CD8AD6: 'vox_frame_copy',
    0x03CD8AEA: 'vox_frame_published', 0x03CD9048: 'vox_native_eof',
    0x03CD8E26: 'dsp_stream_release',
    0x03CD8BA2: 'dsp_b5', 0x03CD8C28: 'dsp_b7',
    0x03C043B2: 'sound_completion',
}


def game_sound_state(machine):
    """Native loader slots and eligibility bytes; no assumed initialization."""
    return dict(engine=machine.read(0x030DA064, 1)[0], state=game_state(machine),
                enabled=machine.read(0x030DA10B, 1)[0],
                availability_byte=machine.read(0x030DA110, 1)[0],
                runner_player_hex=machine.read(0x030E48FC, 32).hex(),
                slots=[machine.u32(0x030DA2A0 + 4 * i) for i in range(18)])


def native_stream_state(machine):
    """Bounded RAM observations of the original producer and its ring."""
    control = machine.u32(0x03098718)
    ring = machine.u32(control + 12) if 0x03000000 <= control <= 0x031FFFF0 else None
    return dict(driver_hex=machine.read(0x0309870C, 48).hex(),
                sound_hex=machine.read(0x0307EB84, 108).hex(),
                action_hex=machine.read(0x03093DA4, 16).hex(),
                action_frame=machine.u32(0x03093E50),
                control=control, ring=ring,
                ring_hex=(machine.read(ring, 12).hex()
                          if ring is not None and 0x03000000 <= ring <= 0x031FFFF4 else None),
                outgoing_hex=machine.read(0x0309797E, 32).hex())


class GameAudioProbe(PreviewProbe):
    """Exact-image observers only; code hooks never alter CPU/device state."""
    def __init__(self, machine, enabled=True):
        super().__init__(machine, enabled=False)
        self.phase = 'boot'
        self.enabled = enabled
        for pc, name in (PROBES.items() if enabled else ()):
            expected = machine.firmware.data[pc-0x03A00000:pc-0x03A00000+8]
            def observe(uc, address, size, data, name=name, expected=expected):
                if machine.read(address, 8) != expected or not machine.cpu.cpsr & 0x20:
                    raise RuntimeError('Games probe lost original Thumb instructions')
                self.counts[name] += 1
                if len(self.events) >= 20000:
                    raise RuntimeError('Games probe evidence budget exhausted')
                cpu = machine.cpu
                event = dict(name=name, phase=self.phase, observer_address=address,
                             **machine.context(),
                             quanta=machine.quanta, registers=[cpu.reg(i) for i in range(16)],
                             task=machine.u32(0x25D4), game=game_sound_state(machine),
                             sound=sound_state(machine), native_stream=native_stream_state(machine),
                             host_audio=machine.host_audio.snapshot())
                if name in ('game_sound_resolve', 'file_name_resolve'):
                    pointer = cpu.reg(0)
                    if 0x03A00000 <= pointer < 0x03FFFF00:
                        event['name_bytes_hex'] = machine.read(pointer, 96).hex()
                if name in ('game_event_publish', 'sound_request_dispatch', 'game_sound_response',
                            'game_response_classify', 'game_response_type0', 'game_response_type4'):
                    event['argument_hex'] = ram_bytes(machine, cpu.reg(0), 192)
                    event['stack_hex'] = ram_bytes(machine, cpu.reg(13), 96)
                if name in ('stream_api', 'stream_policy_boundary'):
                    pointer = cpu.reg(0) if name == 'stream_api' else cpu.reg(4)
                    event['descriptor_hex'] = ram_bytes(machine, pointer, 12)
                event['dsp'] = deepcopy(machine.dsp_mailbox.snapshot())
                self.events.append(event)
            self.hooks.append(machine._code_hook(observe, pc))
        if enabled:
            self.hooks.append(machine._code_hook(self.file_read, 0x03C1510A))


def wait_ticks(run, ticks):
    stop = run.machine.time + ticks
    while run.machine.time < stop:
        run.advance()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--game', choices=('killer', 'runner'), default='killer')
    parser.add_argument('--checkpoint', type=Path)
    parser.add_argument('--checkpoint-stage', choices=('carousel', 'launcher', 'gameplay'),
                        default='gameplay')
    parser.add_argument('--config', type=Path)
    parser.add_argument('--host-config', type=Path)
    parser.add_argument('--host-set', action='append', default=['timing_mode=deterministic'])
    parser.add_argument('--sound-diagnostics', action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument('--probe', action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument('--audio-mode', choices=('capture', 'muted', 'failed-device'),
                        default='capture', help='Host presentation only; guest routing is unchanged')
    parser.add_argument('--quantum', type=int)
    parser.add_argument('--max-quanta', type=int, default=150000)
    parser.add_argument('--timeout', type=float, default=600)
    parser.add_argument('--dwell-ticks', type=int, default=2000)
    parser.add_argument('--keys', default='6,5,2,5',
                        help='Comma-separated physical game digits, each followed by 250 native ticks')
    parser.add_argument('--trace', default='audio,dsp,assertion')
    args = parser.parse_args(argv)
    if digest(args.firmware.read_bytes()) != IMAGE_SHA256:
        parser.error('This observer requires the documented external firmware SHA256')
    if min(args.max_quanta, args.timeout, args.dwell_ticks) <= 0:
        parser.error('Budgets must be positive')
    keys = args.keys.split(',')
    if not keys or any(key not in tuple('0123456789') for key in keys):
        parser.error('Game keys must be comma-separated single phone digits')
    args.nvram = args.output / 'phone.nv'
    clone = None
    if args.checkpoint:
        profile = replace(load_profile(args.config), sim_inserted=True)
        if args.sound_diagnostics is not None:
            profile = replace(profile, sound_diagnostics=args.sound_diagnostics)
        template = OT715Machine(args.firmware, profile=profile,
            output_dir=args.output.parent / (args.output.name+'-loader'), fresh_nvram=True,
            audio_config={'enabled': True, 'playback': False})
        try:
            clone = load_state(template, args.checkpoint)
        finally:
            dispose(template)
        clone.flash.path, clone.display.output_dir = args.nvram, args.output
        route_capture(clone.host_audio, args.output)
        if clone.sound_diagnostics is not None:
            clone.sound_diagnostics.log_path = args.output/'sound-errors.jsonl'
    run = Run(args, args.output, machine=clone)
    if args.audio_mode == 'muted':
        run.machine.host_audio.config['enabled'] = False
    elif args.audio_mode == 'failed-device':
        # Exercise a real SDL-open failure in this validation process, never a
        # device protocol response. This intentionally invalid driver is local.
        os.environ['SDL_AUDIODRIVER'] = 'ot715-validation-unavailable'
        run.machine.host_audio.config['playback'] = True
    run.machine._input_trace = run.trace
    for obj in vars(run.machine).values():
        if hasattr(obj, 'trace'):
            obj.trace = run.trace
    probe = GameAudioProbe(run.machine, enabled=args.probe)
    origin = dict(firmware=str(args.firmware.resolve()), firmware_sha256=IMAGE_SHA256,
                  revision=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
                  source_hashes=source_hashes(), probe_sha256=digest(Path(__file__).read_bytes()),
                  audio_mode=args.audio_mode,
                  physical_game_keys=keys, dwell_ticks=args.dwell_ticks,
                  profile=run.machine.profile.snapshot(), host_settings=run.settings,
                  host_audio=run.machine.host_audio.snapshot(), python_execution='source',
                  native_helper=run.native_helper, firmware_environment={name: os.environ.get(name)
                      for name in ('OT715_FIRMWARE', 'W5200_FIRMWARE')}, probe_enabled=args.probe,
                  initial_guest_identity=guest_identity(run.machine),
                  checkpoint=(dict(path=str(args.checkpoint.resolve()),
                      sha256=digest(args.checkpoint.read_bytes()), stage=args.checkpoint_stage,
                      limitation='Post-initialization continuation; consult fresh reset provenance')
                      if args.checkpoint else None))
    write_json(args.output/'origin.json', origin)
    cases, success, error = [], False, None
    def phase(label, action):
        probe.phase = label
        before = len(probe.events)
        start, quanta = run.machine.time, run.machine.quanta
        audio_before = run.machine.host_audio.snapshot()
        action_error = None
        try:
            action()
        except Exception as exc:
            action_error = f'{type(exc).__name__}: {exc}'
            raise
        finally:
            audio_after = run.machine.host_audio.snapshot()
            row = dict(label=label, game=args.game, start_tick=start, end_tick=run.machine.time,
                       start_seconds=start*3/5200, end_seconds=run.machine.time*3/5200,
                       quanta=run.machine.quanta-quanta, event_start=before, event_end=len(probe.events),
                       success=action_error is None, error=action_error,
                       game_state=game_sound_state(run.machine), audio_before=audio_before,
                       audio_after=audio_after,
                       pcm_frames_delta=audio_after['frames_written']-audio_before['frames_written'],
                       pcm_submissions_delta=audio_after['counts'].get('firmware_pcm', 0)
                           -audio_before['counts'].get('firmware_pcm', 0))
            cases.append(row)
            write_json(args.output/'cases.json', cases)
            write_json(args.output/'game-audio-events.json', probe.events)
            print(f'{label}: tick {start} -> {run.machine.time}, {len(probe.events)-before} probes', flush=True)
    try:
        stage = args.checkpoint_stage if args.checkpoint else 'reset'
        if stage == 'reset':
            phase('fresh-boot-and-home-OK', run.boot_home)
            save_state(run.machine, args.output/'post-startup-carousel.ppst')
        if stage in ('reset', 'carousel'):
            phase('carousel-to-games', lambda: [run.contact('down', f'games-down-{i+1}') for i in range(5)])
            phase('enter-games', lambda: run.contact('select', 'games-entry'))
            run.until(lambda: games_splash_ready(run), 'games-splash-visible')
            phase('open-launcher', lambda: run.contact('select', 'game-launcher'))
            run.until(lambda: game_state(run.machine) == 0x3E, 'launcher-ready')
            if args.game == 'runner':
                phase('choose-run-run-run', lambda: run.contact('down', 'runner-selected'))
                run.until(lambda: run.machine.read(0x030DA064, 1)[0] == 1, 'runner-ready')
            save_state(run.machine, args.output/'native-launcher.ppst')
        if stage != 'gameplay':
            phase('select-new-game', lambda: run.contact('left', 'new-game'))
            phase('enter-introduction', lambda: run.contact('select', 'introduction'))
            run.until(lambda: game_state(run.machine) == 0x5E, 'intro-ready')
            phase('start-round', lambda: run.contact('select', 'start-round'))
            run.until(lambda: game_state(run.machine) == 0x40, 'gameplay-ready')
            save_state(run.machine, args.output/'native-gameplay.ppst')
        wanted = 0 if args.game == 'killer' else 1
        if game_state(run.machine) != 0x40 or run.machine.read(0x030DA064, 1)[0] != wanted:
            raise RuntimeError('Checkpoint/native route does not identify the requested running game')
        def game_contact(key, label):
            run.contact(key, label)
            # The generic physical translator can return before the framework
            # dispatches its queued game action. Retain a bounded native dwell
            # so the game request is attributed to this candidate, not the next.
            wait_ticks(run, 250)
        labels = {'6': 'move-up', '5': 'fire-or-action', '2': 'move-left', '8': 'move-right'}
        for index, key in enumerate(keys):
            label = f'{index+1:02d}-'+labels.get(key, 'digit-'+key)
            phase(label, lambda key=key, label=label: game_contact(key, label))
        phase('passive-gameplay', lambda: wait_ticks(run, args.dwell_ticks))
        success = True
    except Exception as exc:
        error = f'{type(exc).__name__}: {exc}'
        print(error, flush=True)
    finally:
        write_json(args.output/'game-audio-events.json', probe.events)
        write_json(args.output/'evidence.json', dict(success=success, error=error, origin=origin,
            cases=cases, final_game=game_sound_state(run.machine), probe=probe.snapshot(),
            final_guest_identity=guest_identity(run.machine),
            final_context=dict(**run.machine.context(),
                               registers=[run.machine.cpu.reg(i) for i in range(16)]),
            firmware_unchanged=digest(args.firmware.read_bytes()) == IMAGE_SHA256))
        probe.close()
        run.close(success=success, extra=dict(error=error, investigated_game=args.game))
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
