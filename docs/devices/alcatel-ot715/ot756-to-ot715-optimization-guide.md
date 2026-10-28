# OT-756-to-OT-715 optimization guide

## Scope and evidence

This guide transfers the useful optimization work from OT-756 into an OT-715
review. It separates capabilities OT-715 already has from worthwhile adaptation
candidates and conditional techniques that need a measured hotspot first.
It was reviewed against repository revision `c56e44d` on 28 October 2026.
No OT-715 implementation or benchmark was changed for this guide.

The subsequent [28 October OT-715 port measurements](optimization-port-2026-10-28.md)
record implementation, exact-state comparisons and the limits of observed gains.
The [remaining-candidate review](optimization-followup-2026-10-28.md) records
accepted scalar-rule learning and the rejected invalidation, counter-filter
and poll-reset candidates.

An accepted OT-756 implementation can have component-cost or exact-equivalence
evidence without an overall speed gain. Every timing below belongs to the
stated OT-756 workload, not a predicted OT-715 result. Measurements overlap,
some used profiling or concurrent work, and their gains must not be compounded.
The OT-756 final fresh-Home check and full regression remain deferred in the
[end-of-day closure](../alcatel-ot756/validation-2026-10-28.md).

The devices share host infrastructure but have different memory maps, flash
protocols, controllers, RTOS contexts and clock policies. Recover OT-715's own
instruction bytes, loop phases, task/stack ownership and producer behavior.
OT-756 addresses, task IDs, status values and orbit lengths are not port inputs.
The [OT-715 environment guide](ot715-environment-for-ot756.md) documents the
opposite transfer direction and these implementation boundaries.

## What OT-715 already has

These are useful foundations to extend, not missing features to reimplement.

| Area | Existing OT-715 implementation | Consequence for a port |
| --- | --- | --- |
| Native observation | `native_hooks='auto'`, native block history, inactive pending gates, grouped consumers and sparse exact-PC dispatch | Use the existing shared provider and its Python/old-helper fallbacks. |
| IRQ handling | Quiet-source shortcuts, native IRQ-boundary/gate handling and live status-read filtering | Preserve its counted gates, masks and FIQ/IRQ distinctions. |
| DSP polling | Exact original snapshot-read authorization, up to 4,096-read callback batches and committed-load cooperative waits | Ordinary cached iterations still execute instructions; elapsed cooperative waits have their own clock contract. |
| NOR waiting | `NorPollWait` observes original committed busy loads and DQ6/DQ7 behavior | This is an existing **opt-in** path: `nor_deadline_clock=false` by default. |
| Memory and code checks | Shared RAM/ROM-alias backing, bounded direct reads and some native `first_mismatch` code comparisons | Expand existing use at measured proof sites. |
| Display | Duplicate-pixel suppression, dirty tracking, GUI packing cache, native LCD observation, filtered trace accounting and passive GUI RAM counting | Retain OT-715's 2-bit 100x150 controller and publication rules. |
| NOR ARRAY access | Contiguous committed storage/slices and synchronized native ARRAY-read filtering | A new OT-756 sector representation is unnecessary. |
| Common MMIO routing | Native live-scalar paths for proved IRQ/status reads | OT-756's simpler Python dispatch shortcut is already superseded here. |

Source entry points are [machine composition](../../../src/ot715/machine.py),
[DSP poll cache](../../../src/ot715/poll_cache.py),
[NOR wait](../../../src/ot715/nor_wait.py),
[IRQ read filters](../../../src/ot715/irq_gate_reads.py),
[flash bus](../../../src/ot715/flash_bus.py),
[display](../../../src/ot715/display.py),
[LCD transport](../../../src/ot715/lcd_writes.py) and the
[observer review](observer-performance-review.md). The
[shared native-hook contract](../../shared/native-hooks.md) covers lifetime,
ownership, callback ordering and fallback behavior.

OT-756's adoption of shared native hooks plus its quiet-IRQ precheck reduced one
early-reset interval from 3.1417 to 1.8680 host seconds, with equal complete
semantic state. This is a single early path to kernel entry, not a whole-boot
claim or an additional unimplemented OT-715 optimization. See
[the factorial comparison](../alcatel-ot756/performance.md#measurements).

## Worthwhile porting candidates

### 1. Reject unsupported optimizer contexts before expensive proofs

OT-756's NOR observer cheaply rejects unsupported mode/stack contexts before
class-shape scans, full register snapshots, history traversal and live-code
proofs. Canonical CPU accessors are checked first; foreign accessors decline
without being invoked. Eligible cases retain every original positive proof,
and malformed-run diagnostic ordering remains unchanged.

The measured unsupported-stack continuation retained the same 192,965 completed
instructions and full guest state while reducing roughly 25 seconds to 5-6
seconds of process CPU per 100-epoch leg. That measurement predates the later
extension that made the particular Main-task stack eligible; it demonstrates
rejection cost, not a second gain to add to the Main-task result.

For OT-715, profile frequent observers and HLE guards for expensive work before
an inevitable rejection. Cheap supported-PC, width, mode, owner or pending-work
tests are candidates where they can preserve diagnostic and callback behavior.
This approach omits no guest instruction. See
[early rejection](../alcatel-ot756/performance.md#early-rejection-of-another-native-ft17-stack-27-october-2026)
and [the implementation](../../../src/ot756/nor_poll_yield.py).

### 2. Remove allocation from current validation, not validation itself

Accepted OT-756 changes include:

- Explicit short-circuit exact-integer checks instead of generator predicates,
  after exact schema admission. Booleans, subclasses and foreign comparisons
  remain rejected; every field is still checked.
- Computing RAM interval ends once and directly iterating current canonical
  descriptors, permissions and copied-code exclusions. Custom accessors retain
  the original fallback.
- Reusing a positive extent answer only within one synchronous history scan
  over canonical immutable descriptors. Each invocation starts with an empty
  memo; no successful authorization survives it.
- Removing repeated imports and intermediate dictionaries from sibling frame
  geometry helpers while retaining current bounds/depth checks and fallback
  behavior for replaced helpers.
- Comparing pinned immutable ownership identities directly instead of creating
  a tuple and generator on every successful check. Mutable backing retains
  complete validation; protected-sector keys still receive exact-type checks.
- Constructing full PC/LR/SP diagnostic context only when a guard fails, when
  the successful path needs fewer live registers.

Recorded component results include scalar predicates 0.262660 -> 0.136666
seconds, deadline validation 0.546875 -> 0.4375 seconds per 500 validations,
and extent checks 103,082 -> 30,108 in a profiled continuation. A protected-owner
component with 15 sector keys reduced CPU by 25.6%; a larger key set benefited
much less. These do not establish corresponding whole-phone gains.

For OT-715, inspect hot resource, mapping and ownership guards. Do not add the
OT-756 schemas or a persistent "validated" flag. Preserve short-circuit order,
custom callbacks and rollback authority. Evidence:
[scalar loops](../alcatel-ot756/performance.md#explicit-history-loop-focused-checks-and-exact-continuation),
[deadline checks](../alcatel-ot756/performance.md#deadline-scalar-validation-2026-10-24),
[RAM proofs](../alcatel-ot756/performance.md#fresh-source1-ram-proof-26-october),
[geometry](../alcatel-ot756/performance.md#home-to-menu-follow-up-2026-10-25)
and [protected-owner checks](../alcatel-ot756/performance.md#protected-nor-owner-checks-sample192).

### 3. Broaden use of existing batched live inspection

Shared [AddressSpace](../../../src/phoneemu/memory.py) reads stable shared
backing without repeated Unicorn allocation/copy work. Its `first_mismatch`
can batch comparisons against immutable expected bytes, checking every live
byte on every invocation. It reuses geometry, not successful comparison results;
remaps invalidate pointer proofs. Unsupported, crossing and MMIO spans retain
ordinary reads. OT-756 measured roughly 2x cheaper RAM inspection and 2.4x
cheaper code checks, without a consistent whole-route improvement.

OT-715 already uses shared mappings and `first_mismatch` in
[VOX code proofs](../../../src/ot715/vox_stream.py). Extend that existing path
where profiles justify it. One concrete inspection candidate is the opt-in
[NOR wait](../../../src/ot715/nor_wait.py), which takes 15 individual register
reads at entry and again at retirement and separately compares live code spans.
The shared [CPU snapshot](../../../src/phoneemu/cpu.py) and live-byte comparison
interfaces offer possible batching, subject to equal callback/fallback behavior
and measurement. This is not a demonstrated default-path gain.

Do not treat batching as automatically faster: OT-715 previously rejected a
three-register native-MMIO batch because complete 500-quantum continuations had
a slower median, 3.521 versus 3.109 seconds. See
[that experiment](ot715-host-performance.md) and
[OT-756 shared-memory evidence](../alcatel-ot756/performance.md#shared-ram-and-live-code-comparison-2026-10-25).

### 4. Prove causal peripheral idleness instead of requiring empty buffers

OT-756's poll admission distinguishes three cases from genuinely active work:

- An initialized but quiescent SIM can retain historical receipts without
  scheduling a future producer.
- An incomplete APDU header/payload cannot progress without its missing pending
  TX producer. Its existing buffers remain unchanged.
- Queued RX can be eligible when a real receipt exists and actual instruction
  entries are already strictly greater than the receipt entry before yielding.
  The next ordinary positive epoch still publishes the byte; equal-age or
  missing receipts retain native execution.

Pending TX, current events, invalid ownership and custom producers remain
fences. Original schemas, method/property identities and live wire/IRQ state
are checked. No receipt age or instruction count is advanced to admit a yield.

The passive-input comparison retained 16 epochs/512 ticks and reduced completed
instructions 240,385 -> 179,002; ordered CPU was 38.9375 -> 3.21875 seconds.
The eligible-RX comparison retained 100 epochs/3,200 ticks and reduced
instructions 1,523,089 -> 1,205,854; ordered CPU was 141.375 -> 15.2969 seconds.
These are bounded, instrumented/concurrent observations, not boot ratios.

For OT-715, trace its actual SIM, serial and DSP producers. A buffer's existence
does not itself establish future work; omitted instructions must also be unable
to change eligibility. Preserve prior protocol stamps, actual new entry stamps,
completion predicates and deadline/IRQ behavior. See
[quiescent SIM admission](../alcatel-ot756/performance.md#quiescent-initialized-sim-and-source1-polling-27-october),
[partial input](../alcatel-ot756/partial-sim-poll-yield.md) and
[already eligible RX](../alcatel-ot756/queued-sim-rx-poll-yield.md).

### 5. Extend complete busy-cycle proofs to additional hot wait families

OT-756 observes a complete original cycle in the current CPU call before
omitting a positive whole-cycle remainder. The proof binds live code/literals,
phase/predecessor, registers and NZCV, caller/frame ownership, pending operation,
hardware state, IRQ eligibility and peer fences. The next ordinary epoch owns
device progress. Direct CPU stepping and unproved contexts remain native.

Source1 and Source0 support original three-instruction `LDRH/LSLS/BPL` cycles.
One 500-epoch comparison reduced status reads 3,480 -> 32 and instructions
69,774 -> 59,430, retaining 16,000 ticks and 16 IRQs. No elapsed speed gain was
established for that comparison. Source0 variants require their own queued25,
deadline18 or mailbox-tail caller/frame proofs. See
[status polling](../alcatel-ot756/performance.md#final-status-polling-trial-2026-10-21)
and [Source0 yielding](../alcatel-ot756/performance.md#source0-timer-busy-loop-yield-27-october).

NOR loops additionally prove the actual task, pending flash operation, unlocked
unit and repeated phase samples. Samples must show the same architectural,
frame/time/operation state with the required real SERVICE store. Distinct
program/erase, mode2 and Main-task forms have independent proofs:

| OT-756 workload | Completed instructions before -> after | Process CPU before -> after |
| --- | ---: | ---: |
| Initial worker, 200 epochs/6,400 ticks | 2,545,064 -> 48,032 | 79.875 -> 9.8125 s |
| Mode2, 100 epochs/3,200 ticks | 1,169,398 -> 44,138 | 21.3906 -> 5.0469 s |
| Main task, 100 epochs/400 ticks | 192,965 -> 35,192 | Mean reduction 42.68% over two ordered pairs |

No watchdog feed, SERVICE store, readiness, IRQ, return or completed-instruction
credit is fabricated. Transient witnesses are excluded from archives and cleared
on run entry/exit, retry and error. See the
[NOR protocol and variants](../alcatel-ot756/nor-busy-poll-yield.md) and
[Main-task evidence](../alcatel-ot756/performance.md#main-task-nor-busy-cycles-27-october-2026).

OT-715 already has distinct committed DSP and DQ6/DQ7 NOR waits. First measure
whether they remove the same cost. Further omission requires an OT-715-specific
proof and an explicit compatible execution policy; OT-756's FT17 status0/ready80,
task constants and 29/33/34/36-instruction orbits do not establish that proof.

### 6. Collapse free-counter delays only within a constant-counter interval

OT-756 supports eight-instruction normal, six-instruction low-wrap and
eight-instruction high-wrap delay cycles. It proves a complete current-run
orbit, both loaded counter halves, deadline arithmetic, phase flags, live code
and absence of instruction-gated peer work. The counter is unchanged within
the CPU interval; the next existing device epoch advances it. Expiry testing
and the original POP remain native.

A bounded startup delay retained 34 epochs/1,088 ticks while instructions fell
528,011 -> 275, wall time 12.1969 -> 0.0682 seconds and CPU 11.9219 -> 0.0625
seconds. This was measured alongside independent work, not as a whole-boot gain.

For OT-715, establish the actual loop and constant-counter interval first.
Its calibration and peripheral domains require separate preservation. See
[the full delay contract](../alcatel-ot756/counter-delay-yield.md) and
[implementation](../../../src/ot756/free_counter_delay.py).

## Conditional techniques and already-covered OT-756 results

### Pure validation in an optional native helper

OT-756's timer-history helper synchronously checks the current complete history:
exact schemas/types, chronology, statuses and stack/IRQ ownership. It retains
no successful-validation cache. ABI/source/library checks gate loading, the
GIL remains held, and unsupported inputs/custom accessors retain the Python
validator and diagnostics.

The measured native menu route retained 2,384 opportunities and complete final
state while wall time fell 59.8338 -> 47.3179 seconds and CPU 57.6875 -> 45.8906
seconds. This is one ordered pair. OT-715's simpler timers have no matching
Source1 journal; use the technique only if a profile finds comparable repeated
pure validation. See [native history validation](../alcatel-ot756/performance.md#native-timer-history-validator-2026-10-25).

### Local graph indexes for save-state validation

OT-756 counts incoming encoded references once per ADC/SIM/NOR/GIF validator
invocation, preserving exact reference grammar, alias multiplicity and ownership.
Encoded nodes are unchanged and the counts never enter saved state. Profiled
replacement loading fell 21.0118 -> 3.0744 seconds; repeated scanners fell
18.0435 -> 0.2513 seconds. This improves checkpoint iteration, not guest execution.
OT-715 currently lacks those equivalent repeated custom scans. Reuse the local
indexing algorithm where load profiling identifies repeated graph questions.
See [archive evidence](../alcatel-ot756/performance.md#archive-and-nor-validation-2026-10-24).

### Display projection, bulk reads, serialization and small dispatch paths

The remaining accepted OT-756 mechanisms are useful comparisons with existing
OT-715 capabilities:

| Mechanism | OT-756 technical result | OT-715 consequence |
| --- | --- | --- |
| Duplicate LCD sample suppression/RGB cache | Skip assignment only when raw sample and format tag match; retain every cursor/wire/count update and first coverage of unknown zero. Complete unchanged planes reuse immutable RGB; load/change invalidates it. Twenty projections: 0.2903 s -> 18.5 microseconds. | Duplicate pixels, dirty tracking and packing caches already exist. Measure remaining conversion work; preserve partial-sample and controller semantics. |
| Paused committed ARRAY span reads | Assemble immutable sector slices after ownership/idle/bounds proof, then publish destination. No widened physical bus access. Host-only 1 MiB median: 814.9 -> 0.6177 ms. | ARRAY slices/native filters already exist. Use this for remaining guarded import byte loops, if any. |
| Immutable sector encoding reuse | Reuse zlib/base64 only for the exact unchanged immutable sector object; publish the new cache after durable replacement succeeds. Compression calls 930 -> 190 with all 186 fsyncs retained. No total elapsed gain established. | Current OT-715 persistence uses hex changed-byte runs, not zlib sectors. A serialization cache needs a separate measured workload and invalidation proof. |
| Exact common-register dispatch | After unchanged transaction accounting, two IRQ addresses invoke the same controller directly. Exact-state evidence, no whole-route speed gain. | Native status filtering already covers this family. Consider the principle for other measured hot addresses. |
| Width-derived Thumb history label | A two-byte ARMv4T instruction proves Thumb; four-byte BL/ambiguous widths still read CPSR. Synthetic history loop: 1.303 -> 0.5804 s. | No equivalent always-on model history loop exists. Optional execution tracing needs live transition information. |
| Direct CP14 recognition scan | Iterate current executable/readable mappings without a generator, retaining live CPSR, permission order and four-byte read. Component CPU reduction about 17-21%. | Reuse the allocation-removal pattern in comparable hooks; no OT-756 CP14 feature port is needed. |

Evidence: [LCD and early host work](../alcatel-ot756/performance.md#implemented-changes),
[ARRAY reads](../alcatel-ot756/performance.md#validation-and-limits),
[sector encoding](../alcatel-ot756/performance.md#reusing-compressed-committed-nor-sectors),
[IRQ routing](../alcatel-ot756/performance.md#pending-irq-read-route-after-native120)
and [CP14 recognition](../alcatel-ot756/performance.md#live-cp14-recognition-scan-2026-10-27).

## Exclusions and timing boundaries

Do not promote the rejected ready/ARRAY shortcut, private native class-shape
prototype, unsuccessful per-call proof-cache/serialization candidates, removed
unhelpful scalar variants or PyPy adoption as successful ports. Do not replace
OT-715's sparse hook dispatcher with OT-756's slower sparse-hook experiment,
or revive the rejected three-register native batch based on a microbenchmark.
The [OT-756 performance record](../alcatel-ot756/performance.md) preserves those
failures and their scopes.

Corrected clock defaults are a scheduling policy, not a demonstrated host-speed
optimization. OT-756's q2000/four-tick configuration has documented high host
latency and different native work. OT-715 currently uses quantum1000,
`cpu_work_scale="1/2"`, one tick per quantum and free-counter ratio `6144/325`.
Timer0 is board-timed; timer1/2 retain calibration-work semantics. Preserve its
acknowledged/coalesced frame handling, deadlines and unconsumed host-time debt.
See [virtual clock](ot715-virtual-clock.md),
[clock implementation](../../../src/ot715/clock.py),
[timers](../../../src/ot715/timers.py) and
[pacing](../../../src/ot715/pacing.py).

## Implementation order and acceptance

1. Profile current default OT-715 paths with the actual intended workload:
   fresh boot/Home/menu, game or live VOX. Keep trace/frame-dump settings and
   native helper identities explicit. Profiling wrappers must not silently
   disable identity-guarded fast paths.
2. Start with cheap rejection and allocation removal in active paths, then
   measured extensions of shared live inspection. Rank opt-in NOR work
   separately. Add native validators only for proved repeated pure work.
3. Develop new busy-cycle proofs from OT-715 instructions and actual producer
   behavior. Cover every phase, wrap/budget residue, pending IRQ/deadline,
   active peripheral fence, malformed owner and fallback.
4. Use immutable baseline/candidate runtimes, the same valid checkpoint and
   identical physical inputs. Compare alternating unprofiled trials. Report
   requested work, completed instructions, board phases/counter time, host
   wall/process CPU and, for audio, real output continuity separately.
5. Compare all CPU banks/CP15, memory, graph/blobs, NOR durability, IRQ/timers,
   PCM and LCD behavior. For cycle omission, enumerate the precise expected
   instruction-diagnostic differences and prove every affected causal stamp;
   do not normalize arbitrary history or turn omitted work into completions.
6. Verify current/older-helper/Python/custom-callback fallbacks, save/load and
   replacement ownership. Run focused checks with external `OT715_FIRMWARE`;
   skipped cases are not passes. Complete native-route and full regression
   checks appropriate to the eventual implementation before claiming a port.

The [OT-715 host measurements](ot715-host-performance.md) and
[observer review](observer-performance-review.md) remain the baseline evidence.
This guide introduces no new emulator policy, default, speed guarantee or
regression result. Firmware, supplied reference C, runtime captures and generated
helpers remain outside commits; never compile the reference C as implementation.
