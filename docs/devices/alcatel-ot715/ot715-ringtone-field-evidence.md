# OT715 ringtone acoustic field evidence, 8 October 2026

The supplied recording supports a shared IAL pitch-conversion correction and
also exposes SEQ instrument-routing and remaining timbre differences. Separate
manufacturer/firmware evidence now recovers channel 9's original instrument
selection. Acoustic evidence does not establish a new DSP clock or correct
sound for every catalogue entry.
The [46-entry status worksheet](ot715-ringtone-field-status.csv) keeps functional
coverage separate from acoustic comparisons. Blank numerical fields are unknown.
The [compact reviewer summary](ot715-ringtone-field-summary.csv) presents the
same 46 supplied labels with functional scope, acoustic status, pitch/timing,
missing-part limits and confidence; the detailed worksheet retains all hashes
and earlier stages.
The worksheet's `baseline_*`/`revised_*` fields preserve the first repair's
captures. `candidate1_*` retains a superseded continuation renderer;
`followup_*` records the subsequent instrument/waveform investigation. A
functional PCM capture is not an acoustic pass.

## Source and independent audit

The external pack is `C:/Portable/yt-dlp_win/ot715_ringtone_reference_mono/`.
Its `build_status.json` says `complete`, `manifest.json` exists, and README,
manifest, index, playlist and the initially blank triage worksheet were read
before analysis. The actual manifest source is:

| Field | Value |
| --- | --- |
| Source ID | `ot715-ringtones-field-001` |
| Category | `hardware_field_recording` |
| Scope | Recorded acoustic output; device/menu attribution supplied by the user |
| Byte-preserved original | `source_original.webm` |
| Original SHA-256 | `cc28b7c9470ebf16422cfdf0b8a27b3be5fcf89440b60887841559e11a4fab83` |
| Actual source audio | Opus, 48,000 Hz, stereo, one audio stream |
| Master | Float32 mono PCM, 48,000 Hz; 20,576,199 samples, 428.6708125 seconds |
| Mono mapping | `mono = 0.5*c0 + 0.5*c1` |
| Player/sample origin | Inferred offset 0 seconds; not independently verified player synchronization |

Independent checks passed all 702 manifest-listed hashes, and the original hash
also matches the separately supplied `ringtones.webm`. All 46 reference WAVs and
context WAVs are exact half-open sample slices of the master, with child evidence
IDs and parent hashes matching their metadata. All 92 PSD NPZ files were opened
with `allow_pickle=False`; complete-frame masks and their mean-spectrum CSVs
agree. The envelope CSVs agree with the generator's float64 cumulative waveform
power calculation. The 21,434 contiguous decoded-frame records total the master
sample count; maximum timestamp residual is 0.000500000000045 seconds, below the
pack's 0.003-second tolerance. Source container duration is 428.680 seconds,
which is not the decoded PCM extent.

The audit output and its analysis-only script are retained under ignored
`artifacts/devices/alcatel-ot715/ringtone-field-20261008/evidence-audit.*`.
No EQ, denoising, normalization, time warping or reference resampling was used.
An analysis-only float32 decode of the preserved stereo original agrees with the
master's arithmetic mean apart from 220 subnormal float32 samples, maximum
difference `1e-45` FS. Original channels were checked for possible cancellation;
the runtime mixer and voice semantics are not derived from recording channels.
Fixed-scale paired plots resample only the emulator comparison derivative to
48,000 Hz with `resample_poly` to use identical STFT windows/hops. Original
candidate WAVs retain their 22,050-Hz render rate; numerical peak estimates use
each WAV's own rate. The reference is never resampled, and no such conversion
changes the runtime tone clock or sequencer timing.

All 46 clips, images and numerical files are derivatives of this one session.
The user labels, including **Ratime**, **Fanfar** and **Suspens**, remain intact.
They do not establish composition, patch identity or format. `Ratime` has an
ordered-menu candidate matching firmware catalogue filename `Ragtime.SEQ`; the
two spellings are deliberately separate fields. The actual formats come from
firmware resource inspection: 24 SEQ, ten IAL and twelve VOX resources.

No background interval was annotated. No quiet tail was promoted to noise and
no noise-relative SNR or source-separation claim is made. Codec loss,
microphone/speaker/room response, gain/AGC and capture settings remain unknown.
The mono master does not imply monophonic synthesis.

## Comparison definitions and boundary limits

Emulator captures use the existing mono mixer at 22,050 Hz, signed16 PCM and
fixed host gain 0.25. Acoustic reference uses the supplied mono master. Pitch
analysis uses complete raw-WAV intervals with periodic Hann windows; zero
padding samples the finite-window spectrum more densely and does not improve
its underlying frequency accuracy. Peak frequencies below are rounded to the
precision useful for these windows, not the 0.183-Hz interpolated grid spacing.
They are matched partials or supported harmonic bases, not a tracker applied to
the complete polyphonic mixture.

The pack's timing STFT uses Hann 512/hop128 (10.667/2.667 ms); its longer view
uses Hann4096/hop512 (85.333/10.667 ms). Displays retain the fixed PSD scale
[-110,-10] dB re FS²/Hz. Incomplete padded edge frames are excluded. Selected
PNGs were visually inspected for Bip bip, Ring, Ring2, Ring3, Chimeshigh,
Chimeslow, Ding and Chordhigh; numerical measurements use WAV/NPZ/CSV data.
No listening result is claimed.

Original playlist intervals remain annotations. Matching acoustic onsets are
reported relative to those annotated clip starts, without changing the original
times or padding silence. The matched starts occur about 0.58 seconds into Bip
bip, 0.17 seconds into Ring2 and 0.55 seconds into Ring3. These offsets include
menu/annotation alignment and cannot be interpreted as DSP launch latency.
Adjacent clips and context are not scored as one continuous melody. In
particular the Chimes pair abuts other previews; the activity near their edges
is not assigned to additional firmware notes.

## Demonstrated IAL pitch mismatch

Native IAL executes the ARM interpreter and writes the tone register, separately
from SEQ DSP commands. Its missing factory resource1707 was supplied in the
baseline from the DSP C4..B4 tuning table using a provisional octave relation; see
[IAL firmware path and factory evidence](ot715-ial-tone.md). The recording
constrains that approximation; it is not an extraction of factory bytes.

| Child evidence | Explicit reference windows, seconds from annotated start | Matched acoustic structure | Baseline native tone frequencies | Conclusion and confidence |
| --- | --- | --- | --- | --- |
| `#37_bip_bip` | [0.65,0.78], [0.97,1.04], [2.42,2.53], [2.73,2.80] | Repeated family near 830.2, 1660.6, 2491.0, 3321.2 and 4151.7 Hz | 415.070 Hz for the matched G# command | Supported harmonic base near 830 Hz, roughly one octave above the baseline; high confidence in the output-frequency mismatch |
| `#39_ring2` | F# [0.185,0.225], [2.065,2.105]; G# [0.26,0.30], [0.41,0.45], [0.56,0.60], [2.14,2.18], [2.29,2.33] | F# family near 2966, 5930 and 8895 Hz; alternating G# family near 3323, 6646 and 9969 Hz | 1481.313 / 1661.554 Hz | Independent pitch classes support the same approximate factor two; high confidence in relative relation, lower confidence in sub-cent residuals |
| `#40_ring3` (held out) | D [0.59,0.625], [2.46,2.495]; E [0.65,0.685], [2.525,2.56]; F# [0.715,0.75], [0.91,0.945] | D family near 2349–2353 / 4701–4703 Hz; E 2637–2638 / 5274–5276 Hz; F# 2965 / 5930 / 8896 Hz | 1174.133 / 1318.994 / 1481.313 Hz | Held-out D/E/F# commands support the same relation; short 35-ms intervals and transition tails limit precision |

The Bip bip 415-Hz neighborhood is 69–85 dB below its strongest mono partial,
and is weak in each preserved original channel. The series includes odd
multiples of 830 Hz, so simply calling the strong 1661-Hz component the
fundamental would be unsupported. The lower 415-Hz generator hypothesis would
need essentially all its odd partials suppressed across repeated events; the
830-Hz base is better supported acoustically. This still does not identify the
physical oscillator architecture.

Ring2 demonstrates why the original channels matter: downmix reduces its
2966-Hz line by about 11 dB relative to mean original-channel power in the
selected F# windows. That line remains evident, while the 1481-Hz neighborhood
is weak in both channels. No phase correction, adaptive channel selection or
emulator stereo semantics were introduced. A missing part cannot be concluded
from the downmix alone.

The causal correction supported here is **one approximate factor-two relation
in the absent OT715 IAL1707 factory table**, with original pitch-class selection,
octave shifts, integer divider arithmetic and register writes retained. It is
`model_fit` informed by `hardware_field_recording` plus `firmware_observation`,
not recovered ROM data, a patent measurement, or a global emulator clock fix.
It applies by the authentic command path, not by ringtone title. The held-out
Ring3 results support generalization across notes. Timbre remains approximate.
For example, Bip bip's strong second harmonic belongs to the observed acoustic
family; the earlier filtered-triangle substitute mainly supplied odd harmonics.
Aligning the supported base frequency does not establish its waveform or
instrument fidelity. A missing harmonic is not proof of a dropped voice.
The continuation now uses a shared [quarter-duty waveform approximation](ot715-ial-waveform.md):
matched Bip/Film/Mozart windows and both original recording channels support
even harmonics with weak fourth-multiple partials. Its exact duty, phase and
amplitudes remain `model_fit`, and the retained raw comparisons expose the
substantial remaining capture/model differences.

`tone_resources.py` now changes that relation from multiplier 16 to multiplier 32
**before integer rounding**. The table remains twelve halfwords, derived as
`round(original_DSP_frequency_hz * 32)`: 8372,8870,9397,9956,10548,11175,11840,
12544,13290,14080,14917,15804. The twelve source frequencies at original
`03FEA72A` are `firmware_observation`; the multiplier 32 is `model_fit` with the
source/hash and fitted/held-out observations above. Integer divider quantization
means the resulting frequencies are not precisely twice every baseline register
frequency. The missing factory table, electrical waveform and absolute tuning
still remain approximations. `TUNING_POLICY=ot715-ial1707-field-octave-v1`
identifies the changed state policy; older states cannot silently retain the
previous cached factory tuning.

The final native replay now provides before/after captures of the first matched
event in each diagnostic resource, with accepted original commands, fixed host
gain and an active-note state roundtrip. Its source hashes remain unchanged:

| Child / matched first event | Reference line | Baseline line / rounded cents error | Revised line / rounded cents error |
| --- | --- | --- | --- |
| Bip bip | about 830.23 Hz | about 415.07 Hz / -1200 cents | about 830.35 Hz / approximately 0 cents |
| Ring2 F# | about 2967.5 Hz | about 1481.3 Hz / -1203 cents | about 2965.3 Hz / approximately -1 cent |
| Ring3 D (held out) | about 2352.5 Hz | about 1174.1 Hz / -1203 cents | about 2351.7 Hz / approximately -1 cent |

Ring2/Ring3 window sensitivity is several Hz and dominates the rounded small
residuals; these do not establish one-cent physical tuning accuracy. Raw
window definitions, hashes, interpolated values and same-STFT plots are in
ignored `ringtone-field-20261008/comparison-ial-final/comparison.json`.

## Timing is separate from pitch

Onsets were matched using 20%-of-local-band-maximum amplitude rises from
complete short-window PSD frames, with bands chosen from the traced command
order. Bip bip uses 1560–1760 Hz; Ring2 uses 8700–9100 / 9800–10200 Hz;
Ring3 uses 4500–4900 / 5100–5450 / 8700–9100 Hz. Search neighborhoods and all
landmarks are retained in `ial-reference-timing.json`; no flux peak is
automatically counted as a note. Same-pitch intervals reduce differing attack
response. Absolute onset uncertainty is conservatively at least 10 ms.

`tempo_ratio_emu_over_ref = delta_t_reference / delta_t_emulator`; positive
ratios above one mean faster emulator events. Native event times come from
board phases at 5200/3 phases per second, separately from host wall-clock time.

| Matched child | Reference same-pitch intervals | Native intervals | Median observed ratio | Corresponding repeat spacing / apparent residual |
| --- | --- | --- | --- | --- |
| Bip bip | 0.359926 / 0.359242 s | 0.360000 s | 0.99884 | Reference 1.763041–1.763725 s; native 1.763077 s; residual -0.04 to +0.65 ms |
| Ring2 | 0.145882–0.148145 s, twelve intervals | About 0.147692 s, including one-phase scheduling differences | 1.00015 | Reference 1.873190–1.874276 s; native 1.873269–1.873846 s; residual -0.66 to +1.01 ms |
| Ring3 | 0.192628–0.194252 s, twelve intervals | 0.193846 s | 1.00023 | Reference 1.864612–1.865616 s; native 1.865192 s; residual -0.59 to +0.43 ms |

These small apparent residuals are below conservative acoustic-onset
uncertainty. The two observed passes establish no significant uniform speed
error or drift in these diagnostic native IAL paths. They do not establish
long-sequence accuracy or wall-clock host performance for all previews. Correct
local timing alongside the octave mismatch argues against changing the shared
clock or stretching output audio.

## SEQ checks and instrument-routing follow-up

The first SEQ repair addressed a separate routing defect. Jazz's original
section contains no program-selection command before its channel0 notes92/93.
The baseline planner supplied decoder-only program8 for that missing initial
state, so the empirical startup model rendered its first modal line at four
times the melodic note frequency. The recording instead supports the melodic
pitch families. `melody_resources.py` resolved implicit melodic channels
to an **inferred MSEQ reset program0**, initially retaining the unresolved channel9
percussion policy and every explicit program command. It does not alter the
firmware section bytes, note pitches, gates or timebase.

This is a correction to the emulator's approximation policy, combining
`primary_manufacturer_format` inference for MSEQ reset/channel conventions, `firmware_observation`
of actual absent/present commands and `hardware_field_recording` of matched
output. It is not recovered DSP reset RAM or authentic instrument ROM. The
program0 timbre remains a parameterized approximation.

The manufacturer source is `alcatel-mseq-sp-000690-2000`, Alcatel SP-000690,
SHA-256 `b45019c0d6f684badd1962c234228f4cd28d18113a8cdc976b79fba17650bd5f`.
Its stated usual piano reset is a handset hypothesis, corroborated here rather
than treated as measured OT715 reset data. See the source link, exact format
sections and held-out observations in [melodic reset selection](ot715-melodic-reset-selection.md).
Existing patent-derived DSP/SEQ hypotheses remain a separate evidence category;
this manufacturer submission is not relabelled as a patent.

| Matched Jazz events (`#08_jazz`) | Reference complete raw interval | Reference line | Baseline modal line / error | Revised melodic line / error |
| --- | --- | --- | --- | --- |
| First upper note 92, with lower note 53 also sounding | [0.41,0.53] s | about 1661.2 Hz | about 6644.8 Hz / +2400 cents | about 1661.2 Hz / approximately 0 cents |
| Following upper note 93 | [0.59,0.71] s | about 1759.9 Hz | about 7040.0 Hz / +2400 cents | about 1760.0 Hz / approximately 0 cents |

The second-harmonic family and successive upper-note changes support those
event correspondences; these are not monophonic tracking results for the whole
mixture. The 120-ms Hann windows trade timing precision for spectral detail;
sub-cent output from interpolation is not an accuracy claim. Three matched
local intervals have apparent 2–5-ms residuals, without fitting tempo or warping
audio. Raw same-definition/fixed-scale comparisons and explicit window pairs
are in ignored `ringtone-acoustic-20261008/comparison-melodic-final/`.

Latinos and Reggae have independently held-out original sections with implicit
melodic channels. The first repair used program0 for those channels
and retained its former program8 placeholder for channel9. Before/after decoded channel, note pitch,
start, duration, velocity, volume and tick values were compared across all 24
SEQ resources and remain identical; revised captures use the same existing
render/mixer path. Held-out resolution support is not full timbre validation.
The CSV distinguishes explicit requested programs, baseline/revised resolved
programs and the unresolved/inferred initial-state policy for every asset.

A separate source-stable final Jazz replay now passes native stream and
playback-state roundtrips, captures 384044 accepted PCM frames, then completes
original C/close cancellation and cleanup to idle. All 148 notes have absent
explicit requested-program state and resolved program 0; no original program
command was invented. Its PCM SHA-256 is
`9eedbfbf8482ab227ec9586d107a80e7964e87985ea6075651d1bd9f4cb873c4`, identical
to the stable revised offline asset. The report records success with
`source_changed_during_run=false`. This provides an independent stable native
confirmation in addition to the qualified longer mixed-source trial below.

Firmware events and the recording distinguish SEQ from the IAL octave problem:

| Child evidence / actual commands | Measured acoustic observations | Supported conclusion / limitation |
| --- | --- | --- |
| `#22_chimeshigh`, program0 pitches84,88,91,96 | Matched selected windows contain strongest peaks near 1046.4,1318.2,1566.7,2092.5 Hz | Consistent with existing SEQ octaves; no common factor-two correction supported |
| `#23_chimeslow`, program0 pitches72,76,79,84 | Near 524.4,658.8,784.1,1046.6 Hz | Same conclusion over lower notes; 20–90-ms windows contain release overlap and are not hardware stems |
| `#30_chordhigh`, four simultaneous program0 notes74,78,81,84 | Repeated mixture has families near 588,740,880,1047 Hz and corresponding upper partials | All four requested pitch families are evident; consistent with overlapping notes, not an estimate of physical voice capacity from spectral-line count |
| `#24_ding`, channel9 pitch81, absent explicit program command; first-patch placeholder8 | Repeated [0.80,0.98] / [2.12,2.30] windows have strong inharmonic peaks near 3069 and 3646 Hz, weaker 3535 and 4353 Hz | The former startup-derived two-mode placeholder predicted about3520/8350 Hz; this demonstrated approximation mismatch did not identify a hardware patch or justify transposing every program8 note |

The first-patch captures used approximate parameterized program0/32/56/80
families and a separate empirical startup model for program8. Explicit melodic
program8 and the former channel9 placeholder8 occurred in different original
assets and notes. The continuation's [original percussion lookup](ot715-rom-percussion-selection.md)
now proves a separate channel9 selector map, descriptor preset, engine and fixed
synthesis pitch. The planner reads that authentic data from the external image;
the former channel9 placeholder is superseded. Rendering fidelity remains a
separate question, especially where full preset data/algorithms are unresolved.
The recording alone did not establish this architecture, and no title-based
instrument routing or per-ringtone correction table is used.

The bounded offline baseline decodes and renders all 24 SEQ and twelve VOX
resources through existing emulator decoders, voices and mixer. SEQ captures
retain per-channel debug pre-mix stems and note fate/energy metadata. These
are emulator stems, not isolated hardware voices. Functional rendering proves
requested paths can produce PCM; it does not prove every weak recorded part
is present or correctly voiced. Untested acoustic mixtures remain uncertain.
VOX format/codec identity comes from authentic resource and decoder evidence,
not from animal/speech-like labels or spectral shape.

The continuation's [channel 9 acoustic observations](ot715-channel9-acoustic-observations.md)
document matched Ding/Latinos modal families, original-channel checks and
Tada/Claps event timing separately. They constrain the newly investigated
instrument-selector path without fitting recording coloration into the DSP.

The source-stable final-v5 continuation renders all 24 original SEQ and twelve
VOX two-pass plans at the same mono rate/gain with the authentic channel9 map.
An independent per-note audit finds finite nonzero energy for all 464 requested
kit notes in Ding/Tada/Claps/Latinos/Zouk/Reggae/Bass. Their individual emulator
contributions exactly reconstruct the actual kit mixer. This rules out a silent
offline requested path in that run, without claiming hardware stems, physical
voice allocation, or complete acoustic part coverage.

Ten explicit before/after/repeated/held-out windows show the repaired Ding
modal family near 3069/3646/3535/2793 Hz and restored broad Tada/Claps structure.
The reference 4353-Hz Ding line and substantial Tada/Claps raw band/gain
differences remain unresolved. Neither a full timbral pass nor a new field-fit
filter is claimed. See the numeric tables, source categories and reproducible
comparison/voice-audit commands in [the channel9 acoustic note](ot715-channel9-acoustic-observations.md)
and the [renderer provenance note](ot715-percussion-rendering.md).
Original resource bytes, descriptors, decoded note fields, controls, timebases
and transport extents remain invariant. Relative to the first repaired assets,
exactly seven SEQ PCMs change; the other 17 SEQ and twelve VOX WAVs remain byte
identical. Drum's original WAV SHA-256 remains
`d2c37e03ac43781634a8c54b37b3e3b48a3a28d101c7ecdf73281b64d139fef7`.
The continuation also preserves the independently documented current ten-IAL
native register/render/stop trials and separate Bip repeat2 completion.
Its source-stable `native-kit-final-v5/` replay additionally accepts original
menu requests and matching host PCM for all seven kit resources plus Drum.
Ding/Tada/Claps complete their original two passes naturally; the other five
stop through bounded cancellation. Eight native releases/cleanups finish, both
streaming/playback state roundtrips preserve guest state, and final state is
idle with no pending reply or output error. Submitted full-plan PCM does not
prove that a cancelled plan played to its end. The worksheet retains those
per-entry completion flags and hashes.

## Drum and C-button provenance retained

Playlist **Drum**, 03:52–03:59, child `#27_drum`, is regression-only and was not
used to fit any coefficient. It is the original file resource `A307/Drum.SEQ`,
distinct from the generated held-C cue and its resource1709 path.

The prior pack is present separately in ignored
`artifacts/devices/alcatel-ot715/c-button-drum-20261007/reference/ot715_drum_reference/`.
Its source remains `ot715-c-drum-field-001`, `hardware_field_recording`, acoustic
output only; original WAV SHA-256 is
`eb6b89480322a8f4823e11a98feec1391338a8341c52c01953f3bc8d80788bec`.
All 27 of its manifest-listed hashes were rechecked successfully. Its original
stereo acquisition, fitted coefficients and lifecycle evidence are preserved in
[C-key sound evidence](ot715-c-key-sound.md). The ringtone capture neither
replaces nor independently confirms that earlier session.

## Per-ringtone coverage

The complete [CSV worksheet](ot715-ringtone-field-status.csv) contains all 46
supplied labels, child IDs, original annotations, candidate asset IDs/hashes,
actual formats, requested/resolved programs, polyphony, functional/native test
status and separate pitch/timing/timbre/missing-part findings. Native sweep and
revised comparisons are recorded separately; unmeasured acoustic rows are not
passes. The ordered-menu mapping uses
`(25 + playlist_index - 1) % 46`, anchored by the native Sounds index25 Escape
and the authentic contiguous catalogue. A frozen-source native sweep now
confirms every resource's actual menu index, encoded source ID and accepted
request, with no trap. Individual acoustic identity does not come from the
filename alone.

The baseline native sweep physically presses Down through all 46 menu entries
with 6000 board phases per preview. It observes nonzero accepted PCM for 45
entries. Zouk is **not** an audible native pass in this sweep: its transport is
still controlled after partial DATA and the bounded dwell cancels selection
before PCM submission. Its separate offline decoder/render baseline produces
nonzero PCM, so this observation does not by itself establish a missing voice.
A longer native replay separately emits 646299 Zouk PCM frames, after 143 native
DATA frames, with an accepted host submission and no output error. Its score
and PCM match the stable revised offline asset exactly. This supports bounded
prebuffer/launch delay rather than a demonstrated missing voice; it does not
make the shorter sweep an audible pass or prove complete playback. This
distinction is explicit in its CSV row.

Froglaughter, Chimeshigh and Chimeslow reach native idle in that bounded trial.
Other streams and IAL previews can be partial or cancelled when navigation
continues; accepted mixer energy is functional capture evidence, not complete
playback or acoustic fidelity. Reports and event traces are retained in ignored
`ringtone-acoustic-20261008/native-all46/`; production source hashes remained
unchanged throughout that baseline. The CSV records actual submission counts,
PCM frame counts, energy and the scope of the trial for each entry.

The longer Zouk/Latinos/Reggae/Jazz replay also completes four original
cancellation/cleanup lifecycles and ends idle. Its source-change audit is
**true** because `melody_resources.py` documentation was edited during the run;
the executable engine did not change, and all four captured scores/PCMs match
stable revised assets. This is retained as a qualified run, not silently called
frozen-source validation. It denies Python filesystem reads from both acoustic
pack trees with `FileNotFoundError`, records zero attempted reference accesses
and exits successfully; evidence remains unchanged on disk. The reference-free
runtime check therefore does not rely on playing a captured recording.

First-repair validation selections actually run include 379 OT tests and 283 shared/LG
tests, with zero skips in both selections, plus a separate 197-test sound/engine
selection, a 71-test metadata selection and focused five-test comparison/six-test probe selections, also
with zero skips. These selections overlap and are not summed into a fictitious
unique-test total. The OT selection includes the retained Drum/C-button sound,
transport, completion, reset/state and radio lifecycle regressions. All twelve
VOX and Drum.SEQ baseline/revised offline PCM hashes are identical. Acoustic
model correctness remains separate from these functional checks.

The continuation's protected C/Drum, IAL and related sound selection actually
ran 570 tests with zero skips or failures. Its final-v5 offline render additionally
denied five external reference roots and recorded zero attempted file opens,
metadata checks or directory listings. The percussion comparator's four tests
ran separately with NumPy/SciPy installed; the independent 464-note audit is a
reported generator check rather than a unit-test count. These scopes overlap
other selections and must not be summed as distinct test coverage.

Raw field recordings, decoded reference audio, plots, arrays, debug stems,
firmware, NVRAM and captures remain external or ignored development fixtures.
No derivative is a runtime synthesis asset or a normal-build dependency.

## Reproduce the investigation

Baseline production revision was `c98de62`; baseline source snapshots and raw
emulator captures were preserved before tuning. The new probe records the
executing source hashes, image hash, actual descriptors, original commands,
resolved patches, emulated ticks and output hashes. Its `assets` mode tests
decoding/rendering; its `native` mode executes physical-key menu selection,
original firmware, DSP transport, host output and cleanup. The original
inspector's VOX `playback_decode` annotation is historical; current codec and
render results are in the probe report. No recording is supplied to either mode.

Use external firmware and new output directories. These commands use the same
22,050-Hz mono output, gain0.25 and two-pass descriptor policy as the captures:

```powershell
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
$env:W5200_FIRMWARE='C:\firmware\w5200.bif'
.venv/Scripts/python.exe -X utf8 -O scripts/render_ot715_ringtone_probe.py assets `
  $env:OT715_FIRMWARE --sample-rate 22050 --gain 0.25 --repeats 2 --stems `
  --output artifacts/devices/alcatel-ot715/my-field-assets

# Fresh reset -> Escape initial selection -> Bip bip -> Ring2 -> Ring3.
.venv/Scripts/python.exe -X utf8 -O scripts/render_ot715_ringtone_probe.py native `
  $env:OT715_FIRMWARE --selection-steps=-10,2,1 --dwell-phases 5500 `
  --timing-mode deterministic --timeout 300 --no-probes --close-menu `
  --roundtrip-states --trace audio `
  --output artifacts/devices/alcatel-ot715/my-field-ial

# All46 original catalogue entries; bounded6000-phase dwell is not completion.
$ringtoneSteps=((1..46 | ForEach-Object { '1' }) -join ',')
.venv/Scripts/python.exe -X utf8 -O scripts/render_ot715_ringtone_probe.py native `
  $env:OT715_FIRMWARE `
  --checkpoint artifacts/devices/alcatel-ot715/my-field-ial/sounds.ppst `
  --checkpoint-stage sounds --selection-steps=$ringtoneSteps --dwell-phases 6000 `
  --timing-mode deterministic --timeout 600 --max-quanta 450000 --no-probes `
  --close-menu --trace audio --output artifacts/devices/alcatel-ot715/my-field-all46

# Longer Zouk/Latinos/Reggae/Jazz request, streaming and cancellation trial.
.venv/Scripts/python.exe -X utf8 -O scripts/render_ot715_ringtone_probe.py native `
  $env:OT715_FIRMWARE `
  --checkpoint artifacts/devices/alcatel-ot715/my-field-ial/sounds.ppst `
  --checkpoint-stage sounds --selection-steps=2,-1,3,3 --dwell-phases 18000 `
  --timing-mode deterministic --timeout 300 --no-probes --close-menu `
  --trace audio --output artifacts/devices/alcatel-ot715/my-field-melodic
```

For matched analysis, use an analysis Python with NumPy/SciPy and optionally
Matplotlib. Actual analysis used Python3.14.7, NumPy2.5.3, SciPy1.18.1 and
Matplotlib3.11.2. They are development-only dependencies. Run
`scripts/compare_ot715_ringtone_events.py --reference-pack <external_pack>
--pairs <explicit_pairs.json> --output <new_output> --plots`. The tool rejects
incomplete packs and changed original/clip hashes. It estimates only explicitly
matched partials at each WAV's original rate; candidate resampling is confined
to same-STFT plots. It excludes padded edge frames and keeps unwarped local
interval ratios. No reference resampling, waveform MSE, EQ or automatic
mixture-wide pitch/voice inference is performed.

For example, a revised Jazz note92 comparison uses this investigator annotation;
change only `candidate_wav` to the corresponding generated capture path:

```json
[
  {
    "clip_id": "08_jazz",
    "reference_interval_s": [0.41, 0.53],
    "candidate_wav": "C:/Projects/w5200emu/artifacts/devices/alcatel-ot715/my-field-assets/Jazz_SEQ/audio.wav",
    "candidate_interval_s": [0.03, 0.15],
    "reference_partial_hz": 1661.22,
    "candidate_partial_hz": 1661.22,
    "search_radius_hz": 10,
    "comparison_gain": 1,
    "reasoning": "Original upper note92 advances to93 while lower note53 remains; matched harmonic family, not a polyphonic pitch tracker."
  }
]
```

The other matched intervals, timing correspondences, source IDs and uncertainty
are recorded above and in the linked melodic-reset note. Private before/after
specifications are `ringtone-acoustic-20261008/pairs-melodic.json` and
`ringtone-field-20261008/pairs-ial.json`. Generated audio and plots remain in
those ignored investigation folders. Normal functional tests do not read them.

The379-test OT selection used:

```powershell
.venv/Scripts/python.exe -m pytest -p no:faulthandler `
  tests/test_ot715_c_sound.py tests/test_ot715_c_sound_state.py `
  tests/test_ot715_key_sound_cue_transport.py tests/test_ot715_dsp_sound_cleanup.py `
  tests/test_ot715_sound_completion.py tests/test_ot715_key_sound_stream.py `
  tests/test_ot715_key_sound_cleanup.py tests/test_ot715_tone.py `
  tests/test_ot715_tone_edges.py tests/test_ot715_tone_measurement.py `
  tests/test_ot715_ial_field_tuning.py tests/test_ot715_volume_update.py `
  tests/test_ot715_sound_deadline.py tests/test_ot715_ial.py `
  tests/test_ot715_ringtone_probe.py -q
```

That run preceded the final probe provenance clarification; the updated
six-test probe and the IAL/snapshot metadata checks were then rerun successfully
in a71-test selection. The separate five acoustic-analysis tests ran in the
analysis environment; default environments may skip them when NumPy/SciPy are
absent. The earlier shared selection's three missing-OT-firmware skips were
resolved by rerunning with both external-image variables:283 passed, zero skips.

## Final continuation regression, 8 October 2026

The final production source and rebuilt optional arithmetic helper were tested
with both external firmware images. The main suite's 8,350 collected cases ran
in four disjoint file partitions, whose union was checked against collection.
All four partitions completed within their bounds without production source
changes. The original results and subsequent exact-case reruns are retained;
this was not a single all-passing initial run.

| Coverage | Actual result |
| --- | --- |
| Initial four-partition main suite | 8,316 passed, 29 skipped, 5 failed |
| Three corrected OT assertions, original emulated budgets | 3 passed on exact-case reruns |
| Two unchanged LG preview cases, original deadlines, idle rerun | 2 passed |
| Final unique main-suite cases after those reruns | 8,321 passed, 29 skipped, zero unresolved failures |
| Three optional acoustic-analysis modules in the analysis environment | 27 passed, zero skipped |
| Combined unique coverage | 8,348 passed, 29 skipped, zero unresolved failures |

The three OT failures were stale whole-ROM assertions in the DSP boot, delayed
frame-timer and scheduler-observer tests. All preceding functional assertions
passed. Each failure also reproduced at archived pre-sound-patch HEAD
`b4f3bdb`, with its original test and budget. The existing factory fallback
deliberately supplies immutable virtual data in the erased last 8 KiB; these
tests now use the existing full virtual-NOR verification helper while retaining
physical-image equality. No boot, timer, scheduler, overlay or sound production
behavior was changed to satisfy them. The original 3,000/6,000-quanta budgets
and scheduler's 10,000 ticks with quantum 1,000 remain. See
[virtual factory validation](ot715-virtual-battery.md).

The two LG preview failures exhausted their existing host-wall diagnostic
deadlines while the CPU-heavy partitions and archived-baseline proofs competed.
Both unchanged exact tests passed sequentially after those jobs ended, in
93.44 seconds together. Neither LG production behavior nor any deadline was
changed. Composer completed all twelve steps; the ringtone trial completed
eight repaired-mode steps and confirmed the existing three-step strict-mode
diagnostic. The initial failures remain in the logs rather than being counted
as passes from the original run.

The 29 main-suite skips are 23 deliberately selected Python-backend cases for
native-only grouped-pending/sparse-hook exports, and six Windows symlink cases
blocked by host privilege (WinError 1314). Corresponding native export cases
ran. The normal environment also collection-skips three analysis modules when
NumPy is absent; all 27 of their cases ran separately with NumPy/SciPy and are
included only once in the combined count. No external-firmware check skipped
for a missing firmware variable.

Protected C-button/Drum completion, cleanup, retrigger, stop, state and IAL
regressions are included in this coverage, as are other device and unified
window tests. The final Drum PCM/WAV invariants and reference-absence native
trial are documented in [kit rendering](ot715-percussion-rendering.md).
Functional coverage remains distinct from the acoustic findings and unresolved
physical timbres in the two 46-entry tables above.

Reproduce the same suite serially with external images and the rebuilt helper;
serial execution avoids contention between firmware diagnostics with fixed
host-wall budgets:

```powershell
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
$env:W5200_FIRMWARE='C:\firmware\w5200.bif'
.venv/Scripts/python.exe -m pytest -p no:faulthandler tests -q -ra

# Optional analysis interpreter with NumPy/SciPy and pytest/Unicorn available.
C:/Python/python.exe -m pytest -p no:faulthandler `
  tests/test_ot715_c_sound_analysis.py `
  tests/test_ot715_percussion_comparison.py `
  tests/test_ot715_ringtone_comparison.py -q -ra
```

Actual partition manifests, collection, original failures, baseline proofs,
reruns and aggregate checks are development artifacts under
`artifacts/devices/alcatel-ot715/ringtone-followup-20261008/full-regression/`.
`coverage-final-verified.json` records the disjoint-union check and all outcomes;
the archived-baseline summary is separately retained under
`artifacts/shared/ot715-boot-timer-head-b4f3bdb/`. These logs and external inputs
are ignored, not build or ordinary-test dependencies.
