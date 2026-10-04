# OT-715 startup sequence synthesis

The previous OT endpoint was intentionally silent: it accepted the original
startup sequence and returned B7 at transport EOF, without decoding notes,
creating a host output or submitting samples. This was a missing DSP/audio HLE,
not a signedness, gain or sample-rate conversion bug. Startup synthesis now
runs only after all eight original transfers and native EOF checks succeed.
No reference recording is embedded, opened or played by the emulator.

## Original path and evidence

The ARM sound service opens the `.SEQ` resource at physical `03AFB880`
(raw offset `0FB880`). Original parsing/staging at `03C03F70..03C041A8` supplies
its type1 section's 100 bytes at `03AFB8A0`. The native stream producer sends
`0437`/`04F5` configuration, `0225` control, then eight `093C` packets carrying
seven little-endian halfwords apiece. The last packet includes twelve padding
bytes; these are excluded from decoding. The endpoint retains every existing
image, code, heap, source, ring, ordering and request-ID guard.

| Behaviour | Evidence and confidence |
| --- | --- |
| Halfword opcodes; extra word after PlayNote2 | CONFIRMED scanner `03C03CB0` and native packer `03C04C2A..03C04C68` |
| Channel bits5..8, pitch bits9..15 | CONFIRMED native key-tone packing |
| Instrument family4bits/variant3bits, channel volume7bits | CONFIRMED packing; control interpretation STRONG INFERENCE |
| Parameter high10bits duration, low6bits velocity | STRONG INFERENCE: packing, paired-note structure and reference timing |
| Wait opcode16hex; timebase in microseconds | STRONG INFERENCE: original header/04F5 and all recorded intervals |
| Final `01FE` terminates section | STRONG INFERENCE: scanner, repetition handling and actual EOF |
| Twelve semitone frequencies | Original DSP-region table at raw `5EA72A`, physical `03FEA72A`; little-endian halfwords equal C4–B4 in Q16 kHz, within half an LSB. Numerical identity CONFIRMED; its original DSP use/scaling interpretation STRONG INFERENCE |

The original score specifies family1/variant0, volume73, velocity55, sixteen
notes at fourteen timestamps, and two simultaneous-note chords. Repeated pitch
code58, the added code50 and final code57 differ by eight and one semitone.
Wait24 at the original timebase5208 gives **124.992 ms**, wait48 separates the
phrases, and durations23/47 give **119.784/244.776 ms**. Its final wait250
makes the complete timeline **3.051888 seconds**; audible attacks span
**1.749888 seconds**. Channel zero is an instrument selection, not a single
voice that replaces previous notes.

Alcatel's contemporary [SEQ patent US6525256B2](https://patents.google.com/patent/US6525256B2/en)
independently describes combined note/duration events, consecutive events
without a delay as simultaneous, instrument families and synthesis/mixing.
It supports the format interpretation; it does not establish this phone's
actual instrument waveform or provide these opcode bit fields.

## Renderer and host output

The [sequence evidence](ot715-sequence.md) records the exact original bit fields
and further DSP table leads. `ot715.sequence.decode_sequence` retains channel/program/volume/velocity,
integer start/duration ticks and system controls. Unknown commands and missing
channel initialization are explicit errors. `decode_pitch_table` consumes the
external binary's original quantized tuning values.

`ot715.synthesis.render_sequence` mixes independent voices as floating-point
values, then saturates to mono signed16 little-endian PCM. Starts are derived
from absolute integer microseconds to avoid accumulated rounding error. The
shared `phoneemu.audio.HostAudio.firmware_pcm` applies the configured gain and
submits to pygame's mixer; default output is 22050 Hz. Muted or unavailable
host output cannot change emulated timing or DSP status. `--headless` captures
`audio.wav` without opening a playback device; `--mute` disables output/capture,
and `--volume 0..1` adjusts host gain. Key-click fallback is disabled on OT.

Only the observed startup instrument has a renderer. Its **PROVISIONAL modal
percussion HLE** generates two damped sinusoidal modes per note. The first mode
is four times the selected MIDI-code frequency, confined to this instrument;
the second mode is 2.372 times the first. Attack, short upper-mode hold,
duration-scaled decay and release model the recorded bell-like envelope.
These parameters are empirical, not decoded DSP registers. The supplied
binary contains DSP-looking code and tables, but its original instrument
algorithm/patch has not been decoded. Other instruments are not silently
assigned this model. No hiss, microphone noise, captured stereo imbalance,
sampled reference transients or arbitrary host key beep are synthesized.

`DspMailbox` separates transport EOF from musical EOF. The original duration
maps upward to **5290 board phases** at the existing inferred `5200/3` phase
rate. At that deadline it delivers retained `02B7, request-ID` via the original
frame response IRQ, native receive handler, acknowledgement and cleanup.
Unread replies and active transport are not overwritten. Save states retain
this deadline and accepted bytes; loading reconstructs only the remaining
audio tail, without replaying the complete sound or serializing mixer handles.

## Recording comparison

Both references are 48000 Hz, stereo, signed24 PCM and exactly three seconds.
Raw is authoritative. The cleaned derivative has **25 ms processing latency**;
after alignment its mono correlation with raw is **0.999977**. The fourteen
raw attacks fit **124.535 ms** spacing with a skipped beat between phrases.
Both references contain the same strong mode pairs:

| Guest pitch | Recorded modes, Hz | Firmware-table renderer, Hz |
| --- | --- | --- |
| 58 | 932.0 / 2210.6 | 932.343 / 2211.516 |
| 50, simultaneous with58 twice | 587.7 / 1392.9 | 587.341 / 1393.174 |
| 57, final note | 880.1 / 2088.6 | 880.005 / 2087.372 |

The second mode is inharmonic, while ordinary integer harmonics are weak;
square/saw output would be inappropriate. Two different pairs coexist at the
chords, establishing polyphony. Initial native capture pitches differ by about
one cent or less, and its onset fit has **2.61 ms RMS / 4.61 ms maximum** error
after aligning the recording's leading silence. Main-mode decay is about
**86 ms generated / 88 ms recorded**. The first comparison exposed an overly
long/loud upper-mode hold; its level/hold/decay were subsequently reduced using
the aligned raw measurements, without changing original pitch, timing or gain.
The final model's repeated-tone mode balance matches within **1.35 dB** and
modal decay times within **2%**; strongest pitches differ by **at most 1.03 cents**.

Absolute recorded gain and stereo placement cannot calibrate the handset DAC
because microphone placement and speaker response are unknown. The generated
lower chord note is stronger relative to the repeated note than in the field
recording; its relative upper-mode level also differs. The final note's upper
mode decays faster than the recording, and release remains approximate.
Neither uncertainty justifies applying the recording's noise or a global
frequency-response correction to every phone.

## Validation

A fresh external-firmware SIM boot captured one score from eight native
packets, followed by one original B7 acknowledgement and native cleanup; no
boot trap occurred. Evidence is in ignored
`artifacts/devices/alcatel-ot715/ot715-audio-first-boot-20261004/` and
`artifacts/devices/alcatel-ot715/audio-reference-20261004/`. The final model capture is in
`artifacts/devices/alcatel-ot715/ot715-audio-model-final-20261004/`.

The final debug and release executables also boot the external image and
produce startup PCM identical to the native-source capture. Their per-phone
captures are in `artifacts/devices/alcatel-ot715/audio-package-final-20261004/`
and `artifacts/devices/lg-w5200/audio-package-final-20261004/`; the combined
package report is `artifacts/shared/audio-package-final-20261004/report.json`.
Both actual executables match all 121 current source modules. Each startup WAV
contains 67,294 mono signed16 frames at 22,050 Hz, with no clipped samples.

Focused regressions cover original ARM parameter packing and DSP tuning,
simultaneous voices, pitch across sample rates, timing, velocity/volume,
inharmonic modes, envelope changes, signed saturation, strict unknowns,
PCM submission, mute/output failure, delayed IRQ/ack, reset and pending-sound
save/load. LG's separate sound device and its SMAF decoder remain unchanged;
the shared/LG audio selection passes **191 tests** with external LG firmware.
Output-folder isolation/default checks additionally pass **165 tests**, with
seven unrelated cases deselected.
The final pending-sound/save-load selection passes 109 cases, including audible
mixer handoff, failed-load isolation and exact suffix reconstruction.
Firmware-dependent tests require `OT715_FIRMWARE`/`W5200_FIRMWARE`; absent
inputs are skips, not successful firmware validation.
