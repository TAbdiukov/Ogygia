# Original code in protected lower NOR

The current policy is `ot756-protected-nor-tail-factory-array-retry-v6`.
It retains original-instruction fetch guards and the contiguous view below,
while reflecting actual committed data in the two bounded
[factory policy slots](factory-policy-slots.md). Only those slots gain native
program/erase permission; adjacent factory/code bytes remain original. Native
status reads, write repair, positive tick completion and durable commits remain
owned by NOR. Saved ARRAY bytes must match the committed projection before
host rollback storage is reconstructed. The v5 evidence below remains its
historical scope.

`FlashExecute` supplies original protected lower-NOR bytes under exact image,
instruction-state and live idle-ARRAY guards. The preceding virtual policy is
`ot756-protected-nor-tail-interworking-idle-array-retry-v5`: one contiguous
execute/command view at `[0x02EC0000,0x03000000)`, backed by original raw
`[0x6C0000,0x800000)`. Its size is `0x140000` bytes(1.25MiB), equivalent to
320 backend pages. The existing lower bank and writable user-volume bounds
are unchanged. No physical alias, missing0400library mapping or RAM allocation
is added. Focused v5 checks pass351 cases/zero skips. Native026 accepts nine8001 stages including the corrected wait boundary,
then stops at the first strict D018 write. Earlier025 budget/error evidence
remains unchanged.

## V5 virtual permission contract

**CONFIRMED — BINARY BACKING / EXPLICIT VIRTUAL POLICY:** this backing already
exists in the supported image. Native constructors, tasks and initializers
independently establish original instructions at many protected-tail addresses.
The earlier function/state lists were investigation restrictions, not recovered
silicon execute permissions. V5 follows the original CPU's ARM/Thumb state in
all seven ARMv4T modes: user, FIQ, IRQ, supervisor, abort, undefined and system.
It does not select a task, handler, instruction state, result or scheduler path.

This permission choice is virtual. Physical bank geometry/protection and
per-byte execute/data restrictions remain UNKNOWN. Pools, padding and previously
unlisted bytes have no manufactured function meaning; if native control flow
reaches them, ordinary CPU decode/exception behavior applies. The existing
`CODE_RANGES`/`ARM_CODE_RANGES` and page list become binary evidence/observer
catalogs rather than fetch permissions. Earlier interval-specific results remain
valid for their named instructions, not proof of every tail path.

Each fetch requires valid mode/state/width/alignment, original current opcode
bytes, exact live image/NOR ownership and idle ARRAY with no command phase,
pending operation or unfinished bus transaction. Full immutable input identity
is pinned; the whole1.25MiB is not rescanned per instruction. Data reads keep
the same strict NOR contract. Unknown MMIO, missing imports and their exact
caller/frame/allocation guards remain independent. In particular, executable
lower callers are not automatically admitted by memory HLE.

Every store remains a protected NOR bus transaction. Canonical rollback bytes
are pinned independently of live owner replacement. A rejected store crossing
the upper tail boundary also retains the first pre-store snapshot of touched
ordinary RAM; later callbacks cannot replace that snapshot with corrupted
bytes. Repair restores/invalidate both sides before another instruction, with
the unchanged-successor retry and public CPU `finally` contract. Foreign bus
leases are preserved. No protected program/erase or persistence is granted.

State restoration requires one exact contiguous descriptor and canonical tail
bytes before adoption; transient repair/hooks bind the restored owner. The new
policy rejects v1–v4 states. Focused guard/crossing/state results are recorded
below; native025 has the bounded result below. Removing a virtual fetch restriction does not pass M3, Home,
IRQ/wakeup, games, settings or packaging.

## V5 focused validation

`protected-bank-v5-focused-001` passes **351 cases /0 FAIL /0 SKIP**,
136.15pytest seconds(136.93host), with unchanged fingerprint
`ad4fa54b4f1185156ed6667e25ecfee0f39dee6eddaa992af4e591b669fa0cfa`,
basec679daacced09a4339554caee72d8dc90c62d628. Source SHA-256 is
`0662fe90599edc86ab043f5c272ddc8c16853ab080aa36322d4fb5eb31f0a49a`.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
$env:OT715_FIRMWARE='C:/external-firmware/ot715.dat'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_flash_bank_execute.py tests/test_ot756_flash_execute.py tests/test_ot756_lower_worker.py tests/test_ot756_lower_initializer.py tests/test_ot756_worker4002.py tests/test_ot756_flash.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_machine_selection.py tests/test_ot715_flash_bus.py --junitxml=artifacts/shared/ot756-port/protected-bank-v5-focused-001.xml -q
```

The selection is35 new bank checks,51 earlier execute-view,34 C000,26 lower
initializer,33 worker4002,20 NOR,36 machine,20 lifecycle,10 selection and86
OT-715 synthetic flash-bus fixtures; those86 are not old-device firmware boot
coverage. Legacy cases retain their native/bus/repair/state
assertions while intentionally replacing the superseded function-permission
premise and per-page archive shape. Mode admission unit calls do not claim
execution of data as instructions. Controlled original prologue/bridge cases
stop before initializer/service bodies; they are not boots or new task starts.

The new cases cover the contiguous mapping/half-open bounds, all valid modes,
current-opcode identity, original previously unlisted PUSH/8001 prologue and
bridges, top-boundary NOR+RAM rollback across direct CPU stop/exception/budget,
foreign lease/owner isolation, pending-state rejection, canonical entire-tail
archive validation and old-policy rejection. This is selected regression
coverage; full regressions remain deferred. Original-reset025 results are recorded below.

## Original-reset026: corrected wait and bounded filesystem progress

Evidence-only continuation026 uses unchanged code fingerprint
`ad4fa54b4f1185156ed6667e25ecfee0f39dee6eddaa992af4e591b669fa0cfa`
with a60,000-quanta budget. The351 focused checks are reused unchanged-code
evidence; they were not rerun. Archived observer SHA-256 is
`17f9fc764a03de1a866e77c94e0bab93f45ee989a57be1c734bb9b67b4133184`.
All nine8001 stages, including the corrected entry-38 barrier-wait guard,
are accepted with zero observer errors. No8001 barrier return is observed.
This separate run does not repair or relabel025's archived error.

Worker8002 records six slot selectors0..5 and six native returns1,5,898 record
copy candidates plus native helper returns,120 resolver entries and42 sampled
known outer returns.77 preceding returns were not sampled. The final field
named `active_resolver` may already have returned through an unsampled caller;
it is not a live lease or proof that120 resolver calls completed. Bounded
samples show count bound77/maxindex76/maxrewrites0. Only counters/addresses
are captured, with no filenames or inferred IRQ/wakeup causality.

Whole026 is **FAIL /exit1** at original halfword write0600D018=1,
PC03B5E38E/LR03B5E389/SP03157F78/CPSR33, currentTCB23FC/worker8002.
The programmer/store candidates see counter976416; final counter976448 and
native gate depth1. This establishes the strict transaction context, not
recovered D018 control meaning, timer arming, expiry or IRQ. Natural IRQ/causes
remain0.40 first-entry-plus-next and47 resumed-plus-next paths remain observed.

All1,665 events fit below4,096 with zero observer errors. Work is30,514 returned
quanta/30,522,000 requested instructions/10,377,903 entries; imports23,366calls/
978,336bytes. NOR has0 completed operations/no pending/delta and logo is
unchanged. Artifacts remain ignored under `m3-context-observation-026/`.
M3 is partial at the unimplemented timer-control transaction. No full regression,
new tests, packaging, Home/game/settings or complete wait-route claim follows.

## Original-reset025: accepted8001 stages and preserved observer error

On unchanged fingerprint `ad4fa54b4f1185156ed6667e25ecfee0f39dee6eddaa992af4e591b669fa0cfa`,
original reset reaches eight accepted8001 observations: entry02EFA6FC,
retired PUSH02EFA6FE, full frame02EFA700, list initializer02EFAE06,
native self-links02EFAE1E, list return02EFA704, heap-API return02EFA710
and group barrier03B5D382. Original instruction/state/backing identities pass.
These are individual accepted stages, not a complete initialization/wait pass.

One passive observer guard rejects the following B7FCB8 wait candidate because
it predicted SP=entry-0x40. Actual SP03158A58 is entry03158A90-0x38:
worker frame0x20 plus original barrier PUSH0x18. Binary review confirms the
actual stack; this is an observer prediction error, not a guest defect. The
archived025 run/error remains unchanged and the wait event is not retroactively
accepted. Archived script SHA-256 is
`23b86e2a6d797585d1d1568f899b845d982918f9bb4812fcd01122f77b14274f`.

Guest summary, ordinary run manifest and observer document report
**BUDGET_EXHAUSTED /exit2**. The guest and observer CLI both return2. The outer shell/tool reports1 through
a separately reproduced PowerShell status-propagation behavior; that value is
not caused by the passive observer error. No strict hardware stop is established. Terminal
snapshot PC16122/LR16123/SP03157D78/CPSR33 is after a memory import, not a
proved wait or blocker. The last copy is destination031609A0/source03048DC8,
count5C; advancing table-source offsets support ongoing initialization, without
proving its completion or a remaining execution bound.

There are43 initialized TCBs,67 runnable publications,84 queue entries,
42 creator returns,39 selectors and87 switch/restore paths;40 distinct first
entries plus next instructions and47 noninitial resumes plus next across31
started contexts. All1,648 detailed events fit below4,096; the one observer
error is retained. Natural IRQ/causes remain0 and no generated-RAM entry is
observed. M3 is PARTIAL/BUDGET_EXHAUSTED, with no IRQ-wakeup/Home claim.

Work is29,992 returned quanta/30,000,000 requested instructions/10,303,240
pre-instruction entries; imports22,878 calls/934,598 bytes. NOR has0 completed
operations/no pending/delta, view repairs/retries are empty and the native logo
is unchanged. Artifacts remain ignored under `m3-context-observation-025/`.
The351 focused checks remain PASS on this same tree. No full regression,
current packaging, game or native-settings acceptance follows.

## Historical v4 worker4002 coverage

Policy `ot756-protected-nor-worker4002-interworking-idle-array-retry-v4` lists89 Thumb
and33 ARM intervals in18 backend pages, adding the actual022 task4002
initialization/receive permission closure. Its role remains UNKNOWN. This is
**CONFIRMED — BINARY / MODEL POLICY**, with272 selected cases passing across
an initial271PASS/1FAIL and one-case test repair. Original-reset023 executes
the4002 entry and reaches its native group-barrier indefinite wait; the
initializer does not return before a strict register write in another context.
[Worker4002](worker4002.md) separates the blocked
022 first fetch, exact original code and remaining strict callbacks/import
callers. No new HLE endpoint, handle, ready result or task is supplied.

## Earlier sequential initializer coverage

Policy `ot756-protected-nor-startup-interworking-idle-array-retry-v3` lists71 Thumb
and25 ARM intervals in15 backend pages, adding the actual3001 worker
sequential3018–301C initializer closure. This is **CONFIRMED — BINARY / MODEL
POLICY**, with239 selected checks passing/zero skips/125.38s. Original-reset022
separately completes all six native3001 initializer calls and returns, including
upper301E, before another task's protected first fetch. The whole run remains
FAIL; this does not pass Home or natural IRQ/wakeup.
[Lower initializers](lower-initializers.md) records exact bodies/bridges,
nonexecutable pools and the corrected C823BC→02ED4B1C target. No new HLE or
service/result endpoint is added.

## Earlier C000 and constructor coverage

Policy `ot756-protected-nor-c000-interworking-idle-array-retry-v2` lists57 Thumb and
21 ARM intervals in six backend pages, adding the original C000 worker's
initialization and empty-queue path. That extension is **CONFIRMED — BINARY**
and **MODEL POLICY**, with251 selected cases passing across the
initial and fixture-repair batches. Original-reset020 executes the C000
entry/interworking path and returns from its initializer before another strict
zero-count import. [The C000 worker](lower-worker.md) records the exact commands, retained
first failure, scope and019 blocked-entry boundary. No function, queue,
callback or service is replaced.

The first implementation,
`ot756-protected-nor-thumb-idle-array-retry-v1`, exposed the eight Thumb
constructor intervals below in four pages. Its focused and native016 evidence
remains historical v1 coverage; it does not validate the v2 extension. Both
policies preserve original NOR backing without a physical alias or writable
code/data allocation.

The supported external raw16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All intervals below are half-open. There is no container offset. These raw
sources belong to the existing lower-bank mapping at `0x02800000`; they must
not be confused with similarly numbered upper-image offsets or translated C
labels. Backing is original protected NOR for the supported image's lifetime.

## Initial v1 constructor intervals retained by later policies

| Raw instruction interval | C/decompiler entry label | Runtime instruction interval | State |
| --- | --- | --- | --- |
| `[0x6EEB34,0x6EEB62)` | `sub_306EEB34` | `[0x02EEEB34,0x02EEEB62)` | Thumb |
| `[0x6EFAA8,0x6EFACC)` | `sub_306EFAA8` | `[0x02EEFAA8,0x02EEFACC)` | Thumb |
| `[0x6F111C,0x6F1170)` | `sub_306F111C` | `[0x02EF111C,0x02EF1170)` | Thumb |
| `[0x6F2F58,0x6F2F6A)` | `sub_306F2F58` | `[0x02EF2F58,0x02EF2F6A)` | Thumb |
| `[0x6F2F70,0x6F2F72)` | UNKNOWN | `[0x02EF2F70,0x02EF2F72)` | Thumb |
| `[0x6F2F74,0x6F2F76)` | UNKNOWN | `[0x02EF2F74,0x02EF2F76)` | Thumb |
| `[0x6F2F78,0x6F2F86)` | UNKNOWN | `[0x02EF2F78,0x02EF2F86)` | Thumb |
| `[0x6F2F8C,0x6F2F8E)` | UNKNOWN | `[0x02EF2F8C,0x02EF2F8E)` | Thumb |

The four C labels occur at supplied-C lines `106450`, `107704`, `109651`
and `112051`, respectively. Their matching constructor/call structure was checked
against the binary; these labels do not establish a physical alias. No C entry
label was located for the remaining four bodies, so their column remains UNKNOWN
rather than being calculated from a global address difference.

The initial containing pages begin at
`0x02EEE000/0x02EEF000/0x02EF1000/0x02EF2000`; v2 adds
`0x02ED1000/0x02EF3000`. V3 adds the nine exact pages listed in
[lower initializers](lower-initializers.md), for15 total. Each spans `0x1000`
bytes. V4 adds02EC0000/02ED2000/02ED3000, for18 pages; see
[worker4002](worker4002.md). Under v1–v4, data pools, padding and
unlisted code were excluded from the instruction allowlists. ARM bridges
had separate code and target-word intervals, not whole-bridge execution
permission under v1–v4. Those earlier lists are now evidence catalogs. V5 maps
the whole protected tail contiguously; only the lower user-data volume retains
the MMIO-only NOR mapping.

## Evidence and execution boundary

**CONFIRMED — BINARY:** the original constructor-table header at
`0x03C0156C` identifies table `0x03C0141C`, length `0xAC`:43 relative entries,
ending at `0x03C014C8`. Its final five entries begin at `0x03C014B4` and resolve
to the odd Thumb pointers `0x02EF2F59/71/75/79/8D`. The first of these final five
entries (index 38 at `0x03C014B4`) calls both object constructors,
`0x02EEFAA8` and `0x02EF111C`; each calls the
common constructor at `0x02EEEB34`. They initialize native RAM, including the
second object's geometry/configuration values. The other four table entries
return or perform bounded original RAM clears. The mapping keeps those operations
in original instructions; the host does not initialize their objects or call the
constructor functions directly.

**CONFIRMED — NATIVE_RUN:** original reset continuation015 reached the first
protected fetch `0x02EF2F58`, Thumb SVC, LR `0x03B5D563`, SP `0x19EC`,
CPSR `0x20000033`, after native platform return and first-context execution.
The old whole-bank MMIO mapping stopped with `UC_ERR_FETCH_PROT` before this
instruction. The earlier `0x03B5D863` LR transcription is corrected by captured
decimal `62248291`; it was not a different route. Raw `0xEF2F58` is unrelated
to this target; its correct source is raw `0x6F2F58`.

That stopped run does not establish execution of the newly exposed bodies or
completion of the constructor sequence. Native016 subsequently records five
original constructor entry/return pairs and the table/public return, with live
ARRAY captured. Native019's later C000 saved-entry fetch stops before execution
at `0x02EEF534`; it does not validate v2. Focused and native continuation
results are recorded separately in [status](OT756_STATUS.md).

## Bus and backend permissions

The physical register/flash behavior beyond the implemented NOR contract remains
**UNKNOWN**. The selected strict execute policy requires `mode=array`, no command
phase and no pending NOR operation on every instruction fetch and data load in
these pages. Status, busy, suspended and command-phase reads stop diagnostically;
they never consume stale backing bytes as a fabricated ARRAY response. The
existing bank's command/status state remains owned by `NorFlash`.

Unicorn needs writable backing pages to deliver original command stores to the
bus observer. Its page descriptors therefore report backend `rwx`; logical
ownership remains protected NOR. Every store is a NOR bus transaction, with the
original width and existing protection. This does not authorize RAM stores or
program/erase outside the user-data volume ending at `0x02EC0000`. Completed
physical NOR deltas remain limited to that existing volume.

Backend write hooks cannot cancel the backing write. The model queues repair
before dispatching a command, including rejected commands, then restores
committed bytes and invalidates translations before the next guest instruction.
A preinstalled observer stops at that actual successor and retries it unchanged
after repair; it does not predict `PC+2/4`, skip an instruction or change guest
registers. This retry adds no board-time epoch. It prevents an already translated
command-contaminated opcode from retiring after cache invalidation.

Every public `cpu.run` call is covered by a model-owned `finally` repair, including
direct diagnostic calls, budget ends, explicit stops and exceptions. ARM7's
corrected data-read path uses the same idle-ARRAY bus guard. The model does not
inherit OT-715 aliases, factory overlays, optimization policies or flash ABI.

An invalid unaligned store can span a protected-tail boundary. An architectural
observer queues any touched protected bytes before other bus hooks stop the
store. OT-756 delegates suppress only that rejected store's architectural and
fragment callbacks, preventing a partial halfword from becoming a different NOR
command. It creates no common MMIO lease and preserves any pre-existing foreign
transaction. Both crossing directions retain a diagnostic and repair backing;
v5 additionally repairs ordinary RAM touched beyond the upper tail end from
its first snapshot. Internal0x1000 page boundaries are no longer view boundaries.

## Restoration and limits

The fixed mappings and hook object are host resources reconstructed by a fresh
machine, with callbacks resolving through its current execute-view owner.
Archives retain normal NOR mode/phase/pending state and the mapped page bytes;
identity includes the separate execute policy. Before adoption, the complete
canonical0x140000-byte tail and its one exact contiguous descriptor must match
protected image backing. Modified
saved code is rejected, rather than silently overwritten. Saving during an
unflushed repair, host retry or unfinished common device transaction is rejected.

The image cache pins the actual immutable image/raw/baseline objects; mutable
or noncanonical image objects are rehashed. Protected-sector deltas and changed
instruction bytes are rejected. Reset reconstructs these views while the existing
storage contract alone retains committed user-data sectors. Non-ARRAY saved
states remain subject to the strict read/fetch guard on continuation.

V2 has the same repair, transaction ownership and protected-data contract while
adding the exact ARMv4T instruction-state boundaries in
[lower-worker](lower-worker.md). Its changed policy rejects v1 states. The v2 focused
selection passes across two batches. Original-reset020 independently reaches
the worker entry, Thumb-to-ARM bridge, original upper zero-return stub and
initializer return. Its following readiness return and queue wait are not
observed; the whole run fails at the next unsupported zero-copy caller. These
results remain separate from earlier v1 coverage. V3 changes only listed code
permissions/pages and policy identity; all earlier bus/repair contracts remain.
Its239 selected checks pass; native022 separately completes the original
sequential initializer calls, pointer stores and native returns with unchanged
real return values. The whole run fails at another task's first protected fetch.
V2 states reject under that policy. V4 adds the bounded4002 code/state/pages
while retaining these bus contracts. Its272 selected cases pass across the
preserved initial failure and focused repair. Native023 separately passes eight
entry/frame/status/barrier/wait boundaries, with no initializer return or
receive/lower-fill candidate. Whole023 remains FAIL at halfword06000800=0200
at03BB93A0, not a Home/IRQ/wakeup pass. V3 states reject under the changed
identity. Full regressions remain
deferred.

The v1–v4 results above precede v5. Its new whole-tail permissions and upper
boundary RAM repair pass the351 focused checks; native025 exhausts its guest budget with one preserved observer error.
This is a bounded mapping/backend integration policy, not a physical flash clock,
new hardware alias or completed Home/game/settings milestone.
