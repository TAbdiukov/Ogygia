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
