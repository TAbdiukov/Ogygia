#!/usr/bin/env python3.15
"""Compare explicitly selected acoustic/reference and emulator PCM features.

Development analysis only: no playback, source separation, noise profile,
automatic target attribution, timing fit, EQ, or runtime media generation.
Requires NumPy. Different candidate rates
require explicit --resample-candidate and --ffmpeg; the WAV is never rewritten.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import struct
import subprocess
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError:
    np = None

FLOOR = 1e-30


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_wav(path: Path) -> tuple[np.ndarray, int]:
    """Read bounded RIFF PCM/IEEE float without a codec or channel conversion."""
    if np is None:
        raise ValueError("This development analysis tool requires NumPy in its analysis environment")
    raw = path.read_bytes()
    if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(f"Not a RIFF WAV: {path}")
    chunks = {}
    pos = 12
    while pos + 8 <= len(raw):
        name, size = struct.unpack_from("<4sI", raw, pos)
        if pos+8+size > len(raw):
            raise ValueError(f"Truncated WAV chunk: {path}")
        if name in (b"fmt ", b"data"):
            if name in chunks:
                raise ValueError(f"Duplicate WAV {name!r} chunk: {path}")
            chunks[name] = raw[pos+8:pos+8+size]
        pos += 8+size+(size & 1)
    if b"fmt " not in chunks or b"data" not in chunks or len(chunks[b"fmt "]) < 16:
        raise ValueError(f"Missing WAV format/data: {path}")
    fmt = chunks[b"fmt "]
    tag, channels, rate, _, block, bits = struct.unpack_from("<HHIIHH", fmt)
    if tag == 65534:
        if len(fmt) < 40 or struct.unpack_from("<H", fmt, 16)[0] < 22:
            raise ValueError("Incomplete WAVE_FORMAT_EXTENSIBLE")
        valid_bits = struct.unpack_from("<H", fmt, 18)[0]
        if valid_bits not in (0, bits):
            raise ValueError("Packed valid-bit WAV formats are not supported")
        if fmt[26:40] != bytes.fromhex("000000001000800000aa00389b71"):
            raise ValueError("Unrecognized WAV subformat GUID")
        tag = struct.unpack_from("<H", fmt, 24)[0]
    if not (1 <= channels <= 32 and rate > 0 and bits % 8 == 0 and block == channels*(bits//8)):
        raise ValueError("Inconsistent WAV format fields")
    data = chunks[b"data"]
    if not data or len(data) % block:
        raise ValueError("Incomplete or empty WAV frames")
    if tag == 1 and bits == 8:
        values = (np.frombuffer(data, dtype=np.uint8).astype(np.float64)-128)/128
    elif tag == 1 and bits in (16, 32):
        values = np.frombuffer(data, dtype=f"<i{bits//8}").astype(np.float64)/(2**(bits-1))
    elif tag == 1 and bits == 24:
        b = np.frombuffer(data, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        values = ((v ^ 0x800000)-0x800000).astype(np.float64)/8388608
    elif tag == 3 and bits in (32, 64):
        values = np.frombuffer(data, dtype=f"<f{bits//8}").astype(np.float64)
    else:
        raise ValueError(f"Unsupported WAV encoding {tag}/{bits}")
    if not np.isfinite(values).all():
        raise ValueError("WAV contains non-finite samples")
    return values.reshape(-1, channels), rate


def interval(values, duration, name):
    start, end = map(float, values)
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration+1e-10):
        raise ValueError(f"{name} must satisfy 0 <= start < end <= {duration:.9f} s")
    return start, min(end, duration)


def channel(samples, one_based, name):
    if not 1 <= one_based <= samples.shape[1]:
        raise ValueError(f"{name} channel must be in 1..{samples.shape[1]}")
    return samples[:, one_based-1]


def stft(samples, rate, n, hop):
    window = .5-.5*np.cos(2*np.pi*np.arange(n)/n)
    padded = np.pad(samples, (n//2, n//2))
    frames = np.lib.stride_tricks.sliding_window_view(padded, n)[::hop]
    fft = np.fft.rfft(frames*window, axis=1)
    power = (np.abs(fft)**2/(rate*np.sum(window**2))).T
    power[1:-1] *= 2
    starts = np.arange(len(frames))*hop-n//2
    return {"frequency_hz": np.fft.rfftfreq(n, 1/rate), "time_s": (starts+n/2)/rate,
            "frame_start_sample": starts, "full_frame_mask": (starts >= 0) & (starts+n <= len(samples)),
            "psd_fs2_per_hz": power, "window_samples": n, "hop_samples": hop, "sample_rate_hz": rate}


def selected_frames(view, bounds):
    rate, n = int(view["sample_rate_hz"]), int(view["window_samples"])
    start = view["frame_start_sample"]/rate
    return view["full_frame_mask"] & (start >= bounds[0]-1e-12) & (start+n/rate <= bounds[1]+1e-12)


def spectrum_features(view, bounds, gain):
    mask = selected_frames(view, bounds)
    if not mask.any():
        raise ValueError(f"Selected interval contains no complete {int(view['window_samples'])}-sample STFT windows")
    f = view["frequency_hz"]
    mean = view["psd_fs2_per_hz"][:, mask].astype(np.float64).mean(axis=1)*gain**2
    peaks = [i for i in range(1, len(f)-1) if 100 <= f[i] <= 4000 and mean[i] > mean[i-1] and mean[i] >= mean[i+1]]
    chosen = []
    for i in sorted(peaks, key=lambda i: mean[i], reverse=True):
        if all(abs(i-j) >= 4 for j in chosen):
            chosen.append(i)
        if len(chosen) == 12:
            break
    total = float(mean.sum())
    return {"complete_windows_inside_explicit_interval": int(mask.sum()),
            "mean_power_db_fs2": float(10*np.log10(max(total*(f[1]-f[0]), FLOOR))),
            "peak_bins": [{"hz": float(f[i]), "psd_db_fs2_per_hz": float(10*np.log10(max(mean[i], FLOOR))),
                           "relative_to_largest_peak_db": float(10*np.log10(max(mean[i]/mean[chosen[0]], FLOOR)))} for i in chosen],
            "fraction_below_1800_hz": float(mean[f < 1800].sum()/total) if total else None,
            "fraction_1800_4500_hz": float(mean[(f >= 1800) & (f < 4500)].sum()/total) if total else None}


def timing_features(samples, rate, bounds, gain):
    start, end = math.ceil(bounds[0]*rate), math.floor(bounds[1]*rate)
    x = samples[start:end]*gain
    energy = np.cumsum(x*x)
    peak = float(np.max(np.abs(x)))
    n, hop = round(.010*rate), round(.002*rate)
    starts = np.arange(0, max(0, len(samples)-n+1), hop)
    starts = starts[(starts >= start) & (starts+n <= end)]
    rms = np.array([np.sqrt(np.mean((samples[s:s+n]*gain)**2)) for s in starts])
    centres = (starts+n/2)/rate
    peak_index = int(np.argmax(rms)) if len(rms) else None
    return {"rms_fs": float(np.sqrt(np.mean(x*x))), "absolute_peak_fs": peak,
            "first_sample_at_10pct_interval_peak_s": float((start+np.flatnonzero(np.abs(x) >= .1*peak)[0])/rate) if peak else None,
            "energy_quantile_times_s": {str(q): float((start+np.searchsorted(energy, q*energy[-1]))/rate) for q in (.05, .5, .95, .99)} if energy[-1] else {},
            "rms_window_samples": n, "rms_hop_samples": hop,
            "rms_peak_centre_s": float(centres[peak_index]) if peak_index is not None else None,
            "rms_peak_db_fs": float(20*np.log10(max(rms[peak_index], math.sqrt(FLOOR)))) if peak_index is not None else None,
            "rms_envelope_centres_s": centres.tolist(), "rms_envelope_fs": rms.tolist()}


def load_pack(path):
    manifest = json.loads((path/"manifest.json").read_text(encoding="utf-8"))
    annotations = json.loads((path/"annotations.json").read_text(encoding="utf-8"))
    for name, expected in manifest["files_sha256"].items():
        file = (path/name).resolve()
        if not file.is_relative_to(path.resolve()):
            raise ValueError("Pack manifest file escapes reference directory")
        if sha256(file) != expected:
            raise ValueError(f"Reference hash mismatch: {name}")
    if manifest["original_file"] not in manifest["files_sha256"]:
        raise ValueError("Original WAV must be included in the verified manifest hashes")
    samples, rate = load_wav(path/manifest["original_file"])
    return manifest, annotations, samples, rate


def resample_candidate(path, ffmpeg, rate, channels):
    command = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(path),
               "-map", "0:a:0", "-vn", "-sn", "-dn", "-ar", str(rate), "-c:a", "pcm_f32le", "-f", "f32le", "pipe:1"]
    result = subprocess.run(command, capture_output=True, check=True)
    values = np.frombuffer(result.stdout, dtype="<f4").astype(np.float64)
    if len(values) % channels or not np.isfinite(values).all():
        raise ValueError("Invalid comparison-only resampling output")
    return values.reshape(-1, channels), command


def section_features(view, selection, bounds, gain, offset=0):
    mask = selected_frames(view, selection) & (view["time_s"]+offset >= bounds[0]) & (view["time_s"]+offset < bounds[1])
    if not mask.any():
        return {"complete_frames": 0, "metrics": None}
    f = view["frequency_hz"]
    mean = view["psd_fs2_per_hz"][:, mask].astype(np.float64).mean(axis=1)*gain**2
    width = f[1]-f[0]
    total = float(mean.sum()*width)
    metrics = {}
    for low, high in ((0, 1800), (1800, 4500), (4500, 8000)):
        power = float(mean[(f >= low) & (f < high)].sum()*width)
        metrics[f"{low}_{high}_hz"] = {"power_db_fs2": float(10*np.log10(max(power, FLOOR))),
                                        "fraction_of_section_power": power/total if total else None}
    return {"complete_frames": int(mask.sum()), "metrics": metrics,
            "scope": "complete frames within selected source interval; frame centres within analyst section (window may extend beyond section)"}


def write_plots(output, arrays, report):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as error:
        raise ValueError("--plots requires Matplotlib in the analysis environment") from error
    for kind in ("attack", "resonances", "lowband"):
        values = arrays["attack" if kind == "attack" else "resonances"]
        panels = [("Hardware field recording (mixture)", values["reference_time_s"], values["reference_psd_fs2_per_hz"])]
        if "candidate_psd_fs2_per_hz" in values:
            panels.append((f"Emulator candidate ({report['candidate']['evidence_type']})", values["candidate_time_aligned_to_reference_s"], values["candidate_psd_fs2_per_hz"]))
        figure, axes = plt.subplots(len(panels), 1, figsize=(12, 3.8*len(panels)), squeeze=False)
        f = values["frequency_hz"]
        for axis, (title, times, power) in zip(axes[:, 0], panels):
            keep = f > 0 if kind == "resonances" else np.ones(len(f), dtype=bool)
            artist = axis.pcolormesh(times, f[keep], 10*np.log10(np.maximum(power[keep], FLOOR)),
                                     vmin=-130, vmax=-50, shading="auto", rasterized=True)
            if kind == "resonances":
                axis.set_yscale("log")
                axis.set_ylim(20, f[-1])
            else:
                axis.set_ylim(0, min(4000, f[-1]) if kind == "lowband" else f[-1])
            axis.set_xlim(*report["reference_interval_s"])
            axis.set(title=title, ylabel="Frequency (Hz)", xlabel="Aligned reference time (s)")
            figure.colorbar(artist, ax=axis, label="PSD (dB re FS²/Hz)")
        figure.tight_layout()
        figure.savefig(output/f"{kind}_comparison.png", dpi=140)
        plt.close(figure)
    figure, axis = plt.subplots(figsize=(12, 4))
    panels = [("Reference mixture", report["reference_timing"], 0)]
    if "candidate" in report:
        panels.append(("Candidate, single declared gain", report["candidate"]["timing"], report["candidate"]["explicit_time_offset_s"]))
    for name, timing, offset in panels:
        times = np.array(timing["rms_envelope_centres_s"])+offset
        levels = 20*np.log10(np.maximum(timing["rms_envelope_fs"], math.sqrt(FLOOR)))
        axis.plot(times, levels, label=name)
    axis.set(xlim=report["reference_interval_s"], ylim=(-100, 0), xlabel="Aligned reference time (s)", ylabel="10ms RMS level (dBFS)")
    axis.legend()
    figure.tight_layout()
    figure.savefig(output/"envelope_comparison.png", dpi=140)
    plt.close(figure)


def run(args):
    pack = args.reference_pack.resolve()
    output = args.output_dir.resolve()
    if output.is_relative_to(pack):
        raise ValueError("Output directory must be outside the reference pack")
    manifest, annotations, reference_samples, rate = load_pack(pack)
    reference = channel(reference_samples, args.reference_channel, "Reference")
    ref_bounds = interval(args.reference_interval or (0, len(reference)/rate), len(reference)/rate, "Reference interval")
    sections = {}
    for label, start, end in args.section or []:
        if label in sections:
            raise ValueError(f"Duplicate analyst section: {label}")
        bounds = interval((start, end), len(reference)/rate, f"Section {label}")
        if bounds[0] < ref_bounds[0] or bounds[1] > ref_bounds[1]:
            raise ValueError("Analyst sections must be inside the explicit reference interval")
        sections[label] = bounds
    report = {"source_id": manifest["source_id"], "source_type": manifest["source_type"], "evidence_scope": manifest["evidence_scope"],
              "reference_pack": str(pack), "reference_sha256": sha256(pack/manifest["original_file"]),
              "reference_annotations_unchanged": annotations, "reference_channel_one_based": args.reference_channel,
              "reference_interval_s": ref_bounds, "reference_interval_is_analyst_selection_not_source_identity": True,
              "analyst_section_intervals_reference_time_s": sections,
              "environment": {"python": sys.version, "numpy": np.__version__, "platform": platform.platform()},
              "reference_generation_environment_source_provided": manifest.get("tools"),
              "policy": "No target/noise attribution, SNR, denoising, listening, waveform loss, EQ, time warp or runtime assets.",
              "reference_timing": timing_features(reference, rate, ref_bounds, 1), "views": {}}
    candidate = None
    if args.candidate_wav:
        protected_outputs = {output/name for name in ("comparison.json", "attack_comparison.npz", "resonances_comparison.npz",
                             "attack_comparison.png", "resonances_comparison.png", "lowband_comparison.png", "envelope_comparison.png")}
        if args.candidate_wav.resolve() in protected_outputs:
            raise ValueError("An analysis output would overwrite the candidate input")
        if (args.candidate_interval is None or args.reference_interval is None
                or args.candidate_offset is None or args.candidate_evidence_type is None):
            raise ValueError("Candidate comparison requires explicit --candidate-interval, --reference-interval, --candidate-offset and --candidate-evidence-type")
        if not math.isfinite(args.candidate_offset) or not math.isfinite(args.candidate_gain) or args.candidate_gain <= 0:
            raise ValueError("Offset must be finite and the single candidate gain finite/positive")
        samples, candidate_rate = load_wav(args.candidate_wav)
        candidate_bounds = interval(args.candidate_interval, len(samples)/candidate_rate, "Candidate interval")
        overlap = (max(ref_bounds[0], candidate_bounds[0]+args.candidate_offset),
                   min(ref_bounds[1], candidate_bounds[1]+args.candidate_offset))
        if overlap[1] <= overlap[0]:
            raise ValueError("Explicitly aligned candidate/reference intervals do not overlap")
        command = None
        if candidate_rate != rate:
            if not args.resample_candidate or not args.ffmpeg:
                raise ValueError("Different rates require explicit --resample-candidate and --ffmpeg (comparison copy only)")
            samples, command = resample_candidate(args.candidate_wav, args.ffmpeg, rate, samples.shape[1])
        candidate = channel(samples, args.candidate_channel, "Candidate")
        report["candidate"] = {"path": str(args.candidate_wav.resolve()), "label": args.candidate_label,
                               "evidence_type": args.candidate_evidence_type,
                               "sha256": sha256(args.candidate_wav), "source_sample_rate_hz": candidate_rate,
                               "comparison_sample_rate_hz": rate, "channel_one_based": args.candidate_channel,
                               "explicit_interval_s": candidate_bounds, "explicit_single_gain": args.candidate_gain,
                               "explicit_time_offset_s": args.candidate_offset,
                               "aligned_interval_overlap_s": overlap,
                               "offset_convention": "reference_time = candidate_time + offset; no time scaling",
                               "comparison_only_resampling_command": command,
                               "timing": timing_features(candidate, rate, candidate_bounds, args.candidate_gain)}
    elif args.candidate_interval or args.candidate_offset is not None or args.resample_candidate:
        raise ValueError("Candidate settings require --candidate-wav")
    pending_outputs = {}
    for kind in ("attack", "resonances"):
        path = pack/f"ch{args.reference_channel}_{kind}.npz"
        with np.load(path, allow_pickle=False) as npz:
            view = {key: npz[key].copy() for key in npz.files}
        n, hop = int(view["window_samples"]), int(view["hop_samples"])
        if int(view["sample_rate_hz"]) != rate or n < 32 or hop < 1:
            raise ValueError("Reference STFT geometry disagrees with its WAV")
        regenerated = stft(reference, rate, n, hop)
        for key in ("frequency_hz", "time_s", "frame_start_sample", "full_frame_mask"):
            np.testing.assert_array_equal(view[key], regenerated[key], err_msg=f"Invalid reference STFT {key}")
        view["full_frame_mask"] = regenerated["full_frame_mask"]
        np.testing.assert_allclose(view["psd_fs2_per_hz"], regenerated["psd_fs2_per_hz"], rtol=2e-6, atol=1e-30)
        details = {"window": "periodic Hann", "window_samples": n, "hop_samples": hop,
                   "sample_rate_hz": rate, "bin_hz": rate/n, "hann_main_lobe_null_to_null_hz": 4*rate/n,
                   "psd_units": "FS^2/Hz; one-sided; no mean subtraction", "display_limits_db": [-130, -50],
                   "display_frequency_limits_hz": [0 if kind == "attack" else 20, rate/2],
                   "lowband_limits_hz": [0, min(4000, rate/2)] if kind == "resonances" else None,
                   "reference": spectrum_features(view, ref_bounds, 1)}
        details["sections"] = {label: {"reference": section_features(view, ref_bounds, bounds, 1)} for label, bounds in sections.items()}
        arrays = {"frequency_hz": view["frequency_hz"], "reference_time_s": view["time_s"],
                  "window_samples": n, "hop_samples": hop, "sample_rate_hz": rate,
                  "display_psd_limits_db": [-130, -50],
                  "reference_psd_fs2_per_hz": view["psd_fs2_per_hz"], "reference_full_frame_mask": view["full_frame_mask"],
                  "reference_selected_frame_mask": selected_frames(view, ref_bounds)}
        if candidate is not None:
            cv = stft(candidate, rate, n, hop)
            details["candidate"] = spectrum_features(cv, candidate_bounds, args.candidate_gain)
            for label, bounds in sections.items():
                details["sections"][label]["candidate"] = section_features(cv, candidate_bounds, bounds, args.candidate_gain, args.candidate_offset)
            arrays.update(candidate_time_aligned_to_reference_s=cv["time_s"]+args.candidate_offset,
                          candidate_psd_fs2_per_hz=cv["psd_fs2_per_hz"]*args.candidate_gain**2,
                          candidate_full_frame_mask=cv["full_frame_mask"], candidate_selected_frame_mask=selected_frames(cv, candidate_bounds))
        report["views"][kind] = details
        pending_outputs[f"{kind}_comparison.npz"] = arrays
    output.mkdir(parents=True, exist_ok=True)
    for name, arrays in pending_outputs.items():
        np.savez_compressed(output/name, **arrays)
    if args.plots:
        write_plots(output, {name.removesuffix("_comparison.npz"): arrays for name, arrays in pending_outputs.items()}, report)
    (output/"comparison.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-pack", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--reference-channel", type=int, default=1)
    parser.add_argument("--reference-interval", type=float, nargs=2, metavar=("START", "END"))
    parser.add_argument("--section", action="append", nargs=3, metavar=("LABEL", "START", "END"), help="Analyst section in aligned reference seconds; not a target/noise annotation")
    parser.add_argument("--candidate-wav", type=Path)
    parser.add_argument("--candidate-channel", type=int, default=1)
    parser.add_argument("--candidate-interval", type=float, nargs=2, metavar=("START", "END"))
    parser.add_argument("--candidate-offset", type=float)
    parser.add_argument("--candidate-gain", type=float, default=1)
    parser.add_argument("--candidate-label", default="user-specified emulator candidate; source identity not established by this tool")
    parser.add_argument("--candidate-evidence-type", choices=("firmware_observation", "model_fit", "tool_fixture"))
    parser.add_argument("--resample-candidate", action="store_true")
    parser.add_argument("--ffmpeg", type=Path)
    parser.add_argument("--plots", action="store_true", help="Optional comparison PNGs with exact shared scales (requires Matplotlib)")
    args = parser.parse_args()
    try:
        report = run(args)
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError, AssertionError) as error:
        parser.exit(2, f"Analysis failed: {error}\n")
    print(json.dumps({"report": str(args.output_dir.resolve()/"comparison.json"), "source_id": report["source_id"],
                      "candidate_compared": "candidate" in report}, indent=2))


if __name__ == "__main__":
    main()
