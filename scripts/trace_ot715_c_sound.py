"""Trace physical C/back with an external OT-715 image and bounded native input.

The tool starts at reset, observes original request/packing/transport sites and
never writes guest instructions, sound buffers, registers or completion flags.
Generated captures and NVRAM belong in an ignored or external output directory.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from pathlib import Path
import struct
import wave

from validate_ot715_milestones import (
    IMAGE_BASE, IMAGE_SHA256, Run, digest, home_fields, source_hashes, write_json,
)
from ot715.profile import OT715Profile
from ot715.key_sound_synthesis import CUE_PACKED_PARAMETERS, rendered_frame_count, decode_generated_key


PROBES = {
    0x03C02D8C: 'key_request', 0x03C02D94: 'key_native_error',
    0x03C0A968: 'long_contact', 0x03C04B78: 'key190C_consumer',
    0x03C04C2A: 'key_row_load', 0x03C04C6A: 'key_row_packed',
    0x03C04CB0: 'key_source_flag', 0x03C04CBC: 'key_source_result',
    0x03C03B74: 'key_native_configuration', 0x03CD8938: 'key_driver_allocation',
    0x03CD8CD8: 'driver_start_producer',
    0x03C030DC: 'native_configuration1921_request',
    0x03C05188: 'native_configuration1921_consumer',
    0x03C0520A: 'native_voice_parameter', 0x03C053D0: 'native_voice_selector_gate',
    0x03C052F0: 'native_voice_selector_request',
    0x03C0531C: 'native_configuration1922_consumer',
    0x03C054DA: 'native_key_setup_dispatch', 0x03C03492: 'native_key_setup_or_cancel',
    0x03CD8624: 'native_driver_setup',
    0x03C215BC: 'factory_value', 0x03C0580E: 'generated1907_request',
    0x03C0581C: 'generated1907_native_error',
    0x03CD86AA: 'key_cancel_callback', 0x03CD85E4: 'key_action6_arm',
    0x03CD86DE: 'key_callback_return', 0x00006022: 'dsp_transmit',
    0x00016F8E: 'native_radio_release_result', 0x03C387A8: 'native_error_report',
    0x03C25118: 'native_fatal_entry', 0x03C25174: 'native_fatal_self_branch',
}


def original_probe(image, pc):
    """Low driver RAM is the original relocated image, not preboot zero RAM."""
    offset = pc - IMAGE_BASE if pc >= IMAGE_BASE else pc + 0x507188
    return image[offset:offset + 8]


def request_domain(event):
    if event['name'] == 'key_request':
        return '1709 alternate C cue' if event['regs'][0] == 1 else '1708 ordinary key'
    if event['name'] == 'generated1907_request':
        return 'separate generated1907 selector domain'
    return None


def capture_hashes():
    return source_hashes() | {str(Path(__file__).relative_to(Path(__file__).resolve().parents[1])):
                             digest(Path(__file__).read_bytes())}


def terminal_data(packet):
    """Decode only the observed seven-halfword DATA payload and its trailer."""
    if (len(packet) != 9 or packet[0] != 0x093C or packet[-1] != 0x0400
            or any(type(word) is not int or not 0 <= word <= 0xFFFF for word in packet)):
        raise ValueError('Not an original bounded key DATA packet')
    return struct.pack('<7H', *packet[1:8])


class NativePowerOff(RuntimeError):
    """The original firmware completed the guarded terminal power operation."""


class Capture(Run):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.requests, self.stages = [], []
        self.stage = 'reset'
        self.baseline_pcm_frames = None
        self.cue_cases = []
        self.machine.host_audio.config['wav_dump'] = True
        # Comparison captures use unity host gain; guest calibration is unchanged.
        self.machine.host_audio.config['volume'] = 1.0
        self.proof = {pc: original_probe(self.machine.firmware.data, pc) for pc in PROBES}
        self.hooks.extend(self.machine._code_hook(self.probe, pc) for pc in PROBES)

    def advance(self, quanta=1):
        try:
            return super().advance(quanta)
        except RuntimeError as error:
            shutdown = getattr(getattr(self.machine.dsp_mailbox, 'guard', None), 'shutdown', None)
            if (str(error) == 'Original firmware stopped: powered_off'
                    and getattr(shutdown, 'powered_off', None) is True):
                raise NativePowerOff from None
            raise

    def probe(self, uc, pc, size, data):
        m, cpu = self.machine, self.machine.cpu
        if pc == 0x03C215BC and cpu.reg(1) not in (0x1708, 0x1709):
            return
        if pc == 0x03C25174 and any(e['name'] == 'native_fatal_self_branch' for e in self.requests):
            return
        if m.read(pc, 8) != self.proof[pc]:
            raise RuntimeError(f'Original C probe instructions changed at {pc:#x}')
        row = dict(name=PROBES[pc], stage=self.stage, probe_pc=pc,
                   **m.context(), task=m.u32(0x25D4), regs=[cpu.reg(i) for i in range(16)],
                   sound_hex=m.read(0x0307EB84, 0x90).hex(),
                   driver_hex=m.read(0x0309870C, 0x30).hex(),
                   key_stream=deepcopy(m.dsp_mailbox.guard.key_sound_stream.snapshot()),
                   host_audio=deepcopy(m.host_audio.snapshot()))
        sp = cpu.reg(13)
        row['stack_hex'] = m.read(sp, 128).hex() if 0x03000000 <= sp <= 0x031FFF80 else None
        row['request_domain'] = request_domain(row)
        if pc == 0x6022:
            row['transmitted_words'] = deepcopy(m.dsp_mailbox.guard.transmitted_words)
        self.requests.append(row)

    def mark(self, label):
        self.capture(label)
        m = self.machine
        self.stages.append(dict(label=label, time=m.time, quanta=m.quanta,
            home=home_fields(m), native_view=m.u32(0x030989AC),
            key_stream=deepcopy(m.dsp_mailbox.guard.key_sound_stream.snapshot()),
            mailbox=m.dsp_mailbox.snapshot(), host_audio=m.host_audio.snapshot()))
        write_json(self.output / 'request-events.json', self.requests)
        write_json(self.output / 'stages.json', self.stages)

    def held_c(self):
        m = self.machine
        before = len(self.events)
        key = m.factory_fallback.key_sound_resources
        initial_packed = key.packed
        initial_cleanup = m.dsp_mailbox.guard.key_sound_stream.cleanup.completions
        initial_prestart_releases = m.dsp_mailbox.guard.key_sound_stream.prestart_releases
        release_on_retirement = getattr(self.args, 'release_on_cue_retirement', False)
        self.contacts.append(dict(key='back', kind='held_until_original_1681_then_budget',
            pressed_at=m.time, hold_quanta=self.args.hold_quanta,
            release_on_cue_retirement=release_on_retirement))
        if not m.keypad.press('back'):
            raise RuntimeError('Physical C contact did not change')
        try:
            self.until(lambda: any(e['name'] == 'ui_key' and e['logical'] == 16
                and e['event_id'] == 0x1681 and e['flags'] == 8
                for e in self.events[before:]), 'native-long-C')
            # A real held contact remains down while its cue is requested.
            # Releasing immediately at UI1681 could itself queue native key
            # cancellation before the pending1709 setup reaches START.
            for _ in range(self.args.hold_quanta):
                stream = m.dsp_mailbox.guard.key_sound_stream
                current = key.last_selector == 1 and key.packed > initial_packed
                if (release_on_retirement and current and stream.row_generation >= key.packed
                        and ((stream.source == CUE_PACKED_PARAMETERS and stream.releases > 0
                              and stream.cleanup.completions > initial_cleanup
                              and stream.cleanup.completions >= stream.starts)
                             or stream.prestart_releases > initial_prestart_releases)):
                    break
                if any(e['name'] == 'native_fatal_self_branch' for e in self.requests):
                    break
                self.advance()
        finally:
            m.keypad.release('back')
            self.contacts[-1]['released_at'] = m.time
        # After the long-contact view transition, UI release need not be
        # consumed. Physical release and a bounded board-clock tail suffice.
        for _ in range(self.args.tail_quanta):
            self.advance()


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('firmware', type=Path)
    result.add_argument('--output', type=Path, required=True)
    result.add_argument('--context', choices=('home', 'menu'), default='home')
    result.add_argument('--contact', choices=('short', 'held'), default='held')
    result.add_argument('--sim', action=argparse.BooleanOptionalAction, default=True)
    result.add_argument('--sound-diagnostics', action=argparse.BooleanOptionalAction, default=True)
    result.add_argument('--max-quanta', type=int, default=18000)
    result.add_argument('--timeout', type=float, default=180)
    result.add_argument('--tail-quanta', type=int, default=1500)
    result.add_argument('--hold-quanta', type=int, default=500,
                        help='Full physical hold budget after the original long-contact event1681')
    result.add_argument('--release-on-cue-retirement', action='store_true',
                        help='Optionally end the held contact after its native cue retires; default holds the full budget')
    result.add_argument('--repeat', type=int, default=1,
                        help='One cue, or two genuine menu-held contacts with separate PCM baselines')
    return result


def cue_clips(host, baseline_frames):
    """Count only C-channel clips submitted after the measured baseline."""
    return [row for row in host.get('recent', ())
            if row.get('channel') == 'ot715-key-cue'
            and type(row.get('wav_start_frame')) is int
            and row['wav_start_frame'] >= baseline_frames]


def cue_checks(stream, host, baseline_frames):
    """Require real cue PCM and either natural or cancelled native cleanup."""
    expected_frames = rendered_frame_count(decode_generated_key(CUE_PACKED_PARAMETERS), 22050)
    clips = cue_clips(host, baseline_frames)
    frames = sum(row['frames'] for row in clips)
    checks = dict(packed_source=stream['pinned_source'] == CUE_PACKED_PARAMETERS.hex(),
                consumed_source=stream['audio_data'] == CUE_PACKED_PARAMETERS.hex(),
                native_gate_ticks=stream['playback_ticks'] == 139,
                rendered_frames=stream['rendered'] and len(clips) == 1 and frames == expected_frames)
    checks.update(cue_terminal_checks(stream))
    return checks


def cue_terminal_checks(stream):
    """Earlier key completions cannot stand in for the current generation."""
    serviced = stream['starts'] - stream.get('superseded', 0)
    cancelled = stream.get('cancelled', 0)
    checks = dict(native_started=serviced > 0,
                  native_stop=stream['stops'] >= serviced,
                  native_release=stream['releases'] >= serviced,
                  native_cleanup=stream['cleanup']['completions'] >= serviced,
                  native_idle=stream['phase'] == 'idle')
    if stream.get('audio_cancelled'):
        checks['native_cancel'] = cancelled >= 1
    else:
        checks.update(native_b7=stream['replies'] + cancelled >= serviced,
                      native_ack=stream['acknowledgements'] + cancelled >= serviced)
    return checks


def cue_lifecycle(stream, host, baseline_frames, requests):
    """Separate submitted PCM from native gate completion and cancellation."""
    clips = cue_clips(host, baseline_frames)
    frames = sum(row['frames'] for row in clips)
    played = (stream['audio_data'] == CUE_PACKED_PARAMETERS.hex()
              and stream['rendered'] and frames > 0)
    terminal = all(cue_terminal_checks(stream).values())
    natural = played and not stream.get('audio_cancelled') and terminal
    cancelled = played and stream.get('audio_cancelled') and stream['cancelled'] >= 1
    before_data = (not played and stream.get('prestart_cancellations', 0) >= 1
                   and stream.get('prestart_releases', 0) >= 1)
    cancelled_cleanup = cancelled and terminal
    outcome = ('natural_completion' if natural else 'cancelled_after_data' if cancelled
               else 'cancelled_before_data' if before_data else 'incomplete')
    epoch = stream.get('audio_epoch')
    cancel_rows = [row for row in requests if row['name'] == 'key_cancel_callback'
                   and row.get('key_stream', {}).get('pinned_source') == CUE_PACKED_PARAMETERS.hex()
                   and type(epoch) is int and row['emulated_time'] >= epoch]
    cancel_tick = cancel_rows[0]['emulated_time'] if cancel_rows else None
    return dict(outcome=outcome, target_sound_observed=played,
                natural_completion=natural, protocol_progress=natural or cancelled_cleanup or before_data,
                submitted_frames=frames,
                submitted_duration_ms=sum(row['frames'] / row['sample_rate'] * 1000 for row in clips),
                native_data_completed_tick=epoch,
                native_cancel_requested_tick=cancel_tick,
                native_cancel_elapsed_ticks=cancel_tick-epoch if cancel_tick is not None else None,
                native_cancel_elapsed_ms=(cancel_tick-epoch)*3/5200*1000 if cancel_tick is not None else None,
                capture_scope='submitted digital PCM; later native cancellation can stop live playback')


def cue_cases_pass(cases, repeat):
    return (len(cases) == repeat and all(all(case['checks'].values()) for case in cases)
            and (repeat == 1 or all(case['lifecycle']['natural_completion'] for case in cases)))


def main(argv=None):
    args = parser().parse_args(argv)
    if not 1 <= args.max_quanta <= 100000 or not 1 <= args.timeout <= 600:
        raise SystemExit('Use a bounded positive quantum/time budget')
    if not 1 <= args.tail_quanta <= args.max_quanta:
        raise SystemExit('Tail must fit the positive total quantum budget')
    if not 1 <= args.hold_quanta <= args.max_quanta:
        raise SystemExit('Held observation must fit the positive total quantum budget')
    if not 1 <= args.repeat <= 2:
        raise SystemExit('Repeat must be one or two bounded contacts')
    if args.repeat > 1 and (args.context != 'menu' or args.contact != 'held'):
        raise SystemExit('Repeat requires the native menu-held C route')
    if args.context == 'menu' and not args.sim:
        raise SystemExit('Menu context currently requires the observed SIM Home route')
    if digest(args.firmware.read_bytes()) != IMAGE_SHA256:
        raise SystemExit('C request proof requires the observed external OT-715 image hash')
    args.config = args.host_config = args.quantum = None
    args.host_set = ['timing_mode=deterministic']
    args.trace = 'audio,dsp,key,hle,assertion'
    args.nvram = args.output / 'phone.nv'
    before = capture_hashes()
    run = Capture(args, args.output, profile=OT715Profile(
        sim_inserted=args.sim, sound_diagnostics=args.sound_diagnostics))
    success, failure, native_powered_off = False, None, False
    try:
        if args.sim:
            run.until(run.home_visible, 'fresh-native-Home')
        else:
            from validate_ot715_imei import ready_no_sim
            run.until(lambda: ready_no_sim(run), 'native-no-SIM-warning')
        run.until(lambda: run.machine.dsp_mailbox.sound_cleanup_completions == 1
                  and run.machine.dsp_mailbox.stream_release_completions == 1, 'startup-released')
        run.mark('baseline')
        for index in range(args.repeat):
            if index:
                run.until(run.home_visible, 'native-Home-between-cues')
            run.baseline_pcm_frames = run.machine.host_audio.snapshot()['frames_written']
            if args.context == 'menu':
                run.stage = 'menu-entry'
                run.contact('select', 'menu-entry-OK')
                run.until(lambda: not home_fields(run.machine), 'native-menu')
            run.stage = args.context + '-' + args.contact + '-C'
            if args.contact == 'held':
                run.held_c()
            else:
                run.contact('back', 'short-C')
                for _ in range(args.tail_quanta):
                    run.advance()
            run.mark('C-observed' if args.repeat == 1 else f'C-observed-{index+1}')
            if args.contact == 'held':
                stream = deepcopy(run.machine.dsp_mailbox.guard.key_sound_stream.snapshot())
                host = deepcopy(run.machine.host_audio.snapshot())
                run.cue_cases.append(dict(index=index+1, baseline_pcm_frames=run.baseline_pcm_frames,
                    terminal=stream, clips=cue_clips(host, run.baseline_pcm_frames),
                    checks=cue_checks(stream, host, run.baseline_pcm_frames),
                    lifecycle=cue_lifecycle(stream, host, run.baseline_pcm_frames, run.requests)))
        success = True
    except NativePowerOff:
        success, native_powered_off = True, True
    except Exception as error:
        failure = repr(error)
    finally:
        fatal = any(e['name'] == 'native_fatal_self_branch' for e in run.requests)
        stream = run.machine.dsp_mailbox.guard.key_sound_stream.snapshot()
        checks = (cue_checks(stream, run.machine.host_audio.snapshot(), run.baseline_pcm_frames)
                  if args.contact == 'held' and run.baseline_pcm_frames is not None else {})
        lifecycle = (cue_lifecycle(stream, run.machine.host_audio.snapshot(), run.baseline_pcm_frames, run.requests)
                     if args.contact == 'held' and run.baseline_pcm_frames is not None else None)
        cue_pass = bool(checks) and all(checks.values())
        case_pass = success and not fatal and (args.contact == 'short'
                    or cue_pass and cue_cases_pass(run.cue_cases, args.repeat))
        write_json(args.output / 'request-events.json', run.requests)
        write_json(args.output / 'stages.json', run.stages)
        report = run.close(success=case_pass, extra=dict(
            failure=failure, capture_completed=success, native_fatal_self_branch=fatal,
            native_powered_off=native_powered_off,
            cue_checks=checks, cue_complete=bool(cue_pass and lifecycle['natural_completion']) if lifecycle else False,
            cue_lifecycle=lifecycle, capture_volume=run.machine.host_audio.snapshot()['volume'],
            cue_cases=run.cue_cases, repeat=args.repeat,
            source_unchanged=capture_hashes() == before,
            cue_requests=sum(e['name'] == 'key_request' and e['regs'][0] == 1 for e in run.requests),
            cue_terminal=stream, context=args.context, contact=args.contact,
            original_probe_bytes={hex(pc): value.hex() for pc, value in run.proof.items()},
            acoustic_claim='approximate model; this trace does not establish physical equivalence'))
        if checks:
            audio = report['final']['host_audio']
            clips = cue_clips(audio, run.baseline_pcm_frames)
            nonzero = False
            if audio['wav_path'] and clips:
                with wave.open(audio['wav_path'], 'rb') as recording:
                    if (recording.getnchannels(), recording.getsampwidth(), recording.getframerate()) != (1, 2, 22050):
                        raise RuntimeError('Native cue capture PCM shape changed')
                    for clip in clips:
                        if (type(clip['wav_start_frame']) is not int or type(clip['frames']) is not int
                                or not 0 <= clip['wav_start_frame'] <= recording.getnframes()-clip['frames']
                                or clip['frames'] <= 0 or clip['sample_rate'] != 22050):
                            raise RuntimeError('Native cue capture PCM bounds changed')
                        recording.setpos(clip['wav_start_frame'])
                        pcm = recording.readframes(clip['frames'])
                        if len(pcm) != clip['frames']*2:
                            raise RuntimeError('Native cue capture PCM extent changed')
                        nonzero |= any(pcm)
            checks['nonzero_pcm'] = nonzero
            lifecycle['target_sound_observed'] &= nonzero
            for case in run.cue_cases:
                case_nonzero = False
                if audio['wav_path']:
                    with wave.open(audio['wav_path'], 'rb') as recording:
                        for clip in case['clips']:
                            recording.setpos(clip['wav_start_frame'])
                            case_nonzero |= any(recording.readframes(clip['frames']))
                case['checks']['nonzero_pcm'] = case_nonzero
                case['lifecycle']['target_sound_observed'] &= case_nonzero
            cue_pass = all(checks.values()) and cue_cases_pass(run.cue_cases, args.repeat)
            case_pass = success and not fatal and cue_pass
            report['cue_complete'] = cue_pass and lifecycle['natural_completion']
            report['success'] = success and not fatal and cue_pass
            write_json(args.output / 'report.json', report)
        print(f"capture_completed={success} native_fatal={fatal} failure={failure} "
              f"time={report['final']['time']} report={args.output / 'report.json'}", flush=True)
    return 0 if case_pass else 1


if __name__ == '__main__':
    raise SystemExit(main())
