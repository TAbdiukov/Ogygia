# OT715 implicit melodic instrument selection

The approximate SEQ planner previously assigned packed program 8 to every
channel that played a note before an instrument command. That was a declared
placeholder, rather than recovered DSP reset state. It routed Jazz's entire
channel 0 and the implicit melodic channels of Latinos and Reggae through the
startup two-mode percussion model. The independent field recording rejects
that routing. The planner now resolves those implicit melodic channels to
packed program 0, retaining an explicit inference in plan metadata. No original
command, resource, note, delay, gate, volume or velocity is rewritten.

## Evidence and classification

| Source ID | Classification and scope | Identity |
| --- | --- | --- |
| `ot715-ringtones-field-001` | `hardware_field_recording`; acoustic output, one capture session | Original WebM SHA256 `cc28b7c9470ebf16422cfdf0b8a27b3be5fcf89440b60887841559e11a4fab83` |
| `alcatel-mseq-sp-000690-2000` | Primary manufacturer format definition; a reset-state hypothesis for this handset | [Alcatel SP-000690](https://www.3gpp.org/ftp/TSG_SA/TSG_SA/TSGS_10/Docs/PDF/SP-000690.pdf), SHA256 `b45019c0d6f684badd1962c234228f4cd28d18113a8cdc976b79fba17650bd5f` |
| `ot715-kk188451-a3-catalogue` | `firmware_observation`; original A3 resources and note/control commands | External image SHA256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462` |

The pack was accepted only after `build_status.json` reported `complete` and
`manifest.json` existed. Its Opus source is stereo; the comparison WAV is the
pack's unmodified float32 mono average `(L+R)/2` at 48,000 Hz. Child clip evidence
IDs append `#08_jazz`, `#02_latinos` and `#05_reggae` to the parent source ID.
Their WAVs, plots and numerical derivatives are not separate recordings.
Original playlist boundaries remain annotations. The selected windows below
lie inside those slices and are not claimed to identify complete previews.

MSEQ section 4.1.3.2 defines note 60 as middle C and section 4.1.3.3 describes the
usual initial program as classic piano, family 0/variation 0. That word "usual"
does not establish OT715 hardware by itself. Original command data and
independent acoustic observations supply corroboration:

| Child label and inspected window, seconds from original annotation | Original command observation | Acoustic observation and reasoning | Confidence |
| --- | --- | --- | --- |
| Jazz 0.43–0.49 | Channel 0 never selects a patch; its upper note 92 starts at tick 0 while note 53 overlaps | Strong lines near 1661 and 3322 Hz; successive upper note 93 at 0.61–0.67 s has lines near 1759 and 3519 Hz. Their changing octave-related pairs follow requested melodic pitches, whereas the old model starts upper modes near 6645/7040 Hz. The persistent lower note does not explain the 92→93 change. | High that the modal fallback is wrong; strong inference for reset program 0 |
| Latinos 0.86–0.91 | Channel 1 has no patch command; first note 59 has volume 112, independent channel 9 has volume 22 | Lines near 494/741/988/1235/1480/1728 Hz form a ladder based near 247 Hz. The old two-mode fallback at 988/2343 Hz cannot supply that ladder. The fundamental's absence/weakness in the capture is not a missing-voice claim. | Corroborates melodic routing; precise acoustic envelope remains uncertain |
| Reggae 0.45–0.60 | Early channel 1 note 45 has no patch command | Lines near 440/551/661/770/990/1100 Hz are consistent with the requested 110 Hz pitch's harmonics. Later implicit channels 8/13 share the same reset policy; no ringtone name selects their patch. | Corroborates the shared reset hypothesis; mixture prevents per-part hardware isolation |

These approximate peak locations come from selected Hann-windowed WAV spectra
and visual inspection of the supplied PNGs. Padding only interpolates the
spectrum. The short windows, overlapping notes and capture response limit
precision; values above should not be read as calibrated tuning measurements.
No listening result is claimed. No oscillator or envelope coefficient was fit
by this change. Program 0 remains the existing explicitly approximate piano
model, not a recovered ROM patch or generic soundfont.

## Scope and remaining routing uncertainty

`melody_resources._approximate_score` implements the inferred reset once for
implicit melodic channels; later original instrument commands still override
it per channel. Strict decoding continues to reject absent instrument state.
The defaults are decoder context only: synthetic prefix controls are removed
from score metadata and never enter RAM, files or DSP transport.

At this initial melodic correction, channel 9's unselected route remained
unresolved and retained the reported program 8 placeholder. A subsequent
[original manufacturer and ROM lookup](ot715-rom-percussion-selection.md)
establishes its separate note-selected kit routing, including Ding and Claps;
that evidence supersedes the placeholder. The MSEQ description's MIDI channel
reference alone did not establish this mapping. The program 8 model is still
used unchanged when explicitly requested on melodic channels, including
Notify, Drum and Circus. The separately fitted immediate
C cue retains source `ot715-c-drum-field-001`; it is not this recording's Drum
excerpt. Drum is a regression target only.

The initial `mseq-melodic-reset-piano-v1` archive policy prevented loading cached
plans from the preceding implicit program 8 context. It does not change native
completion, emulated time or host audio rate. Fresh state captures should be
used with the corrected policy. The ROM kit resolution advances the policy to
`mseq-melodic-reset-piano-rom-kit-v2` and rejects the earlier cached plans too.

## Reproduction and tests

Private baseline/revised captures and matched-window specifications are under
`artifacts/devices/alcatel-ot715/ringtone-acoustic-20261008/`. The baseline host
sink is mono 22,050 Hz with gain 0.25; reference media are never read by the
production decoder, synthesizer or sink. The matched Jazz specification uses
`pairs-melodic.json`, independently recorded requested pitches 92/93 and absolute
SEQ onset times. Timing comparisons use local event intervals, not file length.
The complete status/measurement table is maintained in the accompanying
ringtone acoustic investigation.

`comparison-melodic-final/comparison.json` records two corresponding Jazz upper
events with 0.12-second windows, periodic Hann weighting and local interpolated
spectral peaks at each WAV's own sample rate. Candidate resampling is confined
to fixed-scale plots. No comparison EQ, gain fit, waveform error minimization
or time warping was used.

| Requested event | Reference line, Hz | Baseline first modal line, Hz | Revised fundamental, Hz | Estimated pitch mismatch |
| --- | ---: | ---: | ---: | --- |
| Note 92, tick 0 | 1661.17 | 6644.78 | 1661.19 | About +2400 cents before; approximately zero after |
| Note 93, tick 72 | 1759.91 | 7040.04 | 1760.01 | About +2400 cents before; approximately zero after |

The stored estimator returns 0.03/0.09 cents after correction, but its
interpolation precision is not calibrated acoustic accuracy. The meaningful
finding is removal of a two-octave routing error on both corresponding events.
Matched first-four attack intervals give
`tempo_ratio_emu_over_ref`≈0.986/0.971/1.017, with identical baseline/revised
emulator times. The 10.7 ms positive-flux window and changing timbre limit those
local attack estimates; they do not establish a clock fault or justify a tempo
retune. Selected PNGs were inspected with equal analysis/display settings.

`tests/test_ot715_melody_defaults.py` checks native-format synthetic commands,
per-channel reset selection, later patch overrides, overlapping voices,
pitch/velocity/volume/gate preservation, and all three original implicit
melodic resources. The external Drum case preserves the existing short-render
bytes and PCM hash. Before the change the new selection reported 6 failed / 1 passed;
the one pass was unchanged Drum. The corrected defaults/resource/stream/
approximate synthesis/startup synthesis/sequence selection passes **197 tests,
zero skips** in 81.40 s with the external firmware image.

```powershell
$env:OT715_FIRMWARE='EXTERNAL_OT715_IMAGE'
.venv/Scripts/python.exe -m pytest -p no:faulthandler `
  tests/test_ot715_melody_defaults.py tests/test_ot715_melody_resources.py `
  tests/test_ot715_melody_stream.py tests/test_ot715_approximate_synthesis.py `
  tests/test_ot715_synthesis.py tests/test_ot715_sequence.py -q
```
