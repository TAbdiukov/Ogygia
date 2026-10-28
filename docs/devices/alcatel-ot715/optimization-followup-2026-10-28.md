# OT-715 optimization follow-up, 28 October 2026

This review follows the [earlier optimization ports](optimization-port-2026-10-28.md)
and investigates the remaining measured candidates. The accepted change is
[current-table scalar-rule learning](scalar-rule-learning-performance.md),
committed as `d99365e`. It adds an optional synchronous native lookup and reuses
the immutable ARM register ordering. Every current proof and original guest
instruction remains; there is no retained validation result or new wait policy.

The other candidates were evaluated separately:

| Candidate | Decision and evidence |
| --- | --- |
| Duplicate code invalidations | [Rejected prototype](code-invalidation-performance.md): fewer native calls did not justify complex fallback guards and an alias-layout component regression. Memory code remains unchanged. |
| Free-counter read filtering | [Frequency review](counter-read-performance.md): roughly three reads per interval do not establish a worthwhile new publisher/proof path. No counter or calibration policy changed. |
| Poll-cache drain/reset | [Transport review](poll-cache-reset-performance.md): the native and fallback gates are distinct; the apparent repeated disarm is needed to revoke both permissions. Empty flushes remain effective. |

The earlier NOR inspection batching and callback-ownership allocation removal
are already implemented and retain their [separate measurements](optimization-port-2026-10-28.md).
No additional busy-cycle family or peripheral-idleness admission is introduced.
The observations below do not establish gap-free live audio or physical timing.

## Firmware comparison contract

Frozen baseline sources are `c789360`; frozen candidate sources are `d99365e`.
Both use CPython 3.14.7 with `-O`, external KK188451 firmware SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`,
inserted SIM, fresh isolated NOR, default quantum 1,000/work scale `1/2`,
deterministic time, no tracer, no frame dumps and disabled host playback.
The default `nor_deadline_clock=false` remains unchanged.

The matching candidate helper SHA256 is
`9eefcd419bd9f3767ca6a55c66f343bb5bb8aeab77d0b78725b61f6e1c70a61c`;
baseline helper SHA256 is
`4b67c1ef430b912c24ab0daceb5ad7435f6bcdcca3478704aab49cf2871b38ce`.
All source/native identities and tool hashes are recorded before and after each
trial. Actual module origins and loaded libraries must belong to the selected
runtime. Firmware and generated helpers remain outside commits.

The existing fixed-work harness verifies complete archive manifests and every
declared blob length/hash. Only archive creation time is excluded from canonical
comparison. CPU banks/CP15, mapped memory/NOR, full device graph and diagnostic
histories, IRQ/timers, LCD, persisted NOR and PCM remain in the comparison.
Construction, checkpoint loading, saving and output inspection are outside
timing. Quiet trials run serially in A/B/B/A order; host activity is uncontrolled.

## Complete-state and timing results

Each row is one serial A/B/B/A set. Times are unprofiled medians in seconds:

| Workload | Baseline wall / CPU | Candidate wall / CPU |
| --- | --- | --- |
| Restored checkpoint, 500 quanta | 2.421377 / 2.312500 | 2.366294 / 2.312500 |
| Fresh reset, 12,000 completed quanta | 53.811859 / 52.671875 | 51.986552 / 50.328125 |

Continuation CPU medians are equal; those trials establish no overall CPU gain.
The fresh-reset candidate median is 3.39% lower wall time and 4.45% lower process
CPU in this sample. Individual baseline wall/CPU pairs are 52.636311/51.750000
and 54.987407/53.593750; candidate pairs are 51.575380/49.609375 and
52.397724/51.046875. Host variation and the limited sample prevent treating
these observations as a general boot-speed guarantee or assigning the entire
difference to the lookup.

All continuation trials retain 500 ticks and complete canonical archive SHA256
`e9d25dc406d433ca9b3f6f252701ee9a7c8f3bf058fd8939470ae2a078193872`.
Separate metered baseline/candidate continuations retain exactly 1,500,013
requested instructions, 1,461,326 admitted, 1,461,313 completed, 13 aborted
attempts and 513 CPU calls. Their complete work-meter objects match; their
times are excluded from quiet timing.

Every fresh-reset trial completes 12,000 board quanta/ticks and reaches the
native Home fields. Each needs 12,001 reset-loop attempts because the first
low-RAM remap retries without completing a board quantum. All four complete
archives have SHA256
`d9eb78b9d0abd65d430a86950e3431de65c88e6ebac88cb94c09106b67bdede4`.
Every run produces the same 67,294 mono PCM frames at 22,050 Hz, with WAV SHA256
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.
Host playback is disabled; this is not a live-speaker continuity test.

An independent verification reopens all 12 final archives from quiet, metered
and profiled trials and verifies **9,292 declared blobs**. Complete same-family
CPU, graph, LCD, DSP, NOR/durable-file hashes and audio agree. Numeric LCD
register/width keys are restored to their original integer types after JSON
reading before verifying the original recorded LCD digest. Source exports
match the stated Git revisions, allowing only recorded checkout line endings;
actual source bytes and native build/source/output hashes are also checked.

## Attribution and checkpoint scope

A separate cProfile pair over the restored 500-quantum interval calls the
learner 193 times in each runtime. Its cumulative attribution falls from
0.017302 to 0.010969 seconds, including all candidate ownership/layout guards.
These instrumented costs are excluded from the quiet timing table.

This differs from the earlier uninterrupted warmup profile's 3,466 calls and
0.266729 seconds. That profile retained a full 128-entry shared poll table;
loading a checkpoint constructs fresh native tables and rebinds the excluded
host adapters. DSP learning calls fall from 3,404 to 131 between those two
contexts, while IRQ/mailbox counts remain 52/10; native DSP records rise from
529 to 3,802. Fresh table capacity admitting additional native DSP consumers
is the supported explanation, inferred from the current code and counters;
individual declined keys were not captured. The checkpointed continuation
therefore does not represent the saturated uninterrupted learner workload,
even with identical guest state. These counts are not an effect of the new
lookup and must not be presented as one.

## Validation and reproduction

The accepted implementation's [249 focused checks](scalar-rule-learning-performance.md#validation)
pass with zero skips using the matching independently built helper. Native
compilation uses existing Zig 0.14.1 and only emulator-owned source. The default
helper was in use by another process, so the candidate build and tests use an
isolated output; no running emulator was stopped. Older helpers retain the
Python lookup fallback.

The broader selection passes **586 tests, zero skips**, in 345.14 seconds with
external OT-715 and LG firmware. It covers DSP/status/mailbox scalar consumers,
IRQ gates, request latches, architectural fragments, cooperative and ordinary
polls, state/code/display restoration, NOR waits and flash mapping, shared
memory/byte proofs, native callbacks and native-build contracts. It uses the
matching candidate helper with production source unchanged. The separate
original scalar/live-source selection passes **75 tests, zero skips**, in
1.76 seconds against the actual older helper without the new export. That
selection specifically exercises the Python lookup fallback in current code.

Together with the 249 focused cases, this is 910 passing test executions
(including the intentional older-helper repetition), no failures and no skips.
The initial lookup validation did not include a complete repository regression
or packaged-executable build. The subsequent
[Debug/Release rebuild](../../shared/package-rebuild-2026-10-28.md) includes the
new helper and separately records packaged checks. Independent source review found no actionable
correctness issue in lookup/layout, capacity ordering or custom-accessor
fallbacks. The rejected memory prototype's 79 checks remain historical
experiment results and are excluded from these accepted-source totals.

`run_integration_checks.py` and `run_older_helper_checks.py` retain exact test
selections/helper choices. Their `integration.log/.xml` and
`older-helper.log/.xml` record the completed results. An initial invocation of
the integration runner stopped before collection because of a runner variable
typo; it was corrected before the complete 586-case run, with no production
source change or omitted test.

Frozen runtimes, the common external checkpoint, complete measurements, verified
archives and tools remain ignored under
`artifacts/devices/alcatel-ot715/optimization-followup-20261028/`. The existing
`optimization-port-20261028/benchmark_ot715_port.py` accepts `--runtime-root`,
`--firmware`, `--output`, `--checkpoint` and `--quanta`. Fresh trials instead use
`--fresh-boot --warmup 0 --quanta 12000`; metering and cProfile are separate
`--meter`/`--profile` modes. `run_trials.py`, `verify_evidence.py`, per-family
`*-summary.json`, `learner-attribution.json` and `verification.json` retain the
commands, measurements and comparison results. Firmware, NVRAM, runtime captures
and generated helpers are excluded from commits.
