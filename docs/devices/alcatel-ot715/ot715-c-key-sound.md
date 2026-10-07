# OT715 immediate held-C sound

The target is the immediate long-press C-key cue. The user explicitly
distinguished it from the later sound request on the power-off route. No host
shutdown timer or C-input audio shortcut is introduced. The endpoint preserves
the original factory getter/packer, generated SEQ transport, mailbox, native
receive, STOP/RELEASE and cleanup. It produces sound in the isolated protocol
tests. The virtual RF profile now repairs the native resource teardown that
previously blocked the worker. **Fresh menu-held C produces finite, non-silent
PCM through native acknowledgement and cleanup.** Home's later file request
genuinely cancels the earlier cue before START; these two routes are detailed
separately below.

The calibrated factory and final power-off follow-up at the end of this note
supersedes the older battery-report policy and package validation below.

## Missing sound and earlier protection

The supplied image's erased factory data omits resource 1709. The October 5
physical held-C investigation established native long event 1681 at 03C0A968,
then `03C02D8C(1)` returning to 03C0A543, then sound task 19A0's 1709 getter
through 03C04C23. Its narrowly scoped compatibility fix supplied seven zero
bytes. Those bytes pack zero pitch, gate and velocity; they cannot describe an
audible note. The corresponding stream endpoint was deliberately silent.
See [the original held-C evidence](ot715-key-sound-resources.md#held-c-and-alternate-row-october-5).

Commit `41b0f2d` added that silent stream's bounded transport/completion;
`e66ba16` added `SoundDiagnostics.key`, which selects original error block
03C02D94/status 10003C00 at 03C02D90, before allocating event 190C. Its rationale
was provisional physical-key calibration, not a recovered DSP implementation.
The key-resource/stream/cancellation/state and sound-diagnostics tests retain
this history. Earlier traps were missing resource/protocol ownership coverage;
no trace establishes a defective hardware synthesis algorithm or an internal
DSP non-advancing loop.

Initial bounded October 7 captures, with the preceding zero RF profile, start
from native Home and reproduce short C on Home and the carousel, then held C.
Short contacts select 1708 row 0. The long event
selects 1709 row 0 immediately; a distinct public generated-tone selector 44
request follows 40/44 compatibility phases later in diagnostic/strict captures.
Selector 44 consumes a different 7104/7103/7102/7101/7100 engine, not 1709.
That request remains outside this repair. The preceding default capture subsequently
reaches original radio release 16F8E with status 10003420, reports category
20/code B420 at 03C387A8, then enters fatal routine 03C25118 and its infinite
branch at 03C25174. This reproduces the separate cached-zero radio
handle cleanup described in [radio reset evidence](ot715-dsp-radio-reset.md);
it is not successful shutdown or proof of a DSP synthesis loop. The initial
capture harness exhausted its budget waiting for a UI release after the view
transition; that run is evidence, not a passing completion test.

The user then authorized a coherent virtual radio resource profile instead of
skipping native fatal cleanup. The [RF investigation](ot715-virtual-radio-profile.md)
records the missing-data dependency, original 20/21/22 handles and bounded
calibration publications separately from the acoustic fit. No radio magnitude
is derived from the recording.

Fresh capture v12 reaches original Home/startup release, then closes actual
tag20/21/22 handles 29/30/31 at phase 12497 with native status zero. The worker
finally receives the C cue's original event2A09 at `03CD8624` at phase 12498.
Its retained descriptor has format0, scalar5000 and request1. A later event1905
had already changed global format3 to format1 while the worker was still
finishing RF cleanup. The prestart setup check therefore stops before cue START:
shared global state no longer describes that queued request, and original RF
teardown has legitimately released the radio clock reference. This is the
next producer/ownership boundary, not evidence that the C request should be
played independently of native cancellation. There is no C PCM in v12.

Fresh Home capture v13 preserves the original event2A09 publication at phase
12483 and the subsequent event2A08 publication at 12485. Both are consumed at
12498, before action6's original frame+3 deadline. The C contact remains held;
this cancellation is not caused by the harness releasing it. No C START,
DATA, PCM or B7 occurs. The later event1905 carries original catalogue source
A307 (`Drum.SEQ`, the existing startup file, 134 bytes, 16 notes, program8).
That identifies the replacement file; it does not identify the C cue's instrument
or authorize retuning startup audio. The retained task16E0 stack and original
instructions at `03D796D0..03D7970E` identify the outer caller: it invokes
`03DCA050` with selector44, then independently obtains a file through
`03DDA56C(4, ...)`, resolves its level through `03DC8F48`, and unconditionally
calls `03DC8EA8` at `03D7970A`. That builds the native UI sound request leading
to `03C0592E` and event1905. The call is not conditional on selector44's return
status, so the observed replacement is not a fabricated host fallback or proof
that suppressing the generated44 failure would preserve the earlier C cue.
The physical meaning of file selector4 is not assigned from its name alone.
The enclosing original function `03D795AC` sets native state `03000641=3` and
starts its animation/completion-timer route. Selector4 resolves through the
original u16 table `03DFEBFC` to configuration record62AB, read with
`03C127C6`. Only the returned descriptor sentinel (byte5=00 and byte4=FF)
selects native record6204 instead. The final Home capture observes
`03C127C6` reading record62AB directly; primary and final returns both contain
`07a3a39000010903`, with no6204 getter between. Neither path is a DSP response
or a generated44 failure fallback.

The setup and cancellation producers share `03C034F2`, but they have distinct
native callers and stacks. The final observer retains the earlier2A09 proof
when the known task19A0/event1905/state7 cancellation returns successfully
through `03C04243`; it does not treat that return as a second 2A09 send or clear
its queued owner. Original2A08 allocation/body/send selection is tested
separately from its later receiver callback. No message or return status is
manufactured by the observer.

A separate physical menu-held-C capture exposes genuine RTOS preemption:
the receiver handles the queued event2A09 before the producer returns from its
send call. The original message body and queue ownership are already established;
requiring that producer return first would reject native progress. Retained
publication proof must support this ordering without accepting an unqueued
candidate, replaying a consumed request or reading a freed message node.

Fresh menu capture v15 validates that preemption using the native sender's
saved stack at task19A0+14h (20 decimal). The original receiver and successful
sender return both run at phase 12505. Action6 expires at 12536 while the
global source remains format3. Original `03CC199C` acquires the audio clock
reference, taking the audio/radio flags to 01/01 and the total to 2, then the
driver transmits its actual eight-word START:
`0437 0001 1CBA 0000 04F5 1388 0100 00FF`. Its first four source words are
`03093FA4..AA`, followed by `030979EE..F4`; 1388h is the retained 5000 timebase
and request1 occupies the high byte of word6. No cancellation or replacement
file has reached the driver before this boundary. The capture exposes a
retained-ownership gap during delayed START completion: setup has already been
consumed, but the completed START counter is still zero. This is a supported
reserved transfer, not permission to reread its freed message node. No C DATA
or PCM is claimed from this deliberately stopped v15 capture.
The implementation now retains the exact accepted publication/START source,
generation, request, FIFO and mailbox reservation across this handoff. Staged,
active and delivered phases and actual save/load after message/source reuse
are checked separately. Its declared two-tick TX completion cannot be changed
by jointly enlarging an archived delay and due time. Publication retires after
the completed first START, so it cannot authorize a later generation.

Fresh menu capture v16 completes that real path without a trap or fatal loop.
Physical OK opens the menu, then C remains down from phase 11023 until 12810.
Original resource 1709 packs exactly one cue; START, CONTROL and DATA each occur
once. The actual DATA at 12616 contains `0300027a3f043e00` and native padding.
Its delayed completion at 12618 submits 2,999 nonzero mono s16 frames at
22,050 Hz, with explicit host volume 1.0. B7 becomes ready at 12757, exactly
139 virtual ticks after DATA. Native acknowledgement, STOP at 12768 and RELEASE
at 12800 each occur once. The original 1919 parameter call at 12804 returns zero;
its cleanup TX completes at 12810 after publication at 12808. The endpoint is idle and
`audio_cancelled=false`; total submitted PCM is 67,294 unchanged startup frames
plus 2,999 C-cue frames. Menu exit leaves the original RF handles and radio
clock reference active; this is not a shutdown test. Production source remains
unchanged throughout the capture.

The full 136.009 ms WAV clip is written when submitted to HostAudio. That file
alone does not prove uninterrupted live audibility; native cancellation can
stop SDL while the file retains the entire submitted clip. This v16 cue has
no native cancellation, and host listening or calibrated speaker output is
not claimed.

### Separate post-cancellation file wake

The final Home producer audit reaches the later A307 file request after original
radio retirement and prestart C cancellation. It queues three entries at
`0309813C`: `03097922`/1 word, `03093FA4`/4 words and `030979EE`/4 words.
The actual nine-word publication is
`013A 0437 0001 1CBA 0000 04F5 1458 0200 00FF`.
Original `130C6`, `16A2E` and `5724` receive nine words and three commands;
`63B8..63C2` therefore requires strobe `0103`. The initially stopped capture
reached `6022` before writing that strobe; producer code and the isolated native
execution establish its value separately from the later whole-phone capture.

This is a distinct MelodyStream wake origin, not another startup or generated
C unit. Native file format is 1, driver format is 0 and request id is 2. All
100 staging bytes at the observed native allocation match the original A307
section. The ring is empty with capacity 504, and audio/radio references are
01/00, total 1. The completed startup endpoint remains intact. The whole nine
words retain their original source/order and three-command reservation; only
the parsed START suffix is shared with the existing eight-word file decoder.
Release follows the original audio-only transition to 00/00, total 0.

The retained origin binds the completed RF history/reset, original canceled-C
release, fresh external-image code and file data. It survives native source and
allocation reuse. Every pending transfer family binds phase, accepted bytes,
sources, staged/active/delivered mailbox ownership and the existing two-tick TX
delay. EOF playback retains the existing decoded-score virtual deadline. The
new origin derives score and tuning afresh from firmware; restored caches cannot
retune it. Ordinary pending file admission remains separate from the current
owned file. No startup counters, DSP RX/status, guest callbacks, file timbre,
generated44 request or shutdown timer are replaced.

Fresh frozen-source Home capture v18 completes this separate file path without
a trap or native fatal loop. The nine-word START is published with actual strobe
0103 at 12609 and completes at 12611; CONTROL completes at 12642. Eight DATA
packets reach EOF at 12931. The decoded-score deadline is 18221, 5,290 virtual
ticks later, with original ACK at 18223. STOP completes at 18244, RELEASE at
18276 and original1919 cleanup at 18285, leaving MelodyStream idle with zero
cancellations. The later file submits 67,294 mono16 frames at 22,050 Hz; PCM
SHA256 is `1b82f755ce1bb26db84e7149499d289b447599c1f6aa9bbcabefc410e26b7d4a`.
It uses the existing file renderer; no timbre coefficient is changed.
The immediate1709 cue has zero START/DATA/PCM and a matching native prestart
cancellation/release. Public target-audio validation therefore exits1 honestly,
despite completing capture with `failure:null`, unchanged source and the proved
separate file lifecycle. Private `native/public-home-file-final-v18/` records
both outcomes. The bounded tail ends at tick19031/PC544C; this establishes sound
cleanup through the relevant Home shutdown route, not powered-off hardware.

The repaired path admits only the proved selector 1 long-C caller. Short-key
feedback, other generated-tone requests, unknown resources, changed code,
caller/state/queue ownership and unsupported protocol still retain their
diagnostics or explicit blockers. LG and existing SEQ/IAL/VOX timbres are not
retuned.

## Evidence and limits

| Category / source | Observation or measurement | Inference / confidence | Affected code |
| --- | --- | --- | --- |
| `firmware_observation`, external image SHA256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462` | Original 03C04C2A..68 loads seven bytes and writes four LE halfwords plus a gain-column byte | Confirmed packing, not recovered erased calibration | `key_sound_resources.py`, `key_sound_synthesis.decode_generated_key` |
| `firmware_observation`, same image and native physical-input traces | Long C selects 1709 row 0 through event 190C; original START 04F5 contains 5000; source 0307EBFC has eight bytes and format 3 | Confirmed request/transport; interpreting 5000 as microseconds uses the existing SEQ timebase inference, not a measured DSP clock | `key_sound_stream.py`, `dsp_mailbox.py` |
| `patent_inference`, [US6525256B2](https://patents.google.com/patent/US6525256B2/en) and existing MSEQ evidence | Compressed note/duration and simultaneous event representation | Supports the existing parameterized SEQ interpretation; supplies no OT oscillator, drum patch, ADSR, voice capacity or sample clock | Existing `sequence.py`; no patent-derived timbre coefficient is changed |
| `hardware_field_recording`, `ot715-c-drum-field-001` | User-attributed OT715 C cue, acoustic output only; byte-preserved original and unfiltered working copy decode identically | High confidence in measurements; microphone, room, gain/AGC, handset settings and component attribution unknown | Development analysis only |
| `model_fit`, derived from that same recording plus the missing-row/native-format observations | A bounded parameterized cue can be fitted through the original packer | Explicit approximation, not an authentic ROM patch or factory measurement | OT-only `key_sound_synthesis.py`, 1709 row 0 compatibility bytes |

Recording source ID is `ot715-c-drum-field-001`, type
`hardware_field_recording`, scope **acoustic output**. ZIP SHA256 is
`4e494f31755586cf722e1bd28d7484674f0ddc5db79425a695b56f7ed5865f38`;
original WAV SHA256 is
`eb6b89480322a8f4823e11a98feec1391338a8341c52c01953f3bc8d80788bec`;
unfiltered working WAV SHA256 is
`a2c992bff80a27fccb8336196409388244528650d722a8892faa6dc33f5a036f`.
All 27 manifest-listed hashes and all four NPZ PSD arrays, their CSV means and
complete envelope windows were independently checked. All ten plots were
visually inspected. No listening claim is made.

The actual pack has 13,091 samples/channel, stereo, 48 kHz,
**0.272729167s**, despite the prose approximation of one second. All timing
annotations are null, including background-only and target intervals. No quiet
tail was promoted to a noise baseline; no noise-relative SNR, source separation
or background fit is used. All derived WAVs, plots, tables and fits point to
this single recording, not independent confirmations. It is neither digital
DSP output, a register trace, a ROM dump nor a known patch identifier.

Measured mixture landmarks: a 10%-of-observed-peak amplitude threshold rises
at 50.521/50.542 ms; 10 ms RMS envelopes peak at 71 ms in both channels. Strong
complete-frame mean resonance bins are 281.250, 480.469 and 726.563 Hz. Their
relative powers differ across capture channels, approximately 0, −6.38/−4.49
and −6.66/−9.10 dB. These are peak neighborhoods, not exact frequencies,
a fundamental or evidence of three voices. Envelope slopes at 75–130 ms are
−111.8/−92.4 dB/s, then −652.4/−595.1 dB/s at 130–155 ms. A single full-event
exponential is unsupported. Broad 1.8–4.5 kHz activity tracks the apparent
rise and returns near 128–144 ms; its source remains uncertain. Neither low
frequencies nor broad activity are automatically discarded as capture noise.

## Explicit model choices

The original packer's row layout is:

| Byte | Native use | 1709 fitted value / source and confidence |
| --- | --- | --- |
| b0 | low 4 channel bits in both program and note words | 0: conventional model channel, not measured |
| b1 | low 7 packed pitch | 61: C#4 is the closest established tuning semitone to the largest peak bin; `model_fit`, approximate |
| b2 | 8-bit gate operand | 16: at the inferred 5000 µs timebase, 80 ms approximately matches the change in recorded decay; `model_fit` |
| b3 | low 6 note velocity | 63: reference maximum for this fit, not measured real-handset velocity; `model_fit` |
| b4/b5 | low 4 family / low 3 variant, packed as a 7-bit program | 0/0: conventional unidentified key-model placeholder, **not GM piano** or a recovered instrument ID |
| b6 | separate 0307EBA2 byte, later 1700 mode 11 gain-column index | 0: preserved compatibility routing; physical calibration/gain law remains unknown |

Row `00 3D 10 3F 00 00 00` packs via unchanged firmware to
`0003 7A02 043F 003E`. Format 3's 003E terminal is different from a file
SEQ's 01FE, and no channel-volume opcode 4 is present. The key decoder therefore
uses a distinct exact-shape contract and explicit unity HLE reference gain 127;
it does not insert a guest opcode or claim a native reset volume. Original
pitch, gate and six-bit velocity are preserved. Approximate linear velocity
and reference-gain scaling are model choices, not calibrated handset laws.
The independent 1700 electrical calibration is not equated to note velocity.

All following coefficients belong to `model_fit` of this same acoustic source,
with low/moderate confidence in internal interpretation:

| Coefficient in `KeyCueModel` | Value | Basis and limitation |
| --- | --- | --- |
| Modal frequency ratios | 1, 1.7334, 2.6213 | Original quantized C#4 ≈277.176 Hz anchor; upper peaks near 480/727 Hz; window bins/capture response limit precision |
| Relative modal amplitudes | 1, .44, .25 | After comparing identical interval/STFT definitions, brings relative upper-mode power into both capture channels' measured brackets; unknown speaker/microphone response |
| Attack | 14 ms | Apparent rise to the 71 ms envelope peak; no measured button/DSP onset |
| Initial amplitude decay | 85 ms | Between the 78–94 ms conditional acoustic slopes, not a recovered DSP envelope |
| Release / retained host tail | 14 ms / 56 ms | Faster later acoustic fall; finite software presentation extent, not a DSP completion measurement |
| Weak edge excitation | level .14, 3100 Hz/Q1.2 bandpass, 6 ms decay | Fits the short-window edge band into the range between capture channels; attribution and hardware algorithm unresolved |
| Digital reference gain | 12000 | Existing HLE scale convention; no calibrated acoustic loudness |

The renderer uses three modal terms **per synthesized voice**, not three
claimed hardware voices. Independent supplied notes mix with wide accumulation
and one final s16 saturation. Nyquist, note count, gate, score duration and
aggregate rendering work are bounded before output allocation. A retained
deterministic excitation seed makes offline output reproducible; reset and
retrigger behavior follow the documented software policy, not a recovered DSP
random generator. No recorded waveform, sampled acoustic table, external
reference file or resampling enters runtime synthesis.

The mailbox's modeled playback epoch begins after accepted terminal native
DATA. B7 waits for the decoded 80 ms gate in virtual board time; transport
consumption alone cannot finish an audible note. That is an explicit emulation
policy consistent with the existing SEQ endpoint, not a measured hardware B7
timestamp. The fitted release tail belongs to host presentation and does not
extend native note gates. Native cancellation clears only its owned pending
completion and stops its cue; natural STOP permits the finite tail to drain.
Mute and a failed host sink do not alter guest completion. No emulation thread
waits for wall-clock playback. Retained cancelled FIFO bytes keep their existing
generation/cursor provenance and cannot replay an already cancelled cue.

Save-state configuration identifies the new 1709 fit. Earlier archives with the
silent row/native cached pointers are rejected rather than repaired in place.
New states retain the exact cue source, epoch and seed, validate ownership
before replacing live audio, and restore only the deterministic PCM suffix.
Staged and active transfers also bind packet family, lifecycle phase, native
source addresses, retained FIFO bytes/padding, mailbox header/strobe and bounded
deadline. This validation survives reuse of native source slots; jointly changing
an archived packet and mailbox cannot make the renderer consume different bytes
from those accepted by the DSP transaction. Unknown saved phases are rejected
before installing the candidate phone.

## Reproduction and comparison

Reference inputs and outputs remain outside version control, under ignored
`artifacts/devices/alcatel-ot715/c-button-drum-20261007/` in this investigation.
The runtime capture must be produced by `scripts/trace_ot715_c_sound.py` with
the external image, physical C contacts and bounded execution. The numerical
comparison uses `scripts/analyse_ot715_c_sound.py`; it accepts explicit external
reference and candidate intervals rather than silently declaring target/noise
annotations. Use the exact tool help for arguments.

For the observed external image, the focused native and parameter tests are
reproducible with the following commands. The ordinary runtime environment has
no NumPy dependency; the separate development analysis requires NumPy and,
for plots, Matplotlib.

```powershell
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot715_c_sound.py tests/test_ot715_key_sound_cue_transport.py tests/test_ot715_c_sound_state.py tests/test_ot715_radio_resources.py tests/test_ot715_radio_resources_integration.py tests/test_ot715_radio_transport.py tests/test_ot715_radio_activation.py tests/test_ot715_radio_state.py
.\.venv\Scripts\python.exe scripts/trace_ot715_c_sound.py $env:OT715_FIRMWARE --context menu --repeat 2 --output artifacts/c-cue-check --max-quanta 22000 --timeout 240 --hold-quanta 500 --tail-quanta 1500
```

Use a new capture directory for each run. The trace tool starts from reset and
uses actual held C contacts; it does not install a guest-state fixture, bypass
radio cleanup, or write a sound request into RAM. Natural cue completion requires
accepted native source bytes, finite nonzero PCM, virtual gate completion and
original ACK/STOP/RELEASE/1919 cleanup for each contact. The tool records native
cancellation separately; cancellation before DATA is not a target-audio pass.
Exhausting either budget is a failure.

Both recording channels are compared independently. The stated candidate
alignment is `reference_time = candidate_time + 0.05053s`, based on the explicit
amplitude threshold; this is not measured input latency. One stated scalar
comparison gain is fitted over the modal envelope segment, never background.
Any 48 kHz resampled candidate is a labelled comparison copy; the host synthesis
rate remains independent. No raw sample-error optimization, unrestricted EQ,
time warping or capture-response correction is placed in the DSP model.

Periodic-Hann short STFT: N512/hop128 at 48 kHz, 10.667 ms window/2.667 ms hop,
93.75 Hz bin spacing, linear 0–24 kHz. Long STFT: N4096/hop256, 85.333 ms
window/5.333 ms hop, 11.71875 Hz bins; resonance display log 20–24 kHz,
lowband linear 0–4 kHz. PSD is one-sided FS²/Hz without mean subtraction,
floor 1e−30 and display −130..−50 dB. Padded frames are excluded from numerical
summaries. Hop is not time resolution; bin spacing is not exact frequency
accuracy. Unknown capture response and unmarked mixture regions limit any fit.

### Approximate acoustic descriptors

The final direct-render candidate contains 2,999 mono s16 frames at 22,050 Hz
(136.009 ms). This is a **direct model output**; the actual physical-input
capture is compared separately below. The comparison uses candidate interval `[0, .136]` and explicitly
selected recorded interval `[.05053, .18653]`, independently for both channels.
The reference has no verified target annotation: these intervals are analyst
choices around the apparent event, not new user annotations. A single gain
`.06856232250758909` was fitted over elapsed 20–60 ms and applied unchanged.
The 48 kHz candidate is a comparison-only resample.

| Descriptor | Candidate after declared alignment/gain | Recorded channel 1 / channel 2 | Interpretation |
| --- | --- | --- | --- |
| Strong long-window peak neighborhoods | 281.25 / 480.469 / 726.563 Hz | Same bins | Agreement at these window bins, not exact oscillator frequencies |
| Upper modal relative PSD | −6.52 / −11.44 dB | −7.35/−10.46 and −5.78/−12.78 dB | Between channel measurements; capture response is unknown |
| Short-window 1.8–4.5 kHz attack power | −71.15 dBFS² | −69.81 / −74.89 dBFS² | Within the channel bracket, with slightly excessive fractional attack power |
| Short-window 1.8–4.5 kHz release power | −69.74 dBFS² | −62.79 / −70.59 dBFS² | Within the broad channel bracket; source attribution remains uncertain |
| 10 ms RMS peak time | 67.53 ms | 71 / 71 ms | Approximately 3.5 ms early |
| Median event energy time | 83.884 ms | 76.750 / 81.792 ms | Candidate energy remains later, especially versus channel 1 |
| 95% event energy time | 128.738 ms | 128.583 / 129.125 ms | Similar event extent under the stated interval choices |

The first candidate's upper modes were too strong and its edge excitation too
weak under these same definitions. The revised modal amplitudes and excitation
improve those descriptors. Broad activity during the body remains substantially
lower than the recorded mixture; its source is unresolved, so it was not fitted
as a phone oscillator or background floor. No pitch trajectory or universal
instrument/voice-count law is recovered from this one clip.

Local outputs are `analysis/model-candidate-v2.wav`,
`analysis/model-v2-gain-comparison-ch1/`,
`analysis/model-v2-gain-comparison-ch2/` and `analysis/candidate-comparison.md`
under the ignored investigation directory. Actual native PCM must be compared
and labelled separately before claiming physical-route acceptance.

### Functional validation

Full regression is excluded at the user's request. Fresh physical menu-held C
completes the natural lifecycle described above. The final frozen-source
publication/wake/RF retained-state selection passes 88 tests with zero skips
(55.13 seconds); the final shared-return correction's publication/wake selection
passes 87 with zero skips (59.28 seconds), including nine new original 2A08
producer and rejected-context cases. The separate existing prestart/update, current-cue transport
and radio-activation selection passes 92 with zero skips (121.83 seconds).
The current model/public-tracer selection passes 45 with zero skips (6.33
seconds). The latest C/RF archive selection passes 37 with zero skips (75.92
seconds), including active-DATA and playing-cue host Reset. Reset retires the
old host clip, starts at the original vector and neither completes the discarded
guest transaction nor replays its PCM. Three separate reset-retirement tests pass
with zero skips (5.78 seconds): repeated reset closes the old VOX/RF hooks while
preserving the replacement; save or construction failure retains the old owner.
The separate post-cancellation file-wake selection passes 62 with zero skips
(75.77 seconds), including native three-command production, real save/load after
source reuse, all retained transfer families, cancellation and rejected owner,
phase, DATA, timing and cache changes. Eleven bounded independent review
assertions also pass; these are not a full regression run.
The frozen source's existing melody, radio-activation and DSP-boot selection
passes 103 with zero skips (211.54 seconds). Those unchanged file/startup paths
retain their preceding data, timing and cancellation contracts.
These scopes overlap other development invocations and are not a full-suite
count. One external LG firmware audio smoke passes with zero skips (10.66
seconds). Invocations without the OT firmware environment that skipped checks
are excluded from these passing counts.

The actual v16 C-only PCM uses generation 1/request 1, seed 2654406892 and SHA256
`f9321fda77da6b4d5366d9b6d6bdcebc628f47f33f0e25dc338c78b695dd7ca6`.
It matches the isolated endpoint/model at the same seed. This is new physical
input/transport provenance, not independent confirmation of the model's
acoustic fidelity. Both channels are compared with the frozen gain, offset,
intervals and STFT definitions above, without further tuning. The rendered
long-window peaks are 281.25/480.469/726.563 Hz; upper-mode relative levels are
−6.520/−11.439 dB. The recorded-seed model's integrated 1.8–4.5 kHz edge power
is −72.624/−68.399 dBFS² for attack/release, versus the previously documented
recorded-channel brackets. Its envelope peak is 67.53 ms, energy median
83.884 ms and 95% point 128.717 ms. The quieter body mixture and tail remain unresolved.
All eight native-comparison plots are visually inspected. Private reports are
`analysis/native-menu-v16-ch1/`, `analysis/native-menu-v16-ch2/` and
`analysis/native-menu-v16-comparison.json`; the actual C-only WAV is
`native/virtual-rf-menu-held-passive-v16/c-cue-only.wav`.

Reference-absent isolated transport/renderer checks already pass:
the extracted reference directory was temporarily unavailable for six tests
(five actual native DATA/current-source cases and finite rendering), zero skips,
6.58 seconds, then restored. The original ZIP hash remained unchanged. This
establishes no runtime reference dependency in those checks; it does not establish
a successful physical C/shutdown sequence.

The final public `--context menu` capture runs from reset with the standard
reference directory temporarily unavailable. It passes natural DATA/PCM/B7,
acknowledgement, STOP, RELEASE and 1919 cleanup, with the same 2,999-frame PCM
hash above and unchanged production source. Its report is
`native/public-menu-reference-absent-final/report.json`. The pack is restored
immediately afterward and the original ZIP hash remains unchanged. This is
actual physical-menu input validation without runtime reference assets;
Home cancellation and full power-off remain separate route evidence.

The final frozen-source `--context menu --repeat 2` capture passes two actual
1709 contacts in one fresh phone. Both native request ids 1 and 2 complete
DATA/PCM/B7/ACK/STOP/RELEASE/1919 naturally. Separate per-contact PCM baselines
67,294 and 70,293 isolate two 2,999-frame clips. Generation 1 retains the PCM
hash above; generation 2 uses seed 1013875260 and PCM SHA256
`29ccccadd0d40f035f7bacfab678dff7445ee43c2d76ca9473749370dfbb19e7`.
The seed-dependent edge variation is the documented reproducible substitute,
not a measured hardware randomness law. Production source is unchanged and
capture volume is 1.0. The subsequent ordinary host Reset preserves committed
storage, retires old audio/VOX/RF hooks and begins at PC0/time0. Its fresh native
boot reaches Home and startup cleanup, with 67,294 startup frames byte-identical
to the initial control (PCM SHA256
`4de624d79a03cd93e9ccbd22c0be838f5b14cb38fc37373f6dfb15499955fc7a`)
and no C clip. Private evidence is under `native/public-repeat-reset-final/`,
including separate cue WAVs and `reset-evidence.json`.

The current no-SIM warning route completes without a runtime trap or fatal loop.
It closes native RF owners 29/30/31 with status0, cancels the immediate cue
before DATA and naturally completes the separate request2 A307 file sound.
`native/public-no-sim-C-final/ordinary-no-sim-smoke-summary.json` explicitly
distinguishes functional route progress from the absent target cue. A fresh
current-policy Killer Expo checkpoint and the proved twelve-contact gate replay
also pass: eight projectiles, one actual right looping-gate hit, four tile writes,
balanced native callbacks, and three VOX generations through STOP/RELEASE/cleanup
to idle, including two native cancellations. No guest edits or timing retuning
are used. Evidence is under `native/killer-right-gate-final/`.

Final Debug and Release packages both pass their CPU/VOX runtime self-test.
The existing LG no-SIM 400-slice physical-input smoke passes all 15 milestones,
two original key callbacks and the nonblank frame in each mode. OT SIM runs use
a 12,000-slice bounded budget (11,999 counted CPU slices because reset remapping
skips the first counter increment); each reaches native UI/startup cleanup and
submits exactly 67,294 frames matching the startup PCM control byte for byte.
Initial LG trials with SIM and with an accelerated diagnostic timer did not
reach input within400 slices; they are excluded from the passing default smoke.
No full regression is run. Package/file verification and installation are
recorded separately from these firmware checks.

## 2026-10-07 follow-up: native calibration and complete power-off

The later report of an impossible-charge warning followed by unknown packet
`(297,)` exposed two distinct problems. The former battery adapter substituted
report registers and one notification while retaining invalid calibration and
an analog error state. The replacement supplies a coherent protected virtual
factory container; original checksum, filtering, percentage, voltage status,
reports and notifications execute. Native Home now reports percentage100,
validity1, analog state7, voltage status0 and service flags42. These are virtual
board assumptions and original firmware observations, not factory measurements
or deductions from the acoustic recording. The exact field changes, sources,
confidence and affected code are in [battery evidence](ot715-virtual-battery.md)
and [factory evidence](ot715-factory-resources.md).

Packet297 is the final one-halfword0129 shutdown transaction, separate from the
immediate key sound. It now completes its bounded owned transmit; no A0 receive
or guest success result is invented. The original counter-four wait, cleanup,
RAM preservation and final0001 power store execute. The preservation copy
overwrites old low DSP code. Completed endpoint histories retire only those
bytes after validated power removal; live transactions and all surviving code
remain checked. The already-off auxiliary domain also retires its redundant
pending OFF when the original power cut commits. See [shutdown root cause,
addresses and ownership tests](ot715-shutdown.md).

Fresh full physical holds use the unchanged default virtual timing and a
30,000-quantum/600-second bounded capture budget. Home reaches committed
PC03C0B294 at tick18736 with counter2333→2337; no-SIM reaches the same store at
17416 with counter2168→2172. Both have one completed0129, power control1, a closed
audio sink, no fatal loop and zero5517 battery-failure events at byte-verified
native probes. Source identities remain unchanged during each capture.
The no-SIM run additionally saves its actual powered-off graph, restores exact
CPU/RAM/NOR/time, stays stopped with zero new PCM, and performs ordinary Reset
with preserved storage and identical startup PCM. These are complete phone
captures, separate from isolated protocol fixtures.

**The Home immediate cue remains unresolved.** Both routes genuinely cancel it
before DATA and submit zero key-cue PCM. This is distinct from muting/routing:
the later A307 file still submits67,294 frames. The combined startup/file WAVs
contain134,588 frames at22,050Hz with PCM SHA256
`d0321131641d9f2a42450aaae94767e545ba12febf2f1dddf8b200569fb59925`.
No cancellation delay or input-handler sound bypass is added. This native
ordering on the virtual board does not establish the real handset's Home timing.
The calibrated menu capture does complete2,999 C-cue frames with the unchanged
`f9321fda77da6b4d5366d9b6d6bdcebc628f47f33f0e25dc338c78b695dd7ca6`
PCM hash. That capture preceded terminal-only corrections, which do not tune
the renderer, pitch, volume, duration or unrelated device audio.

Ignored evidence is under `c-button-drum-20261007/native/`:
`home-native-poweroff-complete/`,
`no-sim-native-poweroff-archive-reset-complete/`,
`menu-full-hold-battery-shutdown-final/`, and
`final-native-poweroff-acceptance.json`. The public cue report deliberately
keeps `success=false` for the canceled Home target; the separate acceptance
record identifies successful native shutdown without relabelling silent audio.

### Focused checks and reproduction

No full regression is run. Current affected selections pass:381 deduplicated
factory/analog/RF/battery/flash cases;412 protocol/state/CLI cases with four
Windows symlink-privilege skips;169 RF/start/melody/C-state cases;74 shutdown and
auxiliary-power cases; and11 strengthened completed-history archive cases.
These overlapping selections are not summed into a suite total. Constructor
fixtures across affected device components now compare the mapped overlay
separately from immutable physical NOR. Their two migration selections pass
1,072 and54 cases. One external LG native-audio smoke and24 public-tracer tests
pass. Firmware-missing preliminary skips and stale-fixture/diagnostic failures
are retained in investigation reports and excluded from these final results.

Relevant commands, with external firmware and new output directories:

```powershell
$env:OT715_FIRMWARE = '<external OT715 raw image>'
.venv/Scripts/python.exe -m pytest -p no:faulthandler -q tests/test_ot715_shutdown.py tests/test_ot715_aux_power.py tests/test_ot715_retired_history.py
.venv/Scripts/python.exe scripts/trace_ot715_c_sound.py $env:OT715_FIRMWARE --context home --hold-quanta 20000 --max-quanta 30000 --timeout 600 --output artifacts/ot715-home-poweroff
.venv/Scripts/python.exe scripts/trace_ot715_c_sound.py $env:OT715_FIRMWARE --no-sim --hold-quanta 20000 --max-quanta 30000 --timeout 600 --output artifacts/ot715-nosim-poweroff
```

The Home/no-SIM tracer returns nonzero when the target cue is canceled; inspect
`capture_completed`, `native_powered_off`, `failure` and `cue_lifecycle`
separately. Extra passive warning probes and actual-off archive/Reset checks in
the retained final capture wrappers do not alter guest execution. The public
battery/hash tool uses native flags42, validity1, analog7 and voltage status0;
its first attempt with obsolete flags0A failed before key contacts.
The corrected tool passes a fresh native Home run, five full-battery samples
over four modeled seconds with an unchanged LCD battery icon, ordinary and
held hash contacts, native display-timer completion and archive continuation.
The report is
`final-c-home/native/public-battery-hash-calibrated-final/report.json`.

Final Debug and Release builds both pass CPU/VOX runtime self-tests. Each
packaged OT SIM boot reaches native startup cleanup and a nonblank display
within12,000 slices, retaining exactly67,294 startup PCM frames and native
100%/validity1/status0. Each packaged LG no-SIM400-slice physical-input smoke
passes its native milestones, two key callbacks and nonblank display.
Reports are `final-c-home/final-package-ot-smokes.json` and
`final-c-home/final-package-lg-smokes.json`. These exercise the final compiled
runtime; the earlier preliminary builds are excluded. Final executable SHA256:
Debug `a6fa1ceb10c4e149cab90cebe0619bd5b513672560b06da53a6940f13cff213e`;
Release `88781037099bf27a2dfe3c07e1fbd0a8227f0a9c52266234b77e37c11568796d`.

## 2026-10-07 follow-up: file wake after completed Games audio

The first post-cancellation capture above used key request1 and file request2.
The original counter is shared with Games: after the first Killer Expo gate
explosion and a held-C game exit, the next held-C route cancels key request5
and starts the same A307 file as request6. Its fixed commands, format and
timebase are unchanged. The file endpoint now admits the native successor
byte, including modulo256 wrap, only with the retained C release, counter,
driver cache, three publication sources and completed preceding VOX ownership.
Saved DATA/EOF/cancellation state uses that actual request. See
[the focused repair and validation](ot715-game-exit-shutdown.md). This does not
resolve the separate immediate Home cue cancellation.

## Follow-up: power-off after Infrared and a completed C cue

Infrared activation followed by held C to Home completes the generated cue.
The second Home hold publishes a new native C setup after RF retirement.
The prestart observer now retains the balanced prior DATA/cleanup ownership
and actual new publication, supporting its cancellation and the later file
sound. See [the focused repair and validation](ot715-infrared-shutdown.md).
The immediate Home cue still follows its native pre-DATA cancellation; this
change does not substitute the later power-off sound for that cue.
