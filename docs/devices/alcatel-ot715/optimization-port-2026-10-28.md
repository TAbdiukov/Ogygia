# OT-715 optimization ports, 28 October 2026

The [transfer guide](ot756-to-ot715-optimization-guide.md) led to allocation
removal in current ownership guards and a separate review of the existing
opt-in NOR wait. These are host inspection changes, not clock or instruction
omission policies. No default emulation speedup is established by the guard
measurements below.

## Current callback ownership guards

`IRQGateReads._status_bindings_valid` now directly checks the same three
method identities and two ordinary status routes. Validation order and
short-circuit behavior are unchanged. A replaced status-address sequence keeps
the original iterable fallback, and a custom address property is evaluated
once, after method validation.

`SnapshotLatch._board_callbacks_valid` directly compares the seven identities
when both signatures are exact seven-element tuples. The complete live LCD
signature is still evaluated before any comparison; custom signature helpers,
other iterable shapes and their original `zip` behavior remain supported.
There is no retained successful ownership answer.

The baseline is revision `827a5e7`. Frozen baseline/candidate source and native
library hashes, scripts, profiles and reports are retained under ignored
`artifacts/devices/alcatel-ot715/optimization-port-20261028/`. The external
KK188451 image has SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Both runtimes use CPython 3.14.7 with `-O` and the identical native helper
`4b67c1ef430b912c24ab0daceb5ad7435f6bcdcca3478704aab49cf2871b38ce`.

Serial A/B/B/A component trials call the actual methods on a real canonical
machine 300,000 times per trial. They execute no guest instructions:

| Component | Baseline process CPU, seconds | Candidate process CPU, seconds |
| --- | --- | --- |
| IRQ/status ownership | 0.625 / 0.859375 | 0.453125 / 0.468750 |
| LCD callback ownership | 0.406250 / 0.500000 | 0.359375 / 0.343750 |

These are approximately 38% and 22% reductions in mean component CPU cost;
they do not describe whole-phone throughput. The normal-path attribution run
confirms 500 IRQ/status validations and 2,126 LCD callback validations over a
500-quantum late-startup interval. Attribution times include profiler overhead.
An initial all-category trace run disabled native guards and is excluded from
the normal-path comparison.

Eight serial unprofiled continuations use the same checkpoint after 9,000
reset-loop iterations, the default profile, inserted SIM, quantum 1,000,
work scale `1/2`, deterministic time, no tracer, no frame dumps and no host
playback. The order is A/B/B/A/B/A/A/B. Each completes exactly 500 board quanta
and 500 ticks. Median wall time is 1.554830 seconds baseline and 1.587213 seconds
candidate; median process CPU is 1.554688 and 1.578125 seconds. This small
spread does not establish an overall gain. The candidate also contains the
inactive NOR proof experiment; `nor_deadline_clock=false` prevents its proof
path from running in these trials.

Every continuation has identical complete canonical final archive SHA256
`e9d25dc406d433ca9b3f6f252701ee9a7c8f3bf058fd8939470ae2a078193872`.
Only the archive creation timestamp is excluded. All declared blob lengths and
hashes are verified; CPU banks/CP15, RAM/NOR, complete graph/histories, IRQ/timers,
LCD, persisted NOR and PCM match. No PCM is generated during this interval.
Separate metered runs both request 1,500,013 instructions and commit 1,461,313,
with 13 aborted attempts and 513 CPU calls. They are excluded from quiet timing.

Focused external-firmware guard/cache checks pass 178 cases with zero skips;
the additional status-property regression brings the focused guard file to
23 passing cases. These include current native, Python, older-helper,
custom-callback and save/load paths. Broader validation is recorded below as
it completes.
