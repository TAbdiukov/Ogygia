# NOR one-byte tail: scoped compatibility boundary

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
