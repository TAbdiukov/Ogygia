# IAL harmonic-family approximation

The register oscillator in `src/ot715/tone.py` now uses one band-limited,
quarter-duty pulse approximation for all admitted native IAL previews. The
previous symmetric triangle omitted every even harmonic, while independently
matched acoustic note windows contain strong even partials. This change affects
only IAL host presentation. Original ARM note/rest order, factory pitch
conversion, divider frequency, native countdown, gain initialization,
completion and cancellation still own playback. The SEQ/C-button/Drum renderer
is separate.

## Evidence and limits

The acoustic parent is **ot715-ringtones-field-001**, classified
`hardware_field_recording`, with acoustic-output scope and original SHA-256
`cc28b7c9470ebf16422cfdf0b8a27b3be5fcf89440b60887841559e11a4fab83`.
The pack has `status=complete`; its manifest and derivative hashes are checked
by the comparison tool. Its original stereo Opus capture is retained. The
48,000-Hz mono master is the documented equal-channel average. Child clips and
the following windows are derivatives of that single capture session, not
independent recordings. The previous **ot715-c-drum-field-001** source remains
separate and was not a fitting target.

The note assignments come from original IAL commands and native register
traces, corroborated by the inspected harmonic plots; titles are lookup labels.
All times below are seconds from the annotated clip start. They identify
interior sustained windows, not intrinsic melody lengths or exact onsets.
Values use a periodic Hann over the complete selected window, padded FFT local
maxima and dB ratios to the matched first partial. Padding interpolates the
spectrum and does not improve its physical resolution. The short Ring windows
retain several-Hz frequency uncertainty.

| Child suffix | Window | Matched first partial, approximate Hz | Captured h2/h1, dB | Captured h4/h1, dB | h4 depression below mean-log h3/h5, dB |
| --- | --- | ---: | ---: | ---: | ---: |
| `#37_bip_bip` | 0.65–0.78 | 830 | +10.2 | −15.3 | 20.6 |
| `#37_bip_bip` | 2.40–2.56 | 830 | +10.2 | −15.0 | 20.4 |
| `#42_film` | 0.70–0.85 | 415 | −3.8 | −18.4 | 13.8 |
| `#42_film` | 1.04–1.18 | 523 | −2.9 | −18.8 | 16.7 |
| `#44_mozart` | 0.98–1.10 | 2094 | +9.4 | −37.4 | 18.6 |

Bip's h8/h12 are approximately −31/−43 dB relative to h1; Film's are
approximately −23/−28 to −32 dB. Ring2 and Ring3 also have depressed h4.
The relative h4 dips occur at different absolute frequencies. Conversely,
about 1660 Hz is weak as Film's fourth partial and strong as Bip's second;
about 3321 Hz is weak as Bip's fourth and strong as Ring2's requested first
partial. This argues against a single fixed capture notch explaining the
fourfold pattern. Film and Mozart are held-out note families for the quarter
duty hypothesis; all remain observations from the same capture session.

An independent control checked these windows in both preserved original
recording channels. Their h4 depressions below mean-log h3/h5 were approximately
21/18 dB for Bip, 13/15 dB for Film415, 18/16 dB for Film523 and 13/10 dB for
Mozart (channel0/channel1). Mono averaging changes depth but does not create
the shared weakness. No channel switching or phase correction enters synthesis.

These measurements support **model_fit**, with moderate confidence, for a
shared excitation family containing even harmonics and weak `4n` partials.
They do not establish measured electrical PWM duty, analogue filters, phase,
speaker response or exact harmonic amplitudes. Absolute-frequency coloration
is substantial: the captured h2/h1 differs by over 14 dB between these notes.
Codec artefacts, noise, nonlinear speaker response and microphone/room gain
remain possible contributors. No frequency coloration is fitted into the DSP
or host oscillator. Partial comparisons exclude frequencies above 12 kHz.

## Independent manufacturer-tool observation

The retained Alcatel PC-suite plugin `ExportIAL.dll` has SHA-256
`67a19a5d400de60d42dc93afcd91164eb3301945e2f1f91f2e8ca69a3bf4d1ad`.
This is a separate `manufacturer_tool_observation`, not a hardware recording or
firmware waveform extraction. Its preview path at PE virtual address
`10003470` iterates the converted notes and calls their virtual preview method
at `10001E80`; that method calls `10001A30`. The sample loop executes `FSIN`
at `10001ACE`, multiplies by signed 16-bit amplitude and appends two-byte
samples. `10001B60` constructs a mono, 8000-Hz, signed-16 WAV header, and
the phase increment uses the `0.00025` constant at `10013620` times π.
The plugin therefore previews converted melodies with a sine approximation.
It supplies no electrical duty or speaker-transfer evidence.

`ExportIal/IALParameters.xml` exposes tempo, volume and style, without a
waveform control. The converter observation was checked before selecting a
field approximation; its PC preview is not played or embedded by the emulator.

Original ARM initialization at `03C027E6..03C027F4` writes value8 into the low
four bits of `0600B004`; `03C0291C` writes the lower fourteen divider bits to
`0600B000`, retains bit14 and sets enable15. These are
`firmware_observation`; the meaning of the `B004` field remains unknown. Neither
that value nor the acoustic model is labelled extracted electrical duty.

## Model and preserved semantics

For phase φ, the host generates

`y(φ) = S * sum(sin(π*n/4)/n * cos(n*φ))`,

where `1 <= n <= 31`, `n*f < sample_rate/2`, and multiples of four are omitted
exactly. This is a compact zero-mean pulse family with duty 0.25. It stores no
recorded waveform, spectrum or per-ringtone parameters. The harmonic
bound of 31 is a computational choice that covers the diagnostic partial families,
not an extracted hardware harmonic count. The exact mathematical `4n` nulls
are part of the selected approximation; the recording's weak components are
retained in every raw comparison and are not claimed absent from hardware.
The single family scale `S = 0.8 / (sin(π/4) + 1/2 + sin(3π/4)/3)` is independent of note,
divider and output rate; the first three terms have the largest truncated
cycle peak. It retains the preceding 0.8 full-scale ceiling without fitting
recording gain. Original gain commands and host master volume still apply.
The arbitrary phase origin remains an explicit host approximation.

The [shared harmonic coefficients](../../../src/ot715/tone.py#L31) and
[register-dependent Nyquist bound](../../../src/ot715/tone.py#L42) implement
this causal change; the register-frequency and native countdown conversions
retain their prior definitions.

Finite PCM and the live 2048-phase interpolated oscillator share the same
coefficient helper. The cycle is generated analytically from requested
frequency and is not captured PCM. Fractional native phase, absolute endpoint
rounding, saved-note suffixes, bounded rendering, Nyquist rejection, silent
rest and edge smoothing retain their preceding contracts. Live ownership
continues until an original retune/rest/disable write.

`ial_waveform_policy=ot715-ial-quarter-pulse-field-v1` belongs to every OT
archive configuration, including profiles without factory fallback. Older
waveform archives reject before reconstructing the phone or changing its
mixer. Snapshot diagnostics explicitly record the policy, source ID and
`model_fit` boundary. LG configuration and synthesis are unchanged.

## Reproduction and validation

Ignored development evidence is under
`artifacts/devices/alcatel-ot715/ringtone-field-20261008/`:

- `final-ial-diagnostics/` retains native revised-octave triangle captures for
  Bip, Ring2 and Ring3, before this waveform change.
- `native-ial-pulse/` is a fresh-reset, deterministic, five-entry physical-key
  trial. Original descriptors identify Bip, Ring2, Ring3, Film and Mozart. It
  records five starts, 53 note writes, 16 rests, four original cancellations and
  one original completion. The final tone is inactive, without deadline or
  output error. Its global `source_changed_during_run=true` is retained because
  SEQ instrument routing files changed in parallel; `tone.py` and `state.py`
  hashes remained unchanged.
- `native-ial-pulse-final/` is the clean fresh-reset, all-ten IAL trial under
  the final shared policies. All ten original descriptors produce accepted,
  nonzero note PCM. It records ten starts, 65 notes, 26 rests and ten original
  cancellations/disables, ending inactive without deadline or output error.
  The active-note complete-state roundtrip preserves the guest and tone state.
  `source_changed_during_run=false`; the ten-row `native-status.json`/CSV retain
  each source, descriptor, rendering energy and native stop tick. This is
  bounded playback/cancellation, not ten complete melody performances.
- `native-ial-pulse-completion/` continues that current-policy Sounds checkpoint
  and completes Bip's two original passes: one start, four notes, three rests,
  one original disable/completion and zero cancellations. The final oscillator
  is inactive, the active-note roundtrip is unchanged and source hashes remain
  stable. This is explicitly a post-initialization continuation.
- `ial-harmonic-pairs.json` documents matched windows and note registers;
  `comparison-ial-harmonics-final/` retains numerical ratios and fixed-scale plots
  from the clean captures, alongside native pre-waveform triangle windows.
  The intermediate source-changing-run annotations and comparison-v2 outputs
  are preserved separately.
  The earlier comparison draft is superseded because its last baseline window
  referenced a different native note.

The revised native waveform has h2/h1 approximately −3.01 dB, compared with
below −100 dB in the old triangle for these three matched captures. Its
generated `4n` components are suppressed below approximately −100 dB in the
selected finite windows. This verifies the selected model's structural change,
not equality with captured hardware harmonic levels. Revised matched partial
frequency errors remain approximately within ±1.3 cents for these diagnostic
windows, with the field-window uncertainty described above.

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\ot715.dat'
.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot715_ial_waveform.py tests/test_ot715_tone_edges.py tests/test_ot715_tone.py tests/test_ot715_ial_field_tuning.py tests/test_ot715_c_sound.py tests/test_ot715_key_sound_cue_transport.py tests/test_ot715_key_sound_cleanup.py -q
.venv\Scripts\python.exe scripts/render_ot715_ringtone_probe.py native $env:OT715_FIRMWARE --output artifacts/devices/alcatel-ot715/private-ial-pulse --selection-steps=-15,2,1,1,1,1,1,1,2,2 --dwell-phases 4000 --roundtrip-states --close-menu --no-probes --timing-mode deterministic --timeout 480
.venv\Scripts\python.exe scripts/render_ot715_ringtone_probe.py native $env:OT715_FIRMWARE --output artifacts/devices/alcatel-ot715/private-ial-pulse-completion --checkpoint artifacts/devices/alcatel-ot715/private-ial-pulse/sounds.ppst --checkpoint-stage sounds --selection-steps=-10 --dwell-phases 10000 --roundtrip-states --close-menu --no-probes --timing-mode deterministic --timeout 240
python scripts/compare_ot715_ial_harmonics.py --reference-pack C:/Portable/yt-dlp_win/ot715_ringtone_reference_mono --pairs docs/devices/alcatel-ot715/ot715-ial-harmonic-comparison-windows.json --output artifacts/devices/alcatel-ot715/private-ial-harmonic-comparison --plots
```

The [paired analysis annotations](ot715-ial-harmonic-comparison-windows.json)
retain ten reference/native windows, including three pre-change controls.
Candidate paths are relative to the repository root and refer to the generated
capture directories documented above. For a new capture, supply a copy with
its corresponding candidate paths and original event/register alignment;
do not infer correspondence from a title alone. These small annotations are
development comparison inputs, never synthesis parameters or runtime assets.

The focused external-firmware test selection passed **174 tests in 40.15s**.
It includes generated spectral structure at four output rates and three
register pitches, finite/live equivalence, original ARM command conversions,
phase restoration, note/rest/stop/reset and incompatible archive rejection,
plus the protected C sound, transport and cleanup regressions. The normal
tests read no reference media. Numerical acoustic analysis needs NumPy/SciPy,
and plots need Matplotlib; they remain optional development tools.

The subsequent protected C/Drum/IAL selection passed **570 tests with zero
skips or failures in 380.03s**. It included the C sound and C state suites;
key-sound stream, cue transport, cleanup, prestart, publication, prior, update
and wake-release suites; melody stream (including Drum's retained scalar and
native terminal semantics); and all four IAL waveform/tone/phase/tuning suites.
Its ignored log is `protected-c-drum-ial-final-tests.txt` in the evidence
directory above. This functional result is separate from acoustic similarity.
