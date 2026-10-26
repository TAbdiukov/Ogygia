# Queued25 frame-grid counter

## Active reload with an already pending interrupt, 27 October 2026

Policy `ot756-source1-inclusive-framegrid-queued25-counter-v5` separates the
current countdown program from the immutable program that raised a pending
Source0 interrupt. A Source1 reload may change the active countdown while the
exact previous queued25 event is selected in Source0's `due` phase, before its
handler, inputs or acknowledgement have begun. The original programmer,
halfword pair, current Source1 owner, controller and slot guards still apply.
Disabling or cancelling an unacknowledged event remains unsupported.

**CONFIRMED — native checkpoint reproduction:** a normally restored fine-grid
startup checkpoint at opportunity16000/tick64000 reaches the former diagnostic
at opportunity17450/tick69800, original Thumb store`1BD0E`. Source1 generation126
reloads a different active list head while queued generation10 is selected and
its cause remains asserted. This native path writes the countdown's low/high
halfwords; it does not execute Source0's final poll or acknowledge that event.
The failed CPU is not a reusable checkpoint.

The bounded `counter_event` record retains the old program and due provenance
across the reload. Source0 continues to deliver and acknowledge that exact
event through its original handler and final poll. If the newer countdown has
also expired, it becomes a separate due event on the next ordinary device epoch
after the genuine old acknowledgement. This is explicit one-deep virtual
latch policy, matching the separate deadline18 counter; physical missed-expiry
behaviour remains unknown. No cause is cleared to admit a reload, no callback
is invoked by the host and no guest timer node or return value is supplied.

Save states carry the independent latch. A preceding complete queued-v4
identity can derive it only when its saved due event names its exact still
active program; identities and migration checks retain their historical order.
An old identity cannot authorize a hidden latch or a staged due reload.

**CONFIRMED — independent pre-trap fresh-run comparison:** fresh runs007 and008
both save their healthy opportunity16000/tick64000 boundary. A read-only ZIP
comparison verifies every CRC, blob length and SHA-256, then compares the full
manifests without executing the guest. Full CPU/banks/CP15, CPU adapter, timer
state, work, memory descriptors, host-clock metadata and all44 physical blobs
are exact. The entire manifest has exactly three differences: `created_utc`,
the configuration identity hash, and the new queued counter's `counter_event`
field, absent before and`None` afterwards. All667 graph nodes match after
removing only that added field; instruction/MMIO diagnostics and every root
field remain exact, with no trace or diagnostic normalization.

The ignored independent comparison is
`fresh007-008-q16000-readonly-comparison-001/comparison.json`, under the evidence
directory below, SHA-256
`ebbc12a62cf5856014ea54c89090304fb88b1c085c9d086041f4f6fd05d41005`.
Both input archives remain unchanged by observation. This establishes the
same represented pre-trap state across the repair; it does not establish a
completed fresh Home/menu/shutdown lifecycle or default-clock acceptance.

**CONFIRMED — repaired native checkpoint continuation:** frozen runtime
`runtime-clock-fine-queued-latch-011` resumes the same healthy16000 archive and
executes through both countdown stores with generation 10 and the IRQ0 cause still asserted.
Original final-POLL acknowledgement10 retires at opportunity17453/tick69812,
with the new program11 still active. Subsequent original programming replaces
programs11/12 before their expiry; the next observed acknowledgement is13 at
opportunity18210/tick72840. No acknowledgements11/12 are manufactured. The
diagnostic's `ACK11_HEALTHY` label means that its threshold`>=11` was reached;
it is not evidence of an acknowledgement11.

The continuation completes2,210 ordinary epochs,8,840 raw ticks
(0.269775390625 virtual counter seconds), and3,255,528 measured CPU.run
instructions in140.072 host wall seconds. Other validation ran concurrently,
so this is no host-throughput comparison. A normal final archive and genuine
replacement restore match full CPU/CP15, canonical represented graph and all38
physical blobs. Final archive SHA-256 is
`1e6b8411cc4245c4c25f96a33a88b843b6b6064c190c6471df4daeff8fbd5487`;
the report SHA-256 is
`0ca1e3b9d4c397b1a72a8285ea4298e8b9fd618de2ae60e25f415cf0f308ce7c`.
This focused continuation is not a fresh Home/menu/shutdown gate.

Configured focused validation passes142 timer/IRQ cases with no skips, followed
by16 overlapping reload/archive/final-ACK cases after primitive scalar checks
were tightened to match deadline18. The latter includes a newer expiry while
the old latch is pending and two separate genuine native final-POLL ACKs.
The repaired complete migration/factory/camera archive subset passes68 cases
with no failures, errors or skips in243.81 seconds;
all16 preceding configuration-catalog prefixes and their complete identities
remain exact. Full regression and fresh lifecycle validation are separate.
The disjoint retained counter/query/arbitration/nested/deadline subset passes
226 cases with no failures or skips in530.83 seconds. That run imported the
model before the final primitive scalar tightening; the16-case rerun above
checks the final reload/ACK/archive helper.

Ignored evidence is under
`artifacts/devices/alcatel-ot756/clock-validation-20261027/`:
`queued-due-native-repro-001`, `queued-due-native-repaired-003`,
`queued-due-rerun-009.xml`, `queued-due-retained-rerun-010.xml`
and`queued-due-primitive-ack-rerun-011.xml`.
The interrupted `queued-due-native-repaired-002` has no final report/archive;
zero-filled interrupted XML and test-file copies are preserved as corrupt
evidence and are not passing results.

## Active v2: scoped contract and native programming

**412 selected checks PASS; native039 programming PASS; M3 PARTIAL.** The active policy is
`ot756-source1-inclusive-framegrid-queued25-counter-v2`. The historical
disabled-v1 evidence below remains pinned to FP9642…/201 selected passes and
native038; none is a test or reset-run pass for the new active behavior.

**CONFIRMED — BINARY / native038 candidate:** active halfwords are written by
original1BD0E/1BD16 through the same source1 caller/frame as the disabled pair.
The accepted context additionally binds head geometry within43 native32-byte
slots`[0x58E8,0x5E48)`, handle/index/allocation byte, native controller cache,
and full original source r6. Native slot initialization/allocation/free code
identities are separate from scalar controller addresses. Original038 showed
head58E8/count9/prior10 but stopped before accepting that low store.

**TENTATIVE — virtual timing:** loaded L is`max(prior_delta-1,0)` with
`0 <= L <= 0x1FFFFFF`. At the high-half commit, retain the source1 arm and
current frame grid F. Duration is inclusive`L+1` frames; due_frame is`F+L+1`
and due_ticks is`arm_ticks + due_frame*1024`. Neither read nor write creates
time. A getter latches`max(0,due_frame-sampled_frame-1)` at its low read and
retains both halves across later epochs. This is explicit virtual policy,
not physical calibration or a new reset value.

The counter latches one scalar due generation; it does not assert an IRQ.
Only [Source0TimerIRQ](source0-timer.md) owns line0 and may acknowledge that
exact event after its native final poll. Reprogramming before due replaces the
owned program. Reprogramming/disable after an unacknowledged due, expiry during
a staged reprogram, unknown active callers and unsupported nested IRQ ownership
remain strict diagnostics. No host node edit, callback, queue/task call or
guest RAM write substitutes for original timer work.

Typed active packets retain exact native CPU continuation sites and live
frame/slot/controller ownership until the second half. A real Core STRH keeps
its exact Board lease. Completed scalar program/history survives guest frame
reuse; archived counts, sample times and acknowledgement provenance must agree
with the retained clock/peer. Unretired host half callbacks cannot be restored
to repeat consumed operations. Old policies reject before live adoption.

Combined `queued-source0-v2-focused-001` passes **70/0FAIL/0SKIP**,103.64s,
on unchanged fingerprint
`a75c1b9dda90a7a049f99afa750dcde1d2b66c7d3556fcb29a60148c34d9e107`:
33 active-counter checks and37 source0 checks. They use controlled native
fragments and explicit synthetic task/controller prerequisites; their result
does not establish reset-route expiry or wake. Retained
`queued-source0-v2-risk-002` passes **320/0FAIL/0SKIP**,513.02s, on the same
fingerprint; its eight-file roster is disjoint from the focused70, giving
**390 current OT756 selected passes across two runs**. A disjoint22 shared/
existing-device synthetic IRQ checks pass1.41s on the same tree, giving412
selected passes; they are not existing-device firmware boots. Native039 starts from
original reset with only the completed038 NOR seed, not CPU or RAM state.
The seed SHA-256 is
`5daee8c0c9b5a98af3820eba32d1b114100bcb72093dc197614ebf4453be9a28`;
the opted-in P1024/ticks32/quantum1000/max40000 profile is unchanged.
Five passive boundaries observe original low9/high0 stores and updater POP
1BD18→16EE6 with SP3C2D0→3C2E0. All code identities and both applicable store
predecessors match. Owned head58E8/handle0100 retains prior10/loaded9 and an
inclusive10-frame program: commit frame387/ticks1021088, due frame397/
ticks1031296. Finalticks1021120 precede due; dueNone/source0generation0 is no
expiry or wake proof.

Whole039 **FAILS exit1** at subsequent halfword write06000800=0080,
PC03B429EE/LR16EEB/SP3C2D8/CPSR33. No source0 handler or final source1 poll/
POP for generation387 is observed. No callback/task wake or complete M3
acceptance follows. Full regressions remain deferred and
the user requires milestones for the next four commits; the038 endpoint audit
is preserved and no such commit has been used.

## Historical known-disabled v1 contract

**201 selected checks PASS; native038 disabled-pair/readback PASS; M3 PARTIAL.** Model-owned
`ot756.queued_timer.QueuedTimerCounter` (`Board.queued_timer`) owns only native
source1 empty-list disabled stores and later readback of its own completed
pair. Policy is`ot756-source1-known-disabled-queued25-pair-v1`. It does not
initialize an empty list's read value, count down, advance time, assert source0
or any other cause, call callbacks, write guest RAM or modify scheduling.
The [18-bit deadline pair](deadline-timer.md) is independent.

## Original route and distinct fields

**CONFIRMED — BINARY:** source1 BL16EE2 enters copied updater1BCDC with
LR16EE7/SP3C2D0, Thumb/SVC, active IRQ/current TCB and gate depth0. Complete
code/pools`[0x1BCDC,0x1BD40)` are backed by raw`[0xFDB238,0xFDB29C)`.
Helper`[0x16ECC,0x16F68)` is separately backed by`[0xFD6428,0xFD64C4)`.
The code and pools retain their original identities after native copy/remap;
the ranges do not authorize other callers or timer apertures.

The16-byte pushed frame binds native source1 bases/saved return, preserving
opaque saved r6, plus the following parent helper words. The existing clock
independently owns the outer handler/interrupted frame and current TCB. The
consumed controller03169D40 must be head0/dirty0. Before empty-branch stores,
native cancellation byte0 and cache sentinel01FFFFFF must already have been
published. No slot is dereferenced with head0; no synthetic allocation or task
is fabricated. Unconsumed pending bytes are not frozen as extra zeros.

## Write, known readback and lifecycle

**TENTATIVE — virtual backing:** initial`completed=None` supplies no read value.
Exact native low0 at1BD1E→0600601C stages a typed owner; high8000 at1BD20→
06006020 revalidates and commits known backing0/8000. Full original source/
base registers and exact halfword bus values are checked. Core writes retain
only their exact typed Board halfword transaction; foreign tuples reject and
the common lease is never cleared. Reads/state validation require no tuple.

Only after a completed pair may getter1BD24 then1BD26 return0 then8000. Its
typed low-read packet retains the original clock generation/TCB/frame/consumed
controller across epochs and checks the original low result before high.
Readback uses stored backing, not a generic ready value or initial reset
assumption. Original instructions mask high to nine bits and change controller
cache from01FFFFFF to0; the getter does not consume the old cache, so repeated
known readback must not require that expired sentinel. The endpoint never
writes that cache.

Pending save/load requires actual adjacent instruction retirement: low-store
post-PC1BD20 or low-read post-PC1BD26; high callbacks still at their unretired
PCs reject. Native post-high results at1BD22/1BD28 remain typed. Completed
backing and bounded32 scalar records release stack/controller ownership;
validation must not reopen reused RAM. Reset removes backing, and policy
mismatch must reject before adopting a live session.

## Validation pending and unknowns

Promoted source and33 new checks are frozen with the independent18-bit pair
at fingerprint`9642de663ff6f8f45d2459ba18920b9bf5948bdc3b3a26cbb54b7f8b67c9c127`.
Source SHA-256 is`b91decdf0b5a5aa9f1313e4cb4e6c94861ae140e0f0d2882f08008f4766413b1`;
test SHA-256 is`09ab6aac018a681cb3c6a81c8a8eeb49d3d01ef4e8ff4d2a6a93b7c40166990b`.
Combined `disabled-timers-v1-focused-001` passes **66/0FAIL/0SKIP**,49.96s,
with33 queued25/33 deadline18 checks. The source1 task/controller inputs are
synthetic. Original empty-updater/getter fixtures construct poisoned frames,
publish their own cancellation/dirty/cache fields, execute both pairs and POP,
and resume real adjacent archives without CPU repair; these are controlled
fragments, not reset runs. Retained135 checks pass113.80s/0SKIP on the same
tree; the two disjoint rosters give201 current selected passes. Native038 uses
the same period1024/ticks32/quantum1000 and a larger40,000-quanta work budget.
Native037 remains historical evidence stopping in the separate18-bit routine
before this caller. Physical disabled/count/read/ACK behavior, clock ratios
and source0 delivery remain UNKNOWN. No complete source1 handler, timer expiry,
callback/task wake, startup release/Home/settings or full-regression/current
packaging acceptance is inferred from a proposed pair or an initially empty list.

## Original-reset038: disabled backing, readback and active-write stop

Fresh reset first executes native empty low0/high8000, native controller
sentinel publication and updater POP to16EE6. The next generation executes
known low0/high8000 readback, original high mask/cache0 store and updater POP.
Those first-generation write and second-generation getter predecessor/source
joins match. Final endpoint counters are writes1/reads383/pendingNone, with
both backing words unchanged; its last32 retired records remain in the journal.
No initial read value is invented. The source1 clock records384 final-status
transactions out of385 generations; original POP16E60→214 is independently
captured for two bounded generations. These are handler returns, not task-wake
or timer-expiry proof.

Whole038 **FAILS exit1** before accepting the first active low write601C=9:
PC`0x1BD0E`, LR`0x16EE7`, SP`0x3C2D0`, CPSR`0x33` (Thumb/SVC),
r0=head58E8/r1=9/r2=06006020/r3=06006000/r4=03169D40/r5=8000/r6=10,
r8=3C2FC/r10=0314E948. The stopped raw controller68B/head-slot32B snapshot
contains slot handle0100/callback03CD66CB. This is bounded byte/slot geometry,
not allocation, list ownership, callback execution or active-countdown proof.
The disabled backing remains intact and supplies no fallback for value9.

Work31,839 returned quanta/31,847,000 requested/11,181,763 instruction entries;
memory imports23,411calls/978,497bytes. All2,772 detailed events fit below4,096,
with zero observer errors. Source1 detail cap64 is reached; four later shortcut
predecessor mismatches remain preserved, so no all-stages-match claim follows.
Repeating trace events contain100 samples each, fewer than the final384/383
counters; journals retain32 records, not all operations. IRQentries385,
NORcompleted144/pendingNone/deltaTRUE and unchanged logo are not settings or
cold-restart verification. Archived observer SHA-256 is
`c807479e56b121747886373a6d8c534d4a3ef0401b1da419f2dca1d66d145707`.
M3 stays partial. No source0 expiry/callback/causal wake, startup release/Home
or milestone acceptance follows; full regressions/current packaging remain deferred/not run.

## Original-reset041: generation2 expiry acknowledged

On the later cbb5e0c2… tree, native low9/high0/POP creates generation2 at
frame387 with duration10/dueframe397. Source0's exact native final8000 poll
acknowledges it; final queued due isNone, acknowledged_generation2. Detailed
source19/waiter/pending-dispatch/restore/resume/callback/free/poll joins are
observed separately in [native041](native-contexts.md#original-reset-observation-041).
Final writes2/reads395 are bounded scalar totals, not395 detailed traces.
The endpoint itself still asserts no IRQ or task action. Whole041 FAILS at a
later frame-snapshot caller, while complete M3/current supporting contracts and
Home/settings remain pending. Earlier201/412 results retain their historical
fingerprints; current command80 validation is127 selected checks.

## Mixed timer ACK provenance

The source0 service journal contains independently numbered `queued25` and
`deadline18` records. Their generation values need not agree: a later
deadline18 ACK must not replace the proof of an earlier queued25 ACK. The
queued counter's validator now selects the latest retained **queued25**
record and requires its exact acknowledged generation and native status
`8 -> 8000`. It still checks the typed source0 owner, bounded journal and
service/generation counts. It neither changes an ACK nor edits old records.
The deadline counter keeps its independent generation and ACK provenance.

If no queued record remains in the full32-entry journal, validation permits
only the bounded aged-history case: total completed services must exceed32
and the stable source0 queued generation must equal the retained ACK scalar.
No expired IRQ, task, collector or controller frame is reread. A newly
selected queued generation after the previous queued ACK has completely aged
out remains a strict unsupported boundary; this repair does not invent an
old receipt or broaden that fallback.

The change adds no state fields, profile input, wire value or policy version.
Ordinary compatible archives retain their identity; there is no archive
rewrite, migration or bypass. Existing pending/active program and final-poll
ownership checks remain unchanged. Physical timer/ACK behavior is not inferred
from this typed scalar join.

Two controlled regression fixtures use accepted programming to create queued
generation2 and deadline generation1, execute original source0 inputs/collector
and final ACK loads, then check the returned save/load replacement. Their
remaining notification/tail setup is explicitly a protocol prerequisite;
there is no callback/task-wake or complete IRQ-return claim. A wrong queued
ACK scalar equal to the independent deadline generation must reject without
mutation.

`ot756-20261018-mixed-ack-before-001` preserves **0PASS/2FAIL/0ERROR/0SKIP**
at unchanged fingerprint
`603ef05d92b9a68003ff1674aa477121261de0b7f7e844d873ade7dcec892f07`.
Both fixtures reach the original final deadline ACK load and reproduce the old
validator's use of the last mixed record instead of the last queued record.
The run takes1.80 console/2.6864206 host seconds; report SHA-256 is
`e4786d6a2f21a37199a31dc1b7bc580d6f85a928ecfc0d94f02af9c560a58b81`.

With only the scalar-proof repair applied,
`ot756-20261018-mixed-ack-focused-001` records
**13PASS/0FAIL/0ERROR/0SKIP**, 14.41 console/15.2545104 host seconds, unchanged
fingerprint `99366435b72a95565baddd428f8134e7b78fef43c3d76f22561c03e72ac8fe65`.
The roster is two new mixed-ACK cases, three active-program/getter cases,
one retired queued-counter check, five native pair archive boundaries,
one retired source0 check and one original deadline collector/ACK check.
The queued source SHA-256 is
`731ae02258ef44546a64e216108adf1a9a5d4a8df3d0434a09f2ab5ddc72d988`;
report SHA-256 is
`eb0676472a7c12fa8c89d0d6b499dda5406254f606c7c4a2ca18263e909d71b9`.
Both ignored reports are under `artifacts/shared/ot756-port/`.

These are controlled regression results, not new original-reset or restored
native progress. Mailbox resume005's existing failure at06004008 is unchanged
by this evidence; it does not become a callback, No-SIM/SIM/Home or milestone
pass. Earlier selected runs and native039/041 observations above retain their
own historical fingerprints. Full regression remains deferred.
