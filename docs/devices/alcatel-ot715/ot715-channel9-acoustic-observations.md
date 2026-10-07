# OT715 channel 9: independent acoustic constraints

The follow-up investigation rechecked that the external ringtone pack's
`build_status.json` is `complete` and its manifest is present before analysis.
These observations use `ot715-ringtones-field-001`, category
`hardware_field_recording`, acoustic-output scope, original SHA-256
`cc28b7c9470ebf16422cfdf0b8a27b3be5fcf89440b60887841559e11a4fab83`.
The source, mono conversion, exact-slice audit, alignment caveats and separate
C-button/Drum provenance are documented in [the field-evidence note](ot715-ringtone-field-evidence.md).

The selectors below come from original decoded channel 9 commands with no
preceding program command, rather than from playlist names. This acoustic
note does not establish their internal instrument identity. The continuation's
separate [original-tool/firmware mapping investigation](ot715-rom-percussion-selection.md) supplies that identity;
the acoustic measurements independently constrain the result. Playlist
**Claps** therefore remains a supplied label even though its authentic selector
is 49, and **Tada** remains a supplied label for selector 38.

The mapping source `alcatel-ot715-pc-suite-exportseq-2002` is
`manufacturer_converter_observation`, converter SHA-256
`73eb9c16b914cbed85e2cbe62adc5c9bb7670ca5529ac3915c50b3929e27d7a4`.
Its exact matching map/descriptors in `ot715-kk188451-original-image` are
`firmware_observation`, image SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Selector 81 maps to preset 17, engine 2, synthesis pitch 101; selectors 38 and
49 map to presets 19/10, engine 3, fixed pitches 0/12. These authentic resolved
pitches are separate from the original selector operand and are not claims
about the strongest acoustic frequency. In particular no conventional GM
instrument name was substituted for the original data.

| Child evidence | Original unselected channel 9 selectors, one section | Acoustic inspection scope |
| --- | --- | --- |
| `#24_ding` | 81 once, gate 320 ticks at 1302 microseconds/tick | Two repeated events, early/late modal spectra and partial envelopes |
| `#25_tada` | 38 three times at ticks 0,48,72, gates 47,23,23 at 5208 microseconds/tick | Two three-event groups, broad-band spectral structure and attack landmarks |
| `#28_claps` | 49 once, gate 5 ticks at 83333 microseconds/tick | Two repeated events, broad-band spectral structure and attack landmarks |
| `#02_latinos` | 67 twice, 68 25 times, 81 28 times | Held-out selector 81 with overlapping melodic notes; not isolated hardware stems |
| `#03_zouk` | 36 24 times, 37 36 times, 42 31 times, 46 six times | Original selector inventory; acoustic routing/missing-part result still uncertain |
| `#05_reggae` | 37 five times, 42 19 times | Original selector inventory; acoustic routing/missing-part result still uncertain |
| `#09_bass` | 36 eight times, 42 23 times, 47 twelve times, 68 eight times | Original selector inventory; acoustic routing/missing-part result still uncertain |

## Modal constraints for selector 81

Selected harmonic/timing PNGs for Ding, Tada, Claps and Latinos were inspected
with the image tool. Numerical measurements use the original WAV and preserved
stereo decode. Complete periodic-Hann windows contain no padded edge frames.
Zero padding only interpolates the finite-window spectrum; it does not establish
the accuracy of the decimal peak positions below. NPZ PSD data were opened with
`allow_pickle=False`. No listening result or source-separation result is claimed.

| Reference window, seconds from annotated clip start | Dominant modal lines | Additional lines and relation to strongest mono line |
| --- | --- | --- |
| Ding [0.80,0.98], [2.12,2.30] | About 3069.0 and 3646.2–3646.4 Hz | 3534.9 Hz about -13 dB, 4353.3 Hz about -22 dB, 2793.5–2793.6 Hz about -28 dB |
| Ding later [1.04,1.16], [2.36,2.48] | Same 3069.0 line; 3646 about -7 dB versus -3 dB earlier | 3535 about -15 to -16 dB; 4353 about -26 dB |
| Latinos held-out [1.13,1.21] | About 3068.9 and 3646.4 Hz | 3534.9 and 4353.3 Hz also present; lower melodic families overlap |

The first Latinos selector 81 event starts at original tick 96, 0.249984 seconds
after its section origin. Its matched field window contains the same modal
family as Ding, despite different volume, gate and concurrent melody. This
supports a shared selector resource. It does not justify a per-ringtone model,
prove a physical voice count from spectral lines, or identify a waveform ROM.

The weak 2793-Hz line is present in each original recording channel. In Ding
[0.80,0.98], it is about -34 dB relative to channel 0's strongest line and -21 dB
in channel 1; the repeated window gives about -35/-23 dB. Mono averaging loses
only about 1–2 dB at this line relative to mean original-channel power, while
3069 Hz loses about 4.6 dB. Early 30–40-ms windows beginning at 0.745,0.755 and
0.780 seconds retain a weak 2793-Hz neighborhood, about -25 to -29 dB in mono.
It is therefore neither absent nor a strong attack hidden by downmix. The
2144-Hz neighborhood remains weak (-38 to -58 dB in the selected mono windows),
without a stable specific 2144-Hz peak. Different original-channel levels show
why absolute modal amplitudes cannot safely be treated as DSP coefficients.

Forty-ms periodic-Hann complex projections, advanced by 10 ms, compare the
same partials through [0.80,1.12] and [2.12,2.44], before the sharp cutoff.
Linear fits to log amplitude give an acoustic 3646-Hz decay time of about
0.47–0.50 seconds (R² 0.90–0.93), and 4353-Hz decay about 0.42–0.46 seconds
(R² about 0.93). The 3069-Hz line is approximately sustained; an exponential fit
has R² only 0.01–0.06 and its long fitted decay is rejected as unreliable.
These are field-output envelope constraints, including unknown capture/room
response, not recovered envelope coefficients. They support checking a
preserved first mode with faster other modes rather than fitting one common
exponential decay to the whole sound.

Relative modal envelopes provide an additional comparison without fitting
capture gain. The measured log-amplitude slope of 3646/3069 is about -1.86 and
-2.07 per second in those two windows (R² 0.978/0.985). Interpreting the authentic
Q15 pole words with the manufacturer's 8000-Hz preview rate predicts -2.20 per
second. The second-window 3535/3069 slope is -1.224 versus -1.221 predicted;
the first window is less consistent (-0.944, weaker fit). Under the proposed
8000-Hz image relation, 4353/3069 slopes of -2.03/-2.30 bracket the same -2.20
prediction as 3646/3069. A common multiplicative time-varying gain cancels in
these ratios under that comparison assumption. This corroborates relative pole
relationships without measuring a hardware clock or fitting gain/poles. The
8000-Hz image interpretation and physical envelope initialization remain
uncertain; the field recording is not a DSP specification.

## Selectors 38 and 49, and local event timing

Tada's selected 60–100-ms raw windows show a component around 1700 Hz plus broad
structure around 2450–2600 and 3200–3600 Hz. Claps has broad structure around
2450 and 3200–3600 Hz whose individual local maxima vary between windows and
repetitions. These do not support treating the entire sound as a single pitched
note or transposing the old two-mode placeholder by its MIDI-like key number.
The selected mixtures have about 70–85% (Tada) and 87–93% (Claps) of their measured
300–12000-Hz power in 2–4 kHz. Shared capture/speaker weighting and codec effects
could contribute substantially: these fractions constrain comparisons, not a
runtime equalizer or exact DSP filter table. There is no verified noise interval,
and weak broad-band parts are not discarded as background.

Complete timing-PSD frames use the pack's Hann512/hop128 definition. Original
event order selects each search interval; acoustic onsets are 20%-of-local-band
maximum amplitude rises, linearly interpolated between frame centers. They are
landmarks for these matched events, not automatic note detection or intrinsic
ringtone boundaries. Conservative absolute onset uncertainty is at least 10 ms.

| Matched events | Reference landmarks/intervals | Original decoded event intervals | Implication |
| --- | --- | --- | --- |
| Ding repeats, 2500–4500-Hz band | Onsets about 0.7409/2.0388 s; interval 1.29787 s | 1.302 s | Ratio 0.9968; apparent -4.1-ms residual is below uncertainty |
| Tada three attacks, 7500–11500-Hz band | First group 0.9204,1.1723,1.2988 s; second 2.3318,2.5802,2.7122 s; local intervals 0.25187/0.12650 and 0.24840/0.13198 s | 0.249984/0.124992 s, section repeat 1.416576 s | Local residuals about +1.9,+1.5,-1.6,+7.0 ms; no demonstrated timebase correction |
| Claps repeats, 1000–4000-Hz band | Onsets about 0.5017/1.8333 s; interval 1.33157 s | 1.333328 s | Ratio 0.9987; apparent -1.8-ms residual is below uncertainty |

Here `tempo_ratio_emu_over_ref = delta_t_reference / delta_t_emulator`.
Positive ratios above one mean faster emulator events. The Tada short-interval
ratios range about 0.994–1.056, illustrating how millisecond onset uncertainty
can dominate a 125-ms interval; they are not evidence for a variable tempo.
The long between-group gap is also retained rather than warped away.

Ding's 20% band-amplitude cutoff occurs about 0.435–0.436 seconds after onset,
compared with its 0.41664-second commanded gate. Claps' last above-threshold
frame is about 0.401–0.407 seconds after onset, compared with its 0.416665-second
gate. Window response, acoustic decay and threshold choice limit these
comparisons; neither cropped clip length nor threshold extent is a new firmware
duration. No waveform stretching or resampling of the reference was used.

Raw numerical outputs and the short analysis scripts remain ignored at
`artifacts/devices/alcatel-ot715/ringtone-field-20261008/percussion-acoustic-measure.*`,
`percussion-envelope-measure.*` and `percussion-event-timing.*`.
The independent authentic-word/relative-envelope calculation is
`ding-ROM-ratio-decay.*` in that same ignored folder.
No acoustic derivative is a runtime input or an unconditional test fixture.

## Corrected renderer: source-stable final-v5

The source-stable `ringtone-followup-20261008/assets-final-v5/` run is the
current comparison candidate. Earlier `assets-final/` and `assets-final-v2/`
remain historical: the first had incorrect original-preview gain/filter
interpretations, and v2 could not render the long Zouk plan within its accounting
policy. Source-stable v3 retained linear host conversion; it is now a historical
comparison for the demonstrated conversion attenuation below. v4 changed source
during capture and is not used as final evidence. The corrected model uses actual ROM preset17/18 modal words, preset19
all-pole coefficients and the separate 235-sample ROM excitation basis.
Presets10/11/13/15/16 use original manufacturer converter parameters whose
matching handset blocks were not located; their application remains `model_fit`.
The [renderer provenance note](ot715-percussion-rendering.md) describes those
sources and model assumptions. No acoustic PCM, frequency-response fit or
per-ringtone correction was used to construct these parameters.

`scripts/compare_ot715_percussion_events.py` measures ten explicitly annotated
before/after, repeated and held-out windows. It rechecks complete-pack status,
original and child hashes, and child role; the regression-only Drum child is not
a fitting target. Numerical profiles use each WAV's own sample rate, complete
periodic-Hann windows and one window-mean removal for DC. FFT padding interpolates
the PSD. Declared nonoverlapping bands cover 20–11000 Hz; all lie strictly below
both inputs' Nyquist limits. No noise subtraction, EQ, phase reconstruction or
aggregate similarity score is used. The paired images use the same fixed STFT
definitions/scales described above and comparison gain 1; only the plot derivative
of emulator output is resampled. The unchanged raw reference is retained.

| Explicit reference/candidate windows, seconds | Measured reference | Old placeholder | Linear final-v3 | Current final-v5 | Interpretation |
| --- | --- | --- | --- | --- | --- |
| Ding [0.80,0.98] / [0.06,0.24] | Modal peaks about 3069/3646/3535/2793 Hz, relative peak PSD 0/-3.3/-13.3/-28.3 dB | Dominant 3520 Hz, original modal family absent | Same modal model as final-v5 | About 3069/3648/3536/2794 Hz, relative 0/-2.0/-9.9/-28.6 dB | Correct fixed modal family and hierarchy; remaining amplitude/capture differences prevent a complete timbral pass |
| Tada [0.94,1.04] / [0.02,0.12] | 2–4 kHz band 72.5% of declared 20–11000 Hz power; largest 300–4000 Hz peak about 1701 Hz; fraction within ±20 Hz of that peak 0.116 | 2–4 kHz 0%; peak about 696 Hz; peak fraction 0.847 | 2–4 kHz 31.7%; peak about 1758 Hz; peak fraction 0.067 | 2–4 kHz 50.8%; peak about 1758 Hz; peak fraction 0.054 | Broad energy restored through authentic preset19 coefficients; captured band balance remains different |
| Claps [0.54,0.66] / [0.04,0.16] | 2–4 kHz 88.8%; largest peak about 2451 Hz; peak fraction 0.367 | 2–4 kHz 0%; peak about 554 Hz; peak fraction 0.572 | 2–4 kHz 56.6%; largest peak about 3066 Hz; peak fraction 0.173 | 2–4 kHz 77.9%; largest peak about 3066 Hz; peak fraction 0.233 | Manufacturer preset10 replaces the pitched placeholder; broad/noisy structure remains approximate |

These band and concentration measures describe raw mixtures, not clean source
noise or an instrument classification. Changing peak positions in the broad
sounds are not matched fundamentals; no cents error is assigned to them.
The repeated Tada/Claps windows have about 72.2/93.0% reference power in 2–4 kHz,
versus 50.7/77.9% in current final-v5 (linear final-v3 gave 31.5/56.5%). Their reference RMS values are also considerably
above the fixed-gain emulator values. Unknown recording gain, AGC and speaker
response preclude deriving absolute handset gain from those differences. These
raw discrepancies are retained, rather than hidden by a fitted response model.

Ding's repeated window [2.12,2.30] retains the same modal hierarchy. The
held-out Latinos window [1.13,1.21], compared with final-v5 [0.309984,0.389984],
retains 3069/3535/3646/2793-Hz modes under simultaneous original melodic notes.
Their local peak differences are about 1–2 Hz and must be interpreted with the
finite 80-ms window and overlapping mixture. The captured 4353-Hz line is about
-22 dB in Ding and remains below about -90 dB in the model's Ding window. An
8000-Hz image of the 3646-Hz mode is a plausible comparison hypothesis from the
manufacturer preview, not a proven hardware clock or an implemented capture
artifact. No new mode or rate correction was invented to force that line.

The final-v5 numeric report, explicit pair annotations and fixed-scale images
are retained under ignored `ringtone-followup-20261008/comparison-percussion-final-v5/`
and `percussion-final-v5-pairs.json`. The ten comparisons preserve the matched
decoded event intervals above; original channel, selector, start/gate, velocity,
volume and timebase remain unchanged. Four development comparison tests
actually passed with NumPy/SciPy installed, covering weak modal energy,
gain-invariant band fractions, measured silent output, invalid bands and a band-edge peak denominator.

An independent conversion diagnostic localizes part of the final-v3 noise
band mismatch. Its raw 8000-Hz generator gives 2–4 kHz fractions 50.87% for the
matched Tada window and 77.88% for Claps. Bounded execution of the original
manufacturer converter independently gives 50.87/77.88% before conversion;
applying final-v3's linear host interpolation gives 31.68/56.63%, matching the
actual host captures 31.72/56.63%. Controlled sinusoidal probes measure that
linear conversion's attenuation at 3 kHz as -4.22 dB and at 3.5 kHz as -5.86 dB.
This is a demonstrated digital model-spectrum loss in host conversion, separate
from a field-derived coefficient fit. Analysis-only longer bandlimited
reconstruction retains 50.75/77.87% in those windows; it does not force the
field's 72.50/88.83% balance. Methods, hashes and original-preview results remain
ignored at `ringtone-followup-20261008/interpolation-investigation/`.
The affected final-v3 code is `ot715.percussion_synthesis.mix_percussion`.
Confidence is high for this measured conversion attenuation and original-tool
agreement; the physical handset reconstruction response remains unknown.
Current final-v5 bandlimited conversion gives 50.76/77.87% in those same two
windows, retaining the original-preview model balance with a finite Nyquist
transition. Independent before/after capture checks find only
Tada/Claps/Zouk/Reggae/Bass WAVs changed relative to v3; the other 19 SEQ and all
twelve VOX WAVs remain byte-identical. Every decoded command, descriptor,
resource body, timebase and output-frame count remains invariant. Protected
Drum's WAV is also identical to its original baseline, independently of this
noise-conversion change. The cross-version checks are retained at
`assets-final-v5/baseline-invariants.json` in the ignored follow-up folder.

The 8000-Hz model rate comes from the manufacturer converter, not the source
recording's 48000-Hz rate or a measured handset DSP clock. Removing known linear
attenuation can preserve the digital model's spectrum, but does not identify a
physical handset DAC/reconstruction filter. The weak 4353-Hz Ding image
hypothesis and remaining field-versus-model differences stay unresolved.

A separate amplitude check uses original native velocities 30/55 for Tada/Claps
and velocity 63 controls, normalizing channel volume to 127 and removing host
gain. Model RMS/peak are consistently about 0.3720 of the manufacturer preview,
the common model calibration `12000/32768 * 64/63`. After accounting for that
known common scale, RMS residuals are 0.0017–0.0033% and peaks agree within 0.014%.
This checks requested velocity behavior and argues against a separate
preset-specific amplitude-unit defect in those comparisons. It does not
recover handset output level, justify fitting capture AGC, or make absolute
acoustic amplitudes a pass. The calibration remains a model approximation;
the independent manufacturer result is not relabelled hardware measurement.
Inputs, rates, provenance and values are retained separately in
`interpolation-investigation/amplitude-check.json`.

## Independent per-voice energy audit

`scripts/audit_ot715_percussion_voices.py` rereads the external image and original
descriptors, verifies its image/source hashes against final-v5, and invokes the
actual configured percussion generator for each requested note at the original
absolute start, gate, velocity and volume. It retains the original score extent
and model release. This is an offline emulator contribution audit; it is not
hardware stem separation, physical DSP slot counting or native allocation proof.

| Original resource | Requested kit notes across original two passes | Nonzero independent contributions | Maximum error reconstructing actual kit mix |
| --- | --- | --- | --- |
| Ding.SEQ | 2 | 2 | 0 |
| Tada.SEQ | 6 | 6 | 0 |
| Claps.SEQ | 2 | 2 | 0 |
| Latinos.SEQ | 110 | 110 | 0 |
| Zouk.SEQ | 194 | 194 | 0 |
| Reggae.SEQ | 48 | 48 | 0 |
| Bass.SEQ | 102 | 102 | 0 |

All 464 requested kit notes have finite nonzero pre-mix energy. Their independent
sum exactly reconstructs the actual kit mixer in this run, with zero unexpected
silent voices and unchanged executing source. This rules out an offline silent
or discarded requested path in these resources. It does not prove that every
recorded acoustic part is present or correctly voiced, nor classify a weak part
as missing rather than masked. Full polyphonic timbre for Bass/Zouk/Reggae has
not been acoustically measured. Native routing, output acceptance, completion,
stop and state behavior are recorded separately in the field-status worksheet.
The bounded per-note report is ignored at
`ringtone-followup-20261008/voice-energy-final-v5/voice-energy.json`.

The separate source-stable `native-kit-final-v5/` trial performs eight physical
menu selections from the documented clean Sounds checkpoint: all seven kit
resources plus regression-only Drum. Each original descriptor is accepted and
its actual host PCM exactly matches its final-v5 offline render. Ding/Tada/Claps
reach natural original two-pass END/completion, with three completion replies.
The other five previews stop by bounded navigation/cancellation; their submitted
full-plan PCM is not proof of playback to the plan's end. All eight releases and
native cleanup requests complete, final state is idle with no error or pending
reply, and streaming/playback state roundtrips preserve guest state. Denied
access to five external reference roots records zero attempts. These native
lifecycle results remain separate from the raw acoustic discrepancies above.

Reproduction uses an external firmware file and newly created output directories:

[The portable comparison annotations](ot715-channel9-comparison-windows.json)
preserve all seven unique reference/event windows, original asset descriptors,
channel9 selectors, modal probes and local event correspondences used above.
The ten-pair numeric run compares the first three windows with both baseline
and current output, then uses four current repeat/held-out windows. Run the
portable seven-pair set once against each capture root to reproduce those ten
claims, with three additional baseline repeat/held-out comparisons. This JSON
contains relative candidate paths and is development annotation data; it is
never read by playback. The current-root seven-pair reproduction was actually
run successfully, and its seven profiles exactly match the current rows of the
ten-pair final-v5 report.

```powershell
# Python must have NumPy/SciPy and repository dependencies including Unicorn.
# Matplotlib is needed only for --plots. Select either a current or baseline root.
$env:OT715_COMPARE_CAPTURE='artifacts/devices/alcatel-ot715/ringtone-followup-20261008/assets-final-v5'
@'
import json, os
from pathlib import Path
rows=json.loads(Path('docs/devices/alcatel-ot715/ot715-channel9-comparison-windows.json').read_text())
for row in rows:
    row['candidate_wav']=str(Path(os.environ['OT715_COMPARE_CAPTURE'])/row['candidate_wav'])
Path('artifacts/devices/alcatel-ot715/my-percussion-pairs.json').write_text(json.dumps(rows,indent=2))
'@ | python -
python scripts/compare_ot715_percussion_events.py `
  --reference-pack C:/Portable/yt-dlp_win/ot715_ringtone_reference_mono `
  --pairs artifacts/devices/alcatel-ot715/my-percussion-pairs.json `
  --output artifacts/devices/alcatel-ot715/my-percussion-comparison --plots
python scripts/audit_ot715_percussion_voices.py `
  --firmware $env:OT715_FIRMWARE `
  --renders artifacts/devices/alcatel-ot715/ringtone-followup-20261008/assets-final-v5/renders.json `
  --output artifacts/devices/alcatel-ot715/my-percussion-voice-audit
```
