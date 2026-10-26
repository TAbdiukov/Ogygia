# NOR byte-tail compatibility boundaries

## Current general writer ABI, v7

The default policy is `ot756-general-ft17-byte-lanes-v7`, following the
[general HLE availability policy](hle-availability.md). Known byte-lane operations
are available to ordinary callers and all valid architectural modes executing
the original Thumb writer. Application, task, TCB, outer return addresses and
enumerated stack depths no longer grant or deny this service. The historical
v1–v6 evidence below retains its original scope and results.

Admission still proves the supported image, complete selected FT17 copy and
allocation lifetime, native function pointers, actual NOR/execute-view ownership,
idle ARRAY state and absence of foreign pending work or bus transactions. The
writer's mapped inner frame supplies only `SP+1C` (original target), `SP+24`
(current buffer), `SP+28` (remaining count) and `SP+40` (mode). Current registers,
bounded source/target extents and progress must agree. Sources may be readable
RAM, ROM or owned ARRAY NOR. Lane conversion accepts the mapped NOR bank;
actual writes stay within the software volume. Native
read-only and sector protection remain effective.

**CONFIRMED — binary:** original branches exclude mode0 and mode2 from these four load sites; all other
uint32 modes use the same byte-lane transforms and require `R6 == [SP+40]`.
Later mode-dependent native error handling still executes. Aligned loads remain
native. At odd loads, this explicit virtual compatibility policy supplies:

| Original PC | Temporary result |
| --- | --- |
| `3C540` | Actual current source byte, later retained as the high lane |
| `3C54A` | Zero; native `OR FF` discards the entire predecessor lane |
| `3C57A`, remaining1 | Zero; native `OR FF00` discards the upper lane |
| `3C57A`, remaining>1 | Actual source byte at current buffer+1 |
| `3C580` | Actual current source byte |

The service reads only the one byte consumed by its load, or no payload bytes
for a discarded load. It does not reread preceding native loads or neighboring
padding. Prepare/apply reproof precedes changing one temporary register and the
Thumb successor; flags, other registers, flash commands, data programming,
polling and returns remain native. ARM7 odd `LDRH` is still architecturally
UNPREDICTABLE; these values are model policy, not recovered silicon behavior.

New retired records use the exact16-field `writer-abi` shape. Dead lanes carry
`payload=None`; consumed lanes retain their uint8 result. Retired validation is
scalar-only and never reopens expired frames or mappings. Exact historical
families remain independently validated, including mixed old/new journals;
old policy identities reject new-only rows before live adoption.

Native108/109 isolated the obsolete admission failure: TCB1DFC and its actual
stack `[0314DB38,0314DF20)` were intact, but the old outer-family selection used
a0x224-byte frame extending to0314DFEC. The actual0x44-byte writer frame at
0314DDC8 fits. The passive109 capture preserved the original failure and guest
state; its report is
`artifacts/devices/alcatel-ot756/native-nor-prefix-probe-109/prefix-discard-probe.json`
(SHA-256 `ed3e2cc4a803bfd469639bc3b6e5c7ee81d5d5aa9a0d6dd76dc6745277854083`).

Validation closed on one unchanged source/test fingerprint
`cd0b2d7ce539ae71406d09844fe6efc63fa53cf4a070dd46c2c36a6a5c3e9c36`:

| Focused report under `artifacts/shared/ot756-port/` | Passed |
| --- | ---: |
| `nor-general-byte-lanes-focused-20261023-017` | 47 new ABI/native-program checks |
| `nor-general-retained-six-focused-20261023-018` | 191 migrated retained checks |
| `nor-tail-general-state-focused-20261023-019` | 97 state/catalog checks |
| `nor-tail-retained-focused-20261023-020` | 162 core/packed/FT17 checks |

Those497 selected checks passed with no failures, errors or skips. This is focused
coverage; the full suite remains deferred. Former caller/queue-catalog negatives
now verify successful register/PC-only compatibility with unrelated data
preserved. Real width, mode-branch, inner-argument, consumed-byte, image/code,
bus, protection and completion-reproof failures remain tested.

The subsequent `nor-marker-general-migration-focused-20261023-021` report adds
41 passed marker checks, with no failures, errors or skips, after migrating one
overlooked historical fixture module. Its unchanged run fingerprint is
`c5e5ead4fb57dc9e16de481fc3581baeabbe7e1bfa6b226c4dd621b09c8dd99c`.
The only changed scoped file since017–020 is `tests/test_ot756_nor_markers.py`;
production source, state code and the previous497 selected units/helpers stayed
unchanged. The native new/old marker constructors, actual programmed bytes,
status/return and queue non-retirement assertions remain intact. The combined
focused coverage is538 distinct passed checks across these two test trees,
without rerunning or relabeling the earlier497.

**CONFIRMED — native saved continuation:**110 resumed108p13 and passed the original prefix load, native
programming and a large subsequent NOR workload. At its later stop it had
11,288 completed NOR operations, no pending operation and624 cumulative byte-lane
assists. The whole run **FAILS** at a separate Source0 FIRST-status ownership
diagnostic at16BD8 after93,911 quanta,32,031,814 instruction entries and2,130 IRQ
entries. Its manifest reports unchanged code identity and no finalization
errors. This is continuation evidence, not a NoSIM, Home or cold-start claim.

## Protected-bank startup regression, 2026-10-26

Original reset reproduces the reported stop at Q31,365, PC `3C57A`, LR
`03B702EF`, SP `0314DE60`. The original direct writer requests two bytes at
`02FEFFFE`, inside mapped NOR but beyond the writable volume. Rejecting this
address in the lane service prevented the flash owner from reporting its
normal protection error. The repaired scalar bounds cover the lower bank;
they grant no unlock, mutation, success status or firmware return.

Protected execute-view data reads now expose the flash owner's exact aligned
halfword status transaction. Temporary read backing is restored through the
existing no-time retry path and after every CPU call. Fetch still requires
canonical idle ARRAY bytes. Wrong status addresses/widths and cross-bank
extents remain rejected. Controlled original writers reach their real nonzero
return with no protected byte, sector or completed-operation change; a retired
protected lane also passes ordinary state replacement.

The retained startup failure is under ignored
`startup-regression-20261026/`: `rejected-record.json` SHA-256
`9d6c6e5415c00724b31bd6bbc27649bef5c469529f302e1f7a3868046c0dc3f7`,
and `error.json` SHA-256
`4800520ed7ca46e2c20fa4738a8366736c781f9b5c9e9d54d7096afde55fa299`.
Continuation passes that load and the native protected-program error, then
stops separately at the public logger's early task-attachment guard at
Q31,367. This result is not a boot pass.

Focused NOR/execute/archive validation records 169 passes and one stale
historical fixture failure. That fixture manually advanced timers without
joining its omitted dormant sound provider; the affected-only repair passes.
Thus all 170 selected cases have passed across those runs, with zero skips;
the earlier failure remains recorded. Reports under `artifacts/shared/ot756-port/`
are `startup-nor-protection-20261026-final.xml` and
`startup-nor-fixture-repair-20261026-r2.xml`. Full regression follows the remaining
implementation work.

The subsequent [storage-logger repair](error-log-timestamp.md#storage-worker-without-auxiliary-task-attachment-26-october)
closes that next guard. A normal load of `progress-30000.ppst` resumes its
actual saved Q29,992; 6,000 requested CPU opportunities then reach Q35,976
without a Trap. Sixteen no-epoch NOR retries account for the difference between
the requested opportunities and5,984 new board epochs. The interval records
1,632,203 instruction entries,349 IRQ entries and191,488 board ticks.
Completed-instruction count is unavailable in this older runner. Its73.2406602
host seconds include the final checkpoint save, so are not a pure execution
throughput measurement. The loaded legacy clock configuration is unchanged.

The final state retains both original storage-logger primary/ring timestamp
receipts for event12/tagB44C,90 cumulative byte-lane completions and101 completed
NOR operations. It is at an ordinary safe boundary with no halt, pending hook
or bus transaction, and NOR is idle ARRAY. Both archives pass ZIP integrity and
all declared blob hashes/lengths; the final report's CPU PC/CPSR/SVC SP/LR and
work counters match the final archive. The scoped startup regression is closed
past the reported30,000–35,000 range. The whole result remains
`budget_exhausted`, not a completed boot, corrected-clock acceptance or full
regression pass.

The sanitized [closure summary](evidence/startup-regression-20261026.json)
pins those checks and limits. Ignored `repair-result.json` has SHA-256
`3f9c4432352e4c08f4cb5a974077d10dad9c8d652add777593aca3c3052fc6bd`;
the nominally named `repaired-35992.ppst` actually saves Q35,976 and has SHA-256
`ecd6a59a6741f7b9f7ca130c093f4b109ab507212364522c32ff492efeade583`.
The runner did not record an executing-tree fingerprint or native-library
hash; no later source tree is inferred from these files.

## Historical v1–v6 evidence

The validated v1 checkpoint below covers only3C57A/count1. The historical v2
extension has separate validation; it does not expand the scope
of the196 selected checks or original-reset028. Sections through028 retain
their v1 policy/hashes. Historical v2/native029 completes the bulk writer, then
fails at a different count1 caller/payload rejected by the retained guard.
Historical v3 adds marker and request-coherence guards with separately qualified
validation; its repaired original-reset route is NOT_RUN. The historical v4
contract below separates source ownership from the byte lane supplied;203
focused and20 lifecycle checks pass. Original-reset031 completes19 native
programs and three request retirements, then stops at an excluded caller family.
Historical v5 has273 selected passes and native032 evidence for62 NOR operations,
nine request retirements and a different strict frame-boundary stop. Historical v6
has331 selected passes and native033 evidence for144 NOR operations and11
request retirements, before an unimplemented halfword MMIO read.

This OT-756-owned compatibility contract addresses one original copied
ThumbLDRH at0003C57A. It does not relax the shared ARM7 odd-halfword boundary,
implement a flash write in the host, or establish historical silicon behavior.
The196 selected checks pass; original-reset028 completes the scoped assist,
native merge/program sequence and original writer return, then **FAILS** at a
different odd LDRH. One boot-metadata NOR operation completes and writes a delta;
this is not settings or independent cold-restart proof.
The selected
temporary result0 is **virtual policy**, justified only where the following
original instructions discard every bit of that load before use.

## Established binary and native027 evidence

The supported external16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Addresses are runtime addresses; ranges are half-open. See
[storage evidence](storage-evidence.md) and [native027](native-contexts.md#original-reset-observation-027)
for existing NOR ownership and the separate reset-run outcome.

**CONFIRMED — NATIVE RUN WITH HLE / STRICT STOP:** original-reset027 stops
before ThumbLDRH opcode8800 at0003C57A, address0314DD9D/width2,
LR03B70347/SP0314DCD8/CPSR33. Native TCB1DFC has saved entry03B6EFBD,
stack[0314DB38,0314DF20), size3E8, with r10 matching the stack base.
Its requested payload is one byte at aligned0314DD9C, within a native caller
stack local; the odd operand would touch adjacent bytes whose initialization
was not captured. NOR has0 completed operations/no pending operation/no delta.

**CONFIRMED — BINARY:** original B6DE32..B6DEC4 chooses7F/F7 from a native
nibble position, then calls the B70284/B70304 writer wrappers. Saved returns
B70347/B702B7/B6DEC3 match the native terminal frame. The selected writer
prefix/merge corresponds to raw[7FF92C,7FF9DA) and runtime[3C500,3C5AE).
Full current copied-algorithm identity/lifetime must be verified at admission;
027's observer did not hash that complete runtime copy.

For count1, original byte merging at3C57E/582 feeds a lane that is subsequently
discarded by ORFF00 at3C590/592/594. The aligned source byte supplies the
consumed low lane. Later original3C5AA/5AC reads the old NOR halfword and
ANDs its native merge mask; command/data/status flow follows in guest code.
Choosing a temporary0 for this one dead load therefore supplies no flash
payload, return status or native completion. It is not a general little-endian
or aligned interpretation of ARM7's architecturally unpredictable odd LDRH.
The filesystem allocation-nibble role is **STRONG INFERENCE**; the historical
CPU result and physical NOR family behavior remain **UNKNOWN**.

## Implemented virtual ownership contract

`ot756.nor_byte_tail.NorByteTail` exposes prepare/apply, summary and
validate_state. Its independent policy is
`ot756-count1-nor-tail-discarded-ldrh-zero-v1`. Admission binds exact image,
original selected-code metadata and all four published function pointers;
the complete copied blob[3C418,3C964)/raw[7FF844,7FFD90), length0x54C;
and the native allocation header at3C408, whose0x55C extent includes its0x10-byte
header. The allocator header, self pointer, successor backlink and original allocation code remain
guarded. This resolves two different lengths without extending either copy.

The active instruction must be the exact ThumbSVC PC/opcode/caller with the
count1/mode1 saved writer chain, zero counted gate, dynamic native TCB and
profile100A stack[0314DB38,0314DF20), r10 and original stack entry. The bounded
frame extent is0xC8, but ownership reads only the actual0x68-byte call frames and
one7F/F7 mask byte atSP+C4, never the unused neighboring operand bytes.
The aligned destination must be in the verified writable NOR volume under the
selected geometry. Live NOR ownership/image/baseline, idle ARRAY/no-phase/
no-pending operation and no foreign architectural transaction remain guarded;
the exact mapped FlashExecute NOR owner and pinned canonical baseline must
agree with the live NOR object, including before its first cached proof.
Idle ARRAY may retain no status address or a valid previous address; neither
creates an active status owner. Read-only and sector-lock state are preserved,
not promoted to success.

Prepare/apply revalidate before mutation, including a typed prepared snapshot.
The assist supplies only temporaryr0=0 and Thumb successor3C57C, preserving
all other registers and CPSR; the original odd LDRH does not execute.
It must not read stack padding, write a NOR command/data byte, change flags,
release a gate, perform a lock operation, enqueue work, call a native callback,
or manufacture flash status/completion. Native instructions retain the merge,
unlock/program/poll/error/cleanup path. Read-only storage remains a native
failure route; no successful persistence is promised. The old import-history
suffix is not an admission requirement: the original caller overwrites the
copied byte with7F/F7, and legitimate intervening work can make other imports.
Current ownership/code/deadness, rather than a guessed prior read sequence,
authorizes this one instruction boundary.

The host pending handoff cannot be saved or restored as completed work. State
retains a typed scalar count and bounded32-entry retirement journal; retired
history does not reopen freed allocation or task-frame leases. The image cache
is host-only and reconstructed after load. Reset creates an empty journal and
fresh proof. Older states reject under the added policy identity.

## Focused validation

`nor-byte-tail-v1-focused-001` passes **196 cases /0 FAIL /0 SKIP**,
106.57pytest seconds(107.30host), on unchanged fingerprint
`1a519c409ea36cb1bdea6e9bdcd1f41509be49fab82497b53fd69ba9f4d68f81`.
The selection is62 new boundary checks,20 NOR,51 execute-view,36 machine,
20 startup-lifecycle and seven milestone-tool cases.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_byte_tail.py tests/test_ot756_flash.py tests/test_ot756_flash_execute.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_milestone_tool.py --junitxml=artifacts/shared/ot756-port/nor-byte-tail-v1-focused-001.xml -q
```

Controlled fixtures verify complete banked CPU preservation exceptr0/PC,
no padding/NOR/payload/cache effects, exact guard rejection, prepare/apply
revalidation and state/reset lifetimes. Four hypothetical temporary values
produce the same original merge and flags. A separate original command/data
continuation retains the locked NOR error92, without unlock, completion or
delta. These are controlled instruction fixtures, not a boot or persistence
test. Native028 supplies the separate original-reset evidence below.

Frozen source SHA-256 is
`ba6e0aa224986ddd574a3a20b4e814170e8b1ba6065b30fbb3fc81ebba35bdb8`;
new test-file SHA-256 is
`39b099b6a1f4ff58c9957d2c2831effad3939b1fcc89a83d44004c1afc60636e`.
A controlled instruction fixture remains separate from original-reset028 and
from independent settings-persistence proof. M3/Home/settings/full regression
acceptance does not follow from this boundary.

## Original-reset028: scoped completion and next boundary

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** unchanged tested
fingerprint1a519c409ea36cb1bdea6e9bdcd1f41509be49fab82497b53fd69ba9f4d68f81
records all seven separate boundaries: candidate, virtual effect, original merge,
count/source stores, program40 command, program data and writer POP return.
One assist supplies the discarded temporary0 for the actualF7 payload. The
full live0x54C copy matches raw[7FF844,7FFD90), SHA-256
`dade76be69ddd41bcd87549bcb2a494f1e668cfa67d63b2468f109d4caeff2d7`;
all four selected pointers and0x55C allocation ownership validate. This resolves
the full runtime-copy identity gap in027, without changing its historical scope.

Original instructions mergeFFF7, then program1417 at02E30DBC through
halfword40/data. The pending3-raw-tick operation completes under the existing
virtual NOR timing; native polling returns status80/ARRAY and original POP
returns0 at03B70346. The host assist does not issue these transactions or set
the return value. Fresh writable storage has one completed operation, no pending
operation and a delta file. This is boot filesystem metadata, not a native
settings change. The delta contains sector49 with one changed byte,
02E30DBC:1F→17; its SHA-256 is
`4ff3440a7a42212b51c580bf81cf884b784e8c74804dc11d6ec16d05e4f2be4b`.
A separate host process reopens only this delta read-only with no CPU or
save-state, confirms halfword1F14→1714 and the preserved neighbor14, and leaves
the file unchanged. This is a durable primitive check; native queue retirement/
reply, native cold-restart loading and M7 settings acceptance remain unproved.

Whole028 is **FAILexit1** before another original ThumbLDRH at0003C54A,
opcode8BC9/address0300608F/width2, LR03B70347/SP0314DCD8/CPSR20000033.
This unscoped load does not execute. All1,713 events fit below4,096 with zero
observer errors; archived observer SHA-256 is
`e6813a7724639570a0ca0cd3fb71b420fddac8c167e8d7b23e8dc0e7dda92dc5`.
Work30,532returnedQ/30,541,000requested/10,393,873entries;
imports23,370calls/978,409bytes.41 first entries plus next and49 noninitial
resumes plus next remain unchanged, with no natural IRQ/causes or transformed
overlay entry. The far alarm remains armed generation1/finalticks977024;
logo is unchanged. See [native028](native-contexts.md#original-reset-observation-028).

## V2: discarded prefix versus consumed payload byte

Addresses, field offsets, byte sizes and request-count bounds in this section
are hexadecimal; validation/event totals remain decimal.

**CONFIRMED — NATIVE RUN WITH HLE / STRICT STOP:**028 reaches another
original ThumbLDRH at3C54A/opcode8BC9, effective0300608F,
CPSR20000033/LR03B70347/SP0314DCD8. It stops before this load; the v1
assist does not authorize it. The complete selected copied routine has the
runtime identity captured separately in028, but the forthcoming bulk-call
frame, queue and live allocation ownership have not yet been captured there.

**CONFIRMED — BINARY:**3C54A feeds a lane that original3C552/554 erase
with ORFF. A temporaryr1=0 for that one prefix load is therefore a selected
**TENTATIVE virtual policy** with no prefix-byte read. This differs from3C580:
its loaded low byte survives3C584/586/588 and contributes actual program data.
The selected580 policy reads the one currently owned payload byte into
r1; it cannot substitute0, ignore data, read an odd halfword's padding, or
report that the original LDRH executed. Both policies preserve CPSR and every
other register while resuming the original next instruction.

Policy`ot756-owned-nor-byte-lanes-v2` retains the original count1/3C57A
route and adds two typed kinds, `odd-target-prefix-discard` and
`odd-buffer-payload-byte`, in the same prepare/apply API. Only odd operands
enter those contracts; aligned instances execute their original LDRH normally.
The existing image/copy/allocation/current-TCB/profile/stack/idle-NOR guards
remain. New original receiver/router/queue code and copied[14C6C,14D2C) also
have exact byte identities; no queue/task or NOR service is replaced.

The bulk call requires a full0x224-byte task-stack frame with saved native
returnsB70347/B702B7/B6DEFD/B6FD79/B7F3D7/B6F121. Initial buffer B0,
original even count n(2..FFEE), request Q and original odd target T are checked
against their separate saved offsets and current source/remaining fields.
The live handle H is loaded through03161594; its signatures/outstanding count
and head link select node L, with L.block=A, Q=A+8 and B0=A+18. Native request
length must be10+n and operation2 or8. The existing live pool validator checks
allocated A capacity for18+n bytes and allocated node capacity forC bytes,
profile-derived slots, descriptor/global bounds, allocated bits and shared
next-header metadata. Their full capacities/metadata exclude the task stack,
TCB, handle/controller globals and copied code. The assist reads only the
consumed request header through Q+D; Q+E/F remain opaque and unread.

Prefix admission requires zero progress, B=B0, remaining=n and current target
T-1, with the original B70347 return/register path and already formed first
payload lane. Payload admission requires positive odd progress c=n-remaining,
odd remaining, B=B0+c/current targetT+c and original helper return3C7E9 or
3C89B. It reads actual byte[B] forr1 and, only while remaining>1, checks the
already formed upper lane against byte[B+1]. The remaining1 route reads no
byte beyond its final payload. Prepare/apply revalidate these live fields and
typed packet before CPU mutation. Original request and current halfword target
must both fit the verified writable volume.

Retired journal entries retain typed kind/progress/owner scalars and immutable
pool-slot capacity relationships; they never reopen expired frame, allocation,
queue or payload leases. V1 archives reject under the new policy. No host NOR
program/status/completion, reply, queue retirement, allocation or native return
is authorized. The shared CPU odd-halfword boundary stays strict elsewhere.

Source/test read-only review is clear. Existing v1 production/test hashes,
196 selected passes, seven028 observations, one
boot-metadata delta and host-only reopen retain their original identities and
limitations; none proves the new prefix/payload paths or native settings.

### V2 focused validation and preserved fixture correction

Initial`nor-byte-lanes-v2-focused-001` records **167 PASS /4 FAIL /0 SKIP**
among171 cases,111.56pytest seconds, on unchanged fingerprint
`d42f172c5dd5701e679446b2d5c889d13878b2fb4b0728b7c8fe60278fa74196`.
The four failures are the new hypothetical-prefix fixture's expected CPSR:
original3C560/562 count-update shifts leave carry0, yielding33 rather than
the asserted20000033. Only that assertion and its instruction-rationale comment
change; production remains SHA-256
`a79cafdf3b9948e10f32384035fdfcd52eb59020a70c793c29528f82096fd1a3`.

Affected`nor-byte-lanes-v2-affected-002` then passes **53 cases /0 FAIL /
0 SKIP**,19.32pytest seconds(20.10host), on unchanged final fingerprint
`ec42463c36d7a6017df190d922fcafc0c387018cde749d33e8f1bd8b44cec02c`.
Final packed-test SHA-256 is
`905afd859061958d4c6092db2271286f722e957e350f1ab7f4bc1e10aa9d9e2f`.
The118 other cases pass on the prior tree with byte-identical source/test
files:62 retained-tail,36 machine and20 lifecycle. They are not rerun on the
final tree; there is no single final171-pass or full-suite claim. Initial
FAIL artifacts remain intact.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_byte_tail.py tests/test_ot756_nor_packed_write.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/nor-byte-lanes-v2-focused-001.xml -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_packed_write.py --junitxml=artifacts/shared/ot756-port/nor-byte-lanes-v2-affected-002.xml -q
```

The53 affected checks include no-prefix/Q-padding reads, real consumed-byte
effects, original merge equivalence, typed live ownership/TOCTOU, aligned
native bypass and state/reset policy. A synthetic queue/pool fixture executes
the original unlock and complete odd10-byte writer through six original NOR
programs/POP; it deliberately leaves the request linked/outstanding. That is
controlled instruction coverage, not native receive/reply/queue retirement,
boot or settings persistence. Native029 supplies separate evidence below.

### Original-reset029 scoped bulk completion

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** unchanged final
fingerprintec42463c36d7a6017df190d922fcafc0c387018cde749d33e8f1bd8b44cec02c
captures a real0x224 frame and live queue/pool ownership. H030058E8 points to
head node0300265C; node.block is A03006078, Q03006080 and initial payload
B03006090. The allocated request has capacity28/class4, its node capacity10/
class0, original count0A/operation2 and odd target02E30DC7. Captured native
descriptor/class-owner/header/shared-next-header/bounds values agree with the
original immutable geometry. No fabricated heap, queue or source data is used
in this reset run; the Q+E/F padding is not read by these assists or snapshots.

One prefix and five payload candidates each complete their separate virtual
CPU effect. Original instructions perform one prefix merge, five payload
merges/one last-byte mask, six count/source updates and six program40/data
sequences. The original writer POP returns0 atB70346. Including the preceding
count1 program, seven NOR operations complete with no pending operation and a
delta file. This is boot metadata, not a settings change. Writer return alone
does not establish queue retirement/reply, native cold restart or M7 acceptance.

Whole029 remains **FAILexit1** at3C57A/ThumbSVC/CPSR33,
LR03B70347/SP0314DCD8. The new candidate still has count1/mode1,
source0314DD9C/odd operand0314DD9D and target02E30DBC, but its mask byte is
F1 and saved ancestor return atSP+64 is03B6DF55. The retained path permits
only7F/F7 under ancestorB6DEC3; its frame guard rejects this new marker caller
before the original LDRH or another assist executes. The journal remains seven
effects: one earlier tail, one prefix and five payloads. No new marker policy
is implied.

All1,752 detailed events fit below4,096 with zero observer errors. Archived
observer SHA-256 is
`48fe98b909c224babbb8255756c1ebab66cffd221c1631b95a14e44231c3bdf1`.
Work30,544returnedQ/30,553,000requested/10,400,485entries;
imports23,370calls/978,409bytes.41 first-entry-plus-next paths and49 resumes
plus next across32 contexts remain unchanged; IRQ/causes0, far alarm still
armed/finalticks977408 and logo unchanged. See
[native029](native-contexts.md#original-reset-observation-029). M3/Home/game/
settings/full regression/current packaging acceptance remains unpassed/deferred.

## V3: later even-target markers and request coherence

The repaired v3 checkpoint has99 affected checks PASS; its original-reset route is
**NOT_RUN**. Historical pre-repair v3 has35+135 selected passes and scoped
native030 completion, recorded separately below. V1/v2 retain their own
policies, fingerprints and limits; none is a completed phone boot.

**CONFIRMED — NATIVE RUN WITH HLE / STRICT STOP:**029 reaches the new marker
return03B6DF55 with maskF1 atS+C4, oldindex0/newindex1, tablebase00630DBC
and even physical target02E30DBC. This establishes the stopped caller tuple,
not another completed program. The full live queued-request lease must still
be checked at each future assist; an earlier bulk journal is not ownership.

**CONFIRMED — BINARY:** DF55 chooses the new index and1F/F1 mask from its
parity. The later normal DF81 path instead chooses the old index and0F/F0.
Normal and error paths share DF81, so a saved return or mask whitelist alone
does not distinguish them. The approved normal scope requires old!=new and
the old-index/base/target/mask tuple; the error path and odd flash-target54A
remain unsupported. DF81 is binary-supported and preapproved for controlled
instruction proof; it was not reached in029.

Policy`ot756-owned-nor-byte-lanes-and-markers-v3` adds two distinct typed
kinds, `count1-new-index-marker-discard` and
`count1-old-index-marker-discard`. Both marker effects apply only at3C57A with an even NOR halfword
target, count1 and the stack-local source. The odd operand remains the
discarded tail lane: proposed temporaryr0=0/ThumbPC+2 preserves CPSR and all
other registers, with the merge/commands/status/native return unchanged.
This is a **TENTATIVE virtual policy**, not recovered odd-LDRH behavior.
An even flash target does not require an even nibble index: actual029's
index1 producesF1 at the even target.

Implemented guards couple saved returnS+64 with old/new indices atS+5C/60,
new duplicatesS+50/58 and old byte offsetS+CC. Both indices are byte-sized and
below the retained nibble count; new>0 and old!=new. Header dimensions at
S+D8/DA, nibble-byte ceilingS+C8, tablebaseS+11C and request-offset copies
S+4C/120/10C must agree with the original request length. The entire metadata/
nibble/data table is bounded inside the writable software volume. Target is
BASE+tablebase+floor(selectedindex/2), even and coupled to the exact parity mask.
Native100A stack/code/NOR and live H/head/request/node allocated-slot proof
remain the same independent ownership checks as v2.

Sparse reads capture[S,S+C0) and[S+C8,S+224) plus actual byte[S+C4];
neither stack-local padding nor Q+E/F request padding is an input. The local
marker source is separate from the heap request. Prepare/apply revalidate the
typed packet, code and all live consumed fields before supplying temporary0;
no payload/NOR command/cache write is performed. Retired kinds retain typed
index/base/header/request/owner scalars and immutable pool geometry, without
reopening expired frames or queues. V2 states reject under the new policy.

Source/test read-only review is clear. Historical pre-repair source SHA-256 is
`ec6a7b0944135985d5b267b120474a41ce3e0244812e73cc9dd0d5e03b14d256`;
new marker-test SHA-256 is
`8ebcfc986ac6f186b05402954729116020b1c78c25b0a7f9fb9872b0a42a89e4`.
No host marker write, NOR completion,
reply, queue retirement, readiness or native settings success is authorized.

### Historical v3 selected validation

`nor-markers-v3-focused-001` passes **35 cases /0 FAIL /0 SKIP**,
23.82pytest seconds(25.16host), on unchanged fingerprint
`7fb08a8d087ef932d2f7708b76c60cb2162ae753a83d7998e8b617fb9d1fb115`.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_markers.py --junitxml=artifacts/shared/ot756-port/nor-markers-v3-focused-001.xml -q
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_byte_tail.py tests/test_ot756_nor_packed_write.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/nor-markers-v3-risk-002.xml -q
```

The checks cover sparse/no-padding reads, complete banked CPU preservation
exceptr0/PC, exact old/new/index/base/mask tuples, error-path rejection,
prepare/apply revalidation and active/retired state-policy lifetime. A controlled
original DF38→DF54→DF80 fragment with explicitly synthetic queue/pool owners
executes both normal marker callers, actual mask construction, program/poll and
returns; it leaves the request linked/outstanding. This supports the separate
DF81 normal contract without claiming it ran in029 or a full reset.

`nor-markers-v3-risk-002` passes the disjoint **135 cases /0 FAIL /0 SKIP**,
94.91pytest seconds(96.14host), on the same historical fingerprint:62 retained
tail,53 packed-write and20 lifecycle. Both reports cover170 distinct selected
cases across two runs, not a full repository regression or the repaired tree.
Those controlled fixtures do not themselves establish native retirement,
wakeup, settings or Home.

### Historical native030 and current coherence repair

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** native030 executes
the pre-repair7fb08a8d… tree. Its three tail effects are the originalF7,
new-indexF1/DF55 and normal old-index0F/DF81. Together with one prefix and five
payload effects, nine original NOR programs complete with no pending operation.
Four outer returns match the original paths, followed by native queue-free
entry, outstanding-count11→10 and return0; every recorded match is true.
Optional reply is not observed, and the decrement does not establish task wakeup.

Whole030 remains **FAILexit1** at3C54A/opcode8BC9, ThumbSVC/CPSR20000033,
LR03B70347/SP0314DCD8. This next request has count1, Q03005884/id2D,
initial payload03005894 and a stack-localF7 marker under ancestorB6DEC3.
Its original odd target02AA989D/current halfword02AA989C selects54A, beyond
the admitted even-target marker and even-count bulk contracts. It stops before
another effect. All1,773events<4,096/zeroerrors; work30,563returnedQ/
30,572,000requested/10,415,617entries, imports23,373calls/978,415bytes.
Observer SHA-256 is
`e23da7d995d19e60bd4900bfd5d668a8018579f20600800a3b35df6233a27693`.

That tree omitted four live request-to-frame equality checks. The repaired
guard now binds Q+4u32, Q+8u16, Q+Cu8 and Q+Du8 to saved native arguments
S+120/138/1E0/148. The synthetic Q+4=0x1234 fixture was incoherent and is
corrected; new negatives cover each consumed binding. Captured030 fields
already agree, but this read-only comparison does not execute the repaired code.

`nor-markers-v3-q-binding-003` passes **99 cases /0 FAIL /0 SKIP**,
48.01pytest seconds(48.75host), on unchanged current fingerprint
`95daf1944830e1fa070c8ab02f9131d93053426a50bfac031924993fc96327ba`:
58 packed-write and41 marker cases. That repaired v3 source SHA-256 is
`9ddcca756778abc6611c5ee4a16caef97ccf9179c07594a79b8c156b62252098`;
packed-test SHA-256 is
`068f52d0b10444fce89f954ad8af894d87c5d71e5f23204ddb1531ad9006bc93`
and marker-test SHA-256 is
`0045b00e81847d3b12a632dcd41bebc364170293e138e969662351a2662a354c`.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_packed_write.py tests/test_ot756_nor_markers.py --junitxml=artifacts/shared/ot756-port/nor-markers-v3-q-binding-003.xml -q
```

The170 earlier cases and native030 remain historical pre-repair evidence.
No current170-pass/full-suite or repaired native-reset pass is claimed. Native
cold restart, settings/Home, natural IRQ/wakeup and M7 acceptance remain unproved.

## V4: structured FT17 source ownership and byte lanes

Policy`ot756-owned-ft17-byte-lanes-v4` is implemented;203 focused and20 separate
lifecycle checks pass. Native031 establishes the scoped completion below;
the whole run remains **FAILexit1**.
Native030 remains historical evidence from the
pre-coherence-repair tree. In particular, its next odd-target initial marker
is a stopped candidate, not a completed v4 operation.

**CONFIRMED — BINARY:** the selected original writer uses the same three load
sites for different source/count/parity combinations. V4 records source family
separately from the supplied lane. The four supported saved returns atS+64 are
B6DEC3(initial marker), B6DEFD(queued payload), B6DF55(new marker) and the
normal old-index B6DF81 path. Other caller families remain strict. The exact
historical even-target B6DEC3/count1 proof retains priority and its narrower
ownership contract; failure of that proof does not fall back to a different one.

The full queued proof retains all four request-to-frame bindings, the original
100A task/frame/caller/code identity, live H/head/Q/node/pool allocation and
selected NOR-copy/idle-ARRAY ownership. Native table dimensions, old/new indices,
request offset, selected target and parity mask must agree. Positive request
counts are bounded to1..FFEF and by the native allocation and table field; no
arbitrary even-count requirement remains. For current remaining countR,
consumed=N-R, source=B0+consumed and the current NOR halfword target must match
the original native progress and target parity. Marker calls separately own one
stack-local byte, while their backing queued request remains live.

The compatibility effects are **TENTATIVE virtual policies**, not recovered
ARM7 odd-LDRH results:

| Original load | Supplied temporary | Consuming native instructions |
|---|---|---|
| 3C54A, speculative prefix | r1=0; no operand read | ORFF discards that lane before the prefix program. |
| 3C57A, R=1 | r0=0; no upper-byte read | ORFF00 discards that lane before the last-byte program. |
| 3C57A, R>1 | r0=actual byte[B+1] | The original shifts retain this upper payload byte. |
| 3C580 | r1=actual byte[B] | The original shifts retain this lower payload byte. |

Only odd effective addresses are assisted; aligned instances execute the
original load. Each effect changes its one temporary and advances ThumbPC by2,
preserving CPSR and all other registers/banks. Original merges, flags, NOR
commands/status/completion and returns still execute. For the four admitted
source families, no source padding, Q+E/F or unused marker-local padding is read
by the assist; the full frame is captured sparsely around that local slot.
This does not promise a precise padding classification for rejected unknown
callers: the E031 rejection captures raw ancestor bytes before classifying them.
Prepare/apply revalidate the complete
typed packet before the CPU effect. No flash, queue, native result, scheduler
or readiness write is synthesized.

Retired records distinguish lane kind from source family and retain typed
count/progress/target/metadata/immutable-slot scalars. Restoring a retired record
does not reopen its expired frame, queue or allocation. The policy change
rejects prior state identities before replacement construction. Native writer
return, request retirement, independent cold restart, settings and Home remain
separate acceptance boundaries. The scoped native evidence below does not
establish a completed boot, settings or native cold restart.

### V4 focused validation

`ft17-lanes-v4-focused-001` passes **203 cases /0 FAIL /0 SKIP**,
98.45pytest seconds(99.18host), on unchanged executable/test fingerprint
`571c74f68fd614cb892e3e042de760441efd5acfeca3a3be8b840dd4ec9dee22`:
62 retained tail,58 packed-write,41 marker and42 new structured-lane checks.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_byte_tail.py tests/test_ot756_nor_packed_write.py tests/test_ot756_nor_markers.py tests/test_ot756_ft17_lanes.py --junitxml=artifacts/shared/ot756-port/ft17-lanes-v4-focused-001.xml -q
```

Controlled original caller/writer fragments cover counts1/2/3/10 under both
target parities and all three marker callers. They compare native AND-programmed
bytes and neighbors, completed operation counts, original returns and the
still-linked request. Separate cases exercise consumed upper-byte dependence,
dead-lane equivalence, bounded no-padding reads, malformed ownership/progress,
prepare/apply changes and expired-record restoration. These are controlled
native-routine fixtures with synthetic request/pool ownership, not reset runs.
`ft17-lanes-v4-lifecycle-002` separately passes **20 cases /0 FAIL /0 SKIP**,
34.51pytest seconds(35.19host), on the same unchanged fingerprint. Its node IDs
are disjoint from the four-file batch:223 selected cases pass across two runs.
No full regression or new packaged-executable validation is claimed.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/ft17-lanes-v4-lifecycle-002.xml -q
```

### Native031: three requests retire before an excluded relocation caller

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** a fresh writable
original-reset run executes the same571c74f6… tree. Its19 effects comprise
six discarded count1 upper lanes, six discarded prefixes and seven consumed
lower bytes. All four full-Q source families and the retained legacy proof
occur, with both original target parities across the aggregate. Initial-marker
full-Q admission occurs only at the odd target; its even-target case uses the
retained legacy proof. No `consumed-upper-byte` effect
(57A withR>1) occurs; that lane remains controlled-fixture coverage only.

The three payload requests have counts0A/01/04 at Q03006080/03005884/030058A8.
Their payload bytes and the separate one-byte initial/new/old markers must not
be combined into a claimed19-byte payload. Original instructions complete19
NOR halfword programs, no operation remains pending and a delta is written.
Twelve outer returns and three native queue-free/count/return sequences match;
outstanding count falls11→10→9→8 and each free returns0. All21 request-boundary
matches are true. Optional reply and a waiting recipient's wakeup are not
observed. Three retired requests do not mean the queue is empty or settings
have committed.

Whole031 is **FAILexit1** before another odd load at3C57A/opcode8800,
ThumbSVC/CPSR33/LR03B70347/SP0314DCD8. Saved source-family returnS+64 is
03B6E031, outside the four-family contract. The current local source0314DDBA
contains7F, r0 points to its odd next byte0314DDBB, remaining count is1 and
the NOR halfword target is02E202B6. Its backing request Q030058CC has count8.
This is an excluded relocation-family candidate, not evidence of corrupt
metadata or an authorized fallback. Its raw ancestor snapshot includes
uninterpreted bytes; the admitted-family no-padding guarantee does not extend
to that rejected context.

All1,856 detailed events fit below4,096 with zero observer errors and no lane
candidate cap reached. Work30,640returnedQ/30,649,000requested/
10,478,963pre-instruction entries; memory imports23,381calls/978,437bytes.
Counts remain43 initializedTCBs/68 runnable publications/84 ready-queue
entries/42 creator returns/40 selectors/90 switches, with41 first entries plus
next and49 noninitial resumes plus next across32 contexts. IRQ entries/causes0;
far alarm generation1 remains armed at finalcounter980480. Transformed-overlay
RAM entry remains unobserved and the startup logo is unchanged. Archived observer
SHA-256 is`86e15fbc666e84d1700f576bfc44f991dea28a4d06a13a4a7e9dd206ebf91e9c`.
See [native031](native-contexts.md#original-reset-observation-031). M3 natural
IRQ/wakeup, Home, settings, native NOR-only cold restart and M7 remain unproved.

## V5: finite direct relocation-writer source contracts

Policy`ot756-owned-ft17-byte-lanes-relocation-v5` is implemented;50 focused
and223 retained risk checks pass. Original-reset032 completes the scoped
continuations below; the whole run remains **FAILexit1**. The passed v4 checks/native031
remain under their own fingerprint. Native031 establishes the stopped E031
source byte/count/target/frame, but did not capture that request's live pool
ownership and did not execute this new guard.

**CONFIRMED — BINARY:** ten direct Thumb BLs in original DDCC call B70284
with an initialized source object. The guard decodes each actual BL and checks
the full original caller/wrapper/selected-copy identity; delegated scratch or
mode2 writers are outside this table. This is an owned source-object contract,
not a host implementation of filesystem allocation, relocation or success.

| Saved return | Original source relative to selected-writer SP(S) | Call count/value |
|---|---|---|
| B6E031 | S+E2 | 1 byte,7F |
| B6E073 | S+DC | 8 bytes of the natively initialized header |
| B6E08F | S+E2 | 1 byte,FE |
| B6E0F1 | S+C4 | 1 byte,7F |
| B6E12D | Live queued payload | Original queued countN |
| B6E17B | S+C4 | 1 byte,1F |
| B6E193 | S+E2 | 1 byte,3F |
| B6E1D7 | S+E2 | 1 byte,03 |
| B6E219 | S+E2 | 1 byte,1F |
| B6E277 | S+E2 | 1 byte,03 |

The source descriptor owns the call's initial buffer/count separately from the
backing queued buffer/count. Both share the unchanged live H/head/Q/allocation/
node proof, four consumed Q-argument bindings, exact100A task/stack/native frame,
selected FT17 code/cache/geometry and idle ARRAY/no-foreign-transaction guards.
Original call target and bounded writable-volume extent remain guest arguments;
no filesystem index/allocation formula or native return is replaced. Only these
ten saved returns select the new guard. A failed v4 or legacy guard cannot
fall through to it.

Only initialized ownership words are captured, while current source bytes are
read separately. In particular, E031's one byte atS+E2 must not read its unused
neighborE3. After original header construction, E073 owns all eight bytes
[S+DC,S+E4), includingE3. Marker slots atC4 likewise exclude their padding;
Q+E/F and payload bytes beyond the call extent are not inputs. These are
admitted-context guarantees; unknown rejected contexts are not assigned a
source layout by analogy.

The four v4 lane effects are retained as **TENTATIVE virtual compatibility**:
zero only for a lane discarded by the following instructions, actual single
payload byte for a consumed lane, and original execution for aligned loads.
Progress uses this call's original count, remaining count, source and target
parity; it does not substitute the backing queued length for a one-byte marker
or an eight-byte header. Prepare/apply revalidate the typed packet before
changing only the named temporary and ThumbPC+2. Native merges, flags, NOR
commands/status/completion, returns, queue retirement and scheduling remain
instructions.

Retired records add the exact direct caller, source-family name and original
call buffer/count to typed owner/progress scalars. They do not reopen an expired
stack, queue or pool lease. V4 state identities reject before constructing a
replacement session. The source contracts alone establish no native completion,
settings, cold restart, IRQ/wakeup, Home or M3 acceptance claim; actual scoped
native032 observations are recorded separately below.

### V5 focused validation

`ft17-relocation-v5-focused-001` passes **50 cases /0 FAIL /0 SKIP**,
24.81pytest seconds(25.52host), on unchanged fingerprint
`74e315d758987d50a601de8ece0b34a04b8aa51f81a75ec41a8bf48c070e864e`.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_relocation.py --junitxml=artifacts/shared/ot756-port/ft17-relocation-v5-focused-001.xml -q
```

The checks distinguish queued count from header8/call1, sparse initialized
source objects, actual consumed bytes, failed-old-family rejection and typed
retired state. Controlled original fragments poison marker source bytes before
native construction, compare an independently derived header and verify original
program/poll/return with the queue still linked. Synthetic allocator outputs,
task and request ownership are explicit prerequisites; the fixtures do not
execute filesystem allocation or claim a phone boot.

`ft17-relocation-v5-risk-002` separately passes **223 cases /0 FAIL /0 SKIP**,
133.56pytest seconds(134.31host), on the same unchanged fingerprint: the four
retained NOR files contribute203 cases and startup lifecycle contributes20.
Its node IDs are disjoint from the new50:273 selected cases pass across two
batches. No full regression/current packaging claim
follows.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_byte_tail.py tests/test_ot756_nor_packed_write.py tests/test_ot756_nor_markers.py tests/test_ot756_ft17_lanes.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/ft17-relocation-v5-risk-002.xml -q
```

### Native032: relocation source objects and nine request retirements

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** fresh writable
original-reset032 uses unchanged74e315d7… and the same explicit startup/clock
profile. Nine of the ten new caller families occur; E277 remains unobserved.
E031's call1/7F source, E073's initialized header8 and E08F's call1/FE are
distinct from their backing queued count8. The later E0F1/E12D/E17B/E193/
E1D7/E219 paths also execute. The source controller, queue/node/allocation and
copied-code guards validate in the live run; this is no longer an ownership
inference from031's terminal frame alone.

The58 effects comprise20 discarded count1 upper lanes,20 discarded prefixes,
14 consumed lower bytes and four actual consumed upper bytes. All four lane
kinds now have native-run evidence; those four upper effects belong to the
header8 caller. The tail observer counts24 effects including those four;
24 is not the number of discarded-tail effects. The bounded endpoint journal
retains the final32 records, while all58 effects have separate detailed events.
Original instructions complete62 NOR operations, including aligned load paths
that need no assist. No operation remains pending and a delta is written.

Nine native queue-free/count/return sequences match, with outstanding count
11→10→9→8→7→6→5→4→3→2 and each free returning0.35 outer returns are
observed: the relocation request has three, the other eight requests four each.
All62 request-boundary matches are true. The new passive software-unlock
observer records nine final-release calls, implementation entries, lock-byte
clears and returns(36 events, all predecessors match). It observes no waiter
removal, ready admission or event8 route. A lock clear/return alone does not
establish a task wake; optional reply, settings and native cold restart remain
unproved.

Whole032 is **FAILexit1** at3C57A/8800, ThumbSVC/CPSR33,
LR03B70347/SP0314DD38. The exact failure is the current100A task/profile/full
frame ownership guard. Current source0314DDC6 contains7F, r0=0314DDC7,
remaining1 and NOR target02E202BE; the passive frame records saved return
03B6ED0B, outside the ten direct callers. The full0x224-byte(548-byte) extent
from this different SP would end0x0314DF5C, past the task's0x0314DF20 bound. No effect is
supplied to this candidate, and it does not authorize truncating/reusing a
different caller's frame. Its raw diagnostic bytes are not an initialized
source-object or padding proof.

All2,199 detailed events fit below4,096 with zero observer errors or reached
lane caps. Work30,849returnedQ/30,858,000requested/10,632,499entries;
memory imports23,409calls/978,487bytes. Counts remain43 initializedTCBs/
68 runnable publications/84 ready entries/42 creator returns/40 selectors/
90 switches,41 first entries plus next and49 resumes plus next across32
contexts. IRQ entries/causes0; far alarm generation1 is still armed at
finalcounter987168. The startup logo is unchanged; transformed-overlay RAM
entry is unobserved. Archived observer SHA-256 is
`18fde4001e486d66d4988800d821a2e5e475b60ae71b82129010a188577f6ed9`.
See [native032](native-contexts.md#original-reset-observation-032). M3 natural
IRQ/wakeup, Home, native settings/NOR-only cold restart and M7 remain unproved.

## V6: separate EC40 record8 frame and source contracts

Policy`ot756-owned-ft17-byte-lanes-ec40-v6` is implemented. Its58 new focused
and273 retained risk checks pass. Native033 has the scoped evidence below;
the whole run remains **FAILexit1**.
V5/native032 keeps its separate tested identity and whole failure.
That run establishes the stopped source0314DDC6/7F/call1 and the EC40
argument chain, but did not capture its live Q/node/pool allocation metadata.
No native v6 admission or completed operation is claimed from that snapshot.

**CONFIRMED — BINARY:** EC40 is a separate original record8 parent, not the
DDCC0x224-byte layout. It owns[S,S+0x1C8),456 bytes, which fits actual032's
SP0x0314DD38 within the100A stack. The guard selects only these nine direct
BLs to B70284, checks original code/pools[03B6EC40,03B6EF08), and retains
the unchanged selected FT17 code/cache/task/NOR/volume conditions:

| Saved return | Call source relative to selected-writer SP(S) | Call count/value |
|---|---|---|
| B6ED0B | S+8E | 1 byte,7F |
| B6ED49 | S+88 | 8-byte initialized header |
| B6ED65 | S+8E | 1 byte,FE |
| B6EDD5 | Live queued payload | Queued countN |
| B6EE21 | S+8E | 1 byte,3F |
| B6EE5D | S+7C | 4-byte zero word,operation8 only |
| B6EE83 | S+8E | 1 byte,03 |
| B6EE9B | S+8E | 1 byte,1F |
| B6EEF3 | S+8E | 1 byte,03 |

The sparse owner snapshot excludes local source objects[7C,80) and[88,90);
only the currently consumed bytes are read separately. Initial ED0B must not
sample unused8F, while the initialized header later owns all eight bytes.
Remaining/count/source/target parity follow the same native writer progress
as v5, using the call's source/count separately from the queued request.
EE5D additionally checks operation8 and each consumed lower/upper byte is0;
its retired consumed-upper result must remain0. Discarded lanes still receive
virtual0 and aligned original loads still execute without assistance.

Thirteen recovered native argument comparisons bind the new frame's payload,
count, offset, identifier, flags, operation/mode and record8 fields across its
caller chain. Q+4/+8/+C/+D are checked against this layout's native arguments
through an exact typed tuple; the shared helper's old default offsets remain
unchanged. The saved parent r7 is positive units at ED0B, and S+A0 at later
calls. Full live H/head/Q/request/node allocation, allocated bits, immutable
slot geometry, bounds and code ownership are still required. Known EC40
callers select this guard before the larger DDCC parser; no failed old guard
falls through or shrinks its own required extent.

These are **TENTATIVE virtual byte-lane policies**, not recovered odd-LDRH
hardware semantics or a filesystem rewrite. Only one temporary and ThumbPC+2
change after typed prepare/apply revalidation. Original source construction,
merges, flags, commands/status/completion, returns, queues and scheduling remain
instructions. Typed retired records use the family's0x1C8-byte extent and
source/count scalars without reopening expired RAM. V5 state identities reject
before replacement construction. Broader handset acceptance remains unproved.

### V6 focused validation

`ft17-ec40-v6-focused-001` passes **58 cases /0 FAIL /0 SKIP**,
27.43pytest seconds(28.15host), on unchanged fingerprint
`ba1006d1f6deba33313f6a52508ce81a42a701c93aaaeec6ab8d6ff1b97f850a`.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_ec40.py --junitxml=artifacts/shared/ot756-port/ft17-ec40-v6-focused-001.xml -q
```

The checks cover the disjoint frame/source table, all four byte-lane effects,
zero-word consumed lanes, live Q arguments, nonmutation on guard failures,
prepare/apply changes and expired-record/state-policy boundaries. Controlled
original fragments use synthetic native-shaped task/request/pool prerequisites;
they do not prove original reset or filesystem allocation.

`ft17-ec40-v6-risk-002` separately passes **273 cases /0 FAIL /0 SKIP**,
160.50pytest seconds(161.31host), on the same unchanged fingerprint. These
retained node IDs are disjoint from the new58:331 selected cases pass across
two batches. No full regression/current packaging claim
follows.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_nor_byte_tail.py tests/test_ot756_nor_packed_write.py tests/test_ot756_nor_markers.py tests/test_ot756_ft17_lanes.py tests/test_ot756_nor_relocation.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/ft17-ec40-v6-risk-002.xml -q
```

### Native033: EC40 completion, empty request queue and remaining barriers

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** fresh writable
original-reset033 uses unchangedba1006d1… . Seven of nine EC40 caller families
occur: ED0B/ED49/ED65/EDD5/EE21/EE83/EE9B. EE5D(operation8 zero-word)
and EEF3 remain controlled-fixture-only. The live EC40 code,0x1C8-byte frame,
native arguments and Q/node/pool guards accept without shrinking the old DDCC
extent. The two EC40 queued payloads each have count0x34; marker calls remain
count1 and header calls8.

There are128 CPU effects:30 discarded tails,20 discarded prefixes,14 consumed
lower bytes and64 consumed upper bytes. Original instructions complete144 NOR
operations; aligned paths need no assist, so these counts differ. All11 requests
reach native free/count/return, outstanding11→...→0, with41 outer returns and
all74 request-boundary matches true. No NOR operation remains pending and a
delta is written. The11 software-unlock call/entry/lock-clear/return sequences
have matching predecessors, but no waiter removal/admission or event8 route
is observed. Queue exhaustion is not a native settings or cold-restart proof.

Capture limits are explicit. Detailed pre/post CPU pairs cover the first98
effects(64 upper/tail-site,20 prefix,14 lower-site). The tail candidate cap64
then omits30 later tail-site candidates; the endpoint journal retains the final32
records. The separate bounded `trace.jsonl` retains all128 scalar policy events,
not full CPU-transition captures for those30 omissions. All2,514 retained
observer events fit below4,096 with zero observer errors.

Both captured old wait frames match their static return chains and actual
predecessors: GUI context1BBC waits at event614/list618;1007 context1F7C
waits on033C9B5C. The startup observer's three events are those two frames and
one filesystem-unlock snapshot. Terminal group0 counters are11/12, group1
12/13; direct event614/624 flags remain0. Global-release, keypad-installer and
GUI-barrier return boundaries are unobserved. Thus first-task execution and an
empty filesystem queue do not establish release of the startup barriers.

Every one of the43 observer-recorded created contexts now has an original
first-entry-plus-next witness. Counts are43 initialized/69 runnable publications/
84 ready entries/42 creator returns/42 selectors/94 switches, with51 noninitial
resumes plus next across33 contexts. Natural IRQ entries/causes remain0, far
alarm generation1 remains armed/finalcounter993632, transformed-overlay RAM
entry is unobserved and the startup logo is unchanged.

Whole033 is **FAILexit1** at original LDRH r2,[r1,#8], opcode0A89,
PC03B726C6/LR03B726B9/SP0314F558/CPSR40000033. r1=06004000;
the halfword read06004008 is outside the implemented write-only interrupt-setup
contract. No status/readback value is supplied. Work31,051returnedQ/
31,059,000requested/10,770,012entries; imports23,411calls/978,497bytes.
Archived observer SHA-256 is
`a9f53473d3411e2f8166d8ee06f96c5cd3373afd1f4dcbc5e52ba960aebed7e6`.
See [native033](native-contexts.md#original-reset-observation-033). M3 natural
IRQ/wakeup, Home, settings/native NOR-only cold restart and M7 remain unproved.

## Record-C native parent and first consumed byte

**CONFIRMED — binary and controlled original routines:** parent B6E288 has
21 writer calls: 17 consume initialized stack locals and four consume bounded
queued-request slices. Its separate 278h frame proof reads consumed fields;
local history has seven provenance scalars, while request history also retains
the actual allocation, queue and slice. Retired validation reopens no expired
frame or allocation. Existing v6 policy, fields and prior families are retained.

Original odd LDRH at 3C540 can supply the first consumed byte only for this
parent, with original odd source/target, zero progress, code/caller/frame and
live byte proofs. Native LSL24/LSR16, merge, program, poll and return execute.
This remains **virtual compatibility policy** for ARM7 UNPREDICTABLE behavior.
Unowned callers return to the shared strict CPU path; no new odd-load semantics
are enabled globally. No filesystem result or host NOR write is supplied.

`nor-serial-corrected-fragments-006` passes **68/0 FAIL/0 ERROR/0 SKIP**:
36 record-C, nine first-byte, 17 descriptor and six retained serial checks.
Console/host time is 58.89/59.8584192 seconds. Separately,
`nor-record-c-retained-007` passes **26/0/0/0**, 23.00/23.8333002 seconds,
covering prior byte lanes, DDCC/EC40, property and archive ownership. Both
unchanged trees have fingerprint
`27d71a59f1af22fa977fcb654ada62854c2b7c1ee20526862ac423db9c77ce72`.
Their exact selected commands and hashes are in the corresponding ignored
`artifacts/shared/ot756-port/*.json` reports. These are focused checks.

Historical fragment001 ran zero tests;002 has 19 PASS/one constructor-fixture
FAIL (MOV then STRB require two instructions);003 has 24 PASS/one genuine
unhandled 3C540 boundary.004 passes45 on the earlier source. Retained005 has
four PASS/one FAIL because the new dispatcher intercepted a legacy caller;
the correction preserves that unchanged old test and strict CPU behavior.

**CONFIRMED — restored native continuation with HLE:**035 passes four actual
record-C families, then stops at the second serial descriptor.037/038/039
advance completed NOR operations189 -> 1012 -> 3376 -> 4526, pending none.
These are program operations, not request counts or settings durability.
039 ends FAIL at a distinct A800 channel; see [saved progress](saved-boot-progress.md#record-c-and-descriptor-continuation).
No-SIM/Home and M4 completion remain unproved; full regression is deferred.

## Bootstrap scanner: two direct marker callers

**CONFIRMED — original binary and read-only native capture054-R2:** the
retained-NOR reset lineage reaches copied `3C57A` from the bootstrap context,
before ordinary task dispatch. Current TCB is `1A3C`, r10 is `26CC`, SP is
`2894`, source `2912` contains byte `03`, and target is `02AA03BE`.
Original bootstrap initialization and the fixed copied size word prove stack
`[26CC,2ACC)`, despite the TCB storing base0/size400. The reused bottom word
is not an immutable entry marker. The capture reports no observer errors and
unchanged CPU, work and sampled RAM. Its SHA-256 is
`b30a4bae9de7dbdddc47c6949ee41124b3ed5da3ce6c452e3abc933e737d9c60`.

On the supported image identified above, scanner `[03B7F17C,03B7F370)` has
two direct calls to `B70284`: `B7F2AA` and `B7F31A`, with saved returns
`B7F2AF` and `B7F31F`. Both original constructors store `03` at parent
local P+16, pass its pointer from P+18 and count1. At the selected writer,
P=S+68, so the consumed source is S+7E; its unused high byte is not read.
The guard binds the exact bootstrap owner, sparse A8-byte frame, original
caller/code identities and immediate parent return `B70EBD` or `B70F05`.
Existing native100A and queued-request owners remain unchanged.

The native target is NOR base + sector base + 8×record index +6. The current
eight-byte mapping entry comes from `(*3161590)+8×logical index`;
`B6B0FC` → copied `15904` checks XOR(first seven bytes) against byte7 before
byte6 selects the physical sector. Admission preserves that checksum and
binds sector base to byte6×20000h. Geometry word `0036h` means **54 decimal**
physical sectors; the scanner's logical index is **less than53 decimal**.
The captured case maps logical41 to physical21, record119. Ordinary RAM,
within-sector record and existing writable-volume bounds remain required.

**VIRTUAL COMPATIBILITY POLICY:** only this count1 discarded lane receives
r0=0 and PC+2 at `3C57A`. Original merge, NOR commands, polls and return still
execute; no storage, RAM, clock, IRQ or filesystem result is supplied.
Prepare/apply reprove the current mapping entry before CPU effects. Retired
history adds five typed provenance scalars to the existing core record and
never reopens the stack or table. No class fields or policy identity change;
prior v6 states remain accepted. The conditional `B7F400` child has different
source provenance and remains unsupported by this family.

The ignored `bootstrap-nor-writer-2026-10-21` investigation records the binary
contract and capture identity. The shared header/NOR selection005 passes127
checks (19 new bootstrap,62 retained byte-lane,9 record-C first-byte and37
header checks),76.76 console/77.6882854 host seconds, unchanged fingerprint
`e290a2216d3b6592fb7a0c2017ddf7a60d3f1e0160ee7417d4b7962dc68eb9e4`.
This one shared selection is also recorded in [startup task configuration](startup-task-config.md).

**CONFIRMED — native retained-NOR continuation058:** original bootstrap uses
the first family once and completes its NOR operation, pendingNone. It then
stops at a different child writer: PC3C57A/LRB70347/SP28AC,21872Q/
4737910 instruction entries. Whole result is **FAIL1**,4.8159118 host seconds,
with no finalization errors. Latest ordinary058p3 remains safe before that
child. Passive059 identifies B7F459/B70ED5 and sourceS74, preserving the
original guard and CPU/work/sampled RAM; its report SHA256 is
`6ff5dcd1182b7922c57bca9fd351d3bae6bee94930505e1c22f92b873fdf58a1`.
The child needs its own source-mask and transaction proof. No new boot,
native settings durability or full-regression pass is claimed.

## Bootstrap direct child: masked and final markers

**CONFIRMED — original binary and read-only059 capture:** this is the direct
`B70ED0` call to child `[03B7F400,03B7F4D4)`, saved return `B70ED5`, rather
than a nested scanner call. Actual SP is `28AC`. The first writer call at
`B7F454` returns `B7F459`; source S+74 (`2920`) contains `72` after native
AND with `F3`. Parent record metadata still contains original byte `7E` and
u16 record count2. This count feeds native bookkeeping; each writer call itself
has **count1**. The later call at `B7F4BC`, return `B7F4C1`, uses literal
`03` at S+70. It had not executed under the extension at capture059;
native063 below provides the later continuation evidence.

A ZIP-only058p3 check verifies the stored record at `02AA03B0` as
`7a020200e90e7e0c`, including count2 and marker7E, with logical index41 in
the sector footer. The sector21 member is131072 bytes with SHA-256
`807314f9fda518529b981842d757c6ef3fba7f9ba4ac99a058deaed402cba1b5`.
This agrees with the captured parent inputs and target `02AA03B6`.
The ignored investigation retains `child-storage-zip-proof.json` separately
from the059 runtime observer; no emulator load or guest mutation produced
that storage comparison.

The child has its own90h writer/child frame. Sparse consumed parent metadata
extends the owned read extent to118h within the same proved bootstrap stack.
Admission binds the exact direct parent, original code, checked logical-to-
physical mapping, record base and source offsets. The first mask must equal
original byte AND F3; that original byte must still match the current ARRAY
byte before the native write.
The final03 call requires its matching first receipt, one additional completed
native NOR operation, the current stored masked byte (`72` here) and the
original table-counter advance: +2, plus8×record count when the old marker's
low bit is clear, with u16 wrapping. Native `B6B14C` recomputes the entry
checksum before that call.
For the captured inputs the increment is18 decimal; the final native program
computes `72 AND03 =02`, rather than replacing the byte with03.

**VIRTUAL COMPATIBILITY POLICY:** both calls receive only the discarded r0=0
lane and PC+2 at `3C57A`. Native merge/program/poll/error/return and metadata
updates remain instructions. Prepare/apply reprove live ownership; retired
records add eight typed scalar provenance fields without reopening old RAM
or NOR. Class fields, policy identity and prior families remain unchanged.
Nested origins `B7F299`/`B7F309` remain unsupported by this child family.

### Focused006 and native063: scoped child completion

`external-link-mode-and-bootstrap-20261021-006` passes all **100 NOR cases**:
19 bootstrap marker,19 direct-child and62 retained byte-lane checks. The whole
157-case selection is **152 PASS /5 FAIL /0 ERROR /0 SKIP**, not a passed
batch. All five failures are external-link archive fixtures rejected by their
free-counter clock state; no NOR case fails. The unchanged test fingerprint is
`42def042d8a30c30a8c9022d2c6d61d955262dc64e94636e9c5c690415c98c5b`.
The exact command and file hashes are retained in the matching ignored JSON,
log and JUnit reports. These are focused checks; the earlier127-pass selection
and historical058 failure retain their own identities and scopes.

**CONFIRMED — restored native continuation063 with HLE:** ordinary loading of
058p3 preserves the saved CPU, work and committed NOR. Original execution
passes both child callers and completes two further NOR programs. The total
is **three completed programs**, including the first marker inherited from058,
with no pending operation. The endpoint journal records mask72 then final03,
the same original record count2 and table counter16064→16082 (decimal +18).
A ZIP-only check of final063p8 confirms record118 now contains
`7a020200e90e020c`, including the resulting marker02.

Whole063 returns **BUDGET_EXHAUSTED /exit2**, after4000 additional ordinary
opportunities, at25492Q/6017426 instruction entries. There are no finalization
errors. Its unchanged fingerprint is
`6f5e828fa329a03abc666a6acf1df60fe686aa892146e60f7af29934c2edd0c8`.
The run-manifest SHA-256 is
`b241d65348ca2d213e06fc6638bb60f7d00f53c24eacef0ec90b12cdc1709fd0`;
summary SHA-256 is
`1d4cd90a03ba11e60b1e707bc9eabacf37c4a197dadc1bb77e07e3d8e36b6d75`.
This validates the scoped retained-state repair, not completed boot, No-SIM,
native settings, independent fresh-process settings persistence or M7.
Full regression remains deferred.
