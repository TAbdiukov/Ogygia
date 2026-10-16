# NOR byte-tail compatibility boundaries

The validated v1 checkpoint below covers only3C57A/count1. The implemented v2
extension at the end has separate validation; it does not expand the scope
of the196 selected checks or original-reset028. Sections through028 retain
their v1 policy/hashes. Current v2/native029 completes the bulk writer, then
fails at a different count1 caller/payload rejected by the retained guard.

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
