"""Bounded development per-note pre-mix audit using original OT715 plans.

Requires NumPy. Firmware, render reports and generated audit output are external
inputs/ignored development artifacts. No field recording is read. Independent
emulator voice contributions are not isolated hardware recordings or DSP slots.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'scripts')]

from ot715.melody_resources import MelodyResources
from ot715.percussion_synthesis import metadata, mix_percussion
from ot715.sequence import decode_pitch_table
from render_ot715_ringtone_probe import source_identity


def audit(firmware, renders, output):
    report_input = json.loads(renders.read_text(encoding='utf8'))
    if report_input.get('source_changed_during_run') is not False:
        raise ValueError('Voice audit requires a source-stable input render report')
    raw = firmware.read_bytes()
    image_sha = hashlib.sha256(raw).hexdigest()
    if image_sha != report_input['firmware_sha256']:
        raise ValueError('Audit image differs from the render report')
    rate = report_input['host_sample_rate']
    if type(rate) is not int or not 8000 <= rate <= 96000:
        raise ValueError('Audit sample rate is outside the renderer contract')
    plans = MelodyResources(raw)
    offset = 0x03FEA72A - 0x03A00000
    tuning = decode_pitch_table(raw[offset:offset + 24])
    before = source_identity()
    if report_input['source']['hashes'] != before['hashes']:
        raise ValueError('Current executing source differs from the input render capture; rerender first')
    rows, voices_seen, evaluated_frames = [], 0, 0
    for resource in report_input['resources']:
        if resource['format'] != 'SEQ':
            continue
        plan = plans.plan(bytes.fromhex(resource['descriptor_hex']), approximate=True)
        if plan.filename != resource['filename']:
            raise ValueError('Original descriptor and reported resource differ')
        notes = tuple(n for n in plan.score.notes if n.instrument is not None)
        if not notes:
            continue
        count = round(plan.score.duration_us * rate / 1_000_000)
        voices_seen += len(notes)
        evaluated_frames += count * len(notes)
        if voices_seen > 1024 or evaluated_frames > 1_000_000_000:
            raise ValueError('Per-voice audit exceeds its bounded evaluation budget')
        reconstructed = np.zeros(count)
        voices = []
        for index, note in enumerate(notes):
            contribution = np.asarray(mix_percussion((note,), plan.score, rate,
                                                     pitch_table=tuning))
            if len(contribution) != count or not np.isfinite(contribution).all():
                raise ValueError('Actual generator returned invalid pre-mix contribution')
            reconstructed += contribution
            active = np.flatnonzero(contribution)
            requested = bool(note.volume and note.velocity and note.duration_ticks)
            identity = metadata(note.instrument)
            # Keep identities/provenance, not repeated authentic parameter arrays.
            for key in ('parameters', 'noise_basis'):
                identity.pop(key, None)
            voices.append(dict(voice=index, channel=note.channel,
                original_note_selector=note.pitch, decoder_program_context=note.program,
                start_tick=note.start_tick, duration_ticks=note.duration_ticks,
                volume=note.volume, velocity=note.velocity, instrument=identity,
                decoded=True, generator_invoked=True, render_requested=requested,
                nonzero_frames=len(active), first_nonzero_frame=int(active[0]) if len(active) else None,
                last_nonzero_frame=int(active[-1]) if len(active) else None,
                pre_mix_peak=float(np.max(np.abs(contribution))),
                pre_mix_sum_squares=float(np.dot(contribution, contribution)),
                fate='rendered_nonzero_independent_voice' if len(active) else
                     'unexpected_silence' if requested else 'original_zero_volume_velocity_or_gate',
                lifecycle_scope='Original absolute start/gate; model release; score extent clips tail. '
                                'Native transport/allocation/stop verified separately.'))
        actual = np.asarray(mix_percussion(notes, plan.score, rate, pitch_table=tuning))
        error = float(np.max(np.abs(reconstructed - actual)))
        if not math.isfinite(error) or error > 1e-9:
            raise ValueError('Individual contributions do not reconstruct the actual kit mixer')
        rows.append(dict(filename=plan.filename, descriptor_hex=plan.descriptor.hex(),
            original_body_sha256=hashlib.sha256(plan.source_body).hexdigest(),
            score_duration_us=plan.score.duration_us, tick_microseconds=plan.score.tick_microseconds,
            decoded_total_notes=len(plan.score.notes), audited_kit_notes=len(notes),
            actual_kit_mix_sum_squares=float(np.dot(actual, actual)),
            reconstructed_mix_max_abs_error=error, voices=voices))
    after = source_identity()
    changed = before != after
    unexpected = sum(v['fate'] == 'unexpected_silence' for r in rows for v in r['voices'])
    result = dict(schema=1, firmware_sha256=image_sha,
        tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        input_render_report_sha256=hashlib.sha256(renders.read_bytes()).hexdigest(),
        source=before, source_changed_during_run=changed, sample_rate=rate,
        scope='Actual offline configured independent kit-voice generator and wide pre-mix '
              'reconstruction; not source separation, hardware voice count or native DSP allocation.',
        resources=rows, audited_voices=voices_seen, evaluated_voice_frames=evaluated_frames,
        unexpected_silent_voices=unexpected, success=not changed and not unexpected)
    output.mkdir(parents=True, exist_ok=False)
    (output / 'voice-energy.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firmware', type=Path, required=True)
    parser.add_argument('--renders', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.firmware, args.renders, args.output)
    print(f'{len(result["resources"])} resources; {result["audited_voices"]} actual kit voices; '
          f'{result["unexpected_silent_voices"]} unexpected silent voices; '
          f'source_changed={result["source_changed_during_run"]}')
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
