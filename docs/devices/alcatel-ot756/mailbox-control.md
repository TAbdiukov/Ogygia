# Native command012B stored mailbox control

`InterruptSetup` policy `ot756-native-interrupt-setup-mailbox-rmw-v2`
extends the [native setup pair](irq-setup.md) with one exact halfword RMW.
The endpoint returns the value1 previously stored by original initialization,
then accepts the original `old & ~1` store0. This is **TENTATIVE — virtual
policy** for stored configuration, not recovered hardware status, delivery,
readiness or interrupt acknowledgement. No reset value is invented for the
shared register: its initial1 must come from the original setup store.

## Evidence and mapping

The supported raw16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Intervals are half-open, with no container offset. Upper raw/runtime ranges
below have original read/execute backing, with literal words treated as data.
Copied-handler RAM has its independent native scatterload lifetime. C names
are navigation evidence only, never an executable alias or implementation.

| Original evidence | Raw interval | Runtime interval / state |
| --- | --- | --- |
| Enqueue body and pool, C navigation `sub_30B72620` | `[0xB72620,0xB72700)` | `[0x03B72620,0x03B72700)`, Thumb/data |
| Native task command construction/call | `[0xCD66DA,0xCD671E)` | `[0x03CD66DA,0x03CD671E)`, Thumb |
| Task literals | `[0xCD69FC,0xCD6A08)` | `[0x03CD69FC,0x03CD6A08)`, data |
| Profile1002 and task-record entry word | `[0xB8499C,0xB849AC)`, `[0xB486E8,0xB486EC)` | Corresponding `0x03xxxxxx` upper backing, data |

**CONFIRMED — NATIVE RUN WITH HLE:** historical original-reset033 stopped at
`0x03B726C6`, original `LDRH r2,[r1,#8]`, reading `0x06004008` at width2.
LR was `0x03B726B9`, SP `0x0314F558`, CPSR `0x40000033`, current profile1002
TCB `0x1FFC`. It supplied no read value and remains a whole-run **FAILexit1**.
That run did not execute the new endpoint or prove its fresh ring guard.

**CONFIRMED — BINARY:** original `0x03CD670E..0x03CD671A` constructs command
`0x012B` and calls the enqueue routine. Its original halfword copy populates
ring `0x03166B30`; the read at C6 is followed by native MOVS/MVNS/ANDS at
C8/CA/CC and STRH at CE. Native instructions then OR4 into RAM byte
`0x03166B22`, release the gate and POP back to `0x03CD671E` with r0=0.
The endpoint performs none of those RAM writes, flag changes, gate release or
returns. The register's physical purpose and other consumers remain **UNKNOWN**.

## Bounded transaction and lifecycle

Admission requires the exact image/raw backing, original enqueue/caller/profile/
literal and copied-handler bytes, active native remap, installed handler slots,
stable controller configuration, Thumb SVC, exact PC/LR/width, current native
TCB/profile/entry, r10 and the full ordinary-RAM stack extent. Stack profile is
`[0x0314E948,0x0314F5C8)`; the selected inner SP is `0x0314F558` and gate depth1.
The first-ring metadata and command must independently agree with the original
frame/register relationships. No import-history suffix substitutes for live
ownership, and no ring contents or task frame are manufactured by the endpoint.

The live owner captures only seven consumed words at frame offsets
`0/4/8/0xC/0x10/0x24/0x64` plus command bytes `[0x38,0x3A)`. Its normalized
`0x68`-byte packet has zero holes; unrelated locals/padding are not read or
frozen. Ring metadata `[0x03166E28,0x03166E3A)` and the command halfword are
rechecked before the store. Only the exact typed current Board write lease
`(board,0x06004008,0x0600400A)` is admitted unchanged; reads and pending-state
validation require no architectural bus lease. Core bus-fragment retirement
retains ownership of clearing that marker.

Pending restoration permits only original continuation PCs C8/CA/CC/CE with
the corresponding r2/r3 stages, captured current TCB/SP/LR/r10/registers and
gate1. A component-only direct read at unretired C6 is not a restorable CPU
continuation. Completed state retains a typed scalar record and stored0;
it does not reopen a task frame or ring the guest may reuse. Reset creates
fresh empty setup storage and idle mailbox state. V1-policy archives are
rejected before live adoption. Other addresses, widths, callers and repeated
command accesses remain strict; no cause, clock, mailbox consumer or reply is
synthesized.

## Validation

**CONFIRMED — CONTROLLED NATIVE ROUTINE FIXTURE:** the new tests use explicit
synthetic installer/controller/task/ring prerequisites and execute original
command construction, native copy/enqueue, LDRH/AND/STRH, software OR4, gate
release and POP. They also restore immediately after actual LDRH has retired
and continue native instructions without host PC/register repair. This is not
an original-reset, mailbox-consumption, IRQ, startup-barrier or Home proof.

The following disjoint selected runs pass on unchanged executable/test
fingerprint `df7d861d9ca161b17b7b63cc22a5c73fe51e5152bd7b35d0053efae9e11424ce`:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_mailbox_control.py --junitxml=artifacts/shared/ot756-port/mailbox-control-v2-focused-001.xml -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_interrupt_setup.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/mailbox-control-v2-risk-002.xml -q
```

The new file passes54 checks in29.82s; retained initializer53 and lifecycle20
pass73 checks in111.71s. Neither run skips a case. These127 selected checks
are not a full regression; full regressions remain deferred by the user.
Original-reset034 was **STOPPED** by host interruption during earlier EC40 NOR
work. It has no final guest exit status, CPU context or completed observer
report, and zero mailbox observations. Its interruption manifest and348 flushed
trace rows are retained; its interrupted storage is not an acceptance seed.

Independent original-reset035 uses the same tested executable tree. It starts
a new CPU and RAM session from reset, loading only the completed
NOR-delta file from033, SHA-256
`5daee8c0c9b5a98af3820eba32d1b114100bcb72093dc197614ebf4453be9a28`.
That source run completed144 NOR operations, had no pending operation and
retired all11 requests. This changes the storage baseline; it does not restore
a CPU/RAM save state or establish native settings persistence.

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** all nine bounded035
stages are observed, with every applicable predecessor matching(eight true,
one deliberately unspecified). At read entry the native command/ring halfwords
are012B, metadata words are `(0x03166B32,0x03166B30,0x03166B32,0x03166E28)`
and count bytes are1/0. This independently confirms the fresh ring guard that
033 did not capture. Original LDRH returns1; native AND/STRH stores0, native
OR4 publishes the software flag, gate release returns0 and original POP reaches
`0x03CD671E` with SP `0x0314F580` and r0=0. The following original call
`0x03B7D944` receives10/unit1 and returns to the task's flag wait at
`0x03CD6736`. No endpoint wrote the software flag or supplied a callback result.

The component therefore passes its scoped native stored-RMW contract.
Whole035 is **BUDGET_EXHAUSTED exit2**, with terminal PC `0x03CD6736`,
LR `0x03B5D635`, SP `0x0314F580`, CPSR `0x60000033`, TCB `0x1FFC`.
Its last native flag reads remainzero; callback delivery is not observed.
All2,760 detailed events fit below4,096 with zero observer errors. Work is
31,992 returned quanta/32,000,000 requested/11,695,400 instruction entries;
imports23,423/978,538bytes. This seeded process completes154 NOR operations,
has no pending operation and retires11 requests. All43 recorded created contexts
enter plus next, with51 resumes across33 contexts/94 switches. IRQ entries and
causes remainzero; startup-barrier counters and logo remain unchanged.
Archived observer SHA-256 is
`4625090aea4cb7fba61c4a0945f8c6ba10ec192e2032a6d77de89c2dc5e56e71`.
See [native035](native-contexts.md#original-reset-observation-035).
Mailbox delivery, natural IRQ wakeup, group release, Home and settings remain
unproved; budget exhaustion is not a completed boot.

## Finite task2001 selector gate alias

The stateless [selector gate adapter](../../../src/ot756/mailbox_selector_gate.py)
admits one later native read/modify/write of this same stored configuration.
It does not repeat or replace the completed012B transaction. The new caller
reads the already stored0 at `06004008`, then original mask/AND instructions
produce0 and original `03B725F6` stores0. This supplies neither an initial
register value nor a ready, DSP-result, delivery or ACK bit. Other control
callers and values remain strict.

**CONFIRMED — read-only native boundary:** mailbox resume005 stops before
the original halfword read at `03B725EE`, LR `03B725E1`, SP `0314FDB8`,
CPSR `40000033`. Corrected passive probe021 is **CAPTURED**, SHA-256
`162091ae25c6d1576de36f540894f51414f65ee4ed7e64196bccf4a891a037d4`.
It confirms the original task2001 entry/stack, all seven sampled original-code
identities, initialized sparse ancestry and selector payload halfwords
`027C/FF06` (`7C 02 06 FF`). CPU, sampled stack and payload are unchanged;
the stopped LDRH is unexecuted. Configuration4008 is0, the old012B scalar
record remains command012B/old1/new0, and gate depth1 is a counted native
critical section, not an active native IRQ. The report is ignored under
`artifacts/devices/alcatel-ot756/native-mailbox-control-probe-021/`.

**CONFIRMED — guarded contract:** task2001 must retain its declared
stack `[0314FA78,0314FE60)`, entry `03CC6E75`, initialized current pool-backed
TCB/R10, exact Thumb/SVC read/write PC/LR/SP and no native IRQ nesting.
The original selector/queue/caller code and literal bytes must still match.
Only initialized sparse saved words, the four-byte owned payload, first
allocated queue bytes and exact cursor/count metadata are read. The live
selector is06 with two halfwords and native contiguous012B+027C queue count2.
Opaque current S+0 and retired012B task/frame/scratch are not reopened.

The old setup must be complete with a typed retired scalar record and known
stored0. A write retains only the exact live Board halfword lease, with native
mask/result registers `FFFFFFFE/0`; foreign leases reject without clearing
them. Original gate/count folding, LDRH/AND/STRH, software flag OR, gate release
and POP remain guest instructions. The012B record/phase is unchanged. No new
Board object, serialized field, profile option or policy version is added, so
the existing compatible mailbox checkpoint is restored normally without an
archive rewrite or migration.

The [controlled selector tests](../../../tests/test_ot756_mailbox_selector_gate.py)
use synthetic task/allocated-queue/outer ancestry after executing the original
012B RMW. Eleven new checks execute the later original gate/count fold and
RMW/flag/release/return, cover real pre-read/post-read/post-store replacement
archives and reject wrong width/caller/payload/lease/old-record/mask. A read
forbid check protects expired012B frame/TCB and opaque current scratch. These
are fragment/state checks, not execution of the full selector producer or a
DSP consumer.

`ot756-20261018-selector-gate-focused-001` records
**17PASS/0FAIL/0ERROR/0SKIP**, 15.43 console/16.2249831 host seconds, unchanged
fingerprint `c035ab715b35620d453d118f6c49335473b72eeaa59b4a761906be502539ac09`.
Its roster is11 new selector cases, four retained012B cases and two mixed-ACK
regressions. The source/test SHA-256 values are
`65133c4dfece29b8af8a2cc03eb8094a7d727922a47e7ecaaa52d62ad4359e3c`/
`323bf420985b8965304398ce8e75c986c67075e3ea239fd6efa911ce0feaad71`.
The ignored JSON report under `artifacts/shared/ot756-port/` has SHA-256
`2ed418f1cd0ae607cd20841552ac0f0d759fc5ece070cae7b3f62d1e53f43c12`.

## Restored selector progress and second E0 cleanup

`first-boot-mailbox-v1-resume-006` restores the untouched mailbox checkpoint
and preserves the17-tested fingerprint
`c035ab715b35620d453d118f6c49335473b72eeaa59b4a761906be502539ac09`.
It proceeds beyond the formerly rejected selector-control path. The shared
configuration remains stored0 and the original012B record is unchanged:
old1/new0/command012B with its original task/frame scalar provenance.
No ready value, synthetic callback return or DSP reply is supplied.

The exact read/AND0/STRH0/flag/release/POP assertions above are controlled
native-fragment evidence. This run's bounded trace does not retain individual
selector MMIO/flag instruction events, so advancing past the guarded path is
not presented as a complete per-stage native trace or proof that the full
selector callback function completed.

Task1008 now drains and cleans up its second original E0 transaction. The
query owner is calls2/phaseidle/pendingNone with no queued RX tokens; both
retired replies are explicit virtual0. The second transaction completed
transport at1041312ticks/32541epoch and its later native cleanup retires at
1041568/32549. The first cleanup remains1041280/32540. Thus both finite wire
replies/cleanup are observed, while their physical SIM meaning stays UNKNOWN.

Whole-run **FAIL1** is now task1008's distinct header-field halfword read
`06006038` at `1565C`, LR `1BF83`, SP `0314C81C`, CPSR `20000033`,
R10 `0314C524`. The native packet is `033C1330` with output at packet+9;
the existing task1007 reader stays strict for this different task/frame.
Counted gate depth1 is retained and IRQ causes are0. No input value is
supplied for that new header caller, and no new LCD pixels or No-SIM surface
are observed.

Work is32554 quanta/32562000 requested/11729433 instruction entries, final
1041728ticks/32554epoch, host9.924645 seconds and no diagnostic finalization
errors. Summary/manifest SHA-256 values are
`999a7d891ac400974578cda72575fe12a78409d32eafb673260d904926c53f07`/
`21099f5d0bb416c36873d63ecff00c473bf1dc210b5f03fc089a132e2c4a3ffb`.
This restored progress does not complete a cold boot, full callback, DSP
operation, No-SIM/SIM insertion, Home, M4 or G1. Earlier005 and probe failures
remain preserved; full regression remains deferred.
