"""Bounded original-data OT715 ringtone renders and passive native diagnostics.

``assets`` renders admitted SEQ/VOX resources through their existing decoders
and host PCM sink. It is a decoder/render comparison, not a menu/transport test.
``native`` wraps the established physical-key preview tool without changing
guest state. It captures individual host submissions and register notes against
emulated time. No reference media are read or used as runtime sound assets.
All generated data must stay outside commits, normally under artifacts/.
"""
from __future__ import annotations

import argparse
from array import array
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True), encoding='utf8')


def write_wav(path, pcm, sample_rate):
    with wave.open(str(path), 'wb') as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sample_rate)
        stream.writeframes(pcm)


def pcm_metrics(pcm):
    samples = array('h')
    samples.frombytes(pcm)
    if sys.byteorder != 'little':
        samples.byteswap()
    total = sum(value * value for value in samples)
    return dict(frames=len(samples), sum_squares=total,
        rms=(total / len(samples)) ** .5 if samples else 0,
        peak=max((abs(value) for value in samples), default=0),
        saturated_samples=sum(value in (-32768, 32767) for value in samples),
        pcm_sha256=digest(pcm))


def source_identity():
    paths = sorted((ROOT / 'src').rglob('*.py')) + [Path(__file__).resolve(),
        ROOT / 'src/w5200/native/hooks.c']
    # Fingerprint the arithmetic image selected by the optional loader's path
    # priority without loading it merely to make a report. Its absence is a
    # valid Python-fallback configuration, never a zero or invented hash.
    candidates = (ROOT / 'src/phoneemu/native/w5200_native.dll',
                  ROOT / 'src/w5200/native/w5200_native.dll',
                  ROOT / 'build/native/w5200_native.dll')
    native = next((path for path in candidates if path.is_file()), None)
    if native is not None:
        paths.append(native)
    return dict(revision=subprocess.check_output(['git', 'rev-parse', 'HEAD'],
        cwd=ROOT, text=True).strip(), hashes={str(path.relative_to(ROOT)):
            digest(path.read_bytes()) for path in paths})


def preview_descriptor(source, format_id, repeats):
    """Observed native encoded-file preview shape, independent of labels."""
    return source.to_bytes(4, 'little') + bytes((1, format_id, 0, repeats, 255, 255, 1, 0))


def voice_metadata(score, sample_rate, *, source_body=None):
    """Requested/resolved events; host allocator is the independent-note model."""
    from ot715.approximate_synthesis import instrument_metadata
    from ot715.percussion_synthesis import metadata as percussion_metadata
    original_notes = None
    if source_body is not None:
        from inspect_ot715_ringtones import inspect_commands
        original_notes = inspect_commands(source_body)['notes']
        if len(original_notes) != len(score.notes):
            raise ValueError('Original command notes differ from the resolved render score')
    notes = []
    for index, note in enumerate(score.notes):
        requested = None if original_notes is None else original_notes[index]
        if requested is not None and any(requested[field] != getattr(note, field)
                for field in ('channel', 'pitch', 'velocity', 'start_tick', 'duration_ticks')):
            raise ValueError('Original command fields differ from the resolved render score')
        requested_program = None if requested is None else requested['program']
        resolution = ('original source commands not inspected' if requested is None else
            'explicit original instrument command' if requested_program is not None else
            'implicit channel state; OT-local decoder approximation')
        start_us = note.start_tick * score.tick_microseconds
        gate_us = (note.start_tick + note.duration_ticks) * score.tick_microseconds
        audible = bool(note.volume and note.velocity and note.duration_ticks)
        notes.append(dict(voice=index, **asdict(note), start_us=start_us, gate_us=gate_us,
            start_frame=round(start_us * sample_rate / 1_000_000),
            gate_frame=round(gate_us * sample_rate / 1_000_000),
            requested_program=requested_program, resolved_program=note.program,
            instrument_resolution=resolution,
            requested_volume=None if requested is None else requested['volume'],
            resolved_volume=note.volume,
            resolved_instrument=(instrument_metadata(note.program) if note.instrument is None else
                                 percussion_metadata(note.instrument)),
            decoded=True, dispatch_scope='offline score renderer',
            render_requested=audible, independent_voice_model=True,
            silent_reason=None if audible else 'zero volume/velocity/duration',
            termination='gate with model release, clipped at decoded score extent'))
    return notes


def assets(args):
    from inspect_ot715_ringtones import inventory
    from ot715.melody_resources import MelodyResources
    from ot715.sequence import decode_pitch_table
    from ot715.approximate_synthesis import render_approximate_sequence
    from ot715.vox_resources import VoxResources
    from ot715.vox_codec import decode
    from phoneemu.audio.codecs import fade_pcm_edges
    from phoneemu.audio.host import HostAudio

    raw = args.firmware.read_bytes()
    catalogue = inventory(raw)
    melodies, vox = MelodyResources(raw), VoxResources(raw)
    pitch_offset = 0x03FEA72A - 0x03A00000
    tuning = decode_pitch_table(raw[pitch_offset:pitch_offset + 24])
    args.output.mkdir(parents=True, exist_ok=False)
    before = source_identity()
    report = dict(schema=1, scope='offline original-resource decoder/render comparisons; '
        'not native request/transport/completion proof', source=before,
        firmware_sha256=digest(raw), channels=1, host_sample_rate=args.sample_rate,
        host_gain=args.gain, repeats=args.repeats,
        descriptor_provenance='encoded-file preview descriptor shape observed in original '
        'menu traces; individual resource requests must be verified separately',
        time_unit='SEQ integer ticks and microseconds; VOX encoded sample frames', resources=[])
    write_json(args.output / 'inventory.json', catalogue)
    for resource in melodies.resources:
        kind = resource.data[:4].decode('ascii')[1:]
        descriptor = preview_descriptor(resource.source, {'SEQ': 1, 'IAL': 0, 'VOX': 2}[kind], args.repeats)
        row = dict(filename=resource.filename, source=resource.source,
            resource_address=resource.address, resource_sha256=digest(resource.data),
            format=kind, descriptor_hex=descriptor.hex(), native_request_tested=False)
        report['resources'].append(row)
        output = args.output / resource.filename.replace('.', '_')
        if kind == 'IAL':
            row.update(status='native-register-capture-required', reason='Original ARM interpreter '
                'owns tone conversion/countdown; no independent offline IAL substitute is added')
            continue
        output.mkdir()
        host = HostAudio(dict(playback=False, sample_rate=args.sample_rate, volume=args.gain,
            keyclick_fallback=False), lambda *a, **kw: None, output)
        try:
            if kind == 'SEQ':
                plan = melodies.plan(descriptor, approximate=True)
                pcm = fade_pcm_edges(render_approximate_sequence(plan.score, args.sample_rate,
                    pitch_table=tuning), args.sample_rate)
                row.update(plan=plan.metadata(), score=plan.score.metadata(),
                    voices=voice_metadata(plan.score, args.sample_rate, source_body=plan.source_body))
                host.firmware_pcm_clip(pcm, args.sample_rate, channel='ot715-melody')
                if args.stems:
                    stem_metrics = []
                    for channel in sorted({note.channel for note in plan.score.notes}):
                        stem_score = replace(plan.score,
                            notes=tuple(note for note in plan.score.notes if note.channel == channel))
                        stem_pcm = render_approximate_sequence(stem_score, args.sample_rate,
                            pitch_table=tuning)
                        write_wav(output / f'channel-{channel}-premix.wav', stem_pcm, args.sample_rate)
                        stem_metrics.append(dict(channel=channel, **pcm_metrics(stem_pcm)))
                    row['debug_stems'] = dict(scope='emulator channel contributions before host gain; '
                        'not isolated hardware voices', metrics=stem_metrics)
            else:
                plan = vox.plan(descriptor)
                result = decode(plan.encoded_frames, plan.frame_flags)
                row.update(plan=plan.metadata(), decoder=result.metadata())
                host.firmware_pcm_clip(result.pcm, result.sample_rate, channel='ot715-vox')
            host.close()
            with wave.open(str(output / 'audio.wav'), 'rb') as capture:
                row.update(status='offline-rendered', capture=str(output / 'audio.wav'),
                    capture_metrics=pcm_metrics(capture.readframes(capture.getnframes())))
        except Exception as exc:
            host.close()
            row.update(status='blocked', error=str(exc))
        write_json(output / 'render.json', row)
        print(resource.filename, row['status'], flush=True)
    report['source_changed_during_run'] = before != source_identity()
    write_json(args.output / 'renders.json', report)
    return int(any(row['status'] == 'blocked' for row in report['resources']))


class NativeObserver:
    def __init__(self, machine, output):
        self.machine, self.output, self.events = machine, output, []
        self.original_emit = machine.host_audio._emit
        self.original_stop = machine.host_audio.stop
        self.original_finish = machine.host_audio.finish
        machine.host_audio._emit = self.emit
        machine.host_audio.stop = lambda channel: self.lifecycle('stop', channel, self.original_stop)
        machine.host_audio.finish = lambda channel: self.lifecycle('finish', channel, self.original_finish)

    def context(self):
        m = self.machine
        return dict(emulated_ticks=m.time, emulated_seconds=m.time * 3 / 5200,
            quanta=m.quanta, pc=m.cpu.reg(15), time_unit='board phases; 5200/3 per second')

    def lifecycle(self, action, channel, original):
        self.events.append(dict(event=action, channel=channel, **self.context()))
        return original(channel)

    def emit(self, pcm, *, source, channel, **details):
        m, row = self.machine, dict(event='pcm_submission', source=source,
            channel=channel, **self.context(), **details, **pcm_metrics(pcm))
        if channel == 'ot715-melody':
            stream = m.dsp_mailbox.guard.melody_stream
            plan = stream.plan()
            row.update(descriptor_hex=stream.descriptor.hex(), plan=plan.metadata(),
                score=plan.score.metadata(), voices=voice_metadata(plan.score, m.host_audio.sample_rate,
                    source_body=plan.source_body))
        elif channel == 'ot715-ial-tone':
            from ot715.tone import register_frequency
            tone = m.ial_tone
            row.update(descriptor_hex=None if tone.descriptor is None else tone.descriptor.hex(),
                register=tone.last_control, note_due=tone.note_due,
                frequency_hz=register_frequency(tone.last_control) if tone.last_control & 0x8000 else None)
        elif channel == 'ot715-vox':
            row.update(descriptor_hex=m.dsp_mailbox.guard.vox_stream.descriptor.hex())
        path = self.output / f'submission-{len(self.events):05d}.wav'
        write_wav(path, pcm, m.host_audio.sample_rate)
        row['capture'] = str(path)
        result = self.original_emit(pcm, source=source, channel=channel, **details)
        row['host_accepted'] = result
        self.events.append(row)
        return result

    def close(self):
        audio = self.machine.host_audio
        audio._emit, audio.stop, audio.finish = self.original_emit, self.original_stop, self.original_finish


def native(argv):
    import trace_ot715_ringtone_preview as preview
    original_init, original_close, old_argv = preview.Run.__init__, preview.Run.close, sys.argv
    observer = None
    before = source_identity()

    def initialize(run, *a, **kw):
        nonlocal observer
        original_init(run, *a, **kw)
        observer = NativeObserver(run.machine, run.output)

    def close(run, *a, **kw):
        if observer:
            write_json(run.output / 'native-audio-events.json', dict(schema=1,
                scope='passive original physical-key native preview; individual host submissions '
                    'at emulated time, no host wall-clock timing fitted',
                source=before, source_changed_during_run=before != source_identity(),
                host_sample_rate=run.machine.host_audio.sample_rate,
                host_gain=run.machine.host_audio.config['volume'], channels=1, events=observer.events))
            observer.close()
        return original_close(run, *a, **kw)

    preview.Run.__init__, preview.Run.close = initialize, close
    try:
        sys.argv = ['trace_ot715_ringtone_preview.py', *argv]
        return preview.main()
    finally:
        preview.Run.__init__, preview.Run.close, sys.argv = original_init, original_close, old_argv


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == 'native':
        return native(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('assets',))
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--sample-rate', type=int, default=22050)
    parser.add_argument('--gain', type=float, default=.25)
    parser.add_argument('--repeats', type=int, choices=(1, 2), default=2)
    parser.add_argument('--stems', action='store_true')
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error('Output must be a new directory; preserve earlier captures')
    return assets(args)


if __name__ == '__main__':
    raise SystemExit(main())
