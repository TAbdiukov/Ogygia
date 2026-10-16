# Original code in protected lower NOR

`FlashExecute` supplies original protected lower-NOR bytes under exact image,
instruction-state and live idle-ARRAY guards. Current policy
`ot756-protected-nor-worker4002-interworking-idle-array-retry-v4` lists89 Thumb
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
[worker4002](worker4002.md). Data pools, padding and
unlisted code remain excluded from the instruction allowlists. ARM bridges
have separate code and target-word intervals, not whole-bridge execution
permission. All other lower-bank addresses retain their existing MMIO-backed
NOR bus mapping.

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
results are recorded separately in [status](status.md).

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

An invalid unaligned store can span an MMIO/execute-page boundary. An architectural
observer queues any touched protected bytes before other bus hooks stop the
store. OT-756 delegates suppress only that rejected store's architectural and
fragment callbacks, preventing a partial halfword from becoming a different NOR
command. It creates no common MMIO lease and preserves any pre-existing foreign
transaction. Both crossing directions retain a diagnostic and repair backing.

## Restoration and limits

The fixed mappings and hook object are host resources reconstructed by a fresh
machine, with callbacks resolving through its current execute-view owner.
Archives retain normal NOR mode/phase/pending state and the mapped page bytes;
identity includes the separate execute policy. Before adoption, all18 page
contents and mapping descriptors must match protected image backing. Modified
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

This is a bounded mapping/backend integration policy, not a physical flash clock,
new hardware alias or completed Home/game/settings milestone.
