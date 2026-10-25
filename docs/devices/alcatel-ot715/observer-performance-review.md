# OT-715 observer performance review, 2026-10-26

This review separates useful observer optimizations from the unfinished live
VOX throughput investigation. None of these changes alters guest instructions,
board clocks, interrupt deadlines, audio formats, decoding or final PCM.
Continuous realtime Yeah, Cow and Cuckoo playback remains a separate acceptance
criterion; passing observer tests or an isolated benchmark does not establish it.

## Filtered LCD trace accounting

The existing compiled LCD observer previously called Python's production
`Trace.__call__` for each accepted byte, even when neither `lcd` nor `lcd_bytes`
was selected for file output. The optional companion now performs that exact
filtered accounting in C for the canonical tracer. It retains event sequence,
recent-event insertion order, counts and suppression thresholds, including the
first 100 byte events and each 10,000th event. Controller histories, GRAM and
pixels retain their existing publication boundaries.

Detailed LCD tracing, custom tracers, replaced methods and injected state retain
the original three-argument observer path. The new four-argument export is
optional; the ABI2 entry point and source/output provenance checks remain intact.
Python integers retain unbounded arithmetic rather than narrowing to C counters.

An alternating original/filtered/filtered/original replay of 100,000 payload
bytes produced identical complete-state hashes in all four runs. Process times
were 1.203/1.578 seconds for the original accounting and 0.563/0.594 seconds for
the filtered accounting. This isolates observer cost; it is not a phone playback
measurement or a calibrated speedup under arbitrary host workload.

The new 23 filtered-trace cases cover thresholds, ordering, counters, file output,
method/subclass/injected-state fallbacks, old companions and the absence of
Python trace calls on the canonical filtered path. They pass with the matching
compiled companion; all 37 observer/loader/filtered-trace checks pass with zero
skips on the normal helper. Evidence, generated libraries and recordings remain ignored
under `artifacts/devices/alcatel-ot715/review-20261026/`.

## Passive GUI RAM observation

While the LCD owns the visible screen and the first framebuffer milestone
already exists, the ordinary GUI RAM-write observer only increments a diagnostic
count. The optional shared RAM counter now performs that count at the original
pre-write observation. Every ARM store still executes; the fast path checks all
84 descriptor bytes plus the two-byte handle and owner on every accepted write.
First-pixel milestones, GUI dirty handling and unsupported contexts keep the
ordinary callback.

CPU callback boundaries revoke permission and publish the live count before
later observers. Canonical callback identities, descriptor ownership and memory
allocations must be proved again before activation. Counter storage and host
pointers are excluded from save states; restoration binds fresh storage from the
saved integer count. Older native helpers retain the complete Python observer.

After removal of the IRQ-mask experiment, the final normal-helper selection
passes **93 tests with zero skips** using external OT-715 firmware: 10 new GUI
counter cases, 79 existing GUI-surface cases and four interrupt-delivery cases.
The tests exercise the compiled counter and compare original stores, CPU state,
pixels, counts, later observers, ownership changes, fallbacks and save/load.

## Deferred IRQ-mask experiment

The uncommitted IRQ-mask adapter and its unused generic transport were omitted
from the reviewed implementation. Its last realtime capture regressed under
uncontrolled host load; the intended quiet paired comparison never completed.
Review also found that replacement of `InterruptController._access` was not
guarded. Correctness test passes do not justify enabling this unproven
optimization. The source and patch are preserved under the ignored review
directory's `deferred-irq-mask/` for a future investigation.

## Playback measurement corrections

`scripts/measure_ot715_vox_throughput.py --window` now exercises the actual
`OT715Window`, ordinary event/presentation path and normal frame-dump setting.
It requires realtime mode and rejects dummy/offscreen display backends. Headless
and windowed results remain separately identified; a window capture is not
inferred from headless throughput.

Controlled comparisons now verify the complete LCD contract as well as CPU,
memory, devices, clock/work accounting and PCM. Numeric LCD register keys retain
their original ordering after JSON round trips, so an existing capture's hash
is verified rather than silently redefined. An LCD mismatch fails comparison.

Attribution uses cProfile without replacing MMIO methods. The old profiling
wrappers could disable identity-guarded native observers, attributing cost to a
different execution path. The tool retains an empty legacy `slow_mmio` field
for schema readers and explicitly records `cprofile_original_callbacks`.
Profiled reports remain attribution-only and cannot pass realtime validation.

All **19 measurement-tool tests pass with zero skips**. A separate full Cow
attribution run on the frozen `46bcfac` reference retains active native
LCD/IRQ/snapshot paths and all 126 exact frames with natural EOF and no audio
errors. It deliberately reports
`validation_passed=false`; its timings do not establish realtime capacity.

## Build validation

The reviewed source builds both native helpers with the existing Zig 0.14.1
compiler. The final RAM-counter/native-helper/callback selection passes
**78 tests with zero skips**, including all 60 RAM-counter cases and the external
LG firmware callback check. This is separate from the OT selections above;
there was no full-suite regression run.

The release package compiles successfully, and both staged and installed
`--runtime-self-test` checks pass. Installation preserves unrelated user files.
The generated manifest is `build/package-staging/latest-release.json` and the
build log is retained beneath the ignored review directory. Package self-tests
do not establish native menu playback or realtime continuity.
