"""Development-only partial comparison on explicitly matched IAL note windows.

Requires NumPy/SciPy; --plots also requires Matplotlib. Annotations establish
note correspondence and partial centres. This does not track a polyphonic
mixture, infer electrical duty, fit speaker EQ, or read references at runtime.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from compare_ot715_ringtone_events import mono_window, peak_frequency, sha


def partials(samples, rate, fundamental, count):
    n = len(samples)
    window = .5 - .5 * np.cos(2 * np.pi * np.arange(n) / n)
    fft_size = 1 << (n * 8 - 1).bit_length()
    amplitude = np.abs(np.fft.rfft((samples - samples.mean()) * window, n=fft_size))
    frequencies = np.fft.rfftfreq(fft_size, 1 / rate)
    radius = min(fundamental / 5, max(15, 2 * rate / n))
    result = []
    for harmonic in range(1, count + 1):
        centre = fundamental * harmonic
        # The capture's upper coded band is unsuitable for duty validation.
        if centre + radius >= min(rate / 2, 12000):
            break
        indices = np.flatnonzero(np.abs(frequencies - centre) <= radius)
        index = int(indices[np.argmax(amplitude[indices])])
        result.append(dict(harmonic=harmonic, peak_hz=float(frequencies[index]),
                           amplitude=float(amplitude[index])))
    if not result or result[0]['amplitude'] <= 0:
        raise ValueError('Nonzero matched fundamental is required')
    for row in result:
        row['db_relative_to_fundamental'] = 20 * math.log10(max(row['amplitude'], 1e-30)
                                                         / result[0]['amplitude'])
    for index, row in enumerate(result[1:-1], 1):
        if row['harmonic'] % 4 == 0:
            neighbours = (result[index - 1]['db_relative_to_fundamental']
                          + result[index + 1]['db_relative_to_fundamental']) / 2
            row['fourfold_depression_db_vs_adjacent_partials'] = (
                neighbours - row['db_relative_to_fundamental'])
    for row in result:
        row.pop('amplitude')
    return dict(window_seconds=n / rate, unpadded_bin_spacing_hz=rate / n,
                analysis_frequency_ceiling_hz=min(rate / 2, 12000),
                fft_padding=fft_size, peak_search_radius_hz=radius, partials=result)


def compare(pack, specification, output, *, plots=False):
    status = json.loads((pack / 'build_status.json').read_text(encoding='utf8'))
    if status.get('status') != 'complete' or not (pack / 'manifest.json').is_file():
        raise ValueError('Field evidence requires status=complete and manifest.json')
    manifest = json.loads((pack / 'manifest.json').read_text(encoding='utf8'))
    if sha(pack / manifest['original_file']) != manifest['original_sha256']:
        raise ValueError('Original source differs from manifest SHA-256')
    pairs = json.loads(specification.read_text(encoding='utf8'))
    output.mkdir(parents=True, exist_ok=False)
    report = dict(source_id=manifest['source_id'], source_sha256=manifest['original_sha256'],
                  source_type=manifest['source_type'], scope='acoustic output',
                  mono_mapping=manifest['processing']['mono_mapping'],
                  specification_sha256=sha(specification), tool_sha256=sha(Path(__file__)),
                  estimator='periodic Hann of complete annotated window; local padded FFT maxima',
                  uncertainty='Peak ratios include capture response, codec and background. Padding does not improve physical resolution. No phase or electrical waveform claim.',
                  pairs=[])
    for pair in pairs:
        clip_id = pair['clip_id']
        if Path(clip_id).name != clip_id:
            raise ValueError('Clip must identify a pack child directory')
        clip = pack / 'clips' / clip_id
        for name in ('clip.json', 'reference.wav'):
            if sha(clip / name) != manifest['files_sha256'].get(f'clips/{clip_id}/{name}'):
                raise ValueError('Clip derivative differs from its manifest SHA-256')
        child = json.loads((clip / 'clip.json').read_text(encoding='utf8'))
        if (child['parent_source_id'] != manifest['source_id']
                or child['parent_sha256'] != manifest['original_sha256']):
            raise ValueError('Clip provenance differs from the parent source')
        if child['role'] == 'regression_only':
            raise ValueError('Regression-only clips cannot be harmonic fitting targets')
        reference, ref_rate = mono_window(clip / 'reference.wav', pair['reference_interval_s'])
        candidate_path = Path(pair['candidate_wav'])
        candidate, emu_rate = mono_window(candidate_path, pair['candidate_interval_s'])
        ref_peak = peak_frequency(reference, ref_rate, pair['reference_partial_hz'], 20)
        emu_peak = peak_frequency(candidate, emu_rate, pair['candidate_partial_hz'], 20)
        count = pair.get('harmonic_count', 12)
        if type(count) is not int or not 2 <= count <= 31:
            raise ValueError('Harmonic count must be 2..31')
        row = dict(annotation=pair, child_evidence_id=child['evidence_id'],
                   reference_sha256=sha(clip / 'reference.wav'), candidate_sha256=sha(candidate_path),
                   reference_rate=ref_rate, candidate_rate=emu_rate,
                   reference_peak=ref_peak, candidate_peak=emu_peak,
                   cents_error=1200 * math.log2(emu_peak['frequency_hz'] / ref_peak['frequency_hz']),
                   reference=partials(reference, ref_rate, ref_peak['frequency_hz'], count),
                   candidate=partials(candidate, emu_rate, emu_peak['frequency_hz'], count))
        if plots:
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
            fig, axis = plt.subplots(figsize=(9, 4), constrained_layout=True)
            for key in ('reference', 'candidate'):
                values = row[key]['partials']
                axis.plot([v['harmonic'] for v in values],
                          [v['db_relative_to_fundamental'] for v in values], 'o-', label=key)
            axis.set(xlabel='Matched fundamental multiple', ylabel='dB relative to fundamental',
                     ylim=(-100, 20), xlim=(1, count), title=f'{clip_id}: {pair["stage"]}')
            axis.legend()
            path = output / f'{len(report["pairs"]) + 1:02d}-{clip_id}.png'
            fig.savefig(path, dpi=140)
            plt.close(fig)
            row['plot'] = str(path)
        report['pairs'].append(row)
    (output / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-pack', type=Path, required=True)
    parser.add_argument('--pairs', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--plots', action='store_true')
    args = parser.parse_args()
    result = compare(args.reference_pack, args.pairs, args.output, plots=args.plots)
    print(f'Compared {len(result["pairs"])} explicitly matched partial families')


if __name__ == '__main__':
    main()
