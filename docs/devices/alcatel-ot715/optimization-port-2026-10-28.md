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

## Existing opt-in NOR proof inspection

`NorPollWait` now uses the existing complete CPU snapshot to read its fifteen
register witnesses in one backend call. Exact canonical CPU readers are
required; replaced readers keep the original fifteen scalar calls in order.

Immutable expected instruction/literal spans are retained by image identity
and compared with `AddressSpace.first_mismatch` at every admission and
retirement. Only expected bytes and pointer geometry are reusable, never a
successful comparison. Image replacement discards expected spans; mapping
replacement invalidates the address space's pointer geometry.

The fast route requires canonical machine/address-space methods, correct bound
owners and ordinary fields. Foreign-bound canonical methods, custom properties,
subclasses and replaced accessors retain the original read loop and callback
order. Earlier provisional guards missed the foreign-bound/property cases;
independent review found them before acceptance. The final source adds six
regressions for those cases. The final firmware NOR wait/pacing selection passes
**137 tests, zero skips**. It covers every supported poll, Python/native hooks,
live code/literal mutations, replacement images/mappings, missing native byte
comparison, committed-load state archives and instruction-budget residues.

Final-source A/B/B/A component trials perform 30,000 actual checks per leg:

| Component | Baseline process CPU, seconds | Candidate process CPU, seconds |
| --- | --- | --- |
| Complete code/literal check | 0.328125 / 0.281250 | 0.218750 / 0.218750 |
| Fifteen-register witness | 0.765625 / 0.593750 | 0.171875 / 0.156250 |

Mean component CPU falls approximately 28% and 76%. The extra current ownership
guards are included. Provisional faster component reports do not describe the
final guarded implementation and are excluded from these numbers.

## Fresh-reset whole-machine comparisons

The final candidate contains both guard edits and the final NOR inspection
port. Each trial completes 12,000 actual board quanta from reset, with the same
default settings described above except for the explicit NOR policy. The first
low-RAM remap consumes a reset-loop attempt without a completed board quantum;
the harness records 12,001 requested run iterations to complete 12,000 quanta.
No instruction or time credit is created. An earlier 10,500-attempt harness
trial failed this accounting assertion and is excluded.

The four observations for each policy are A1/B2/B3/A4. A1 for each policy was
collected before the remaining default and NOR trials; all measurements were
serial, without concurrent test/build jobs. Host workload and clock variation
were not controlled. Times exclude construction, archive inspection and output
inspection. Source/tool hashes remain unchanged during every accepted trial.

| Policy | Baseline wall / CPU seconds, A1; A4 | Candidate wall / CPU seconds, B2; B3 |
| --- | --- | --- |
| Default, `nor_deadline_clock=false` | 37.940 / 37.547; 38.512 / 38.000 | 38.775 / 38.484; 40.996 / 40.453 |
| Existing opt-in NOR deadline policy | 49.416 / 48.641; 45.612 / 44.875 | 40.826 / 40.500; 40.409 / 40.250 |

The default candidate averages **4.34% more wall time**, despite cheaper guard
components. These samples do not establish a default boot speedup. Under the
already-enabled NOR policy, candidate mean wall/CPU falls **14.51% / 13.65%**.
That is a bounded startup observation, not a default-phone gain or a precise
attribution of the whole difference to one component. The policies themselves
have different guest work/timing and must not be compared as a host optimization.

Every default trial reaches native Home fields and has complete canonical
archive hash
`d9eb78b9d0abd65d430a86950e3431de65c88e6ebac88cb94c09106b67bdede4`.
Every opt-in trial has complete canonical archive hash
`86ad4f43a93b49e704d2bde00fdf0861ddf46bd7564f824d88e9a40e995d1407`.
Within each policy all CPU banks/CP15, verified blobs and graph/history data,
LCD, DSP, IRQ/timers, native fast counters and persisted NOR match exactly.
There are 12,000 ticks with the default policy; the opt-in policy retains
11,749 ticks and exactly 3,617 committed NOR yields. The bounded opt-in endpoint
has not reached Home and is not reported as a complete boot.

All eight runs produce the same 67,294 mono PCM frames at 22,050 Hz and startup
WAV hash `a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.
Host playback was disabled, so these results do not establish live speaker
continuity. `nor_deadline_clock` remains **false by default**. No new busy-cycle
family, clock rate, watchdog store, IRQ readiness or peripheral producer is
substituted by this port.

The ignored evidence directory includes `benchmark_ot715_port.py`,
`benchmark_ot715_guard_components.py`, `benchmark_ot715_nor_components.py`,
source/native identities, the common checkpoint, verified archives and JSON
measurements. The fixed-work harness accepts `--runtime-root`, `--firmware`,
`--output`, `--checkpoint` and `--quanta`; fresh trials use `--fresh-boot
--warmup 0 --quanta 12000`, optionally `--nor-deadline-clock`. Profiling and
instruction metering are separate explicit modes.

## Regression follow-up

The broader selection initially exposed a stale display-cleanup assertion.
The same `set_caption` failure reproduces against unchanged `827a5e7` sources:
existing window centering calls `pygame.Window.from_display_module`, which can
call `display.init` internally even after initialization. The cleanup test now
stubs the placement helper so its exact call sequence tests initialization
cleanup independently. Exception identity, `quit` and the final uninitialized
display assertions remain. No production window code changed. The complete
display/input file then passes **36 tests, zero skips**.

An independent evidence check verifies 26 start/final archives and 20,124 blobs,
complete same-policy equality and current source/native identities. Its
machine-readable report is the ignored `verification.json`. Component tools
record source/helper identities but lack a tool self-hash; the fixed-work tool
records source and tool stability separately. The complete OT-715 regression
selection and shared native/memory contract checks are recorded below.

The complete selection comprises all 237 OT-715 test files plus six shared
native/pending-hook/memory contract files, with external OT-715 and LG firmware.
Three independent pytest processes use the same native helpers. Their results
are:

| Group | Passed | Failed | Skipped | Elapsed seconds |
| --- | ---: | ---: | ---: | ---: |
| 1 | 2,566 | 0 | 0 | 1,425.96 |
| 2 | 2,029 | 1 | 4 | 1,237.40 |
| 3 | 2,478 | 0 | 5 | 1,125.81 |
| Initial total | **7,073** | **1** | **9** | Parallel test execution; not a benchmark |

The sole failure is the pre-existing GUI assertion described above, executed
before its test-only repair. The entire repaired file subsequently passes
**36 tests, zero skips**; its final retained rerun takes 1.17 seconds. There are
no unresolved failures. The full selection was not repeated after that
test-only change. Three skips require optional NumPy acoustic-analysis support;
six require Windows symlink privileges unavailable to this process. None is
counted as a pass. The focused firmware port checks have zero skips.

Reports are retained as `ot715-regression-{1,2,3}.log/.xml`,
`ot715-regression-shards.json`, `regression-summary.json`, the baseline/candidate
display-failure reproductions and `display-repair.log/.xml`. The first serial
full-selection attempt was stopped and restarted as these three complete
groups; its partial output is not a completed regression result. Production
source remains identical to the final frozen benchmark candidate. These are
device regression and shared-contract results, not a complete LG/OT-756 suite
or a new packaged-executable validation.
