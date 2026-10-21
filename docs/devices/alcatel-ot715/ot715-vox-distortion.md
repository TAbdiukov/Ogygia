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
   are unchanged by this fix. With the current native helper, a bounded PCM FIFO
   feeds one continuously owned SDL channel, avoiding per-frame Sound promotion.
   Older helpers retain the queued-Sound fallback. A postmix capture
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

## Historical live throughput measurements before ARM/MMIO optimization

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

## ARM/MMIO throughput follow-up

The subsequent investigation starts from `e4917db`, after the decoder and initial
channel-ownership corrections above. All optimization changes preserve the
configured CPU instruction allowance, board phases, snapshot deadlines, IRQ
arbitration, 8 kHz decoding and existing host-format conversion. Original guest
instructions execute; no untransmitted audio is produced ahead of DATA.

The remaining cost is host dispatch. An exact first-to-last Cow attribution
window contains 4,336 board intervals, 4,758 CPU runs and 3,902,440 native
preinstruction admissions. Admissions include aborted/retried loads and are not
committed instructions or physical cycles. Even after earlier native filtering,
24,724 callbacks still cross into Python. Of 6,580 ordinary device reads, 2,672
read IRQ pending status and 1,125 read back the just-staged outgoing mailbox.
The controller methods' arithmetic is cheap; callback routing, barriers,
register observations and diagnostic publication account for the larger cost.
Profile timings establish attribution only, not realtime capacity.

After those general dispatch reductions, a WASAPI Cow run delivered its
2.501538-second first-to-last DATA span in 2.606916 wall seconds, retaining all
126 chunks but inserting six gaps. Its DATA118-to119 interval alone consumed
155.787 ms of host time for 19.615 ms of board time. Selective profiling locates
all 3,990 LCD port stores, including 1,900 GRAM words for a complete 100-by-150
repaint, inside that interval. Only 36 CPU runs occur there; Python LCD dispatch
dominates the burst. This is an emulator host-throughput fault caused by a
screen redraw interrupting timely audio production, independent of sample rate.

The optional native transport removes repeated boundary crossings:

- Original aligned scalar loads check live instruction bytes, full CPSR and
  effective address. DSP clocks/countdowns are freshly derived at every CPU
  interval and after actual programming stores. IRQ status reads use a live
  controller-owned scalar refreshed by existing IRQ mutations. Outgoing mailbox
  readbacks mirror accepted staging stores; incoming replies keep their original
  guards and `reply_reads` side effects.
- Snapshot request/release stores mutate the same immediately shared latch at
  the architectural store. Existing device advance completes requests. A proved
  zero poll stops at its committed successor before the original LSRS: it yields
  CPU execution without changing device time or generating completion.
- Precisely proved repeated stores retain existing state and publish the same
  passive events. Ordered read/write history is visible before Python observers;
  unknown callbacks revoke future authorization. Diagnostic warning and blocker
  thresholds retain the ordinary callback path.
- Mapped write fragments consume the original architectural transaction in C.
  The device receives the original width exactly once. Both peripheral and LCD
  buses retain direct-host/invalid-fragment fallbacks. Native exact-PC lookup,
  live shared-memory reads, complete byte-proof batching and register-batch reads
  reduce transport work without caching guest results. The narrowed watcher
  registration still covers every overlapping access.

The LCD burst has a separate bounded transport. Only original STRB sites
`03CF1272` and `03CF127A`, writing data bytes while the original GRAM command,
mode, mask, selected panel and cursor are valid, can enter its native journal.
The live panel descriptor is checked from the actual shared guest RAM at each
store. A byte budget cannot cross the last valid cursor word, including an
already pending high byte. Every original instruction and mapped store executes.
Before any Python callback or CPU return, the same LCD write implementation
applies the captured bytes, original CPU/time context and original panel to its
port history, digest, partial-word state, GRAM and pixels. The LCD provides no
guest readback; unsupported reads keep their original trap. The initial pixel
milestone must already have occurred so its stop boundary cannot be deferred.
Every Python callback revokes permission; a later ordinary successful LCD write
must prove a fresh budget. Another native device journal must be empty before
acceptance and is suspended until LCD publication, preserving cross-bus order.
Unknown contexts, changed policies, full journals and exhausted budgets execute
the original writer, including its original exception/fragment behavior.

An optional compiled LCD controller observer applies those accepted payload
batches with the same high/low assembly, masked GRAM writes, vertical pixel
coordinates, hidden rows and packed output as the Python implementation. It
retains each byte's counters, history, digest and trace ordering. It is entered
only after the original framebuffer milestone and while the canonical
controller, display, callbacks and bounded integer state are proved. Unbounded
host-injected values keep Python arithmetic. This moves LCD emulation work to
compiled code; it does not defer drawing past an observer or substitute guest
rendering instructions. Its separate Python 3.11 stable-ABI companion is
optional, source/hash checked and rebuilt independently of firmware inputs.

Ownership/diagnostic checks, code or device replacement, detailed tracing,
unsupported contexts and older helpers retain conservative fallbacks. Host
pointers, mirrors and learned contexts are excluded from save states and rebuilt
around the restored phone. The [shared native contract](../../shared/native-hooks.md)
describes the primitive boundaries.

A separate paced-SDL test exposed another queued-Sound race: the pinned pygame
completion callback can choose its no-queue branch before acquiring the GIL,
while the producer then queues against the old owner. In the recorded Cow run,
125 of 126 submitted chunks survived; the missing 441-sample chunk was nonzero.
This differs from the earlier overlapping-channel bug. The native PCM FIFO
copies already converted PCM directly into callback space and removes per-frame
promotion. It primes two actual callback extents once; EOF flushes a short
stream, and later underruns do not restart buffering. VOX takes the byte-copy
path without gain, smoothing, filtering or resampling. Zero-lead 20 ms producer
tests preserve all content at 8 kHz and 22.05 kHz on both dummy and WASAPI.
Prequeued audio is not a throughput test: sustained ARM starvation remains visible.

Final live checks use WASAPI. The pinned SDL dummy driver's integer millisecond
callback delay runs 256-frame/22.05 kHz callbacks faster than their nominal audio
clock. This diagnostic limitation does not justify changing guest timing or
buffering to hide a sustained producer deficit.

`scripts/measure_ot715_vox_throughput.py` records imported source and native
library identities, resumes the reset-derived Sounds checkpoint and uses only
original keypad contacts. Controlled elapsed-policy comparisons require
identical CPU, RAM/NOR, IRQ, timers, DSP, raw/host PCM and clock/work-accounting
contracts. Realtime checks separately require complete native EOF/cleanup,
ontime first-to-last DATA and an exact contiguous final postmix stream, allowing
only leading/trailing presentation silence. The native observer only copies
bytes and never calls Python. Reports marked attribution-only or
policy-equivalence do not prove continuous live playback.

Current-run evidence is retained under the ignored
`artifacts/devices/alcatel-ot715/vox-throughput-20261021/` directory.

### Wrap-up validation and remaining gap

The final frozen V26 runtime preserves Cow's complete controlled elapsed-policy
contract against the earlier reference: CPU, RAM/NOR, IRQ, timer/DSP state,
clock/work accounting and raw/host PCM are identical. Its separate complete LCD
contract also matches the ordinary V22 writer: port counts/history/digest,
partial bytes, GRAM, packed pixels, coverage and display state. All 3,799
journaled bytes between first and last DATA use the compiled observer, and the
journal is empty at completion.

The final quiet WASAPI capture **does not pass continuous realtime playback**:

| Measurement | Final Cow result |
| --- | ---: |
| Original native frames / natural EOF | 126 / yes |
| First-to-last DATA, board time | 2.501538 s |
| First-to-last DATA, wall / process time | 2.603325 / 2.578125 s |
| Exact captured chunks | 126/126 |
| Inserted gaps | 9, totaling 1,679 samples / 76.15 ms at 22.05 kHz |
| Largest gap | 839 samples / 38.05 ms |
| Cancellations / output errors | 0 / 0 |

The raw 8 kHz PCM hash remains
`18afca50c1732576bbfd98320bd681830bea6aacd0da59d9537f8505daff09f3`.
Source, both native helpers and the measurement tool retain their recorded
identities throughout each capture. The final reports are
`optimized-v26-cow-policy-complete/measurement.json` and
`optimized-v26-cow-wasapi-final/measurement.json` beneath the evidence directory.
The user requested compilation, commit and push at this point, so further
throughput investigation stopped. Final-revision continuous Yeah, Cuckoo and
Bird playback was not subsequently verified. This is validated dispatch work
and diagnosis, not a claim that the original continuous-playback objective is
complete. No hardware timing or audio post-processing workaround was added.

The final LCD implementation passes 40 checks with the external firmware and
compiled helpers, including exact original-loop CPU/controller/display/history
comparisons, conservative fallbacks, save/load, 190 stateful randomized masked
row batches and trace-exception publication boundaries. Optional helper fallback
and shared transport checks are recorded separately; overlapping selections are
not summed into a complete-suite claim.

After rebuilding both helpers into their normal runtime locations, the final
focused shared/OT transport selection passes **481 checks with zero skips**
(external OT and LG firmware paths supplied). It covers the compiled observer's
loader/provenance fallbacks, pending/sparse ordering and lifetimes, passive
journals, architectural fragments, callback barriers, scalar/live reads,
request/poll/latch boundaries, CPU register and memory transport, exact PCM
transport, IRQ status, DSP reads and mailbox readback. The release package
compiles successfully and both staged and installed runtime self-tests pass.
These checks establish implementation/regression behavior; they do not turn
the failed WASAPI continuity result into a pass.
