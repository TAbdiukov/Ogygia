# Task1002 NOR-property entry input

Status: bounded controlled validation is complete as composed selected evidence:
six corrected affected checks PASS plus41 prior byte-identical remaining checks.
The original47-case batch remains46PASS/1FAIL. Native003 establishes the
original hardware-reader entry and then FAILS on its first upper-ROM query
store. Original-reset004 now observes the bounded HLE return and native
prefix/copy/return to the third material consumer, then FAILS in a separate
source1 sampling path. No hash match, startup completion, No-SIM or Home is claimed.

Confidence: **CONFIRMED — BINARY / NATIVE_RUN / PASSIVE_OBSERVER** for the
caller and consumed extent; **TENTATIVE — MODEL_POLICY** for external input
bytes, the entry HLE ABI and physical hardware meaning. Controlled fragments
use synthetic outer task/material prerequisites and remain separate from boot.

## Bounded hardware service and virtual input

Original task1002 obtains its third material input through
CD6FE4→CD7ED4→CDA4C8→D47E18→B4D664. The original reader queries the upper NOR
bank, samples eight halfwords and serializes16 bytes into its caller's scratch.
Its exact D47E18 caller copies only the first8 bytes, after a native08 prefix,
to a nine-byte material buffer. The remaining8 scratch bytes are discarded.
The physical manufacturer/device branch, query data and unused tail remain
UNKNOWN. The lower-bank NOR model does not authorize these upper-ROM writes;
see [protected NOR execution](flash-execute.md).

[NorPropertyService](../../../src/ot756/nor_property.py), policy
`ot756-task1002-owned-nor-property-entry-input-v1`, intercepts only the original
B4D664 entry for LR D47E23. Profile field `virtual_nor_property` defaults to
`null`/disabled. An enabled external `--config` value must be an exact string
of16 hexadecimal characters, representing eight wire bytes. Whitespace,
coercion and other types are rejected. Configured values and runtime inputs
stay outside commits; no physical identity is recovered or published here.

The bounded HLE writes only[P,P+8), where P is incoming SP/R0. It returns R0=16
at original D47E22 and preserves all other CPU registers, flags and banked state
as named virtual ABI policy. It does not execute the original query body or
manufacture the unused query tail. The original caller overwrites the volatile
arguments and resets NZCV with D47E28's ADDS before its copy; original prefix,
copy and wrapper return1 still execute. No upper-ROM query/array alias is added.

The original service balances a counted gate acquire/release. The atomic HLE
preserves its entry depth0 without issuing those hardware transactions. It
performs no clock advance, pin/configuration operation, IRQ, callback, task or
queue work. The ordinary machine opportunity accounting remains unchanged;
this is not physical cycle calibration. Allocation, factory correction, possible
native dirty/writeback decisions, [material hashing](task1002-hash-tail.md),
expected data and comparisons remain original instructions.

## Ownership and completion

Admission requires the exact supported image and current original service,
caller, bridge, copied code and profile bytes. The owned RomLibrary rechecks
actual immutable image/backing identity; changed owners/backings do not inherit
its cache. The exact NorFlash/library/FlashExecute relationship, immutable
baseline, idle ARRAY mode, typed protection state and clean repair queues must
agree. A foreign device transaction, pending host operation or active IRQ
handler is rejected.

The original Thumb/SVC entry has width2, PC03B4D664/LR03D47E23, r0=SP,
r4=SP+40h, r6=0 and gate0. An initialized dynamic currentTCB pool slot must own
native1002's stack[0314E948,0314F5C8), entry03CD66DB and r10. Full[P,P+60h) is
bounded allocated ordinary stack; only initialized sparse ancestor words are
read. P+18 is the original saved zero argument from CD7ED6/CDA4C8, and current
r6 is its native copy at CDA4D0. P+20 is independently initialized by CDA4CE.
Opaque saved arguments, previous output scratch[P,P+10h), padding and future
material[SP+40h,SP+49h) are not guard inputs.

Prepare captures the CPU, sparse live ownership, exact external input and NOR
protection scalars. Finish repeats every proof and requires recursively exact
typed packet equality before any write. Normal elapsed opportunity time is not
misclassified as a NOR ownership change. An in-flight prepare/finish interval
is unsavable. Archives before entry preparation or after its return are valid;
restoration returns a replacement machine and retains the native CPU boundary.

Completed history is bounded to32 typed scalar records. Validation never
reopens expired task, frame, scratch or code memory. The component's policy and
profile input form state compatibility; old policy or different input rejects
before replacement construction. Reset creates a fresh component through the
ordinary machine construction path. Other callers and disabled input keep the
ordinary native/strict bus path, without an exception fallback.

## Controlled validation and retained failure

[The focused tests](../../../tests/test_ot756_nor_property.py) cover exact
eight-byte effects and untouched neighbors, full CPU/banked-state preservation,
sparse nonreads, live code/task/stack/NOR/foreign-lease guards, prepare/finish
TOCTOU and typed packets, pending archive rejection, replacement restoration,
old policy/input rejection and retired-history independence.

The native controlled fragment begins at original CD7ED4, with poisoned caller
space. Three original PUSHs construct the frames; MOV r1,0, its saved argument,
STR-zero local and MOV r6,r1 execute natively. The entry HLE is followed by
original prefix08, positive-count copy through the existing
[memory import](rom-library.md), flag convergence and POP. It stops at CDA4D8
before allocation/correction. This proves the bounded wrapper contract, not
successful factory correction, digest comparison or boot.

`m4-nor-property-v1-focused-001` preserves47 tests:46PASS/1FAIL/0errors/0skip,
36.0976891 host seconds, unchanged fingerprint
`20ecff48046f4acd8d6da7ee2532f3cf08bdbaf80a86526989d7d86ed7f20f4f`.
The single fixture tried to stop at the HLE entry after the model's earlier
preparation hook had already stopped that instruction. The corrected fixture
stops at original BL D47E1E, retires exactly that native instruction to the
entry with public run(), and asserts PC/calls/pending before saving. It repairs
neither CPU nor PC and changes no production guard or result assertion.

`m4-nor-property-archive-fix-002` passes the six affected checks with0 failures,
errors or skips in6.6269588 host seconds, unchanged current fingerprint
`8df6f909e544a10a9d345521d130d721be617f21951595fafcabb8c1b754fbe2`.
`m4-nor-property-selected-provenance.json` records those6 current passes and41
prior byte-identical remaining checks. This is composed coverage, **not47
newly rerun passes**, and the original failure remains evidence. Reports are
ignored under `artifacts/shared/ot756-port/`; full regression was deferred at
that checkpoint. The latest requested single wrap-up suite is pending.

## Closed native003 and native004 continuation

Fresh original-reset003 completes both native serial material transactions,
then reaches original B4D664 with SP/R0=0314F4A8, R4=0314F4E8, R6=0,
LR03D47E23, currentTCB1FFC, Thumb/SVC and gate0. The bounded passive observer
finds the captured sparse ancestry and full service/caller code identities
matching. Its output scratch is deliberately not sampled before initialization.
P+18 was not captured; its zero value is the independent instruction proof
above, rather than a retrospective runtime claim.

Without this HLE,003 then **FAILS exit1** at original halfword STRH98 to03800AAA,
PC03B4D674/LR03B4D671/SP0314F480/CPSR33. That is an upper-ROM protected-write
boundary, not a modeled successful query. The closed-run integrity audit is
PASS_INTEGRITY while the native run remains FAIL. Its unchanged startup LCD
does not establish a new No-SIM or Home screen.

Ignored evidence is under
`artifacts/devices/alcatel-ot756/m4-property-continuation-003/`.
The startup notice/property journal SHA-256 is
`5e5ed8e82f863d1e9f6ca904257227bc4b1739626d867ee95104cfa1d3a924b9`;
summary SHA-256 is
`58cc1f4089207af299d7acb8916e5d0db0169791c201d2d7cebd30e3de0f0c7f`;
audit SHA-256 is
`24e243641bf7b4f1731071eacc87c26082d721e3a5370bc85d9620f18acdd003`.
Fresh writable-NOR original-reset004 uses the explicit eight-byte input and
unchanged executable/test fingerprint8df6f909e544a10a9d345521d130d721be617f21951595fafcabb8c1b754fbe2.
The bounded HLE returns16 to D47E22; native STRB creates prefix08, the original
positive-count memory import copies exactly8 bytes, and native POP returns1 to
CDA4D8. The actual third material consumer returns at CD6FE8. The observer has
52 property,8 NOR and1 GUI-entry records, all original point identities matching,
no observer errors and100 repeated serial polls honestly omitted by its cap.

Whole004 remains FAIL/exit1 at B72364/LR B72361/SP3C2C0/CPSR33 while source1
handler396 is active. Its interrupted task is1002, paused in native SHA
finalization at SP314F484. The initial StartupSample owner is already retired;
its strict one-shot policy rejects this later REQUEST6048=1. This is an IRQ-side
sampling boundary, not evidence of another task, a hash mismatch or completed
startup. Native digest comparison, No-SIM text/rendering and Home are unobserved.
The logo still has20480 known native-written cells. The closed read-only audit
is PASS_INTEGRITY while preserving native FAIL, at checkpoint-audit.json under
m4-property-continuation-004; SHA2569e1dc5925140882e650cfb87f8583efee8ba9c98e9f6acf74fe617b568232cf9.
Historical M3 evidence is unchanged; no endpoint-only M4 milestone acceptance
follows these checks.

## Two initializer calls in restored continuation002

After the [source1 current-flags correction](source1-sample.md),
`first-boot-source1-resume-002` resumes the original-reset checkpoint and
completes the second native material initializer. Its NOR-property history has
two calls: the checkpoint already retained the first, while the continuation
executes the second under fresh native frames. The passive NOR journal records
the original wrapper/service return, prefix store, eight-byte copy and material
return; no unused output tail is supplied or sampled. The original correction
and hash instructions continue without a model digest or comparison result.

Both initializers return and native CD683A is reached. This proves neither an
integrity match nor completion of the member barrier. The ordinary result is
still FAIL1 at a later task3003 lower-flash fill import; [its bounded contract
and subsequent result](fixed-global-fill.md) are separate. No new GUI/text/LCD
surface, Home, No-SIM or SIM insertion is established. This is a restored
continuation, not a second fresh cold-boot run.

Summary SHA-256 is
`29f89bad501ab3c558b9db52791eae1a1e303d27f4726d7bb84d200ea282f554`;
the property/NOR passive journal is
`26369bba957d214bd006d6e8a7394462bf6a02ff57b22cd538140d7ef4e89f9c`.
The closed integrity audit preserves FAIL1 and is linked from
[source1 sample evidence](source1-sample.md).

## Task5001 information-query caller

**CONFIRMED — binary and passive restored boundary:** native022 reaches the
same hardware reader from D06BA2→D0610E(selector82)→D060C4→D36A32→D47E18.
This is a different caller from the earlier task1002 correction/hash route.
Read-only042 confirms task5001, stack031524A8+2710h, entryCF05EB, currentTCB1B7C,
SP03154A78=end−140h and gate0. Its four initialized saved returns are
P14=D36A3B, P1C=D060D7, P4C=D06163 and P5C=D06BA7; the native outer trampoline
is at end−C. Probe SHA-256
`d9d066271a6816b981491ec60f0b22ff2e63e5316dbd321b2f6dca0ff6d1f364`.
P10, expired P24, R6 and the dynamic object are opaque, not zero prerequisites.

The bounded extension proves this route's own original code/profile/entry,
TCB and writable stack, four initialized returns and absolute trampoline.
Material is at P34, independently of task1002's P40/global-object assumptions.
Only the same configured eight bytes are written to the service scratch P.
Original D47E18 prefixes08 and copies8 to H+1; the information-query caller
then formats the data natively. No formatting, object result or GUI function
is supplied by the host. Physical query meaning, unused tail and chip identity
remain UNKNOWN; these bytes and the return16 remain explicit virtual policy.

The historical policy identifier contains `task1002`; its input, effects and
serialized field shape are unchanged. Retired scalar history recognizes the
two disjoint owned stack ranges and their material offsets without reopening
RAM, TCBs or expired frames. Current access always rebuilds its live proof.

`nor-property-task5001-focused-001` passes **50/0/0/0** (new10, retained1002forty),
28.69 console /29.5374633 host seconds. Original argument setup, prefix/copy/
return and two actual pre/post-entry replacement archives execute; opaque/
future-field spies and caller rejection remain separate controlled evidence.
Tested fingerprint `789a6cecf62e23d332a32ab780be131048c8896c808170f0cf53c6b39f8d8c94`;
report SHA-256 `393a3a7cb953590922770f302bad287066c4b0d9c6f2963da5f6e2b6a749a86f`.
These checks do not establish No-SIM, insertion, Home or a full regression pass.
