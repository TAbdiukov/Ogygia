"""Compare explicitly matched ringtone events against a complete mono field pack.

Development analysis only, requiring NumPy/SciPy (Matplotlib for --plots).
Pair windows/onsets and frequency-search centres are investigator annotations,
not an automatic note tracker. Resampling is confined to comparison plots;
frequency estimates use each original-rate WAV. No runtime synthesis is imported.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import platform

import numpy as np
from scipy.signal import resample_poly

from analyse_ot715_c_sound import load_wav, stft


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mono_window(path, interval):
    samples, rate = load_wav(path)
    if samples.shape[1] != 1:
        raise ValueError('Comparison WAVs must consistently contain one mono output channel')
    left, right = interval
    if not (0 <= left < right <= len(samples) / rate):
        raise ValueError('Explicit event window must lie inside its source WAV')
    start, end = round(left * rate), round(right * rate)
    if end - start < 32:
        raise ValueError('Event window is too short for a frequency comparison')
    return samples[start:end, 0], rate


def peak_frequency(samples, rate, centre, radius):
    """Local Hann/log-power interpolation; centre identifies a matched partial.

    Zero padding interpolates the spectrum, not its physical resolution. The
    caller must rule out harmonic/octave ambiguity and neighbouring voices.
    This estimator does not determine a mixture's fundamental or voice count.
    """
    if not (math.isfinite(centre) and math.isfinite(radius)
            and 0 < radius < centre and centre + radius < rate / 2):
        raise ValueError('Frequency search must be finite and strictly inside Nyquist')
    n = len(samples)
    if not np.isfinite(samples).all() or not np.any(samples != samples.mean()):
        raise ValueError('Frequency comparison requires finite nonzero AC energy')
    window = .5 - .5 * np.cos(2 * np.pi * np.arange(n) / n)
    fft_size = 1 << (n * 8 - 1).bit_length()
    power = np.abs(np.fft.rfft((samples - samples.mean()) * window, n=fft_size)) ** 2
    frequency = np.fft.rfftfreq(fft_size, 1 / rate)
    indices = np.flatnonzero((frequency >= centre - radius) & (frequency <= centre + radius))
    if len(indices) < 3:
        raise ValueError('Frequency search has too few interpolation bins')
    index = int(indices[np.argmax(power[indices])])
    if index in (indices[0], indices[-1]):
        raise ValueError('Peak is on the search boundary; inspect correspondence')
    a, b, c = np.log(np.maximum(power[index - 1:index + 2], 1e-30))
    denominator = a - 2 * b + c
    offset = .5 * (a - c) / denominator if denominator else 0
    return dict(frequency_hz=float((index + offset) * rate / fft_size),
        window_seconds=n / rate, unpadded_bin_spacing_hz=rate / n,
        estimator='periodic Hann, eightfold-or-greater FFT padding, log-power parabola',
        uncertainty='No automatic accuracy claim; inspect modulation, overlap and window sensitivity')


def timing_ratios(reference, emulator):
    if len(reference) != len(emulator) or len(reference) < 2:
        raise ValueError('At least two explicitly corresponding onsets are required')
    result = []
    for index in range(len(reference) - 1):
        ref, emu = reference[index + 1] - reference[index], emulator[index + 1] - emulator[index]
        if not (math.isfinite(ref) and math.isfinite(emu) and ref > 0 and emu > 0):
            raise ValueError('Corresponding onset times must be finite and strictly increasing')
        result.append(dict(interval=index, delta_t_reference=ref, delta_t_emulator=emu,
            tempo_ratio_emu_over_ref=ref / emu,
            unwarped_interval_error_seconds=emu - ref))
    return result


def plot_pair(reference, reference_rate, candidate, candidate_rate, path, gain):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    # Analysis-only resampling to the reference grid; input WAVs stay untouched.
    common = math.gcd(reference_rate, candidate_rate)
    candidate = resample_poly(candidate, reference_rate // common, candidate_rate // common) * gain
    fig, axes = plt.subplots(2, 2, figsize=(12, 7), constrained_layout=True)
    for row, (values, label) in enumerate(((reference, 'reference mono'),
                                          (candidate, 'emulator mono, comparison gain'))):
        for col, (n, hop, limit) in enumerate(((512, 128, 12000), (4096, 512, 4000))):
            spectrum = stft(values, reference_rate, n, hop)
            mask = spectrum['full_frame_mask']
            if not mask.any():
                axes[row, col].text(.1, .5, 'No complete analysis windows')
                continue
            power = 10 * np.log10(np.maximum(spectrum['psd_fs2_per_hz'][:, mask], 1e-30))
            axes[row, col].pcolormesh(spectrum['time_s'][mask], spectrum['frequency_hz'],
                power, shading='auto', vmin=-110, vmax=-10)
            axes[row, col].set(ylim=(0, limit), xlabel='Seconds from explicit window',
                ylabel='Hz', title=f'{label}; Hann {n}/{hop} at {reference_rate} Hz')
    fig.savefig(path, dpi=140)
    plt.close(fig)


def compare(pack, specification, output, *, plots=False):
    status = json.loads((pack / 'build_status.json').read_text(encoding='utf8'))
    if status.get('status') != 'complete' or not (pack / 'manifest.json').is_file():
        raise ValueError('Field evidence requires status=complete and manifest.json')
    manifest = json.loads((pack / 'manifest.json').read_text(encoding='utf8'))
    if sha(pack / manifest['original_file']) != manifest['original_sha256']:
        raise ValueError('Original field source differs from manifest SHA-256')
    pairs = json.loads(specification.read_text(encoding='utf8'))
    output.mkdir(parents=True, exist_ok=False)
    report = dict(source_id=manifest['source_id'], source_type=manifest['source_type'],
        source_sha256=manifest['original_sha256'], evidence_scope='acoustic output',
        mono_mapping=manifest['processing']['mono_mapping'], specification_sha256=sha(specification),
        tool_sha256=sha(Path(__file__)), python=platform.python_version(), numpy=np.__version__,
        analysis='explicit event correspondence; no sample MSE, EQ or time warping', pairs=[])
    for index, pair in enumerate(pairs):
        clip_id = pair['clip_id']
        if Path(clip_id).name != clip_id:
            raise ValueError('Clip must identify a pack child directory')
        clip = pack / 'clips' / clip_id
        hashes = manifest['files_sha256']
        for filename in ('clip.json', 'reference.wav'):
            key = f'clips/{clip_id}/{filename}'
            if key not in hashes or sha(clip / filename) != hashes[key]:
                raise ValueError('Clip derivative differs from its manifest SHA-256')
        child = json.loads((clip / 'clip.json').read_text(encoding='utf8'))
        if child['parent_source_id'] != manifest['source_id'] or child['parent_sha256'] != manifest['original_sha256']:
            raise ValueError('Clip provenance differs from the parent source')
        if child['role'] == 'regression_only' and pair.get('purpose') != 'regression':
            raise ValueError('Regression-only clips cannot be fitting targets')
        ref, ref_rate = mono_window(clip / 'reference.wav', pair['reference_interval_s'])
        candidate_path = Path(pair['candidate_wav'])
        emu, emu_rate = mono_window(candidate_path, pair['candidate_interval_s'])
        row = dict(annotation=pair, child_evidence_id=child['evidence_id'],
            reference_sha256=sha(clip / 'reference.wav'), candidate_sha256=sha(candidate_path),
            reference_rate=ref_rate, candidate_rate=emu_rate)
        if 'reference_partial_hz' in pair:
            reference_peak = peak_frequency(ref, ref_rate, pair['reference_partial_hz'], pair['search_radius_hz'])
            emulator_peak = peak_frequency(emu, emu_rate, pair['candidate_partial_hz'], pair['search_radius_hz'])
            row.update(reference_peak=reference_peak, emulator_peak=emulator_peak,
                cents_error=1200 * math.log2(emulator_peak['frequency_hz'] / reference_peak['frequency_hz']))
        if 'reference_onsets_s' in pair:
            row['timing'] = timing_ratios(pair['reference_onsets_s'], pair['candidate_onsets_s'])
        if plots:
            gain = pair.get('comparison_gain', 1)
            if not (math.isfinite(gain) and gain > 0):
                raise ValueError('Comparison gain must be one finite positive scalar')
            path = output / f'{index + 1:02d}-{clip_id}.png'
            plot_pair(ref, ref_rate, emu, emu_rate, path, gain)
            row['plot'] = str(path)
        report['pairs'].append(row)
    (output / 'comparison.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference-pack', type=Path, required=True)
    parser.add_argument('--pairs', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--plots', action='store_true')
    args = parser.parse_args()
    result = compare(args.reference_pack, args.pairs, args.output, plots=args.plots)
    print(f'Compared {len(result["pairs"])} explicitly matched event windows')


if __name__ == '__main__':
    main()
