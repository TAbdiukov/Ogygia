# VOX ringtone distortion: queue ownership and decoder throughput

## Diagnosis and scope

**VERIFIED OBSERVATION (2026-10-21):** the emulator could overlap correctly
decoded VOX samples during host playback. It also repeatedly decoded a growing
history on every frame, eventually taking longer than the media being played.
These are emulator output/decoder scheduling faults. Changing the firmware's
sample rate or processing its waveform is not the correction.

**UNRESOLVED:** these fixes do not establish continuous live playback on the
investigation host. Subsequent native C postmix captures still show starvation
because original ARM/MMIO execution delivers frames slower than real time.
The results below distinguish exact decoded/output samples from live continuity.

The investigation uses the external KK188451 image SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`,
starting from source revision `fe5de1a`. Firmware, decoded recordings, phone
storage, checkpoints, compiler output and raw captures remain ignored inputs.
No supplied firmware/decompiler C is compiled.

## Complete playback path

1. The native Sounds catalogue selects the A3 source handle. Cow, Cuckoo and
   Yeah are `.VOX` recordings, not SEQ instruments or IAL oscillator notes.
   Their original files contain 63, 378 and 70 eighteen-byte records respectively.
   The original preview requests two consecutive passes, without a codec reset
   between passes: 126, 756 and 140 transmitted frames.
2. The unchanged ARM file reader, sound dispatcher and stream1 driver own the
   descriptor, 504-byte encoded ring and frame scheduling. Each record contains
   fourteen GSM-HR bytes and a good-speech trailer `0200` or `4200` (TAF). The
   native producer changes command `0990` to `093C`, preserving the payload.
   The emulated endpoint validates original code, source prefix, ring consumption,
   request identity and publication addresses before accepting DATA.
3. Native activation index4 selects clock client5/class1 under the existing
   guarded virtual-board policy. START is `0437,1,1CBA,0`; CONTROL is `0225,1`.
   The shared driver scalar 5208 also used by SEQ is not a VOX sample rate.
   Native frame timing is measured in board phases at 5200/3 phases per second.
   Observed successive deliveries normally alternate 32/40 phases around the
   required 20 ms cadence; no host buffer state supplies a guest deadline.
4. The independent GSM-HR decoder unpacks the original least-significant-bit
   importance ordering and produces 160 signed PCM16LE mono samples per frame
   at 8,000 Hz. Re-running all thirty original resources against the committed
   original-PC-Suite preview hashes passes sample for sample, including the
   three reported ringtones. The existing [codec evidence](ot715-vox-codec.md)
   separately establishes that reference's provenance and rate. Sustained
   clipping is absent: Cow and Yeah each contain one full-scale sample and
   Cuckoo contains none before host gain.
5. Only delivered DATA supplies PCM to `HostAudio.firmware_pcm_append`.
   Its existing 8,000-to-22,050 Hz host-device conversion produces 441 mixer
   samples per 160-sample frame. Conversion, gain and signed sample handling
   are unchanged by this fix. A bounded host FIFO feeds SDL's current and one
   queued Sound. SDL mixes to the selected host audio device; a postmix capture
   observes this final stream, while `audio.wav` records submissions before
   SDL. A correct submission WAV alone cannot prove correct audible playback.
6. Original EOF drives STOP (`0225,0`), RELEASE and 1919 cleanup. Natural EOF
   drains accepted host PCM; native cancellation/replacement discards it.
   There is no fabricated B5/B7 completion and no output-dependent clock change.

## Fault 1: a queued Sound was mistaken for an idle channel

**VERIFIED OBSERVATION:** pygame-ce 2.5.8's
[`endsound_callback`](https://github.com/pygame-community/pygame-ce/blob/2.5.8/src_c/mixer.c#L268-L290)
promotes its queued Sound under the Python GIL, releases the GIL, then restarts
that SDL channel. Before and during promotion, `get_busy()` can be false while
`get_sound()` still identifies an owned Sound. The old host pump treated this
temporary state as completion and allocated another channel for the backlog.
SDL then played both channels at once.

An isolated real-SDL postmix test submits 100 constant, distinct 441-sample
markers, with all PCM available in advance. Before the fix it captures 43,730
samples instead of 44,100. At offset512, 370 samples contain the sum of two
markers, proving overlap independently of firmware speed, lossy decoding,
interpolation or acoustic judgement. Directly queueing two Sounds without the
host pump preserves all 882 samples. The
[SDL mixer loop](https://github.com/libsdl-org/SDL_mixer/blob/release-2.8.2/src/mixer.c#L362-L388)
continues a promoted Sound inside the same callback; it does not require padding
each frame to a host buffer.

The pump now waits while an idle-reporting channel retains a Sound owner.
Explicit stop/replacement also handles this state: stopping the owned channel
acquires SDL's audio lock and cancels the pending promotion. Ordinary transition
behavior and protection of recycled foreign slots remain intact. Three repeated
postmix trials preserve all 44,100 samples exactly, without overlap or gaps.
Deterministic callback-boundary tests cover both sides of promotion, cancellation,
replacement, natural draining and foreign ownership; an actual SDL regression
checks the final mixed samples.

The same comparison with actual decoded Cow, Cuckoo, Yeah and Bird recordings
fails for all four with the old host and preserves every submitted sample with
the corrected host on both the dummy driver and Windows WASAPI. One-pass host
extents are 27,783, 166,698, 30,870 and 97,902 samples respectively. These checks
prequeue the PCM to isolate output transport from guest throughput. Final-host
WASAPI evidence identifies `host.py` SHA256
`7983f1a1c2949cbf99395952c0e2a4a61904ec09041bae8d3444356af802d868`.

## Fault 2: quadratic work starved real-time frame delivery

**VERIFIED OBSERVATION:** `_render_frame` previously called `decode` on every
accepted prefix, reset the predictor and discarded all but the newest frame's
PCM. A 378-frame recording therefore decoded 71,631 frames' worth of history.
The second native preview pass continued this growth.

An isolated same-process comparison, with byte-identical output, measured:

| One source pass | Previous prefix replay | Incremental decoder |
| --- | ---: | ---: |
| Cow, 63 frames / 1.26 s | 0.388 s | 0.011 s |
| Cuckoo, 378 frames / 7.56 s | 15.695 s | 0.064 s |
| Yeah, 70 frames / 1.40 s | 0.446 s | 0.012 s |

Cuckoo's last prefix call took 66.78 ms and its maximum call took 140.13 ms,
before any ARM execution or host submission, exceeding the 20 ms media frame.
Incremental maximum frame work was 0.246 ms. These measurements establish the
decoder bottleneck; instrumented headless native run times are not a claim of
production window throughput.

The native adapter ABI2 now exposes create/frame/destroy operations for the
same existing GSM-HR predictor. A live request advances it once per accepted
frame. START, STOP and disposal release it; repeated file passes retain predictor
history. A decode failure discards the derived cache before any later retry.
The cache is excluded from save states. A restored stream reconstructs it from
validated, already accepted frames before decoding its next frame. Saved-time
PCM suffix reconstruction still uses the unchanged deterministic bulk decoder.
No future resource data is played early. Codec/packing policy and save-state
compatibility identities remain unchanged because output bytes and guest behavior
are unchanged. Source builds must rebuild the helper for ABI2.

## Validation and limits

The codec suite passes 91 tests with external firmware, including incremental
sample identity for all thirty original resources, independent predictors,
prefix restoration, invalid input, allocation failure and cleanup. The native
transport/save/load/ownership/clock/runtime-smoke group passes 270 tests in
81.08 s with no skips. The broader shared/LG PCM/SMAF and OT audio, SEQ, IAL,
generated-key and melody selection passes 836 tests in 328.56 s with no skips.
After the final empty-channel stop guard and predictor-failure tests, the
stream/codec-cache/runtime-smoke selection passes 75 tests in 40.30 s and the
shared PCM/clip/transitions/ramp selection passes 150 tests in 9.22 s, no skips.
These groups overlap and are not summed as a whole-suite total. Both external
OT715 and W5200 images were configured for the broader selection.

The native observer resumes a Sounds checkpoint produced by a fresh reset and
original physical menu contacts. It uses physical Down/Up contacts only:
Cow36, Cuckoo37 and Yeah45 each complete their full two-pass request, with exact
126/756/140 accepted frames, matching continuous decode, natural EOF and original
STOP/RELEASE/1919 cleanup. There are no host/VOX errors or cancellations in these
three completed selections. Cow's 126 individual PCM hashes and board delivery
times match the old implementation exactly, separating output correction from
guest timing. Bird's separate control completes 444 frames with the same checks.
No observer writes guest memory, registers, audio gates or DSP events.

The first combined four-selection harness ends at its 100,000-quanta budget
during Bird (192/444 frames). That overall run is incomplete, despite completing
the three reported ringtones beforehand. The separate Bird run supplies its
complete control evidence. Source changes are disclosed: unrelated concurrent
OT-756 edits affect the whole-source identity; the first Bird control also
precedes the final empty-channel stop guard. OT-715/decoder/observer identities
remain stable. Final host WASAPI checks and the 75/150-test selections exercise
the final stop guard separately. Bird was then repeated on the final source:
444/444 frames, exact PCM, one complete natural lifecycle, no errors and
`source_changed_during_run=false` with no changed paths.

The Release package rebuild includes ABI2 and passes both staged and installed
runtime self-tests. Generated files are installed by the existing merge-only
builder without deleting user storage or other files. Build identity is retained
in `build/package-staging/latest-release.json`; binaries remain uncommitted.
The installed executable also reaches `MILESTONE_OS_BOOTSTRAP` from the external
image with fresh isolated storage, exit status 0. This is a bootstrap smoke test,
not a packaged native ringtone replay.

## Remaining live throughput limit

A final real-time experiment uses the same reset-derived Sounds state, physical
contacts, production board pacing and final source. Its original C postmix
observer only copies output into preallocated memory; it does not enter Python,
allocate per callback or modify PCM. There is no observer overflow. Every
submitted chunk is preserved, but late native delivery still leaves gaps:

| Native request | Exact chunks | First-to-last DATA, guest | First-to-last DATA, host | Captured silence between chunks |
| --- | ---: | ---: | ---: | ---: |
| Cow | 126/126 | 2.502 s | 5.362 s | 2.864 s |
| Cuckoo | 756/756 | 15.097 s | 34.262 s | 19.277 s |

The host spans and gap counts describe those executions, not calibrated
benchmarks. A Cow control without any postmix observer takes 3.390 s; another
with playback disabled, no mixer/device opened and unchanged decoded PCM takes
8.293 s for the same 2.502 s guest span. Host load varies substantially. An earlier
Python postmix observer can also perturb scheduling, so its measurements do not
establish production throughput. These controls have different tracing/observer
loads and are not paired speed comparisons.

Profiling locates about 75% of elapsed time inside original CPU execution and
its Python MMIO callbacks, including about 11% in nested repeated code
verification. The native snapshot path performs roughly 25 request/poll/release
transactions per audio frame. Frame decoding/rendering accounts for about 3%;
the harness advance function itself accounts for 0.024 s of the 9.832 s profiled
run. Profiling adds overhead and establishes attribution, not real-time speed.

The playback-disabled control establishes that SDL output is not necessary for
the remaining shortfall. No further audio-specific correction sufficient to
eliminate it has been established. Changing snapshot deadlines, CPU work/board
ratios or the 8 kHz codec rate to conceal this would change unverified hardware
behavior. Preplaying untransmitted resource bytes or stretching/filtering PCM
would also evade the native transport. These changes are not made. Continuous
live playback remains an open throughput problem; the two validated fixes must
not be described as a complete audible-playback resolution.

The original assets are low-bit-rate speech-coded recordings. Their remaining
codec character is preserved. Physical handset DSP execution, exact oscillator
calibration, DAC precision and amplifier/speaker response remain unresolved;
neither the original preview hashes nor a host postmix capture proves physical
handset PCM identity. No rate, filtering, smoothing, envelope, gain or resampling
quality policy was introduced to hide the faults.

Private evidence is under `artifacts/devices/alcatel-ot715/vox-distortion-20261021/`,
`artifacts/devices/alcatel-ot715/ringtone-distortion-20261021/codec-timing.json`
and `artifacts/devices/alcatel-ot715/audio-distortion-audit/`. The first directory
retains the reset-derived Sounds checkpoint, baseline/final native observers,
raw PCM reports and JUnit results. Baseline observations disclose concurrent
source edits and establish behavior of their already loaded old implementation;
final captures separately verify their relevant runtime identities.
Additional live evidence is under `audio-distortion-audit/live-realtime-native-postmix/`,
`live-realtime-cow-no-postmix/`, `live-realtime-cow-profile/` and
`live-realtime-cow-headless-control/`. The original observer C and its generated
DLL are diagnostic artifacts, separate from the emulator and supplied reference C.
