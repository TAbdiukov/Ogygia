# Source1 disabled18 deadline pair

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
