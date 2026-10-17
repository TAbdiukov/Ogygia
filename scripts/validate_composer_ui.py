"""Validate original Composer navigation, score output and native completion.

Uses ordinary SDL scancodes and an external firmware path. Optional source
NVRAM is copied; all captures and state stay under the chosen output directory.
The default sequence is Menu > Fun > Composer > Edit > Options > Listen.
"""
import argparse
from array import array
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import wave

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))

from unicorn import UC_HOOK_CODE
from w5200.config import load_config
from w5200.display import PygameUI
from w5200.machine import Machine
from w5200.smaf_score import decode_smaf_score
from w5200.trace import Trace
from ui_validation_probe import NativeIdleProbe
from validate_language_ui import NativeMenuProbe


# Original main menu and the seven enabled children of Fun root 0x0800B1CC.
MENU_COUNTS = {'menu': 8, 'fun_7': 7}


class ComposerTiming:
    """Keep deterministic acceptance independent of host scheduling delays.

    The existing packaged Composer check uses one tick per CPU quantum. This
    validator can use that same explicit test profile; it does not change the
    interactive timer policy or shorten native score durations.
    """
    def __init__(self, *, deterministic, tick_hz, max_quanta, wall_seconds):
        if type(deterministic) is not bool or type(max_quanta) is not int or max_quanta <= 0:
            raise ValueError('Expected a timing mode and a positive guest-work bound')
        self.deterministic = deterministic
        self.rate = Fraction(str(tick_hz))
        if self.rate <= 0 or not 0 < wall_seconds < float('inf'):
            raise ValueError('Expected positive tick rate and finite host watchdog')
        self.max_quanta, self.wall_seconds = max_quanta, wall_seconds

    def position(self, ticks, wall_seconds):
        return ticks if self.deterministic else wall_seconds

    def duration(self, milliseconds):
        if not self.deterministic:
            return milliseconds / 1000
        ticks = milliseconds * self.rate / 1000
        return (ticks.numerator + ticks.denominator - 1) // ticks.denominator

    def exhausted(self, quanta, wall_seconds):
        if self.deterministic and quanta >= self.max_quanta:
            return 'guest_work_budget'
        if wall_seconds >= self.wall_seconds:
            return 'host_watchdog' if self.deterministic else 'wall_budget'
        return None


class ComposerTrace(Trace):
    def __init__(self, directory):
        self.machine = None
        self.audio_events = []
        super().__init__(directory)

    def __call__(self, category, event, **fields):
        super().__call__(category, event, **fields)
        if category == 'audio':
            row = dict(sequence=self.seq, event=event, **fields)
            if self.machine is not None:
                row.update(tick=self.machine.virtual_ticks, quanta=self.machine.quanta)
            self.audio_events.append(row)


class ComposerObserver:
    """Read-only boundary observations, never firmware acknowledgements."""
    OFFSETS = {0x154B50: 'listen', 0x207A84: 'imelody_conversion',
               0x209D70: 'asset', 0x209956: 'callback', 0x20A078: 'cleanup'}

    def __init__(self, machine, trace):
        self.machine, self.trace = machine, trace
        self.events, self.hooks = [], []
        for offset in self.OFFSETS:
            address = machine.code_base + offset
            self.hooks.append(machine.uc.hook_add(UC_HOOK_CODE, self.observe,
                                                  begin=address, end=address))

    def observe(self, uc, address, size, user):
        m = self.machine
        offset = address - m.code_base
        registers = [m.cpu.reg(index) for index in range(4)]
        row = dict(kind=self.OFFSETS[offset], offset=offset, registers=registers,
                   tick=m.virtual_ticks, quanta=m.quanta, sequence=self.trace.seq)
        if row['kind'] == 'listen':
            payload = m.u32(registers[1] + 4)
            row['selection'] = m.read(payload, 1)[0]
        elif row['kind'] == 'asset':
            format_id, pointer, length, repeat = registers
            row.update(format_id=format_id, pointer=pointer, length=length, repeat=repeat)
            if 18 <= length <= 65535:
                try:
                    blob = m.read(pointer, length)
                    score = decode_smaf_score(blob)
                    row.update(score=score.metadata(), sha256=hashlib.sha256(blob).hexdigest())
                except ValueError as error:
                    row['unsupported_score'] = str(error)
        elif row['kind'] == 'callback':
            row['reason'] = registers[0]
        self.events.append(row)

    def after(self, sequence, kind):
        return [row for row in self.events if row['sequence'] > sequence and row['kind'] == kind]

    def close(self):
        for handle in self.hooks:
            self.machine.uc.hook_del(handle)
        self.hooks.clear()


def composer_steps(preview=False, listen_count=1, stop_first=False):
    steps = [dict(name=name, key=key, code=code) for name, key, code in (
        ('menu', 'F1', 23), ('fun_7', 'KP1', 8), ('composer_3', 'KP9', 16),
        ('edit', 'RETURN', 24))]
    if preview:
        steps.append(dict(name='note_preview', key='KP7', code=6, audio='preview'))
    if stop_first:
        # Host F2/F3/F4 now belong to save states; LG Back retains guest code21.
        steps.extend([dict(name='options_stop', key='F1', code=23),
                      dict(name='listen_stop', key='KP7', code=6, audio='listen', interrupt=True),
                      dict(name='stop_listen', key='F11', code=21, stop=True)])
    for index in range(listen_count):
        steps.append(dict(name=f'options_{index + 1}', key='F1', code=23))
        steps.append(dict(name=f'listen_{index + 1}', key='KP7', code=6, audio='listen'))
    return steps


def native_cleanup(machine):
    return dict(media_handle=machine.u32(0x08016E2C),
                sequence_handle=machine.u32(0x08016E30),
                sequence_media_pointer=machine.u32(0x08160340),
                sequence_context_pointer=machine.u32(0x08160348),
                sequence_state=machine.read(0x08160340 + 12, 2).hex())


def cleanup_complete(machine):
    # Original sub_20FFCC clears ownership but preserves state 1 after a
    # natural rewind. Explicit stop can leave state 0 instead.
    state = native_cleanup(machine)
    device = machine.audio.score_device.snapshot()
    return (not state['media_handle'] and not state['sequence_handle']
            and not state['sequence_media_pointer'] and not state['sequence_context_pointer']
            and state['sequence_state'] in ('0000', '0100')
            and device['playing'] is None and device['active'] is None)


def verify_wav(path, playbacks):
    summaries = []
    with wave.open(str(path), 'rb') as stream:
        assert stream.getnchannels() == 1 and stream.getsampwidth() == 2, 'Expected mono signed-16 PCM WAV'
        for playback in playbacks:
            row = playback['pcm']
            assert stream.getframerate() == row['sample_rate'], 'WAV rate differs from emitted score'
            assert row['frames'] == round(playback['asset']['score']['duration_ms'] * row['sample_rate'] / 1000), (
                'Score PCM duration differs from decoded event/gate timeline', playback)
            stream.setpos(row['wav_start_frame'])
            data = stream.readframes(row['frames'])
            assert len(data) == row['frames'] * 2 and any(data), 'Composer score WAV segment is empty/silent'
            signal = array('h')
            signal.frombytes(data)
            if sys.byteorder != 'little':
                signal.byteswap()
            peak = max(abs(value) for value in signal)
            assert 0 < peak < 32767, 'Composer PCM is silent or clips'
            summaries.append(dict(name=playback['name'], frames=row['frames'], peak=peak,
                                  wav_start_frame=row['wav_start_frame'], sample_rate=row['sample_rate']))
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--nvram', type=Path)
    parser.add_argument('--profile', type=Path)
    parser.add_argument('--seconds', type=float, default=75,
                        help='Wall budget for the default real-time validation')
    parser.add_argument('--deterministic', action='store_true',
                        help='Use the existing one-tick-per-quantum test profile and virtual-tick input pacing')
    parser.add_argument('--max-quanta', type=int, default=20000,
                        help='Finite guest-work bound in deterministic mode (default: 20000)')
    parser.add_argument('--watchdog-seconds', type=float, default=1800,
                        help='Separate host liveness watchdog in deterministic mode (default: 1800)')
    parser.add_argument('--preview', action='store_true', help='Enter a C4 editor note and verify its preview before Listen')
    parser.add_argument('--listen-count', type=int, default=1, help='Repeat the verified Options/Listen route after completion')
    parser.add_argument('--stop-first', action='store_true',
                        help='Interrupt a preliminary Listen with the verified right softkey before natural repetitions')
    parser.add_argument('--loop-audition', action='store_true',
                        help='Wait for automatic Composer-list audition to complete one native repeat before Edit')
    args = parser.parse_args()
    if not 1 <= args.listen_count <= 5 or not 1 <= args.seconds <= 300:
        parser.error('Use one through five listens and a one through 300 second wall budget')
    if not 1 <= args.max_quanta <= 1000000 or not 1 <= args.watchdog_seconds <= 3600:
        parser.error('Use one through 1000000 guest quanta and a one through 3600 second host watchdog')
    config = load_config(args.profile)
    config['sim']['inserted'] = True
    config['audio'].update(playback=False, keyclick_fallback=False)
    config['input']['numpad_arrangement'] = 'phone'
    if args.deterministic:
        # Reuse the documented deterministic Composer-package profile. Host
        # contention can delay execution but cannot create extra timer work.
        config['timer']['quanta_per_tick'] = 1
    timing = ComposerTiming(deterministic=args.deterministic,
                            tick_hz=config['timer']['tick_hz'], max_quanta=args.max_quanta,
                            wall_seconds=args.watchdog_seconds if args.deterministic else args.seconds)
    args.output.mkdir(parents=True, exist_ok=True)
    state = args.output / 'phone.nv'
    source_hash = None
    if args.nvram:
        if args.nvram.resolve() == state.resolve():
            parser.error('--nvram must be a separate input file; choose another output directory')
        source_hash = hashlib.sha256(args.nvram.read_bytes()).hexdigest()
        shutil.copy2(args.nvram, state)
    config['nvram'].update(path=str(state), fresh=not bool(args.nvram))
    trace = ComposerTrace(args.output)
    machine = Machine(args.firmware, config, trace)
    trace.machine = machine
    observer = ComposerObserver(machine, trace)
    idle = NativeIdleProbe(machine)
    menu = NativeMenuProbe(machine)
    ui = PygameUI(machine.display, config['input'], config)
    sequence = composer_steps(args.preview, args.listen_count, args.stop_first)
    steps, playbacks, wav_segments = [], [], []
    pending = release = awaiting = ready = interrupted = awaiting_loop = loop_audition = None
    idle_ready = None
    error, reason = None, 'wall_budget'
    started = time.monotonic()
    budget_exhaustion = None

    def capture(name):
        frame = machine.display.frames['main']
        frame.image.save(args.output / (name + '.png'))
        (args.output / (name + '.raw')).write_bytes(frame.raw)
        return frame.digest

    try:
        assert config['audio'].get('smaf_scores', False), 'Profile must enable audio.smaf_scores'
        assert config['audio']['enabled'] and config['audio']['volume'] > 0, 'Profile must enable audible/captured output'
        assert machine.audio.score_device is not None, 'Native Composer score device is unavailable'
        while True:
            budget_exhaustion = timing.exhausted(machine.quanta, time.monotonic() - started)
            if budget_exhaustion is not None:
                break
            machine.run(1, ui=ui, realtime=not args.deterministic)
            wall_elapsed = time.monotonic() - started
            now = timing.position(machine.virtual_ticks, wall_elapsed)
            if release is not None and now >= release[1]:
                ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYUP, scancode=release[0],
                                                   key=ui.pg.K_z, unicode=''))
                release = None
            if ready is None:
                idle_ready = idle.ready()
                if idle_ready is not None:
                    ready = now
                continue
            if now < ready or release is not None:
                continue
            if awaiting_loop is not None:
                starts = [row for row in trace.audio_events
                          if row['sequence'] > awaiting_loop['sequence_before']
                          and row['event'] == 'score_device_started' and row['repeat'] == 0]
                returns = [row for row in trace.audio_events
                           if starts and row['sequence'] > starts[0]['sequence']
                           and row['event'] == 'score_device_completion_returned']
                if len(starts) < 2 or not returns:
                    continue
                assert starts[1]['tick'] >= starts[0]['deadline_tick'], 'Automatic audition repeated before its end'
                assert machine.audio.score_device.playing is not None, 'Automatic audition did not resume'
                loop_audition = dict(starts=starts[:2], completion_returned=returns[0],
                                     digest=capture('composer-native-loop'))
                print('COMPOSER_NATIVE_LOOP', json.dumps(loop_audition), flush=True)
                awaiting_loop = None
            if awaiting is not None:
                callbacks = [row for row in observer.after(awaiting['asset']['sequence'], 'callback')
                             if row['reason'] == 2]
                if not callbacks or not cleanup_complete(machine):
                    continue
                returned = machine.audio.score_device.snapshot()['counts'].get('completion_returned', 0)
                if returned <= awaiting['completion_returned_before']:
                    continue
                starts = [row for row in observer.after(awaiting['asset']['sequence'], 'callback')
                          if row['reason'] == 0 and row['sequence'] < callbacks[0]['sequence']]
                assert starts, 'Original score startup callback 0 was not executed'
                elapsed_ticks = callbacks[0]['tick'] - starts[0]['tick']
                rate = Fraction(str(config['timer']['tick_hz']))
                required_ticks = (awaiting['asset']['score']['duration_ms'] * rate.numerator
                                  + 1000 * rate.denominator - 1) // (1000 * rate.denominator)
                assert elapsed_ticks >= required_ticks, 'Original completion callback ran before the score duration'
                awaiting.update(ending='completed', completion=callbacks[0], elapsed_ticks=elapsed_ticks,
                                cleanup=native_cleanup(machine),
                                digest_completed=capture(awaiting['name'] + '-completed'),
                                completion_returned=returned)
                playbacks.append(awaiting)
                print('COMPOSER_COMPLETED', json.dumps(dict(name=awaiting['name'],
                      duration_ms=awaiting['asset']['score']['duration_ms'],
                      elapsed_ticks=elapsed_ticks, cleanup=awaiting['cleanup'])), flush=True)
                awaiting = None
            if pending is not None:
                if (now < pending['pacing_position'] + timing.duration(1500)
                        or machine.callbacks.completed_keys < pending['callbacks_before'] + 2):
                    continue
                if pending['name'] in MENU_COUNTS:
                    rendered = menu.ready_after(pending['render_before'], MENU_COUNTS[pending['name']])
                    if rendered is None:
                        continue
                    pending['menu_after'] = rendered
                if not pending.get('audio') and (
                        machine.display.counts['main'] <= pending['frame_before']
                        or machine.display.frames['main'].digest == pending['digest_before']):
                    # Native callbacks can return while Composer initialization
                    # or its destination render is still pending. Keep running
                    # until the original frame arrives or the wall budget ends.
                    continue
                if pending.get('stop'):
                    assert interrupted is not None, 'Stop has no active Listen to interrupt'
                    stops = [row for row in trace.audio_events if row['sequence'] > pending['sequence_before']
                             and row['event'] == 'score_device_stopped']
                    if not stops or not cleanup_complete(machine):
                        continue
                    assert stops[0]['tick'] < interrupted['started']['deadline_tick'], 'Listen ended before Stop'
                    assert not [row for row in observer.after(interrupted['asset']['sequence'], 'callback')
                                if row['reason'] == 2], 'Stop unexpectedly used the natural-completion callback'
                    interrupted.update(ending='stopped', completion=None, native_stop=stops[0],
                                       cleanup=native_cleanup(machine),
                                       digest_completed=capture('listen-stopped'))
                    playbacks.append(interrupted)
                    interrupted = None
                if pending.get('audio'):
                    wanted_format = 0 if pending['audio'] == 'preview' else 3
                    assets = [row for row in observer.after(pending['sequence_before'], 'asset')
                              if row['format_id'] == wanted_format and row['repeat'] == 1 and 'score' in row]
                    if not assets:
                        continue
                    asset = assets[0]
                    emitted = [row for row in trace.audio_events if row['sequence'] > asset['sequence']
                               and row['event'] == 'pcm' and row.get('source') == 'firmware_score']
                    if not emitted:
                        continue
                    if pending['audio'] == 'listen':
                        listens = [row for row in observer.after(pending['sequence_before'], 'listen')
                                   if row['selection'] == 0]
                        conversions = observer.after(pending['sequence_before'], 'imelody_conversion')
                        assert listens and conversions, 'Listen did not execute native Composer/iMelody conversion'
                        assert listens[0]['sequence'] <= conversions[0]['sequence'] <= asset['sequence'], (
                            'Native Listen/conversion/asset order differs')
                    else:
                        assert len(asset['score']['notes']) == 1 and asset['score']['notes'][0]['pitch'] == 60, (
                            'Editor key did not produce the expected original C4 note preview', asset)
                    awaiting = dict(name=pending['name'], kind=pending['audio'], asset=asset,
                                    pcm=emitted[0], completion_returned_before=pending['completion_returned_before'])
                    if pending.get('interrupt'):
                        starts = [row for row in trace.audio_events if row['sequence'] > asset['sequence']
                                  and row['event'] == 'score_device_started']
                        assert starts and machine.audio.score_device.playing is not None, 'Listen was not playing before Stop'
                        awaiting['started'] = starts[0]
                        interrupted, awaiting = awaiting, None
                pending.update(callbacks_after=machine.callbacks.completed_keys,
                               digest_after=capture(f'{len(steps) + 1:02d}-' + pending['name']),
                               audio_after=dict(machine.audio.counts))
                assert pending['callbacks_after'] == pending['callbacks_before'] + 2, (
                    'Expected one original press/release pair', pending)
                if not pending.get('audio'):
                    assert pending['digest_after'] != pending['digest_before'], (
                        'Original Composer menu/editor LCD did not change', pending)
                if args.loop_audition and pending['name'] == 'composer_3':
                    awaiting_loop = dict(sequence_before=pending['sequence_before'])
                if args.loop_audition and pending['name'] == 'edit':
                    assert cleanup_complete(machine), 'Edit did not release the repeating audition'
                    assert any(row['sequence'] > pending['sequence_before']
                               and row['event'] == 'score_device_stopped' for row in trace.audio_events), (
                                   'Edit did not execute original native Stop')
                steps.append(pending)
                print('COMPOSER_STEP', json.dumps(pending), flush=True)
                pending = None
                if awaiting is not None or awaiting_loop is not None:
                    continue
            if len(steps) == len(sequence):
                assert len(playbacks) == args.listen_count + int(args.preview) + int(args.stop_first)
                assert not machine.audio.score_device.counts.get('contract_rejected', 0), 'Native score lifecycle contract was rejected'
                assert cleanup_complete(machine), 'Original native score handles remain live after completion'
                assert not machine.audio.errors, 'Audio output failed'
                reason = 'composer_sequence_completed'
                break
            item = sequence[len(steps)]
            if not steps:
                capture('00-idle')
            descriptor = machine.u32(0x08141A48 + 8 * item['code'])
            if item['name'].startswith('options') and (
                    not descriptor or machine.read(descriptor, 2) != item['code'].to_bytes(2, 'little')):
                # The native completion can precede the GUI's editor return.
                # Wait for its Options input row before posting the next key.
                continue
            # Composer widgets can own keys without a matrix row. Record that
            # observation; require the original completed callbacks and route.
            pending = dict(item, seconds=wall_elapsed, tick=machine.virtual_ticks, pacing_position=now,
                           sequence_before=trace.seq, descriptor=descriptor,
                           render_before=menu.serial, frame_before=machine.display.counts['main'],
                           callbacks_before=machine.callbacks.completed_keys,
                           digest_before=machine.display.frames['main'].digest,
                           audio_before=dict(machine.audio.counts),
                           completion_returned_before=machine.audio.score_device.snapshot()['counts'].get('completion_returned', 0))
            scan = getattr(ui.pg, 'KSCAN_' + item['key'])
            ui.pg.event.post(ui.pg.event.Event(ui.pg.KEYDOWN, scancode=scan,
                                               key=ui.pg.K_z, unicode='z'))
            release = (scan, now + timing.duration(100))
        if reason != 'composer_sequence_completed':
            missing = 'automatic audition native repeat' if awaiting_loop else (
                awaiting['name'] + ' native completion/cleanup' if awaiting else (
                pending['name'] + ' original route/audio' if pending else 'firmware/menu readiness'))
            budget_name = {'guest_work_budget': 'Guest-work budget',
                           'host_watchdog': 'Host watchdog', 'wall_budget': 'Wall budget'}[budget_exhaustion]
            raise AssertionError(budget_name + ' expired waiting for ' + missing)
    except Exception as exception:
        reason, error = 'diagnostic', str(exception)
    finally:
        if 'main' in machine.display.frames:
            capture('final')
        device_snapshot = machine.audio.score_device.snapshot() if machine.audio.score_device is not None else None
        cleanup_snapshot = native_cleanup(machine)
        observer.close()
        idle.close()
        menu.close()
        machine.audio.close()
        if reason == 'composer_sequence_completed':
            try:
                wav_segments = verify_wav(args.output / 'audio.wav', playbacks)
            except Exception as exception:
                reason, error = 'diagnostic', str(exception)
        machine.flash.save()
        machine.snapshot(reason)
        ui.close()
        trace.close()
        preserved = not args.nvram or source_hash == hashlib.sha256(args.nvram.read_bytes()).hexdigest()
        if not preserved:
            reason, error = 'diagnostic', 'Source NVRAM changed during isolated validation'
        result = dict(reason=reason, error=error, steps=steps, expected_steps=len(sequence),
                      playbacks=playbacks, pending=pending, awaiting=awaiting, interrupted=interrupted,
                      loop_audition=loop_audition, wav_segments=wav_segments,
                      events=observer.events, audio_events=trace.audio_events,
                      score_device=device_snapshot, cleanup=cleanup_snapshot,
                      audio=machine.audio.snapshot(), callbacks=machine.callbacks.snapshot(),
                      milestones=machine.milestones, quanta=machine.quanta, ticks=machine.virtual_ticks,
                      idle_ready=idle_ready,
                      source_nvram_preserved=preserved, source_nvram_sha256=source_hash,
                      profile=str(args.profile) if args.profile else None,
                      wall_seconds=time.monotonic() - started,
                      timing=dict(mode='deterministic' if args.deterministic else 'realtime',
                                  pacing_unit='virtual_ticks' if args.deterministic else 'host_seconds',
                                  tick_hz=config['timer']['tick_hz'],
                                  quanta_per_tick=config['timer']['quanta_per_tick'],
                                  max_quanta=args.max_quanta if args.deterministic else None,
                                  host_watchdog_seconds=timing.wall_seconds,
                                  key_hold=timing.duration(100), route_dwell=timing.duration(1500),
                                  budget_exhaustion=budget_exhaustion),
                      input='normal SDL scancodes; original press/release callbacks and audio boundaries verified')
        (args.output / 'validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print('COMPOSER_RESULT', json.dumps({key: result[key] for key in
              ('reason', 'error', 'quanta', 'ticks', 'wall_seconds')}), flush=True)
    return 0 if reason == 'composer_sequence_completed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
