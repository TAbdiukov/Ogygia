# Native boot continuation, 2026-10-23

Original firmware now passes the missing allocation-helper and F804 input stops.
Native098 draws the camera-themed beginning of the boot animation, identified
by the user. Later114 reaches native No-SIM output;117 starts inserted-card
reset and120 reaches113 card commands and14 read file IDs. Home remains
unverified. The historical runs below retain their separate execution limits.
Full regression remains deferred at the user's request.

The external image is16MiB, SHA256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
This batch starts at repository46bcfac. Concurrent OT-715/shared changes are
outside this batch. Runtime manifests retain global changed-tree results;
scoped source/test hashes establish the selected checks' actual coverage.

## Contracts and evidence

- **CONFIRMED — binary/native continuation:** three specialized NOR consumers
  still call `_table_allocation`, removed in an earlier change. The restored
  verifier checks original pool geometry, live class/header/tag bounds and
  ownership. It reads no payload or retired stack. Generic imports remain
  independent of allocation metadata. Native098 passes the former37488Q stop.
- **CONFIRMED — binary:** original03B5FC16..03B5FC80 derives0600F804 from its
  literal input and requests one halfword through the copied move16 veneer.
  **Virtual policy:** configured2564 is typed input; its physical role is UNKNOWN.
  General callers need no PC/task catalog. Apply binds and checks one Board
  halfword read before writing bounded RAM. Other MMIO imports remain rejected.
- **CONFIRMED — controlled archives:** the complete v10/property-v1 identity
  migrates without guest effects. Its preceding18/7 configuration identities
  retain exact order/content; totals become19/8. Mixed policy pairs reject
  before replacement-session construction.
- **CONFIRMED — profiling/exact-state comparison:** repeated queued-record
  validation dominates the measured500Q interval. An equivalent ordered scalar
  predicate removes606672 generator admissions while retaining50556 validations.
  All576 graph nodes and13 blobs, CPU banks, memory/NOR, journals, work and clocks
  match exactly. Concurrent timings establish no elapsed/FPS improvement. Existing
  LCD unchanged-cell and projection caching already apply; see [performance](performance.md).

## Native runs and next boundary

All runs use the reviewed ordinary saved-state runner, isolated outputs and
the full-battery profile. They inherit original-reset execution; they are not
new cold-reset acceptance runs. Raw budget2 is never a completed boot.

| Run | Outcome | Observed boundary |
| --- | --- | --- |
|098|FAIL1|71115Q,16997310 instruction entries; F804 move16 rejected by the old source guard. Native GIF callbacks/render/cleanup execute; new camera animation frame.|
|099|FAIL1|71350Q,17098606 entries; passes F804, then original STRH06004828=4000 at03BB90F6, index1.|
|100|STOPPED0|Same71350Q, passive diagnostic stop before that original store; clean saved state, no CPU/RAM adjustment.|

The next configuration is native0316979C with base4000/limit4780 and selector2.
The actual writer's four pointer tables cover sixteen address halfwords plus
CONTROL06004800 and ENABLE06004844. Physical engine identity, mapping effects,
data movement and IRQ behavior are UNKNOWN. No new DMA completion or memory
alias is justified. The [general bounded storage contract](window-config.md)
now executes that configuration. Native101 initially rejected old metadata at
hydration before guest work; the replacement-only repair permits102 to normally
load the unchanged100 checkpoint.102 executes the stores and reaches71449Q/
17137593 instruction entries/1422 IRQ entries, then stops at a separate Source0
frame check (16BD8, LR214, SP3C294). Window validation adds174 distinct passing
selected cases; it is not a full regression gate.

The [nested IRQ extension](nested-irq.md) now executes that native body/header
path.104 reaches a separate write-only command10 helper at03B4294E,71452Q.
105 saves an unchanged pre-store checkpoint with the active nested owner.
The extension's scoped selections provide230 distinct passing intended cases
across recorded revisions and fixture repairs; full regression stays deferred.
The [command10 extension](power-command-pulse.md) then passes that store and
native helper.106 retires nested mailbox ACK5 and reaches71699Q, then stops
because a second native Deadline program expires while an earlier event is
latched.93 focused pulse/cold-power checks pass on the final repair tree.
The [single pending deadline cause](deadline-timer.md) now permits native
reprogramming while retaining that first event.107 saves a passive pre-HIGH
boundary;108 normally loads it and advances6586Q to78285Q/19600199 instruction
entries/1641 IRQs. Whole108 FAILS at copied3C54A because the separate NOR
byte-lane compatibility handler rejects the current task's stack. The camera
animation remains; its lone observed text request is resource3081, not an
identified No-SIM resource.97 focused timer/archive checks pass on unchanged
source/test hashes. No-SIM is still unobserved.

The [general copied NOR writer ABI](nor-byte-tail.md) now passes that boundary.
The passive109 probe confirms the same native storage task and valid inner
frame; an obsolete0x224-byte ancestor assumption exceeded its stack extent.
110 normally restores108p13 and reaches93911Q/32031814 instruction entries/
2130 IRQs. It completes11288 NOR operations in total, then FAILS at a separate
Source0 FIRST input16BD8: `unowned source0 event kind`. The retained selected
owner is queued25 generation39, due at93905Q, with no handler yet; its previous
receipt is Deadline320's real final poll at93910Q. That contradiction needs
its exact host call context before a repair. The passive112 probe now shows
why the terminal summary differs: immediately before failure Source0 is still
idle with kindNone and queued38 acknowledged. The native dispatcher calls its
next FIRST within the same CPU quantum, while queued39's already retained cause
is asserted. The old input path expects the end-of-quantum observer to have
selected a kind; only the failed run's final epoch does so. The pending cause
needs admission at the actual original FIRST without advancing time or creating
another event. No new screen or No-SIM path is
observed. The538 selected NOR/archival checks pass on the first attempt.
497 precede a41-case marker-fixture migration; only that additional test file
changes between those successful trees. Production source and every previously
selected unit/helper remain byte-identical. No full suite or new cold-reset
run follows.

## Native No-SIM partial milestone

**CONFIRMED — native saved-reset continuation and LCD capture:** the
[same-quantum pending-peer repair](source0-mailbox-availability.md#pending-peer-admission-within-one-cpu-quantum)
passes110's event-kind stop. Native114 normally loads110p31 and reaches the
original Russian SIM notice: "SIM-карта отсутствует или не читается!"
("SIM card is absent or cannot be read"). The CPU-only observer records the
native text request1663 at100135Q; the final hardware LCD projection visibly
contains that notice, its title and status bar. No screen, GUI event, guest
message, callback or CPU register is manufactured for this result.

The [capture](../../../artifacts/devices/alcatel-ot756/native-nosim-resume-114/lcd.png)
has SHA256 `893c8099be1058a1f695c86cf937f0ce149287badb5a1dab18ee0e92ab3c2699`.
LCD0773 remains in the documented virtual RGB/orientation policy. Native114
also completes17389 total NOR operations with none pending; this does not
establish a durable settings change. It advances10354Q from the saved source,
ending104053Q/39696982 instruction entries/2447 IRQ entries. The executable/test
fingerprint stays `f315736c39a536e8b82d99ea60c36651ea70b8cf8bd28bec7785403d26efd826`.

This **passes the user-authorized No-SIM partial milestone**, while the whole
run remains **FAIL1** at a later `quiet native timer-only body is not owned`
check: original Thumb PC`1762E`, CPSR`33`, LR`16D0B`, SP`3C2B0`.
There are no finalization or passive-observer errors. The
[run manifest](../../../artifacts/devices/alcatel-ot756/native-nosim-resume-114/run-manifest.json)
SHA256 is `5884653dfb76035ba6551996870f426a2e3b1f1cdb00aeaab4291ca0d3836c15`.
Home, interactive key admission, SIM insertion and a fresh-reset reproduction
remain unverified. Full regression remains deferred.

The latest ordinary safe state is114p20 at103699Q,354Q before the later stop:
`native-nosim-resume-114/progress-0020.ppst`, SHA256
`82ace6f24e4c86a1190d9d00579099a3b81beb0ea8cd7f65f96444e3c12ecdf4`;
sidecar SHA256 `d6e0596df2344e8130ba1e8d0b03bfd3512ae68b4cda030a952b7b7c3b0637d7`.
The same reviewed runner can reproduce this continuation with a new output:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/external-port-available-2026-10-21/run_external_link_notice_all.py resume $env:OT756_FIRMWARE --archive artifacts/devices/alcatel-ot756/native-nosim-resume-110/progress-0031.ppst --checkpoint-manifest artifacts/devices/alcatel-ot756/native-nosim-resume-110/progress-0031.json --output artifacts/devices/alcatel-ot756/nosim-reproduction-new --max-quanta 20000 --progress-every 500 --lcd-capture
```

These are ignored local investigation tooling and checkpoints, not packaged
runtime dependencies. The pending-peer change passes105 distinct selected
runtime/archive checks on its first attempt; exact commands and scope are
recorded in the linked contract. No full-suite gate follows.

The [application-activity correction](source0-mailbox-availability.md#application-activity-does-not-authorize-timer-inputs)
then passes the1762E stop:115 proves only the obsolete software CF==0
restriction fails, while all body words/status remain valid.116 normally
loads114p20 and runs all3000Q without a trap, ending106699Q/42147520 instruction
entries/2529 IRQs,19741 total completed NOR operations and none pending. The
LCD image is byte-identical to114. Whole result **BUDGET_EXHAUSTED2**; no Home
or inserted-SIM proof.83 focused cases pass on the unchanged executable/test
tree, fingerprint `cfdb389f61d4510a68066914959ec3255ab26f6412cfec1fcd1ccf3600a47cca`.
Manifest SHA256 `4d41c2ab00329dd13a6297a27def91fb56c1aacecb82ee43919d2b2c54177057`.
New latest state116p12 SHA256
`0b4d107716f5d4e938671460c9374ba5042ae94b0c48402b0e14feb3f1498c92`,
sidecar `ec857ecfa5f1340f8c1b8b27f728ac9faf4f871f6295f55e8fecdda303882092`.

Run100's current checkpoint is
`artifacts/devices/alcatel-ot756/native-dma-entry-100/pre-dma.ppst`, SHA256
`2d1b0405d3723be04924719b9145a0d0a984b5cb1820e9ec5bf226e84bdede7a`;
sidecar SHA256 `90e9ee6d3a21dbc674bf68ced908b3558009a6007b63eddebeabff8fa0892e24`.
The historical filename is a diagnostic label, not proof of physical DMA.

## Inserted-card continuation

The [local test SIM](sim-card.md) is integrated with reset-based insertion and
in-flight states.117 starts original reset and receives ATR through native
IRQ8. The [bank0 counter/compare implementation](card-timer-bank.md) then lets118
execute94 SIM commands and read13 files, including subscriber identity,
language, service flags and SMS records. It observes129 bank-handler visits;
the first eight prove source21 dispatch/status4 and native handler return.
Home remains unverified; the LCD is still the camera-themed startup frame.

Whole118 FAIL1 at106738Q/23633719 entries/3897 IRQs on source1 FIRST16E3A,
SP3C27C, LR214, CPSR60000033. Passive119 proves this is a legitimate depth2
interrupt over the native bank callback, reproducing the same stop without
guest changes. Latest safe state is118p74 at105992Q. The linked timer contract
records checkpoint/manifest hashes, exact reproduction and189 selected checks.
Full regression remains deferred.

The [Source1 frame extension](source1-nesting.md) then admits the proven depth2
owner and its dependent helpers without a fixed SP catalogue. Native120 normally
loads118p74 and retires generation2724's actual status1/8000 transaction. It runs
all20000 continuation opportunities without a trap, ending125992Q/32266276
instruction entries/5059 IRQ entries,113 card commands,14 read file IDs and3246
completed NOR operations. The camera frame remains; Home is NOT_REACHED.
Whole result BUDGET_EXHAUSTED2, no finalization errors. The linked guide records
277 selected current passing cases across initial/repair runs, five repeated
rejection checks, exact commands and latest120p20 identities. Full regression
remains deferred.

The [inherited-register correction](irq-registers.md) then removes the unused
R10-to-stack comparisons exposed by121 and passively confirmed by122.123
passes that stop and draws new native wallpaper/date/time/soft-key output,
ending136211Q on an original ARM LCD redraw guard at10E6C. Whole result FAIL1;
completed Home/input remain unverified. All60 selected correction checks pass.
The [complete native ARM transparency paths](lcd-transparency.md) then pass
that redraw.124 runs all6000Q without a Trap and retains the new GUI screen,
ending141992Q with221184 native pixel writes (whole BUDGET_EXHAUSTED2).
Home identity/native input remain unverified;35 selected LCD checks pass across
the preserved initial run and seven-case test-clock repair.
The [native keypad extension](native-keypad.md) then observes physical SELECT
press/release through IRQ2 and the standby callback/return in125. Subsequent
screen construction stops at03E10508/033D0D38 on a normal FFFF child sentinel;
the no-input control completes3000Q.201 selected keypad/state checks pass across
the original runs and a three-case native LR fixture repair. Menu navigation
and fresh-storage boot remain unverified.

## Earlier focused validation

Commands use `.venv/Scripts/python.exe -m pytest -p no:faulthandler` with the
external `OT756_FIRMWARE`. Exact argument arrays, scoped hashes, durations and
original failures are retained in JSON/XML/log files under
`artifacts/shared/ot756-port/`:

| Report stem | Final selected outcome |
| --- | --- |
|table-allocation-repair-focused-20261023-001|98PASS/0FAIL/0ERROR/0SKIP|
|f804-general-input-focused-20261023-001 and -001-r2|97 distinctPASS after one fixture-only repair; original96PASS/1FAIL retained|
|f804-policy-state-focused-20261023-003|11PASS/0FAIL/0ERROR/0SKIP|
|f804-legacy-catalog-focused-20261023-005|25PASS/0FAIL/0ERROR/0SKIP|
|queued-scalar-focused-20261023-002|100PASS/0FAIL/0ERROR/0SKIP|

The final XML union has331 distinct passing cases after the one fixture repair.
These are selected changed-unit/native-fragment/archive checks. No full suite,
old-device firmware run, No-SIM screen, physical key admission, gameplay or
durable-settings milestone was claimed by those earlier331 checks. The later
No-SIM criterion and integrated SIM/timer results above supersede that earlier
prototype boundary while retaining their separate execution limits.
