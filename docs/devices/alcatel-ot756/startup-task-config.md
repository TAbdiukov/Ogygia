# Native startup task fields and configuration

## Current passive counter service

The header getter now uses the general halfword counter service described in
[passive frame fields](task-frame-fields.md). Reads at `0x06006030`,
`0x06006038` and `0x06006040` do not require a known task, SP, constructor,
packet allocation, mode or caller. They validate the supported image and
existing clock domain; a coherent unarmed clock reads the frozen frame `0`.
The active Source0 receipt instructions remain explicitly owned by Source0.
Unrelated queued/deadline/snapshot work is independent of passive reads.
Native allocation, H38 retry, formatting, output stores and task execution
remain firmware work. No state fields, archive keys or synthetic readiness
inputs are added. The [selected counter result](task-frame-fields.md) is
163PASS/0FAIL/0ERROR/0SKIP; native continuation with this general service is
pending.

The header sections below retain the earlier caller-specific evidence and
its exact test/run results as history. Their task/stack/constructor admission
lists no longer apply to these passive registers. Other configuration
adapters in this guide retain their separately documented contracts.

These finite adapters preserve original instructions and use exact image,
code, current TCB/profile/R10/stack, sparse initialized caller and gate proofs.
They add no scheduler/task/callback or GUI writes. All native runs below are
restored continuations of the new original-reset V2 checkpoint; they are not
fresh cold boots. Physical peripheral roles remain unknown.

## Task1007 header fields

[The stateless header reader](../../../src/ot756/task_header_fields.py) owns
only original1565C/1565E/15660/15662, LR1BF83. Native task1007 entryB3D6A1
declares stack0314BC28/640h; the live SP is end−100h, gate1. Sparse callers,
the live header/output extent, existing opted-in frame grid and independent
timer/source0 leases must agree. The native H38 retry and output stores run;
the old cache flag is not reopened after the native branch selected this route.
The virtual H30/H38/H40 fields have the same explicit coherence policy as the
[task2001 reader](task-frame-fields.md), not physical radio timing.

`m4-task-header-fields-focused-001` has **10PASS/0FAIL/0SKIP**,5.084 JUnit
seconds/5.9128414 host seconds on unchanged fingerprint
`b3b95778143043fd6f3441ad99f11e97422b25b20825d062e1977931e5a85bde`:
8 [new header cases](../../../tests/test_ot756_task_header_fields.py) plus2
existing frame-field cases. Resume001 preserves FAIL1 at the old unsupported
getter; resume002 passes this path, then FAILS at a different native task's
E000 store. Neither result is Home or barrier/readiness acceptance.

## Task1005 E000 stores

[The E000 adapter](../../../src/ot756/e000_config.py) records seven original
halfword zero stores BB9D2A/2C/2E/30/34/36/38 at E000 offsets0/4/C/1C/24/28/2C.
Native task1005 entryB3E2FF/profileB8491C declares stack0314C268/2BCh;
SP=end−40h, LRBB9D21, gate0. The original clock-result branch has already
selected cold initialization. The adapter does not reread its retired mutable
mask between stores or manufacture a ready/status bit. Native calls and RAM
state updates continue.

`m4-e000-config-focused-001` has **7PASS/0FAIL/0SKIP**,2.745 JUnit
seconds/3.5538321 host seconds on unchanged fingerprint
`9bafa6acb09792597707c058a47855d7e75e13b5f7427e28aeeb5fd749cef509`.
Resume003 proceeds past the seven-store cold initialization, then FAILS at the
separate task1008 configuration read0810. E000's physical role is UNKNOWN.

## Task1008 configuration0810

[The0810 adapter](../../../src/ot756/pin810_config.py) owns only readB46586 and
writeB46590 in original helperB46582, called by BLB4774E/LRB47753. Task1008
entryB476DD/profileB8492C declares stack0314C524/3E8h; SP=end−58h, gate0.
Native PUSH preserves opaque r7; only initialized saved returns atSP+4 and
SP+4C are constrained. The adapter does not use the old E000 task's ancestry.

**TENTATIVE — named virtual configuration:** an unset0810 backing reads0.
Original instructions compute `(value&FFFE)+1` and STRH1; that stored1 remains
readable only in this same guarded route. There is no poll or readiness branch
in this RMW. No SIM/presence/parity or electrical meaning is claimed. The
stateless module adds no Board instance/state-graph field or policy key, so an
older checkpoint with no0810 backing remains valid; saved optional backing is
typed0/1. Unknown callers, widths, foreign leases and values stay rejected.

`m4-pin810-config-focused-001` has **10PASS/0FAIL/0SKIP**,5.129 JUnit
seconds/5.9158496 host seconds on unchanged fingerprint
`e4e9c5e1979dc31a3dd92e2ecba42d704e564107ff67b97866a4bc7684753a41`.
Controlled original BL/PUSH/LDRH/mask/set/STRH stops before the separate
resource lookup. Actual pre-read/post-read/post-store archives restore returned
replacement machines without CPU repair or graph changes.

Resume004 proceeds past this RMW and native following callee work, then
**FAILS exit1** at the existing serial owner's unsupported finite query:
halfword06009800=0, PC1632A/LR16327/SP0314C84C/CPSR40000033 in task1008.
Its summary SHA-256 is
`3a747949e25bfa05dee0c05249a2cd313e08c1c4da3184e3bff8e4682d59e857`.
At ticks1041280/frame406, active18 target407/ticks1041312 has not expired;
due remainsNone. No18 IRQ/collector/ACK, new LCD surface, Home, No-SIM or SIM
insertion follows from these configuration transactions.

## Finite task1008 header-field caller

This extension adds one task1008 caller to the existing stateless
[task-header reader](../../../src/ot756/task_header_fields.py); the earlier task1007 route and its evidence
remain unchanged. It supplies only H38/H30/H40/H38 at original
`1565C/1565E/15660/15662`, LR `1BF83`, using the existing opted-in frame grid.
Native repeated-H38 comparison, byte stores, gate release and enclosing calls
remain original instructions. No packet, task result, clock advance, IRQ or
guest-RAM write is supplied by the adapter. Physical phase/frequency and RF
meaning remain **TENTATIVE/UNKNOWN**.

**CONFIRMED — preserved native boundary and passive capture:** mailbox
resume006 completes both finite E0 reply cleanups, then whole FAIL1 is the
first header-field read in task1008. Probe022 is **CAPTURED**, SHA-256
`dc2d63054ae4c7fc404a01a733c024f676a24662d0c9b88ce23b72be7371dbbf`.
It stops before the original LDRH at `1565C`, LR `1BF83`, SP `0314C81C`,
CPSR `20000033`, R10 `0314C524`, packet `033C1330` and output packet+9.
All ten sampled original-code identities and initialized sparse ancestry
match; CPU, sampled stack and initialized packet fields remain unchanged.
The existing queued program is active but not due, source0 is idle, counted
gate depth is1 and native IRQ nesting is0. This observes inputs, not a returned
header or completion of the new reader.

**CONFIRMED — binary allocation and finite guard:** task1008 entry
`03B476DD` has stack `[0314C524,0314C90C)`. Its selected sampler SP is
end−0xF0; the saved task trampoline at S+0xE4 is initialized and bounded.
The shared low sampler/parent returns and additional original1008
profile/entry/direct-allocation code must match. Only the consumed initialized
saved words and caller relationships are checked; opaque saved registers and
future output are not frozen as additional zeros.

The original direct route `12490 -> B7E8D8 -> B6B25C -> 1C164` requests
0x16 bytes and rounds the reservation to0x18 bytes. The native arena is
`[033C1300,033C1940)`, with u16 cursor/free cells `031699F0/031699F2`.
Both normal and wrap allocation branches preserve aligned
`cursor + remaining == 0x640`; the admitted packet is the most recent block,
`arena + cursor - 0x18`. Probe022 records cursor0x48/free0x5F8, yielding
packet033C1330. This is a bounded native-arena proof, not an arbitrary heap
descriptor or pool-header interpretation.

The direct wrapper initializes prefix bytes `40 16`; this prefix alone is
read as packet-content admission evidence. Probe022 also records an
initialized word4 of0, but the guard does not consume it. Packet+2..3,
packet+8..0x11 and future output packet+9..0xC are not read before the native
stores. The existing ordinary readable/writable header/output bounds and
nonoverlap with declared task stack/copied code remain mandatory.

The allocator annotation is corrected without rewriting probe022. Its field
named `native_optional_ring_flag` sampled **031658D9**; that remains only a
raw observation with unestablished native consumption. The separate C060
optional-ring branch actually uses **000058D9**, whose live value was not
captured. The observed direct tag40 path consumes neither address, so neither
flag supplies a guard or grants optional-ring ownership. This distinction is
recorded in `native-header-fallback-allocation-static-r2.json`, SHA-256
`ed6219de20bcb6e9c73710528e22f2a0eee47bc67d9c92b4c2308ecf97039f0b`;
the preceding annotation artifact and probe remain preserved.

The endpoint adds no class, serialized field, profile input or state-policy
version. Existing independent clock/counter/source0 validators and absence of
partial MMIO/active native IRQ leases remain required. An already due scalar
may coexist under the native counted gate without servicing or acknowledging
it; it is never converted into a native handler by the reader. Compatible
checkpoint restoration needs no archive rewrite or digest bypass.

The production reader SHA-256 is
`7ece64d49d00757aecab904330ee82095a839053e0fc70a02f5b5af8b61e2f97`.
`ot756-20261018-task1008-header-focused-001` records
**24PASS/0FAIL/0ERROR/0SKIP**, 12.57 console/13.2600981 host seconds, unchanged
fingerprint `496d80a0f586948e20c208376e403bc9e8f3d0756e4bddd188fcad8dc670c5c5`.
Its roster is14 [task1008 cases](../../../tests/test_ot756_task_header_fields_task1008.py), eight retained task1007 cases and two mixed-ACK
regressions. The ignored JSON report under `artifacts/shared/ot756-port/`
has SHA-256
`29169224079e723bb0b62bb2e8d3926c011e33c1af40d19c5a51a2b9b79e64fe`.
Historical task1007 selected10 and resume002 evidence remain separate;24 is
neither24 new cases nor a full regression.

**CONFIRMED — restored native continuation:** same-tree
`first-boot-mailbox-v1-resume-007` passes this finite task1008 header path and
continues to later native work. Whole **FAIL1** then occurs at the same
original `1565C` helper under a different task/frame: LR `1BF83`,
SP `031523D0`, R10 `03150D38`, CPSR `20000033`, packet `033C1378`,
output packet+9. That task's ownership is not covered by this extension;
the new caller is rejected before receiving its first header field. No
successful result is inferred for it.

Resume007 uses the unchanged selected fingerprint, with32567 quanta/
32575000 requested/11742713 instruction entries, final1042144ticks/32567epoch,
7.2843862 host seconds and no diagnostic finalization errors. Summary/manifest
SHA-256 values are
`95910c4405007237a95afe9859c72c80a3995f1ac8d327d42c8a045dc746e34c`/
`785b413ee47a49e861143916d5420fa8c58462a51b5722851a2389a089601232`.
This is bounded acceptance of the named1008 caller, not a generic task header
service, complete cold boot, callback completion, No-SIM/SIM insertion, Home,
new LCD surface, M4 or G1 pass. Full regressions remain deferred by the user.

## Finite task5000 header-field caller

The same stateless reader adds native profile5000 at `B84A2C`, entry
`03CE1347` through `CF0698`, stack `[03150D38,031524A8)` (size0x1770).
Its exact sampler SP is end−0xD8=`031523D0`, with the initialized task
trampoline at S+0xCC. Earlier1007/1008 guards and their historical results
remain unchanged. This is a third finite caller, not a generic task service.

**CONFIRMED — passive capture and original code:** probe023 is **CAPTURED**,
SHA-256 `caf578807b05c00d14f6d793c8020925814f02ac969469f19fc784d24d9b787f`.
CPU, sampled stack and initialized packet fields are unchanged. Its expected
ancestry annotations retain three mismatches out of nine: actual S+8/S+0x14
are S+0x48, and actual S+0x44 is `1C1E1`, rather than the prior caller's
descriptor/return. They are preserved observations, not failed predicates
silently rewritten into a pass. Original `1C1C4` constructs this different
descriptor; at `1C1DA` R1=6 leads through `1C1DC ->1C204` to the native
request0x18 and initialized prefix `40 18`. The new guard pins this code and
the profile/entry path independently.

The packet is again the most recent native0x18-byte direct-arena allocation:
cursor0x90/free0x5B0 yields packet `033C1378`. Only its initialized two-byte
prefix is read; word4, padding and future packet+9 output are not admission
inputs. The previous022 high/low optional-flag correction above still applies;
neither flag is consumed by this direct route. Existing clock fields,
H38 retry, native stores/gate release and state-policy identity are unchanged.
No archive rewrite, new field or physical timing/input is introduced.

`ot756-20261018-task5000-header-focused-001` records
**32PASS/0FAIL/0ERROR/0SKIP**, 20.53 console/21.5055589 host seconds, unchanged
fingerprint `5845c693c6dafc13f00867aeb21831bb4972d3229f8be9138c6c8d2daa70d986`:
10 [new5000 cases](../../../tests/test_ot756_task_header_fields_task5000.py),
14 retained1008 and eight retained1007 cases. Original descriptor/allocation/
getter execution, three actual replacement archive boundaries, sparse reads,
cross-origin rejection and H38 retry are controlled fixtures with explicit
outer prerequisites. Reader SHA-256 is
`4a6fb92d91dbc9ec93a0804546b2c93359b0751bd811fc966010326daf3b1d07`;
report SHA-256 is
`b681ac7992703da117fb1ec3953a51f857b84a3eb4c5dcc804e4944ac6ff9be3`.

**CONFIRMED — restored native path:** same-tree mailbox resume008 passes
the5000 header path. Whole **FAIL1** then occurs at the separate timestamp
read `B72062`, LR `03B5CF41`, SP `0315F510`, CPSR `BB` (**Thumb/UND**).
The guard remains strict; the reason for this exception-mode context is
**UNKNOWN** and is being investigated before any endpoint widening. This is
neither a timestamp pass nor a diagnosed physical DSP/firmware failure.
Work is32577 quanta/32585000 requested/11751407 instruction entries, final
1042464ticks/32577epoch, 12.6003967 host seconds, no diagnostic finalization
errors. Summary/manifest SHA-256 values are
`87689312fe3aed769bcf3d1ad730fe4b2bf7aa4864bbb3bf9159dbbddd159299`/
`121cf7156cb938b47cf48c5854307653ee27512e21569874311e719c2455705c`.
The32 selected cases and restored segment establish no complete cold boot,
No-SIM/new LCD surface, SIM insertion, Home, M4 or G1 pass.

### Later exception diagnostic: unimplemented CP14 debug transfer

The008 closure above preserves what was unexplained at that time. Subsequent
`first-boot-mailbox-v1-exception-diagnostic-001` uses the same `5845c693…`
executable tree, enables the existing exception trace and bounds the restored
segment to1000 quanta. It reproduces the same final timestamp guard failure,
but records the preceding **undefined vector4** at `03FC967C`, saved CPSR
`20000013` (ARM/SVC), sequence5030. This identifies an unimplemented backend
coprocessor transfer, rather than a native task fatal-condition branch.

Original Thumb `BX PC` at `03FC9678` validly enters ARM state. The unchanged
word `EE010E10` at `03FC967C` decodes as
`MCR p14,0,r0,c1,c0,0`; the neighboring interworked routine at `03FC9688`
uses `MRC p14,0,r0,c0,c0,0`. Section5.8 of the
[Arm ARM7TDMI Technical Reference Manual](https://documentation-service.arm.com/static/5e8e1323fd977155116a3129)
describes the CP14 Debug Communications Channel data-write and control-read
register convention. It does not establish a physical handset debug link or
authorize arbitrary coprocessor instructions.

Diagnostic trace/summary SHA-256 values are
`ab850fe1c08d1f5eabbf45b16a4f13dd3270624a2e4a16142b81c0e0a8c908cd`/
`a36ee988fd3b0974a6467df9e5af4df085515a7b6560ec3798faadd2ea31dd86`;
manifest SHA-256 is
`75a1f4c16cf84047d2383a05a332844dc3a7ba2f0f4927ceba2a6a9df74fce07`.
The diagnostic stays wholeFAIL1, with the same work/final CPU boundary and no
finalization errors. **No CP14 assist is implemented yet**; guarded entry
capture is pending. No new timestamp endpoint or relaxed timestamp permission
is needed to explain this exception path. Header acceptance and all previous
failure artifacts remain unchanged; this diagnosis is not a boot/No-SIM pass.

## Finite task5001 header-field caller

The fourth finite scope uses immutable profile5001 at `B84A3C`, entry
`03CF05EB` through `CF0694`, stack `[031524A8,03154BB8)` (size0x2710).
Sampler SP is end−0xB8=`03154B00`; initialized S+0xAC holds the task
trampoline. Descriptor S+0x48 and saved header return `1C1E1` select the same
original0x18-byte request/`40 18` path as5000. Probe026 is **CAPTURED**,
SHA-256 `a630bec08b5d6f473bfefc5cacbbd628ca97b37225f5e4094d77f7f5d4feb8a4`:
all nine sparse ancestry and fourteen original-code identities match, with
CPU, sampled sparse stack and initialized packet fields unchanged. Cursor0xF0/
free0x550 select the last0x18-byte native arena block at `033C13D8`.
Only its initialized two-byte prefix is read; no future output, padding,
word4 or optional-ring flag is an admission input. Native four LDRHs/H38 retry,
byte stores and gate release retain the existing virtual frame-grid semantics.
No class, fields, profile setting or state-policy version changes.

`ot756-20261018-task5001-header-focused-001` has **38PASS/0FAIL/0ERROR/0SKIP**,
31.99console/33.6028343host seconds, unchanged fingerprint
`9dc605957fae25f7ae58044f0bb9374133393034cc044077c8b302d147fd1c55`:
six [new5001 cases](../../../tests/test_ot756_task_header_fields_task5001.py),
ten retained5000, fourteen1008 and eight1007. These controlled original
allocation/getter and actual replacement-archive fixtures declare outer task,
initial arena cursor and eligibility prerequisites. Reader/test SHA-256 values
are `552541cd704506696f8f335d358b2223254fbb51308e8a70309ac7b3b9ac926f`/
`450867ff762dbdb249f9f8ba67bedbc0da0ccef89cc4a943f80690116a64b195`;
report SHA-256 is `f71a469ade1c1ca4c0aa41ceb28561f923cdf39336d3b3faa4eb4f0601f0e686`.
Earlier10/24/32 selections are separate, not a combined full-regression run.

Same-tested restored `first-boot-mailbox-v1-resume-011` passes the named5001
header query. Whole **FAIL1** then occurs at the CP14 writer `03FC967C`,
LR `03FC9543`, SP `03154B58`, R10 `031524A8`, ARM/SVC CPSR `20000013`:
a different native20-byte (`0x14`) sender scope is not admitted by the existing
16-byte CP14 contract. No new stream word is supplied at that boundary.
Work is32655 quanta/32664000 requested/11777626 instruction entries, final
1044960ticks/32655epoch,13.5746681host seconds, no finalization errors.
Summary/manifest SHA-256 values are
`f7ae9ba9754d6ec0e9851b21d7e28b5865240813c0a2c45d6a41d285ea67c0b6`/
`d9cc6dcc6452d4be071af5b93556a76f4a038045f99a11731190a8f1be90b53f`.
The LCD remains the native logo. This finite header acceptance is not generic
header/CP14 permission, complete boot, No-SIM/SIM/Home, DSP RX, M4 or G1 pass.

## Native GUI6000 header ABI

**CONFIRMED — binary and restored native boundaries:** GUI profile6000 at
B84A5C declares stack `[00034CF8,00036C38)`, size1F40, entry03E3D585. Passive
probe035 captures sampler1565C/LR1BF83 atSP36A90; probe036 captures the same
native header ABI atSP36A98. Both have currentTCB1BBC, Thumb/SVC and gate1,
with initialized descriptorS48/headerreturn1C1E1 and task trampolineB80EF3 at
absolute stack-end−C. Last native arena allocations are033C1738 and033C1828,
with two-byte prefix4018 and cursor/free0450/01F0 and0540/0100 respectively.
Probe hashes: `1d9d44b7c224197ec055a7315fd8246ec72eed1aec05cfbc14ad91f4589f8383`
and `dcc481be191728cb9d340f01061a781002609229109b072d9ebcbddfd9df37de`.
Both leave CPU, stack, TCB, initialized prefix and allocation cursor unchanged.

The first exact-depth implementation passed44 checks, then native009 reached
the second call depth and stopped diagnostically (wholeFAIL1). The revised
[header input](../../../src/ot756/task_header_fields.py) admits the understood
GUI allocator/header ABI within its exact declared task stack. ExactR10 selects
GUI6000 before the four unchanged older fixed scopes. SP must be aligned,
SP>=stack+4 andSP+60<=end−C. All eight initialized common header-frame words,
the absolute outer trampoline, original image/copied allocator/leaf/entry/profile
code, current pool/TCB/entry, newest24-byte arena allocation/prefix4018, writable
extents and independent gate/clock/timer/IRQ ownership are rechecked. It reads
no future packet output, padding, word4 or optional ring flag.

**STRONG INFERENCE — bounded ABI, supported by original prologues and two native
frames:** legitimate GUI call depths can share these invariants. Controlled
coverage includes both captured geometries and one explicitly synthetic bounded
geometry; it does not assert that every possible GUI caller was observed.
Original H38/H30/H40/H38 reads, stability retry, byte stores, native gate release
and application code still execute. Existing virtual frame-grid values remain
unchanged, with no host clock advance, new state field or compatibility policy.
Physical clock calibration and unknown calling contexts remain outside scope.

`task6000-header-abi-focused-001` passes **52/0/0/0** (GUI14 plus retained5001six,
5000ten,1008fourteen,1007eight),49.45console/50.2462052host seconds. It includes
six replacement-archive cases, stack bounds/alignment/outer-return corruption,
entry/caller/latest-allocation rejection and a future-field nonread check.
Unchanged executable fingerprint
`ad305fc3c9ada9abea0f1570e324c15bc7890f1fc18b6ad6dcf0ae8f0861bdb5`;
report SHA-256 `99dc58b07d31253be7755784d815991536495ee8b5c7342528ecd493a0ece282`.
The prior44 selection is preserved at its own ee4cb58d… fingerprint and report
SHA-256 `581605ffe17da33f7de3cd75763fdb0c9b08e24d3a51a5f6682edc8882314e5b`.

Same-tested normal resume010 loads036/progress4, passes the GUI header ABI, then
wholeFAIL1 is a separate halfword read0600081C at03B44B4A/LR03B43325/
SP0314C1A8/CPSR60000033 in task1007's native status handler. Work38088quanta/
38096000requested/12955278entries,1218816ticks/epoch38088. Native status7 was
copied before this pin-configuration RMW; it is not a host-supplied SIM result.
No No-SIM/Home or new LCD pixels are observed. Full regression remains deferred.

## Native task9000 header ABI

**CONFIRMED — original binary and passive restored boundary:** profileB84AFC
declares task9000, stack0315913C+2EE0h and entry03E82DDD. Probe041 records
SP0315BF3C=end−E0, gate1, currentTCB1CBC, all eight initialized header-frame
words, absolute end−C trampolineB80EF3 and latest native packet033C18F4 with
prefix4018/cursor060C/free0034. CPU, stack and sampled metadata remain unchanged
(probe SHA-256 `c50fd8d330df93e8bb6afa0e043980c0648997b46f9411e015d79aada7c646e4`).
Its historical artifact directory says7000; the actual profile establishes9000.

The bounded ABI catalogue now contains exactly GUI6000 and task9000. Each has
its own immutable entry/profile code proof; the four older fixed scopes remain
unchanged. Stack bounds, initialized callers, newest arena allocation and all
independent clock/IRQ leases retain the same checks. Original allocation,
four clock reads, retry, stores and returns execute. Physical frame timing
remains virtual policy. Additional task9000 depths are **STRONG INFERENCE**
from this ABI; only the captured geometry and an explicitly synthetic geometry
are exercised by its four replacement-archive cases.

`task9000-scalar-descriptor-focused-001` passes76 checks, zero failures/errors/
skips: new9000ten, prior header52 and scalar/descriptor14. Console/host times
52.10/53.0484778 seconds; unchanged fingerprint
`4aab04078a8b7b6f0e24d142fa17365462daf8cba2a6d004f22270ff1a23176f`.
Normal020 passes these native reads and later stops at a separate memory-import
bridge. Neither this fixture nor that whole-run failure establishes a GUI
event, visible No-SIM, SIM insertion or Home.

## Task1007 available-path header17 ABI (2026-10-21)

**CONFIRMED — original instructions and passive native056:** the available
external-link path calls the same four-read clock leaf from task1007, using a
different header constructor. ProfileB8490C, entry03B3D6A1, currentTCB1F7C and
stack `[0314BC28,0314C268)` match the existing task. The captured sampler has
SP0314C070=end−1F8, LR1BF83, Thumb/SVC and gate1. Its descriptor is S+48,
saved constructor return is **03B250BD**, and the absolute end−C trampoline is
B80EF3. [Passive056](../../../artifacts/devices/alcatel-ot756/native-external-link-task1007-header-probe-056/native-task1007-header-probe.json)
has SHA-256 `a8a0925e5e665d68f4ea9da8495984ea4e45e79e4b1e6e4754ce81d0c39f749f`:
no observation errors, all fifteen sampled code identities match, and CPU,
work, sampled RAM and source archive/sidecar remain unchanged. The original
guard still rejects this boundary in that diagnostic.

Original B2509E builds its descriptor and passes length5 through B6AFFC to
1C204. Adding the common0x12-byte header requests **0x17 bytes**.
Native1C060 fallback allocation through
1C164 rounds this to0x18 and writes prefix **C0 17**. The captured packet is
033C1300, cursor/free0018/0628. The initialized S44/B250BD and prefix distinguish
this route from the older fixed task1007 S4C/B7E92D/request16 route and the
S48/1C1E1/request18 families.

The [header reader](../../../src/ot756/task_header_fields.py) now admits this
specific constructor at bounded, aligned depths within the exact task1007
stack. Original fixed scopes retain precedence. The new route checks the
immutable profile/entry/constructor/copied allocation code, current TCB, common
initialized caller words, end−C trampoline, newest0x18-byte arena allocation
and C017 prefix. Independent clock, gate and timer leases remain required.
It reads no future packet fields, word4, optional allocator flag or expired
fixed-frame words. Clock values, native retry/stores/returns and saved-state
schema remain unchanged.

[Fifteen new controlled cases](../../../tests/test_ot756_task_header_fields_task1007_available.py)
run original B2509E allocation/header fragments to B250BC. They declare task,
outer frame, clock, prior arena cursor and fallback-selector inputs; cover the
captured and one synthetic bounded depth, four replacement-archive boundaries,
H38 retry, foreign caller/allocation rejection, nonreads and retained fixed16
priority. They do not claim complete callback dispatch or startup acceptance.

The [shared focused005 report](../../../artifacts/shared/ot756-port/external-link-startup-compat-20261021-005.json)
passes **127/0FAIL/0ERROR/0SKIP** in77.6882854host seconds on unchanged fingerprint
`e290a2216d3b6592fb7a0c2017ddf7a60d3f1e0160ee7417d4b7962dc68eb9e4`.
This selection comprises header15 new +8 retained1007 +14 GUI cases, together
with NOR19 new +62 retained byte-tail +9 first-byte cases. It is one shared
NOR/header selection, not127 header cases or a full regression. Full regression
remains deferred for the next3–4 milestones; no No-SIM, SIM insertion or Home
acceptance is established here.

## Historical common18 expansion and task2000 observation

[Passive076](../../../artifacts/devices/alcatel-ot756/native-task2000-header-probe-076/native-task2000-header-probe.json)
(SHA-256 `46a456a9bb131e18a9bc4a69ccb37210c432dab0e8339ed9af9cc658281b83ba`)
observes selector2000, original profile index16 at `03B849CC`, currentTCB217C,
stack `[0314F5C8,0314FA78)`, entry `03C9ABA7`, SP `0314F9B8`, and the
common18 initialized constructor frame. Descriptor S+48, saved S44=`1C1E1`,
absolute end-C=`B80EF3`, latest packet prefix4018 and all sampled identities
match. The sixteen-byte ROM profile declares selector, size, stack and
priority; it does not declare the entry pointer. The capture is read-only,
with no observation errors or CPU/work/sampled-RAM changes, and delegates the
original rejection unchanged. The supported image is
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.

The subsequent common18 revision kept fixed routes first and proved one of
42 original task geometries plus its current attachment. Its
[focused016 report](../../../artifacts/shared/ot756-port/common-task-header-focused-20261021-016.json)
records **69PASS/0FAIL/0ERROR/0SKIP**, 72.91 console/75.1458631 host seconds.
Concurrent unrelated changes affected the global fingerprint; the separate
[model hash audit](../../../artifacts/shared/ot756-port/common-header-016-077-model-hashes.json)
finds all 208 recorded OT756 source/test hashes unchanged across that result
and native077. This is a model-scoped audit, not all-dependency stability.

[Native077](../../../artifacts/devices/alcatel-ot756/native-common-header-resume-077/summary.json)
restores the ordinary075 checkpoint, passes the first task2000 common18
getter, then retains whole **FAIL1** at the next `1565C` read. At Q38156 /
12,683,167 instruction entries, SP is `0314F9E0`, R10 `0314F5C8`, LR `1BF83`,
R0 `033C1389` and R1 `0314FA2C`. The differing caller/descriptor layout was
rejected by the constructor whitelist. No result for that unobserved
constructor or prefix is inferred. The global finalization also reports
concurrent fingerprint drift, preserved rather than described as stable.
The later general service removes this task/constructor admission mechanism;
it leaves original getter, allocation and output behavior native. The 22
controlled common18 constructor/archive/retry cases are retained with passive
caller-independence checks. Logo-only output is not No-SIM, Home or insertion
acceptance.
