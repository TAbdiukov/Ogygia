# Native deadline18 counter

## Passive counter readback, 28 October 2026

**Virtual policy:** `ot756-deadline18-passive-framegrid-readback-v1` permits
halfword reads of `06006014`/`06006018` from any caller. The previous method
accepted only the two configuration604C read sites and inadvertently rejected
every counter read. The diagnostic's historical `disabled18 pair` label did
not mean that the current timer was disabled.

Readback rejects malformed widths, foreign device transactions, unfinished
native low/high programming, uninitialized backing and invalid component or
program ownership. It does not maintain a list of permitted instruction
addresses. The configuration604C RMW and native programming guards retain their
existing contracts. A completed native disable reads its actual0/8000 words;
no reset value is invented before native initialization.

For an active program, remaining counts are
`min(loaded, max(0, due_frame - current_frame))` on the already selected virtual
frame grid. LOW returns bits0..15 and HIGH bits16..17. The deadline remains the
existing absolute target; a read neither advances time nor creates an expiry,
acknowledgment, interrupt, callback or journal entry. Repeated snapshot reads
between ordinary epochs therefore stay stable. Expired active counts clamp to
zero, while the separately latched due cause remains until its original native
Source0 ACK. This supplies no physical frequency or silicon-reset claim.

**CONFIRMED — original binary and exact reported failure:** native getter
`03B787D0` reads LOW at `03B787FA`/`03B787FE` and HIGH at
`03B787FC`/`03B78804`, retrying an inconsistent snapshot. Its original masks,
comparison with the native remaining field, output store and caller return
remain guest instructions. The external supported image retains SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

The user's release slot3 is preserved without altering the original. Its
SHA-256 is `a6ae6425982294dfcc98760a252384995f1f3167ba8a6deb25b09973fd935fd5`.
From Q107462/T429848,423 ordinary opportunities reproduce the exact reported
`only original604C RMW read` Trap at Q107885/T431540, PC03B787FA,
CPSR60000033, LR03B42635 and SP0314F554. The failed CPU is not saved or resumed.
The preserved source and `before-fix-replay.json` are under ignored
`artifacts/devices/alcatel-ot756/disabled18-user-repro-20261028/`.

The repaired replay starts from the same healthy saved source, under isolated
source1f65231 plus the counter-read implementation. It completes all2,000
ordinary opportunities, ending Q109462/T437848 without a Trap. The original
getter executes229 snapshot entries: its first value at the old stopping site
is3/frame2517, then2/frame2518 and1/frame2519. The resulting archive passes the
public loader and retains equal CPU and deadline state; its SHA-256 is
`9f2b15c9a2af65849538ce8cf3b8a7e84c560ae482abbc2e53adb83c99a9848e`.
`after-fix-replay.json` and `readback-closure.json` pin the source and result.
The original user slot remains byte-identical. This bounded no-input
continuation establishes recovery past the reported read, not complete
application or fresh-boot acceptance.

The read capability adds no saved fields and changes no previously accepted
transaction, timer program or grid. The existing v5 state identity and every
historical identity remain unchanged; old archives resume their exact saved
counter state with the new passive reads available.

Focused validation uses the external firmware and passes57 cases in
`deadline18-readback-20261028-001.xml`, followed by60 in
`deadline18-readback-retained-20261028-002.xml` (14 overlap;103 distinct cases).
Both reports have zero failures, errors or skips and remain under ignored
`artifacts/shared/ot756-port/`. The15 new readback cases cover original getter
execution, arbitrary callers, stable reads without CPU/device/time changes,
both frame grids, count halves above65535, expiry without ACK, malformed
widths, foreign leases, partial programming and corrupt backing. Retained
checks cover native programming, disabled storage, nested owners, due-latch
replacement, Source0 rearm and archive boundaries. Full regression remains
deferred.

## Current V4: one pending cause across native reprogramming

Policy `ot756-owned-native-deadline18-absolute-frame-program-v4` retains the
first immutable due/program record until its real Source0 acknowledgment.
The latest accepted native counter pair remains separate. Reprogramming an
already expired counter cannot overwrite the pending cause or create an
independent acknowledgment. Source0v9's [nested geometry](nested-irq.md)
remains in effect; the preceding Deadline-v3 policy added that geometry.

**CONFIRMED — native saved continuation:**106 stops at71699Q because program20
expires while program19 is still pending.19 selected node1/FN1419 at71697Q;
the higher-priority original Source1 updater then commits20 for node0 at the
same FN. Source0 has not entered its handler. The old generation-mismatch
diagnostic rejects a legitimate software-list transition.

**CONFIRMED — original binary:** collector17540 zeros the selected remaining
count at17560..1756E, retires/unlinks each head at17582..175C8, and loops at
175CA..175D4 while the next head has zero remaining and the list is nonempty.
Only afterward does17604..17630 reprogram or disable the counter. It can
therefore collect both due nodes in one interrupt. It does not require two
host-created status events. These copied instructions retain separately
checked original-image backing; no global address alias is introduced.

**Virtual policy:** one pending cause holds its original event while later
accepted programs update `active`. After the actual final native LDRH ACK,
the next ordinary positive clock epoch reevaluates an uncanceled program.
A native disable prevents another event. No physical timer rate, interrupt
latency or silicon latch behavior is recovered by this choice.

An immediate post-ACK archive may contain an expired newer program without a
replacement cause. This requires the independent Source0 acknowledgment
scalar and its retained real final-status row to agree on generation, ticks
and the exact current epoch. Re-observing that epoch remains passive. Loading
or re-saving never observes time, creates a cause or replays an ACK. A missing,
older or malformed receipt does not permit an otherwise missed expiry.

The state adapter preserves the exact preceding21/10 complete identity lists
and appends only Source0v9/Deadline-v3, giving22/11 for the available/unavailable
profile catalogs. No cross-product identity, new state field, guest-memory
repair or synthesized transaction is added.

The passive original-store checkpoint107 is
`native-deadline-latch-entry-107/pre-deadline-high.ppst`, SHA256
`45db77c25ad51f0edc13e0e4f9b51feec190b2c18b97ef9aae208dc875468354`;
sidecar `e64f4c48ecb3a3fb23e486748703ffacad53dcf1a3d5bc97ba9e19daa1788e41`.
It normally resumes105, stops before original HIGH STRH176C0 with LOW20
pending and cause19 retained, then publicly saves without CPU/work/RAM/device
changes. It is STOPPED0, not completed boot or No-SIM acceptance.

**CONFIRMED — native saved continuation:**108 normally loads107 under V4 and
passes the collision. It reaches78285Q/19600199 instruction entries/1641 IRQs;
Deadline writes95 and acknowledgments94 are retained, with no active/due owner
at the terminal stop. The separate NOR byte-lane handler then rejects its
current task frame at copied3C54A/LR03B70347/SP0314DDC8. Whole108 is FAIL1,
not a boot pass. The camera image remains; the one observed text request is
resource3081, not either identified No-SIM resource. No finalization errors or
global executable fingerprint changes occur during this run.

Focused validation uses external `OT756_FIRMWARE`,
`.venv/Scripts/python.exe -m pytest -p no:faulthandler`, with exact selected
argument arrays and hashes in `artifacts/shared/ot756-port/`:

| Report stem | Result and scope |
| --- | --- |
|deadline-latch-coalescing-focused-20261023-015|31PASS/0FAIL/0ERROR/0SKIP;7 new causal cases plus24 retained nested/expiry/collector/rearm checks.|
|deadline-latch-state-focused-20261023-016|66PASS/0FAIL/0ERROR/0SKIP;18 new replacement cases plus48 retained archive/catalog cases across13 metadata-updated modules.|

Both selections pass on the first attempt with unchanged global and scoped
source/test hashes, executable fingerprint
`d20f5b458d4e2fc2498212092199bdb22f22d6756ea75254aa620c673b0c0c61`.
Source SHA256 is `558f0318857b3e4dea83a65eef05b3399b2edb2b9575ea207ac998bce1402088`;
state adapter `6d3f979f4ef91202d0780e8353e90769642a79dde3960334dae67be3b725eaf8`.
The controlled causal fixtures explicitly supply outer task/IRQ/list/cache
prerequisites, execute original17658/17540 and final LDRH acknowledgment, and
do not claim reset-to-screen or callback-delivery proof. Full regression stays
deferred for this batch. SIM insertion was outside that revision; the later
[local test SIM](sim-card.md) has its own implementation and native evidence.

<a id="active-v2-and-source0-selection"></a>

## Historical active V2 and source0 selection

`ot756.deadline_timer.DeadlineTimerCounter18` now uses policy
`ot756-owned-native-deadline18-absolute-frame-program-v2`. The earlier
disabled-pair evidence below remains historical. Source1's original17658
updater and source0's original17540 collector retain their own finite callers,
frames, gate depths1/0 and original configuration604C RMW sites. The admitted
604C backing must already be initialized by the native configuration owner;
there is no fabricated reset read value. Current image/copied-code identities,
clock/TCB/stack ownership and the selected native record are rechecked.

**TENTATIVE — virtual policy:** low/high stores commit the native loaded value
and absolute target frame on the existing opted-in frame grid. The observed
source1 case is frame405, native cache404, target407, prior remaining3 and
native decrement to loaded2. No frequency is recovered. At the target, the
counter latches an immutable scalar due/program record; only the separate
[source0 owner](source0-timer.md#dual-timer-v2) controls IRQ0. Native list unlink,
record clear, callback and any replacement/disable stores remain instructions.
The old due record survives a native replacement until its own final poll ACK.

Pending low stores retain only the current caller/controller/frame lease.
Actual post-store boundaries can restore; unretired host stores cannot.
Committed and acknowledged history is bounded and scalar-only. Old policy
archives reject before replacement construction; expiry does not reopen a
retired record. There are no initial counter reads or generic active modes.

Core `m4-deadline18-v2-core-focused-001` passes **38/0FAIL/0SKIP** in16.248
JUnit seconds/17.1148665 host seconds on unchanged fingerprint
`1244f4ba1b0d130215b08c337708240f109194ff31d4945a61ee9952b9c2d4d0`:
33 retained deadline checks and5 selected source0 checks. This is not active
native expiry proof or a full regression.

The new active/collector selection records **10 new PASS plus1 aged-history
fixture FAIL**,0skip, in6.131 JUnit seconds on fingerprint5a26f4ca… . The old
artificial idle fixture lacked typed kind/generation fields and did not clear
kind/counter_program. Its corrected affected case then PASSes0.795s onfc19f453…;
only `tests/test_ot756_source0_timer.py` changes between the report closures.
Production and all10 new checks are byte-identical; this is not11 newly rerun
passes. Controlled original17658 and source0 collector17540 execute through
the native stores/clear/disable. Remaining final-ACK protocol staging is
explicitly synthetic and does not substitute a native notification return.

Fresh original-reset `first-boot-deadline18-checkpoint-001` uses the V2 tree
and saves before B72364/6048 REQUEST1 at generation396. The normal returned
opportunity advances board ticks1030080→1030112; saved CPU is unchanged at
the pre-instruction diagnostic boundary. The manifest is STOPPED/exit0,
archive status SAVED, with restore validation explicitly NOT_RUN. Deadline
backing has only the earlier native0/8000 pair, no active/due event. This is a
new original-reset checkpoint, not native active18 success or Home/No-SIM.
Summary SHA-256:
`0c09ffdaa43a196c0c8da7368a91c1551b4dd1f5bd145a9009a36ca60971da9b`.

The checkpoint's restored resume001 then observes native active programming:
generation2/index8/type0, cache404, target407, prior remaining3 becomes loaded2
at frame405. Commit ticks1039296 gives due ticks1041312. Original604C RMW and
the native low/high stores retain that absolute target. Whole resume001 FAILS
at the separate task1007 header getter1565C in frame406; it is not an expiry
failure. Later resume004 ends at ticks1041280/frame406, before the deadline,
so due remainsNone and native18 expiry/collector/ACK remain NOT_OBSERVED.
Its summary is pinned in [the task continuation guide](startup-task-config.md).

The later serial-v7 checkpoint's resume001 reaches terminal frame407 at
ticks1041312. The existing positive returned-opportunity epoch latches due
generation2 for the programmed target407; source0 becomes due/kinddeadline18,
counter_generation2, handlerNone. This is **modeled due provenance**, not a
native18 interrupt-service observation. Guest execution is already blocked at
the unrelated mode80 timestamp read: no native18 STATUS4, collector or ACK has
executed. Earlier004's pre-deadline dueNone remains historical, not contradicted.

## Historical disabled-only V1 contract

**201 selected checks PASS; native038 disabled-pair component PASS; M3 PARTIAL.** The model-owned
`ot756.deadline_timer.DeadlineTimerCounter18` (`Board.deadline_timer`) records
only ordered halfword stores0→`0x06006014`,8000→`0x06006018`. Policy is
`ot756-source1-native-disabled-deadline18-pair-v1`. It supplies no reset/read
value, active countdown, time advance, cause, callback or guest RAM/task write.
The [queued25 pair](queued-timer.md) is a separate owner and domain.

## Evidence and native context

**CONFIRMED — native037 candidate:** the original source1 path stops before
STRH0 at PC`0x176BE`, LR`0x1765F`, SP`0x3C2C8`, CPSR`0x33` (Thumb/SVC).
This is an unaccepted store, not an initialized counter. The prior
[frame snapshot](frame-snapshot.md) has completed; the first18-bit store has not.

**CONFIRMED — BINARY:** updater`[0x17658,0x176E4)` has independent copied-RAM
backing from raw`[0xFD6BB4,0xFD6C40)`. Native gate bridges
`[0x11724,0x11744)` come from`[0xFD0C80,0xFD0CA0)`. Upper gate code/pools
`[0x03C00960,0x03C00970)` and`[0x03C009F8,0x03C00A00)` have supported-image
RX/read-only backing at raw runtime-minus03000000. Intervals are half-open;
copied lifetime/remap/current byte identity are distinct from immutable source.

The admitted empty branch requires consumed headFF/count0 and cleared pending
bytesAC/AD at native controller03167E9C/03167EAC. It never dereferences the
out-of-array r4 value produced by headFF; it does not invent an allocated slot.
Mode/cache fields unconsumed by this branch remain unconstrained. Exact
source/base registers, gate depth1, source1 first-status shadow1 and the active
opt-in clock's captured current-TCB/interrupted-frame ownership are required.
The six-word updater frame plus parent words occupy32 live bytes at3C2C8;
saved r3/r6 are opaque captured PUSH values, rather than guessed constants.

## Ordered backing and state

**TENTATIVE — virtual policy:** unset has no backing. Native low0 at176BE
stages a typed generation/TCB/frame/controller/time owner; high8000 at176C0
revalidates that owner and commits the pair. Repeated low, missing low, changed
fields, nonzero/active words, reads and adjacent apertures stay strict. The
retired native pair releases its frame/controller lease before original
release/POP may reuse that RAM. The32-record journal and completed backing are
typed scalars, constrained by the independent clock's chronology.

Actual Core STRH owns only the exact typed`(Board,address,address+2)` bus tuple.
The component preserves it unchanged and rejects all foreign tuples; direct
protocol fixtures may useNone. Read/archive validation permits no live tuple.
Clock ownership is checked with that narrow write exception, without clearing
the common lease or weakening the clock's ordinary validator.

Only a retired low-store continuation at176C0 can restore a pending pair;
direct host callbacks at unretired PCs cannot serialize replayable writes.
Completed history must not reopen expired RAM. Reset returns to unset, and
old policy states reject before live adoption. No hardware frequency or
disabled/read/ACK semantics is recovered by storing these explicit words.

## Validation pending

Promoted source/test bytes are frozen at executable fingerprint
`9642de663ff6f8f45d2459ba18920b9bf5948bdc3b3a26cbb54b7f8b67c9c127`.
Focused `disabled-timers-v1-focused-001` passes **66/0FAIL/0SKIP**,49.96s,
with33 checks for this component and33 for the independent queued25 pair.
Retained risk002 (snapshot34/clock81/lifecycle20) passes
**135/0FAIL/0SKIP**,113.80s, on the same tree. The rosters are disjoint:
**201 current selected checks PASS across two runs**. Native038 uses
from fresh writable NOR with explicit periodic opt-in, ticks32/quantum1000 and
max40,000 quanta; this extends work only, with period1024 unchanged. Deadline source SHA-256 is
`bca48fff599879fa8589f80f55a9b94eb6d6832543c557cc9300babe78228ec9`;
test SHA-256 is`e2661839ae0d9d67ca74d69d75d5138f64bca92e437c23524c78a45c338d726f`.
Controlled native fixtures poison the updater's saved words, execute the
original gate/pending-clear/STRH/release/POP path and restore actual post-low/
post-high boundaries without CPU repair. Their source1 task/controller inputs
are explicitly synthetic, rather than original-reset prerequisites.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_deadline_timer.py tests/test_ot756_queued_timer.py --junitxml=artifacts/shared/ot756-port/disabled-timers-v1-focused-001.xml -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_frame_snapshot.py tests/test_ot756_frame_clock.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/disabled-timers-v1-risk-002.xml -q
```

Existing037 remains historical wholeFAIL before the first store.

## Original-reset038: empty pair and native return

Fresh original reset accepts the ordered0/8000 stores at176BE/176C0 in
generation1/TCB1ABC, both at625600/epoch19550. Separate passive observations
join each original store, gate release and POP to16EE2; the endpoint finishes
writes1/pendingNone. This is scoped native disabled-pair/return proof, not an
active18-bit counter or recovered frequency. The later source1 status poll and
POP16E60→214 are separately observed for two bounded generations.

Whole038 **FAILS exit1** at the independent first active25 store601C=9 at1BD0E.
There is no expiry, callback, task-wake, startup release/Home or complete M3
acceptance. The source1 detail cap64 is reached:57 predecessor checks true,
four later shortcut arrivals false and three vector predecessors unspecified;
zero observer errors does not make every arrival a completed store. Repeating
trace events retain100 samples; journals retain32. Full regressions/current
packaging remain deferred/not run. See [queued25's exact terminal context](queued-timer.md#original-reset038-disabled-backing-readback-and-active-write-stop).
