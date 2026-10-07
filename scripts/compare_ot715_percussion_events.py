"""Development-only spectral constraints on explicitly matched mono events.

Requires NumPy/SciPy; --plots also requires Matplotlib. Pair annotations select
windows, bands and modal probes. This tool does not infer instruments, notes,
voice count, noise origin or a DSP clock, and is never imported by playback.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from compare_ot715_ringtone_events import compare as compare_events, mono_window, sha


DEFAULT_BANDS = ((20, 300), (300, 1000), (1000, 2000), (2000, 4000),
                 (4000, 8000), (8000, 11000))


def spectral_profile(samples, rate, bands, *, modal_probes=(),
                     concentration_band=(300, 4000), peak_radius=20):
    """Raw periodic-Hann PSD and explicit band/probe measurements.

    Complete input windows have no padded edges; FFT padding interpolates only.
    One window-mean subtraction removes DC, without background subtraction.
    Relative powers do not identify source-separated voices or clean noise.
    A silent candidate has measured zero power and undefined power fractions.
    """
    samples = np.asarray(samples, dtype=float)
    if (type(rate) is not int or rate <= 0 or samples.ndim != 1
            or len(samples) < 32 or len(samples) > 2 * rate
            or not np.isfinite(samples).all()):
        raise ValueError('Profile requires a finite mono window of 32 samples through two seconds')
    bands = tuple(tuple(b) for b in bands)
    last = 0
    for lo, hi in bands:
        if not (math.isfinite(lo) and math.isfinite(hi)
                and last <= lo < hi < rate / 2):
            raise ValueError('Bands must be ordered, nonoverlapping and strictly inside Nyquist')
        last = hi
    if not bands or not (0 < peak_radius < concentration_band[0]
            < concentration_band[1] < rate / 2):
        raise ValueError('Concentration band and peak radius must lie inside Nyquist')
    n = len(samples)
    window = .5 - .5 * np.cos(2 * np.pi * np.arange(n) / n)
    fft_size = 1 << (n * 8 - 1).bit_length()
    frequency = np.fft.rfftfreq(fft_size, 1 / rate)
    power = np.abs(np.fft.rfft((samples - samples.mean()) * window, n=fft_size)) ** 2
    power /= rate * np.sum(window ** 2)
    power[1:-1] *= 2
    spacing = rate / fft_size

    def band_power(lo, hi):
        return float(power[(frequency >= lo) & (frequency < hi)].sum() * spacing)

    rows = [dict(band_hz=[lo, hi], power_fs2=band_power(lo, hi)) for lo, hi in bands]
    total = sum(row['power_fs2'] for row in rows)
    for row in rows:
        row['fraction_of_declared_bands'] = row['power_fs2'] / total if total else None
    indices = np.flatnonzero((frequency >= concentration_band[0])
                             & (frequency < concentration_band[1]))
    index = int(indices[np.argmax(power[indices])])
    concentration_power = band_power(*concentration_band)
    concentration = (band_power(max(concentration_band[0], frequency[index] - peak_radius),
                                min(concentration_band[1], frequency[index] + peak_radius))
                     / concentration_power if concentration_power else None)
    probes = []
    for centre, radius in modal_probes:
        if not (math.isfinite(centre) and math.isfinite(radius)
                and 0 < radius < centre and centre + radius < rate / 2):
            raise ValueError('Modal probe must be finite and strictly inside Nyquist')
        local = np.flatnonzero(np.abs(frequency - centre) <= radius)
        peak = int(local[np.argmax(power[local])])
        maximum = float(power.max())
        probes.append(dict(annotated_centre_hz=centre, radius_hz=radius,
            band_power_fs2=band_power(centre - radius, centre + radius),
            local_maximum_hz=float(frequency[peak]) if maximum else None,
            local_maximum_on_search_boundary=bool(peak in (local[0], local[-1])) if maximum else None,
            peak_psd_db_relative_to_window_maximum=(10 * math.log10(max(float(power[peak]), 1e-30)
                                                   / maximum) if maximum else None)))
    return dict(window_seconds=n / rate, unpadded_bin_spacing_hz=rate / n,
        fft_padding=fft_size, psd_window_mean_removed=True,
        rms_fs=float(np.sqrt(np.mean(samples ** 2))),
        declared_band_power_fs2=total, bands=rows, modal_probes=probes,
        concentration_band_hz=list(concentration_band), peak_radius_hz=peak_radius,
        largest_peak_in_concentration_band_hz=float(frequency[index]) if concentration_power else None,
        power_fraction_around_largest_peak=concentration,
        caveat='Local maxima are not automatically fundamentals or separate voices; '
               'power includes capture response, background and codec effects. No EQ, '
               'noise subtraction, phase reconstruction or raw-waveform MSE.')


def compare(pack, specification, output, *, plots=False):
    # Reuse the source/child hashes, role guards, mono contract and fixed-STFT
    # plots. Numerical profiles below retain each WAV's actual decoded rate.
    report = compare_events(pack, specification, output, plots=plots)
    report.update(tool_sha256=sha(Path(__file__)),
        event_comparator_sha256=sha(Path(__file__).with_name('compare_ot715_ringtone_events.py')),
        profile_definition='Complete periodic Hann raw-window one-sided PSD; '
                           'explicit nonoverlapping band powers and caller-annotated probes. '
                           'No aggregate similarity score or automatic pitch/voice tracker.')
    for row in report['pairs']:
        pair = row['annotation']
        reference = pack / 'clips' / pair['clip_id'] / 'reference.wav'
        bands = pair.get('bands_hz', DEFAULT_BANDS)
        kwargs = dict(modal_probes=pair.get('modal_probes_hz', ()),
                      concentration_band=pair.get('concentration_band_hz', (300, 4000)),
                      peak_radius=pair.get('concentration_peak_radius_hz', 20))
        ref, ref_rate = mono_window(reference, pair['reference_interval_s'])
        emu, emu_rate = mono_window(Path(pair['candidate_wav']), pair['candidate_interval_s'])
        row['reference_profile'] = spectral_profile(ref, ref_rate, bands, **kwargs)
        row['candidate_profile'] = spectral_profile(emu, emu_rate, bands, **kwargs)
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
    print(f'Compared {len(result["pairs"])} explicitly matched event profiles')


if __name__ == '__main__':
    main()
