# Original FT17 busy-cycle epoch yield

The instruction-budget policy can finish an ordinary device epoch after a
complete, unchanged cycle of the original copied FT17 NOR writer. It changes
neither the NOR command/status protocol nor its existing virtual latencies.
The legacy-yields opt-out executes the previous path.

This is virtual scheduling policy, not a recovered CPU frequency or hardware
watchdog implementation. The native code still writes RAM `5020=10000` and
timer SERVICE `0600D01C=A814` before a yield is possible. Repeated stores at
fixed guest time leave those values unchanged. Their actual instruction,
service-write and MMIO diagnostic counts are smaller; no host code fills the
counter or manufactures the omitted writes. These FT17 feeds are separate
from the native Main task's periodic watchdog feed.

## Binary and live ownership

The original body is copied from raw `7FF844` to `3C418`, for `54C` bytes.
The busy loop starts at `3C6D2`, reads its owned halfword status at R5, performs
both watchdog stores, reads status again, then reads the pending IRQ halves
`060028AC/A8`. Only its zero-pending branch at `3C776` returns to `3C6D2`.

The initial admitted orbits contain36 instructions for program R6=1,34 for erase
R6=0, and29 when the natural R4 data word is zero. The separately checked
mode2 volume extension is described below. Original writer setup
branches R6=0 to its `FF/20/D0` erase sequence, and R6=1 to `40/data` program.
R4 is a data word, not a ready mask. Ready80, suspended, error, command-phase
and unknown paths retain ordinary execution.

Admission requires the actual native100A worker: current TCB `1DFC`, stack
base/R10 `0314DB38`, size `3E8`, bottom entry `03B6EFBD`, original TCB-pool
metadata, and a bounded aligned64-byte writer frame. Both the original writable
volume units0..53 and the two declared factory slots may qualify. The actual
NorFlash pending operation must own R5, its matching kind/data and unlocked
unit, with busy status0 and positive remaining time. This grants no additional
write aperture or executable permission.

The host witness samples the one phase of a continuous orbit that can end the
current instruction budget without changing the final PC. Consecutive actual
native instruction admissions still validate ownership and must follow the
complete original orbit in the current CPU call. The repeated phase must have
identical current GPR/CPSR, writer-frame
bytes, RAM5020, service values, IRQ state, pending operation and board time,
with exactly one additional actual service write. The remaining instruction
allowance must be a positive whole number of those cycles. Every phase can
qualify; no branch, flag, return or completed-instruction count is synthesized.

The complete live copied code and literal pool are checked afresh, with original
firmware and ordinary RAM mapping ownership. IRQ arbitration runs first.
Original core/device read/write methods and all preceding SERVICE-dispatch
predicates must retain their original typed owners, accessors and module
bindings. This includes unrelated predicates such as UART `handles`, which
could otherwise acquire side effects. Board's inline mutable
`WRITE_ONLY_PIN_SITES` table must also retain its complete typed outer/nested
contents: an in-place SERVICE key would change dispatch without changing its
object identity. Other reached predicate address constants are immutable;
mutable tables behind different address branches are not consumed. Shared SIM
and external-link producer fences remain in force.
The IRQ-read path also pins its preceding `ui_leaf_type.handles` module; exact
typed InterruptController dispatch then returns directly for A8/AC. Descriptor
lists, regions, bounds and permission strings must have their exact primitive
types before the proof compares extents or permissions, so a foreign string
accessor cannot run during a proof.

The witness belongs to the excluded host-only FlashExecute attachment. Every
`run_cpu` entry and exit clears it, including preparation errors, retries and
exceptions; an unexpected original PC or admission gap clears the sequence.
Each resumed CPU call and restored archive must execute another real full
cycle. No saved field, archive identity, clock, IRQ or timer policy is added.

## Storage hook cost

The live class check already pins the original method descriptors. The
per-instruction instance check now rejects shadows by inspecting instance keys
without binding each method. The legacy policy bypasses an idle FT17 witness.
ROM memory imports and FT17 byte-lane assists call their prepare hooks only at
the PCs in their existing dispatch tables. All reached guards and the normal
NOR persistence path still run.

A retained TH42V-3EALRU1 Melody PUT checkpoint was replayed into separate
durable delta files with both versions. The source is
`profile-host/last-0.ppst` from the storage settling campaign, SHA-256
`79ca37152e2dc81250fa453e654d3e988b80c413b9ad0beaa9d59bd3af0a2332`.
The instruction-budget comparisons started from the same contents and enabled
that policy on both machines. All runs kept the checkpoint's clock grid and
the stock NOR program/erase delays. The 2,000-instruction, 4-tick allowance
matches the runtime defaults. That row gives the median of four runs per
version, with the order reversed on alternating pairs.

| Epoch policy | Instructions / ticks per invocation | Invocations | Completed NOR operations | Before | After |
| --- | ---: | ---: | ---: | ---: | ---: |
| Instruction budget | 2,000 / 4 | 64 | 64 | 1.89 s | 1.50 s |
| Instruction budget | 10,000 / 32 | 64 | 62 | 1.72 s | 1.32 s |
| Legacy yields | 10,000 / 32 | 24 | 24 | 2.85 s | 1.90 s |

For each policy, the two versions matched the full CPU and adapter state,
device graph, all 49 archive blobs and the durable NOR delta byte for byte.
The archive creation time differed. The host timings cover this write interval
and its durable commits. The 2,000/4 stock row is L3 at 0.0234 s per
operation after the change. The 10,000/32 legacy stock row is L1 at
0.0792 s per operation. The 10,000/32 instruction-budget row is a
separate schedule outside L1–L3. The benchmark did not log admitted
yields as a separate counter.

The Stage 5D provider smoke began earlier, at the original IrDA re-enable
checkpoint. It admitted 6,766 yields over 6,766 stock operations in
295.49 s, including restore and the initial wait. Modes 1 and 2 ran on
`0x1DFC`. The continuation also admitted polls on the already verified
Main TCB `0x1FFC` while the write queue was empty and native reclamation
was active. The cumulative L3 cap was 878.09 s for 23,315 operations
and 23,315 admitted yields, or 0.0377 s per operation. The native close
was still waiting on reclamation. These observations include the
normal per-operation durable commit path.
[Stage 5D rates and cap](speed-ledger.md#observed-rates).

A separate L2 replay resumed the timing-modified MIDI checkpoint and completed
the native close and move. The 192 committed bytes at `/UD/SOUND/MELO/CTL.MID`
matched the factory SHA-256
`b0be6943c5f517784959eb2eb0fe8ffa42e97e4e070451c9c20a44fc2acf0a9c`.

**Confirmed.** Stock NOR L3 later completed CTL.MID with the same file
ID and bytes. CTL2.MID started from that settled checkpoint and again
entered reclaim state 3. **Inferred.** The latter queue-zero interval
and ownership place roughly 26,000 collection operations on Main
`0x1FFC`. The whole-run ownership counters count admitted polls, and
their total is three above completed operations in each control.
Original status polling at `0x03B35174` reads the queue and collector
bits. The worker's free-space check requests collection. The effect of
changing the polling cadence remains unmeasured.
[Stock timeline and ownership](java-obex-export.md#phase-6a-stock-runs-and-campaign).

**Confirmed.** From the same finished stock checkpoint, small HTML and
rejected transfers had zero collections. Camera collected once after
its queue reached zero. The large XHTML transfer collected twice before
the provider returned. Camera recorded 10,154 admitted worker polls
and 27,044 on `1FFC`, with 27,040 completed operations in the collector
interval. Large XHTML recorded 64,569 worker polls and 55,560 on
`1FFC`, with 55,552 completed operations in the two intervals.
The sums exceed total completed operations by four in both cases.
The observed state transitions establish recurrent collection on
`1FFC`, including runs started from a settled checkpoint. In C7 the
first collection began with 32 queued jobs and the second began at
queue zero. A queue-zero check alone would miss that second collection.
[Full L3 cost comparison](openwave-jar-guest-save.md#full-l3-archive-costs).

## Live storage proof cost

In a profiled block of 256 ordinary epochs from a retained stock provider
write interval, the FT17 witness accounts for 4.98 of 14.21 profiled
seconds. The 255 durable commits account for another 2.62 seconds inside
the device-epoch path. The
[JPEG write attribution](file-transfer.md#why-this-jpeg-takes-11358-nor-operations)
records the native work that keeps invoking both paths.

The witness now checks the small set of relevant method names against each
live instance dictionary's keys. The SERVICE dispatch proof uses the
existing native class-identity scan when available. The full Python scan
remains the fallback. The four fixed worker RAM fields use the existing
batched live comparison when its original address-space helper is attached.
A changed or unavailable helper uses ordinary live reads. The witness still
checks the mode2 stack argument separately at its current address.

The same live class, instance, dispatch-table, RAM, stack and code
requirements apply before a yield. The FT17 commands, program and erase
ticks, completion count and per-operation atomic persistence retain their
existing behavior.

In the full JPEG profiles, which sample every 128th epoch, witness time
falls from 2.44 s to 2.30 s across the same 7,998 calls. The two
instrumented transfers ran under different host load, with extra
copy observers in the final run.

A separate CPU-only diagnostic restores the same native busy writer and
holds device time fixed for 512 calls per leg. Four ordered pairs each
retire 29,184 native instructions and match the final PC, watchdog writes,
and pending NOR state. One pair also matches the complete archives. Median
process CPU time falls from 2.84 s to 2.33 s. Each of the four pairs takes
less CPU time with the new checks.

Four ordered pairs replayed 256 epochs at 2,000 instructions and four raw
ticks per epoch. Every leg completed 255 NOR operations. Final CPU state,
the device graph, all 51 archive blobs and the durable delta matched. The
median went from 12.61 s to 11.99 s wall time and from 10.79 s to 10.01 s
process CPU time. These runs overlapped other validation, and one of the
four pairs took longer after the change. In two longer 512-epoch pairs
without the transfer and tests running, each leg completed 510 operations
with the same state and durable bytes. Mean wall time was 18.07 s before
and 19.50 s after. Mean process CPU time was 15.30 s before and 16.61 s
after. These measurements give mixed results for the complete storage path.

### Native FT17 owner checks

The optional OT-756 C companion checks the original FT17 class namespaces,
owner types, inheritance and instance method shadows in one GIL-held call.
It reads the current owner dictionaries on every call. A missing export, unsupported
runtime or declined check falls back to the original class and instance
checks. The instruction witness still checks each observed PC, the current
registers and stack, device and IRQ state, and one executed full orbit.

Two alternating-order L3 pairs restored the same Melody PUT checkpoint used
in the earlier storage profile. Each leg ran 128 ordinary epochs at 2,000
instructions and four raw ticks with stock NOR timing and its own
per-operation durable backing. The Python legs disabled only the new
batch. Each C leg accepted 10,930 batches.

Both paths completed the same 128 operations at ticks 6,108,260 through
6,108,768. The per-epoch IRQ snapshots, queue header and reclaim state,
and pending NOR state matched. The queue count stayed at 29 and the
reclaim byte stayed at 0. The final CPU, device graph and all 49 archive
blobs matched. Both durable delta files and their independently reopened
8 MiB NOR banks were byte-identical. The cold NOR SHA-256 was
`9e9f2c1e6b1d8c44157f1a279dce89dbd6628fe4b061dcb1c3f997765f098452`.

The 128-epoch pairs took 2.69 and 2.75 host seconds in Python and 2.75 and
3.25 with the C batch. Process CPU time was 2.28 and 2.25 seconds in Python
and 2.38 and 2.19 with the C batch. The replay established equivalence at
this boundary. Sustained speedup remains unverified.

### FT17 RAM range checks

Profiles of both 128-epoch L3 legs show where the owner batch saved time.
With the original range checks, median cumulative time in owner checks
fell from 0.440 s in the Python leg to 0.229 s in the C leg. The full FT17
witness still took 1.494 s in the C leg, the largest individual remaining
protocol check. Durable commits took another 0.992 s in that leg,
including one sync and atomic delta replacement per completed operation.

The witness now checks its five RAM spans in one pass over the live
descriptors. It still requires each span to fit within one readable and
writable region, and checks the descriptor and field types before covering
those ranges. Across two profiled comparisons, median cumulative FT17
witness time fell from 1.731 to 1.502 s with the Python owner checks and
from 1.494 to 1.425 s with the C owner batch.

Three alternating 128-epoch comparisons without profiling measured median
wall times of 3.74 to 3.37 s for the Python leg and 4.68 to 3.05 s for the
C leg. Individual pairs varied, including a slower optimized C leg. The
times cover this replay window and its per-operation commits.

Every run used the same Melody checkpoint, 2,000 instructions per epoch,
four raw ticks per epoch and stock NOR timing. All 128 completion ticks,
per-epoch IRQ, queue and reclaim state, pending NOR state, final CPU state
and device graph, and all 49 archive blob hashes matched across both
implementations and both backends. The independently reopened 8 MiB
NOR bank and the durable delta file matched byte for byte in every run.

## Native comparison,27 October2026

The same normal Q2320 checkpoint was continued for200 ordinary q16000 epochs
in each version, without an invocation tick override or guest edits. Every
epoch matched full CPU banks/CP15, execution-adapter counters, all44 saved
blobs, mapped bytes, and the complete660-node represented device graph. Only
actual work/requested allowances, instruction/MMIO histories, service-write
diagnostics and the current actual SIM entry watermark were compared as named
diagnostics. All pre-existing protocol stamps, timer programs, statuses,
deadlines, IRQ evolution and NOR bytes stayed raw. No new timer creation-stamp
normalization was needed in this interval.

| Measure | Ordinary cycles | Whole-cycle yield |
| --- | ---: | ---: |
| Completed native instructions |2,545,064 |48,032 |
| Actual SERVICE writes |69,763 |401 |
| Positive board epochs |200 |200 |
| Board ticks |6,400 |6,400 |
| Guest time at32768 ticks/second |0.1953125s |0.1953125s |
| Native IRQ entries |42 |42 |
| Ordered host process time |79.875s |9.8125s |

There were158 actual admitted yields. Host timings overlapped other functional
work and include proof instrumentation; they are not an isolated cold-boot or
Home-to-menu latency claim. The combined comparison wall time was192.807s,
including both continuations and state captures.

Ignored exact evidence under `clock-validation-20261027/`:

- `nor-poll-native-equivalence-001/report.json`, SHA-256
  `0c068e8bdb6fe3efa13557c5ff86a9ec0d74cae9876e5a417e655a0456db4a94`.
- Source archive SHA-256
  `b9cb39465ff9328ad1a5d5235a1f44d78558d097b1ffafa0d51be2661fd945a0`.
- Final-source replay `nor-poll-final-source-equivalence-006/report.json`, SHA-256
  `e83366aafe42ca366ed7722d0b051deadb95986034ac09b00588418f63fe8a80`.
  It independently repeats all200 epochs, matching the accepted candidate's
  full raw graph, CPU/adapter and all44 blobs, including its actual48,032
  completions and service-write counts. Genuine replacement save/load also
  matches. This final run takes9.688s wall/8.328125s process time under
  overlapping functional work.

That initial mode0/1 replay pins `nor_poll_yield.py` to
`44c6623db18b2f1eea605ae7815fa4d2b669aab2e2003c93e4db6dc2ce2babca`,
`flash_execute.py` to
`e875de35d593940e857fd165772ce65fed584789bb381b3bbba6b61ff2657e64`,
and `machine.py` to
`db163cd23dda244f8264e5007d2a225178fcb03056ba098d2a1ff837538f9fc6`.
The external firmware remains SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

The first focused draft exposed a fixture that had not erased its external
target; the next draft used an unnecessarily expensive archive per phase.
Both are preserved as failed/interrupted checks. Subsequent test fixes declare
the target through the real erase protocol, exercise all phases with original
CPU instructions, and separately check ordinary epochs and archive joins.
A later SERVICE-owner draft conservatively declined the original Timers
classmethod binding; that diagnostic was stopped and preserved. Replay004
passed the stock native comparison before review identified the in-place
dispatch-table hole; its report remains preserved with SHA-256
`f7f18a6d78c28b24d03e2e666c817429da4a8aa728066fe88167d1afa2aa1c07`.
The typed contents guard, two after-real-cycle mutation negatives, primitive
descriptor proof and original IRQ-read predicate checks precede final replay006
above. Full regression and a fresh final-code lifecycle
remain separate required gates.

Focused checks pass156 cases across the new native-loop file and retained
factory status-restoration, protected-NOR execution, image-owner and commit-owner
files. The final34-case guard selection repeats28 of those cases and adds six:
162 distinct checks total, with no failures or skips and external OT756 firmware
configured. XML evidence is `nor-poll-retained-focused-008.xml` and
`nor-poll-final-guards-focused-012.xml`. Intermediate boundary/dispatch checks
remain preserved as009..011.
The new native cases cover every phase of all four orbits in volume/factory
contexts, genuine short budgets, save/load and ready exit, native IRQ arbitration,
current-run reset, and post-real-cycle code/context/callback-owner corruption.

## Unsupported-mode cost repair

The first normal Home retry exposed original volume-program modeR6=2, which
the initial optimization did not admit. Its rejection occurred after the full
owner scan on every loop instruction, adding substantial overhead to ordinary
fallback work. The initial scope did not establish this native mode's orbit.

Unsupported modes now decline before those scans after one read through the
pinned original CPU register accessor. Replaced class/instance register readers
are declined without calling them. This repair grants no new cycle admission;
the unsupported original instructions, MMIO and device epochs remain unchanged.
Seven focused unsupported-mode/foreign-accessor cases pass with external
firmware, no skips or failures (`nor-poll-fallback-focused-013.xml`). The exact
normal retry evidence remains under `accepted-home-lifecycle-q16000-002/`,
including its read-only, non-resumable observation atQ14119.

## Native mode2 volume programs

The original `3C508` loads R6 from caller argument `[SP+40]`. A nonzero value
takes the original `40/data` program path. In the busy loop, exact mode2 with
nonzero R4 follows `3C6D8/DA/EA/EC`, then the same watchdog feed, program-status
and IRQ-tail instructions:33 instructions total. Zero R4 takes the existing
direct equal-data branch and29 instructions. Ready80 and error handling remain
original code.

Mode2 admission requires the same exact native100A worker and pending busy
program/value ownership, a lower volume unit0..53, and actual caller argument2
at `[SP+40]`. Its bounded frame snapshot therefore includes68 bytes. Mode2
factory operations, erase operations, other modes, and mismatched mode/data
arguments decline. No general nonzero-mode admission is inferred.

The cheap early mode read also rejects class descriptors for CPU `uc`,
`_register_pointer` and `_register_value` before calling the original reader.
Three foreign-property tests prove zero getter invocations. These constant-size
checks preserve the ordinary unsupported-mode fallback cost without weakening
the complete eligibility proof for supported modes.

A normal Home-lineage archive from
`fresh-home-feed-sleep-q16000-005/final.ppst` has SHA-256
`d448b06060657373c1b8cc7e4fad59162ff3681c72c666d05d2724b5d43594b9`.
It is a validated normal snapshot, separate from the non-resumable failure
observation. Both continuations run100 ordinary q16000 epochs, without guest
edits, input or tick overrides. Every epoch matches full CPU/CP15 and adapter,
all saved blobs/mapped bytes, and the complete represented graph under the
same named diagnostic comparisons as the initial proof. Existing protocol and
timer stamps remain raw; no new timer-stamp adjustment is needed.

| Measure | Ordinary cycles | Mode2 cycle yield |
| --- | ---: | ---: |
| Completed native instructions |1,169,398 |44,138 |
| Actual SERVICE writes |38,906 |170 |
| Board epochs/ticks |100 /3,200 |100 /3,200 |
| Guest time at32768 ticks/second |0.09765625s |0.09765625s |
| Native IRQ entries |22 |22 |
| Ordered host process time |21.390625s |5.046875s |

The72 real firings include both observed mode2 forms: R4=0 with29 instructions,
and R4=1282 with33. All firings join actual caller argument2 and a lower-volume
pending program. Process times overlap other focused work and proof observers;
they are not an isolated Home/menu or cold-boot speed ratio. The complete paired
proof takes70.981s wall time, including both runs and state captures.

`nor-mode2-native-equivalence-001/report.json` has SHA-256
`ecedbfa80f7f856ace59fe029953e4e5867f93d9687f74194747d09a824402bf`.
The final-source replay repeats all100 epochs and matches every raw accepted
candidate field, including all921 graph nodes,48 blobs, CPU/adapter and actual
instruction/service counts. A genuine replacement save/load also matches.
`nor-mode2-final-source-equivalence-001/report.json` has SHA-256
`bd77eda5ff769984d566fd6eb02f3b282d42b2bec923ec748270ebb3f4f55a52`;
it takes7.079s wall/6.5625s process time under overlapping checks. It pins the
current `nor_poll_yield.py` to
`1e6a105f526a80acfa1383de28236457a34bf90693d2bb3b9ccd297dd18bd5ed`.
The copied body and external firmware retain their earlier exact identities.
`nor-mode2-original-static-proof.json` retains the original instruction and
archive metadata evidence outside commits.

The complete retained selection passes177 cases, and three additional reader
storage-descriptor cases pass separately:180 distinct checks, zero failures or
skips with external firmware configured. Evidence is
`nor-mode2-retained-focused-015.xml` and `nor-poll-reader-storage-focused-016.xml`.
The new cases cover every33/29 phase with original instructions, ordinary
epochs, archive replacement and declined factory/argument/kind/data contexts.
A new fresh final-code lifecycle and the final full regression remain required.
