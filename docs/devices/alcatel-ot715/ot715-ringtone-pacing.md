# Native ringtone pacing and host throughput

Investigation starts at `d1502a2`, external KK188451 SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The reported Film and Mozart are IAL entries20/22, sources `90A3A316` /
`90A3A318`, original locations `03AFBC5A` / `03AFBE5D`.
Both run the original ARM interpreter and program `0600B000`; they do not
use the polyphonic SEQ/DSP stream.

## Diagnosis

The bounded elapsed policy prevents autonomous frame work from starving the
native main loop and its key-admission epoch. It also exposes the existing
host-throughput deficit: the baseline requests6,000 instructions for each
high-selector board phase, up to10.4 million requested instructions/second.
These are work allowances, **not cycles or MHz**. Neither GSM nor successful
ARMv4T execution establishes the handset's physical ARM frequency.

An original Film/Mozart A/B from the same post-init Sounds checkpoint preserves
every ordered `(descriptor, tone control, native duration)` tuple. The native
tempo and divider values do not change. A276.9 ms Film clip nevertheless ends
before its next native transition arrives2.606 host seconds later. The result
is a normal-pitch short note followed by2.329 seconds of unintended silence.
No malformed sound command, changing gain or alternate clock selector explains
that trial. Host SDL consumes a finite clip in real time while the ARM
interpreter falls behind. Capture WAVs concatenate submitted clips and do not
show those intervening live silences.

| Same checkpoint, baseline work allowance | Guest span | Host span |
| --- | ---: | ---: |
| Film, bounded |3.471 s|24.408 s|
| Mozart, bounded |3.471 s|25.431 s|
| Film, legacy unbounded |3.475 s|5.748 s|
| Mozart, legacy unbounded |3.471 s|4.479 s|

These are diagnostic, contended trials, not quiet release benchmarks. The
legacy policy fails sustained native game input and is not a safe remedy.

A separate8-note cProfile run attributes92% of time to CPU execution,5.3% to
tone rendering/conversion, and0.057% to strict IAL validation. A lower-overhead
1,600-phase Film probe commits9.516 million instructions in0.923 guest seconds.
1,586 slices execute their entire6,000-instruction allowance; only14 stop at an
IRQ gate. Gate-credit rounding cannot explain most of this slowdown.

Roughly51,000 writes in that interval originate in native power arbitration
`03C0B0DE..03C0B236`: `B1C4` writes halfword3 to `060028DC`, and `B22A` writes
halfword1 to `06003000`. Those are distinct from the established command2
sleep store at `B20E`. **UNKNOWN:** additional electrical effects of `06003000`.
Repeated writes are not evidence to invent a new sleep or clock-gating rule.

The only pacing exceptions are already guarded pending DSP/NOR waits and
native command2 sleep. Unknown hardware calls do not secretly select a different
CPU rate. The existing sixfold selector relation remains intact.

## Bounded rate experiment

The same original Run Run Run origin receives100 raw mouse/numpad contacts,
then held C, over12.263 modeled seconds. Direct typing is off; no host admission
wait or guest key-quota reset is supplied.

| Work scale | High requested instructions/phase | Accepted incl. C | Rejected | C |
| --- | ---: | ---: | ---: | --- |
|1|6000|101|0|Home|
|1/2|3000|101|0|Home|
|1/4|1500|101|0|Home|
|1/8|750|5|96|Ignored|
|1/16|375|5|96|Ignored|

The two failing rates retain epoch19311 while rendering continues. Native
`03C0A8EC` rejects the sixth contact. This brackets a tested compatibility
boundary between750 and1500 requested instructions/phase, not an exact
physical frequency. A simple boot-time bisection would select invalid input
behaviour; multiple constraints are required.

Fresh quarter-rate Killer Expo and separate-process English persistence pass
native calibration (baseline14/new2), startup STOP/RELEASE, original game
initialization/update/render and physical6/action15 movement. However, its
first nonblank frame occurs3.600 guest seconds after reset and Home at8.178,
which does not match the approximately2-second first-frame observation.
Passing functional milestones alone does not justify that rate as default.

## Host corrections

Standard OT bus writes now invalidate native counter polls once rather than
twice. Counter history still drains before DSP history and before the write.
External LCD/NOR writes and direct device writes retain their invalidation.

An optional generic native filter batches **proved no-effect repeated stores**,
enabled by default only on OT. `native_poll_cache=false` also disables this
acceleration; measurement tools expose `--no-native-repeat-writes` for A/B runs.
Only OT authorizes the two original halfword contexts above, after a normal
write succeeds and the retained value matches. Every architectural STRH still
executes. Each hit checks live code, full CPSR, PC, address and source operand;
it records the transaction in the same ordered bounded ring as counter reads.
New values, overlapping mutations, changed routes/code/state, detailed tracing
or missing helper support retain the ordinary callback. There is no new device
success, sleep, interrupt, timer or register meaning.

The shared PCM sink avoids interpolation when the source and mixer rates are
identical. Exact signed16 gain/rounding bytes, captured samples, clip extents,
transitions and different-rate resampling remain unchanged. This applies to
both devices; isolated conversion gains are not whole-phone speed evidence.

Live IAL output now lasts until an original register rest, retune or disable.
The software countdown predicts a finite capture extent, but does not establish
a hardware auto-off. The previous host clip ending at that extent was therefore
an independent bug. An optional native SDL effect maintains oscillator phase
across audio buffers without running Python or advancing guest time. Muting,
rest, retune and disable release or replace the owned host channel. Cancellation
follows the original disable write rather than an earlier HLE stop. Finite
headless captures remain deterministic and unchanged. Missing helper support is
reported explicitly and retains finite playback. That pacing checkpoint used
the filtered triangle; the later [IAL pulse model](ot715-ial-tone.md) replaces
its steady waveform without retiming native note counts. Waveform, per-note
phase reset and short host gain ramps remain approximations.

## Final measured configuration

The selected compatibility allowance is `cpu_work_scale="1/2"`, or500/3000
requested low/high instructions per board phase. The sixfold relationship,
peripheral time and native calibration remain separate. It passes the original
baseline7/new1 calibration within its eight-count tolerance; that is not
independent evidence for a physical CPU clock. Earlier `cpu_work_scale=1`
checkpoints require that explicit work rate and all other matching board/transport
policies; persistent NOR compatibility alone does not make an archive loadable.

Quiet fresh-reset trials use the same final implementation, original NOR,
local SIM, bounded elapsed mode, optimized Python, no work meter or profiler,
and narrow observational milestones. Launch/image loading precedes guest reset
and is excluded. The first four rows use dummy audio; the last two use WASAPI.

| Configuration | First nonblank guest / host | Home visible guest / host | CPU time to Home |
| --- | ---: | ---: | ---: |
| Scale1, stores unbatched |1.397 /18.991 s|5.472 /64.926 s|62.563 s|
| Half, stores unbatched |2.108 /12.600 s|6.306 /43.034 s|40.719 s|
| Half, stores batched |2.108 /8.959 s|6.306 /38.890 s|36.094 s|
| Half, batched repeat |2.108 /8.463 s|6.306 /41.152 s|37.734 s|
| Half, batched WASAPI |2.108 /7.214 s|6.306 /34.656 s|33.938 s|
| Pre-LCD exact defaults, WASAPI |2.108 /6.109 s|6.306 /28.967 s|27.891 s|

The pre-LCD default run uses source tree SHA256
`af716385f19f5e419e1e507aca72f6c66652a4f6dffb5cd7ad7fc09c4da02865`
and helper SHA256
`483cc629ea5d2da074bf4a2502d0a8944a79069d3c3157f4dda95609be6114f0`.
The earlier table rows use the same behavior with explicit trial flags; their
source tree `37175bce…` predates default/tool alignment and host-handle exclusions.
The exact-default trial has no work/filter overrides, passes original startup
and STOP/RELEASE, and reports unchanged source across measurement. Its faster
wall result also demonstrates host variability;29 seconds is not a guaranteed
boot time.

All half trials start audio at2.239615 guest seconds, finish animation at
5.086731, reach native DSP completion at5.291538, and Home at6.306346. The
modeled playback lifecycle spans5290 ticks, or3.051923 guest seconds; the decoded
score remains3.051888 seconds. In the real-output trial audio begins
at8.172 host seconds, or7.029 in the exact-default trial. Its nominal PCM duration
predicts a host end near10.081 seconds in that final trial, but actual mixer EOF
was not measured. Native DSP completion is observed at20.727 host seconds and
animation ends at18.714. The host score can finish before the slower live
animation; real-time synchronization remains limited by host execution.

The filter's whole-boot wall improvement is only4–10% against the half unbatched
trial, with7–11% less process CPU time. Variability is visible above; the actual
audio-driver run is not an interchangeable duplicate of the dummy trials.
Half OFF/ON complete CPU banks, mapped RAM/NOR hashes, device histories and guest
stage times match exactly. The native filter accepts80,218 stores at two proved
contexts. Only performance and host presentation differ.

The public original-key Film/Mozart test, with WASAPI22050Hz signed16 mono and
the half allowance, preserves all46 original control/duration/frame tuples and
byte-identical finite-plan WAVs. Film's3.471346 guest-second preview spans
12.208 host seconds without filtering and5.975 with it; Mozart spans11.837 and
5.493. These are post-init trials, not cold-start validation. Across25 enabled
intervals exceeding their predicted clip extent, the actual held channel stays
owned and busy. Thus unintended EOF silence is fixed; playback tempo still
depends on how quickly the host executes native firmware. Original divider
pitches have not been stretched or replaced.

A pre-LCD post-init eight-note Film profile, with concurrent validation
and headless capture, spends19.324 of24.150 profiled seconds inside CPU
execution (about80%),2.405 in device advancement and1.434 in rendering/submission.
These inclusive timings are not an additive breakdown or release benchmark.
Strict IAL validation takes0.021 seconds. Ordered history drain/flush and slow
register reads remain measurable host costs. The existing guarded DSP
cooperative wait is active; no new missed completion or supported sleep rule
was established. A next performance probe should attribute remaining slow
reads by original PC/address before changing any device semantics.

## Functional validation

Fresh intended-default native game, settings writer and separate cold-reader
workers all start at PC/time zero. They pass calibration, startup PCM and
original STOP/RELEASE/cleanup without sound errors. Killer Expo reaches state40,
initializer `03EEC6D8`, update/render and original `03EE519A` physical6/action15;
movement differs from no-key input by `(0,-2)`. Original4/2/8/5 controls remain
valid and joystick fallback remains disabled. An additional100 raw physical
contacts, Direct typing off, all return through native handlers without rejection;
held C reaches Home.

The original Tools/Settings/Languages route writes `622B=01` and `6205=04`.
Delayed NOR completes without pending operations or errors. A separate process
loads only the saved NOR deltas and verifies native getters and English menu
selection. The game/writer/reader's19/37/31 protected-image checkpoints are
unchanged. Their deterministic Home times are6.314–6.332 guest seconds; concurrent
host timings are not performance evidence.

The fresh deterministic store-filter OFF/ON comparison matches full CPU banks,
mapped-memory hashes, serialized guest device state, histories, IRQ, requested
and committed work at250/1000/4000/8000/12000 phases. Both commit33,866,550
instructions including a100-phase save/load continuation; ON batches81,549
proved no-effect stores. Restoration discards runtime proofs and learns them
again. The save/load comparison separately excludes only host redraw/rebind
counters and canonicalizes set ordering; raw differences are retained privately.

Debug and Release build through `scripts/build.ps1`, preserve user files in
their normal installed folders, and pass staged/installed runtime self-tests.
Both installed packages execute original OT OS bootstrap and LG scatterload/
continuation with matching staged executable and native-helper hashes. Final
full-suite results are recorded below separately from focused reruns.

The complete pre-LCD suite collected6,980 tests:6,901 passed,9 failed,41 setup
errors and29 skipped in2,193.24 seconds. All50 failed/error cases exhausted
historical test work bounds before their unchanged original-PC endpoints:
49 used a shared single-phase512-work helper, and one fresh boot allowed only
1,400 phases. The component helper now retains its original work allowance
using the inverse configured scale; fresh boot allows up to3,000 phases and
still stops only on the original native reply. No DSP assertion or guest
behavior was weakened. Separate private diagnostic reruns passed137 and116
tests before these repairs were applied. These reruns do not turn the failed
full run into an all-green result.

After applying the two fixture repairs, all15 affected DSP/sound/boot modules
and the complete held-oscillator module pass693 tests with zero skips in356.76
seconds. The applied LCD cache, bus, native GUI, display-state and code-guard
selection separately passes126 tests in19.89 seconds. These are focused reruns;
the final full-run result is recorded separately.

Of the29 skips,23 are native-only group/sparse tests parameterized with the
Python backend; their native counterparts ran. Six require Windows symlink
privilege unavailable on this host. Both external firmware images were supplied.

## LCD observer follow-up

The OT-only display observer now compares visible pixels before modifying its
host image or dirty rows. All original LCD transactions, GRAM changes, masks,
cursor movement, counters, history and coverage remain observed. A first
visible zero write still switches sources and captures. Direct GUI capture
validates ownership/code before reusing normalization of exact native bytes;
host-only caches are excluded from save states. Shared/LG display code is unchanged.

A native five-operation comparison (bulk drawing, identical repeat, vertical
word, masked clear and its identical repeat) matches CPU context, RAM hashes,
ordered bus traffic, GRAM/cursor/masks, pixel/image hashes, coverage and
milestones. Host captures drop from5 to3 while changed images remain3.
This removes redundant observer work rather than accelerating guest drawing.
The pre-LCD headless Film profile spent0.621 of24.150 seconds in display work;
it was not a windowed boot measurement or proof of the principal bottleneck.

Four quiet fresh resets alternate the frozen original and optimized display
modules, two trials each. Windows video and WASAPI22050Hz signed16 mono are
confirmed; no profiler/work meter runs. The final production source tree is
`8850b5e6d3eaa343aec7800f2646359bb51f25643d8fa56cd5451c3b5bdf0588`,
with the same native helper above. Private reports additionally identify the
exact frozen modules used by each trial. A dummy-video preliminary trial is
retained separately and excluded from this comparison.

| Stage | Guest seconds, both | Original host seconds, two runs | Optimized host seconds, two runs |
| --- | ---: | ---: | ---: |
| First nonblank |2.107500|5.719 /6.438|5.830 /5.565|
| Audio begins |2.239615|6.426 /7.226|6.737 /6.233|
| Animation ends |5.086731|14.872 /15.631|15.493 /13.971|
| Native DSP completion |5.291538|16.567 /17.338|17.849 /15.619|
| Home visible |6.306346|23.594 /23.965|26.255 /21.614|

Median Home wall time is23.780 original versus23.935 optimized; process CPU
times are23.438/23.609 versus26.078/21.313 seconds. No whole-boot speed gain is
established: the optimized trials span4.641 seconds. All guest stage ticks,
full CPU context, RAM/NOR hashes, ordered LCD bus state and visible pixel
hashes match. Captures fall18 to14 while changed images remain13;
26,600 LCD transfers and57,704 native GUI writes remain intact. Startup PCM
and native STOP/RELEASE retain their original behavior.

An isolated50,000 equal-word observation/capture workload improves median
wall time1.314 to0.310 seconds (about4.24 times faster). It proves reduced
duplicate presentation cost, not4.24 times faster phone emulation. Evidence
is under `lcd-capture-optimization-20261006/`, including native equivalence,
four boot reports, paired summaries and the isolated benchmark. Host CPU
throughput and live startup audio/display synchronization remain unresolved.

Final-LCD fresh native game, settings writer and separate cold-NOR reader all
pass under unmodified production defaults. Matching stage names give exactly
the prior deterministic guest ticks (Home entry10838, return10852, fields10853,
visible10976); entry and visible must not be compared interchangeably. CPU,
timers, IRQ, DSP, LCD and NOR state match the prior run. Original English writes,
delayed NOR completion, protected-image checks and100 raw physical contacts/
held C pass. Their concurrent host times are not performance measurements.

Final-source Debug and Release builds pass staged and installed runtime
self-tests. All four installed-package smokes pass: original OT OS bootstrap
and LG continuation/scatterload for each build. Executables match their staged
copies, and bundled native helpers match the validated helper hash. User
firmware, settings and saves remain intact.

The final full suite covers exactly6,996 collected cases across four isolated
pytest processes, with file-level fixtures retained, distinct temporary paths
and both external firmware images supplied. Its disjoint collected IDs equal
the whole-suite collection. Results:6,965 passed,29 skipped,2 failed,zero setup
errors in1,068.94 seconds overall wall time. Production, helper and complete
test-tree hashes remain unchanged. All OT cases pass. The two LG subprocess
validators (Names navigation and Composer preview/stop/repeat) expire their
unchanged host deadlines under concurrent load, without a guest trap.
Their unchanged quiet rerun results are reported separately below; this
partitioned run must not be described as a single all-green pytest run.

The exact two LG tests then pass quietly without changing source or deadlines:
2 passed,zero skipped in85.56 seconds pytest time (86.35 seconds runner wall).
Names completes its native sequence in23.55 seconds with no error. The full
run's deadline failures remain recorded; these separate quiet passes validate
the affected native routes without claiming the parallel run was all green.

Final full-run logs/JUnit, commands, partition safety/collection checks and
source hashes live in `artifacts/shared/ot715-ringtone-pacing-final-full/`.
Skips retain the23 intentional Python-backend native-only and six Windows
symlink-privilege cases described above.

Runtime proofs and host callback/mixer handles are excluded from save states. Pending
history drains before saving, and restored retained values require new original
store proofs. Guest hardware/NOR state is preserved.

## Reproduction

`scripts/measure_ot715_tone_timing.py` runs the original physical-key preview
route and records guest ticks, actual host intervals, native control values,
submitted frames and whether the previous SDL clip remains busy. Optional
`--meter` adds requested/committed work and is an instrumented measurement.
`--config` selects a rate before fresh reset; explicit checkpoint experiments
are labeled separately and do not validate earlier initialization.
`--no-native-repeat-writes` disables the default store filter for A/B trials.

Use the valid existing post-init Sounds checkpoint with Up5/Down2 to reproduce
Film/Mozart, or start fresh and record the current native catalogue selection.
`--legacy-pacing` requires an explicitly matching legacy archive/profile; it
must not silently change an in-flight saved timing policy.

Private evidence is under
`artifacts/devices/alcatel-ot715/ringtone-pacing-20261006/`,
`runrunrun-sustained-20261006/`, `milestones-fresh-quarter-20261006/`,
`milestones-final-half-nativewrites-20261006/` and
`raw-physical-killer-final-half-20261006/`, `lcd-capture-optimization-20261006/`,
`milestones-final-lcd-20261006/` and `raw-physical-killer-final-lcd-20261006/`.
The supplied startup recording is not a Film/Mozart reference, and is not
embedded or used as an emulator asset.
