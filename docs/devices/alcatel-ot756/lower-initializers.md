# Native3001 sequential lower-NOR initializers

Policy `ot756-protected-nor-startup-interworking-idle-array-retry-v3`
adds ten original Thumb bodies and four split ARMv4T bridges to the protected
NOR execution view. The scope follows the actual3001 worker's sequential
initialization calls; it does not admit the adjacent message handlers.
**CONFIRMED — BINARY / MODEL POLICY.** The focused selection passes239 cases,
zero skipped,125.38s. Original-reset022 separately completes all six native
initializer calls, including the unchanged upper301E. The whole run remains
**FAIL** at another task's protected first fetch; native021 stays preserved as
the earlier initializer-entry stop.

No new HLE endpoint, native handle, success/status value, object field or task
routine is supplied. The physical/application roles of task3001 and its
3018–301C selectors remain **UNKNOWN**.

## Native021 boundary and corrected call target

The supported external raw16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All ranges below are half-open; there is no container offset or new alias.

**CONFIRMED — NATIVE_RUN_WITH_HLE / STRICT_STOP:** original task entry
`0x03C4E8B4`, profile selector3001/index19 at `0x03B849FC`, belongs to TCB21FC
with native stack `[0x03150180,0x03150568)`. Its original PUSH leaves
SP03150548 before BL `0x03C4E8F8`. The original upper bridge `0x03C823AC`
targets odd `0x02ED6D29`;021 stops on protected fetch `0x02ED6D28`, raw
`0x6D6D28`, width2, Thumb SVC, LR03C4E8FD/SP03150548/CPSR33,
with `r0=r1=0x032EE7C8`. This is a called initializer inside an already
executing task, not another task-entry event. Its instruction does not execute
in021. Terminal NOR mode and the complete calling ABI were not captured.

**CONFIRMED — BINARY, corrected interpretation:** after that initializer's
return, original `0x03C4E8FC` restores the object argument and BL
`0x03C4E8FE` calls bridge `0x03C823BC`. Its actual target literal at
`0x03C823C8` is odd `0x02ED4B1D`, so the next initializer is
`0x02ED4B1C`. It is not the neighboring3018 payload handler `0x02ED6D56`.
Adjacency or a decompiler function boundary is not call-target evidence.

## Original startup closure

Original caller order is3018,3019, upper-ROM301E,301A,301B,301C, followed by
the existing upper native3001 registration/wait path. Five lower initializers
use original selector-store/slot-claim/diagnostic services. Four publish their
passed object pointer to native RAM;301B claims a handle without that pointer
publication. The code's real returned pointer/status is retained. In particular,
3018 returns `0x032E6428`, not a host-imposed zero result. The3019/301A
pointer-publication returns likewise retain their RAM addresses;301C propagates
the original RAM-initialization result2, while301B retains native slot status.

| Selector | Original Thumb initializer | Selector pool word | Pointer publication target |
| --- | --- | --- | --- |
| 3018 | `0x02ED6D28` | `0x02ED6DF4` | `0x032E6428` |
| 3019 | `0x02ED4B1C` | `0x02ED4BCC` | `0x032E6418` |
| 301A | `0x02EDC8D0` | `0x02EDC988` | `0x032E6FD8` |
| 301B | `0x02ED88F8` | `0x02ED8954` | No object-pointer store in this initializer |
| 301C | `0x02EE6234` | `0x02EE643C` | `0x032ED2C8`, followed by native RAM initialization |

The301C helpers initialize native RAM/message fields, clear a native state
byte, update feature bits and read a native global. Two original checked fills
use byteFF and lengths4/16 through copied `0x23C20`. They retain the existing
guarded memory-import policy; v3 adds no helper ABI, forced fill or function
return. No new direct MMIO/status/comparator cause is established by this
closure. Native kernel services and their failure paths remain instructions.

The new body mapping record follows. Every row uses fixed original protected
lower-NOR backing, read in idle ARRAY and executable only as the listed Thumb
SVC instructions under exact byte/image guards. The supplied C entry
`sub_306D6D28`, lines81690–81702, independently describes the first pointer
publication/return. Other C labels have not been established separately for
these exact records and remain UNKNOWN; they are not calculated by a global
address subtraction.

| Raw file interval | C/decompiler entry | Runtime Thumb interval | Binary role |
| --- | --- | --- | --- |
| `[0x6D6D28,0x6D6D56)` | `sub_306D6D28` | `[0x02ED6D28,0x02ED6D56)` | initializer3018 |
| `[0x6D4B1C,0x6D4B4A)` | UNKNOWN | `[0x02ED4B1C,0x02ED4B4A)` | initializer3019 |
| `[0x6DC8D0,0x6DC8FE)` | UNKNOWN | `[0x02EDC8D0,0x02EDC8FE)` | initializer301A |
| `[0x6D88F8,0x6D8920)` | UNKNOWN | `[0x02ED88F8,0x02ED8920)` | initializer301B |
| `[0x6E6234,0x6E6266)` | UNKNOWN | `[0x02EE6234,0x02EE6266)` | initializer301C |
| `[0x6E4856,0x6E48B4)` | UNKNOWN | `[0x02EE4856,0x02EE48B4)` | 301C RAM init |
| `[0x6E5230,0x6E5240)` | UNKNOWN | `[0x02EE5230,0x02EE5240)` | 301C message init |
| `[0x6E49C8,0x6E49D4)` | UNKNOWN | `[0x02EE49C8,0x02EE49D4)` | 301C state byte clear |
| `[0x6DD17E,0x6DD1A2)` | UNKNOWN | `[0x02EDD17E,0x02EDD1A2)` | 301C feature bit update |
| `[0x6E5226,0x6E522C)` | UNKNOWN | `[0x02EE5226,0x02EE522C)` | 301C global getter |

Upper301E is already backed at runtime `[0x03C82058,0x03C82086)`, raw
`[0xC82058,0xC82086)`. The five upper call sites/bridges are original upper ROM,
not new execution pages. Their targets and the exact lower literal records are
retained in ignored `lower-native-code/native3018-init/startup-closure.json`.
Execution of the newly admitted lower bodies is established separately by
native022 below, not by the earlier021 protected fetch.

## New bridges, pages and strict exclusions

Each16-byte bridge splits into Thumb `[entry,entry+4)`, ARM
`[entry+4,entry+12)` and nonexecutable odd-target data `[entry+12,entry+16)`.
ARM pairs require ARM SVC, width4 and four-byte alignment; Thumb code retains
its own width/alignment guard. No pool word or whole page becomes executable.

| Raw bridge start | Runtime Thumb entry | Original odd target | Service reached by original instructions |
| --- | --- | --- | --- |
| `0x6EB744` | `0x02EEB744` | `0x03C83789` | Selector halfword store |
| `0x6EB754` | `0x02EEB754` | `0x03C83371` | Native slot/handle claim |
| `0x6EB764` | `0x02EEB764` | `0x03C835DD` | Native diagnostic path |
| `0x6EB894` | `0x02EEB894` | `0x00023C21` | Existing copied checked fill |

Nine new0x1000-byte pages begin at `0x02ED4000`, `0x02ED6000`, `0x02ED8000`,
`0x02EDC000`, `0x02EDD000`, `0x02EE4000`, `0x02EE5000`, `0x02EE6000`
and `0x02EEB000`. With the retained constructor/C000 pages, v3 lists
71 Thumb intervals,25 ARM intervals and15 backend pages. Exact constants are in
[flash_execute.py](../../../src/ot756/flash_execute.py). Data pools and padding
inside these pages remain readable original data and fail execution guards.

Payload handlers starting `0x02ED6D56`, `0x02ED4B4A`, `0x02EDC8FE`,
`0x02ED8920` and `0x02EE6266` remain unlisted. Future8001 worker `0x02EFA6FC`
and the other previously excluded workers/payload/recursive paths remain strict.
No callback, message result or application route is inferred from a startup
initializer's literal or selector.

V3 preserves original NOR ownership/protection, live idle ARRAY/no phase/no
pending operation/no unfinished bus transaction, original code identity,
uncancellable-store restoration/invalidation and unchanged-successor retry.
The public CPU `finally` repair and crossing-store isolation are unchanged.
All15 mapped page blobs/descriptors must match canonical protected backing
before state adoption; changed policy rejects older-policy archives. Fresh
hooks rebind to the restored NOR owner. Backendrwx remains a command-observation
requirement, never writable RAM/code or a physical permission claim. See
[protected execution and state](flash-execute.md).

Focused v3 checks pass within the selection below; native022 records the exact
initializer sequence separately. Native021's
43-context/21-first-entry/nine-noninitial-resume observations retain their
original fingerprint and scope; they do not validate these permission changes.
Full regressions remain deferred. M3 natural IRQ/wakeup, Home, game, durable
settings and current packaging acceptance remain unproved.

## Focused validation

On unchanged fingerprint
`b749899d0f6b47f5bab3aa7d2807122226f02698d8ea284cebe0c8fe2a345358`,
base revision `604e8b31354da499598bad72de4213a32e38a4eb`, the following
selection passes **239 cases, zero failed, zero skipped**,125.38 pytest seconds
(126.13 host seconds). Counts are26 new initializer,34 lower-worker,51 original
protected-view,20 NOR,36 machine,20 lifecycle,10 selection and42 directory-prefix
cases. `OT756_FIRMWARE` points to the supported external image.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler `
  tests/test_ot756_lower_initializer.py `
  tests/test_ot756_lower_worker.py `
  tests/test_ot756_flash_execute.py `
  tests/test_ot756_flash.py `
  tests/test_ot756_machine.py `
  tests/test_ot756_startup_lifecycle.py `
  tests/test_ot756_machine_selection.py `
  tests/test_ot756_directory_prefix.py `
  --junitxml=artifacts/shared/ot756-port/lower-initializers-v3-focused-001.xml `
  -q
```

Controlled original bridge fixtures verify actual Thumb→ARM→callee transfers
and stop **before each callee body**. They do not pass initializer allocation,
selector stores, pointer publication or function return. Exact interval/state/
pool exclusions and before-adoption page/policy rejection are separately checked.
All previous51 protected-view and34 lower-worker cases remain in the selection;
only their exact tables/pages expand with this independent closure.
Reports remain ignored under `lower-initializers-v3-focused-001.{json,xml,log}`.
Original-reset022 is separate native evidence below; no full regression or
packaging acceptance is implied by the focused result.

## Original-reset022: six original calls and native returns

**CONFIRMED — NATIVE_RUN_WITH_HLE / PASSIVE_OBSERVER:** unchanged fingerprint
`b749899d0f6b47f5bab3aa7d2807122226f02698d8ea284cebe0c8fe2a345358`
continues original reset under the recorded source16/contact/32-virtual-tick
profile and fresh writable NOR. All six initializer entries and original PUSH
retirements occur in their original order; all six return to the upper caller.
Five object-pointer stores retire separately. No native initializer return or
pointer/status is supplied by the host.

| Selector | Native initializer | Observed object publication | Native return PC | Observed `r0` at return |
| --- | --- | --- | --- | --- |
| 3018 | `0x02ED6D28` | `[0x032E6428]=0x032EE7C8` | `0x03C4E8FC` | `0x032E6428` |
| 3019 | `0x02ED4B1C` | `[0x032E6418]=0x032EE7C8` | `0x03C4E902` | `0x032E6418` |
| 301E | `0x03C82058` | `[0x032F29C0]=0x032EE29C` | `0x03C4E908` | `0x032F29C0` |
| 301A | `0x02EDC8D0` | `[0x032E6FD8]=0x032EE29C` | `0x03C4E90E` | `0x032E6FD8` |
| 301B | `0x02ED88F8` | No pointer store in this initializer | `0x03C4E914` | `0` |
| 301C | `0x02EE6234` | `[0x032ED2C8]=0x032EE29C` | `0x03C4E91A` | `2` |

Each entry belongs to original task TCB21FC at SP03150548. Five PUSH frames are
0x18 bytes;301B's is0x10. All original POP returns restore that SP. At301C's
post-store boundary02EE6260 the next original instruction is a four-byte Thumb
BL, distinct from the earlier halfword pointer store; its width/code guard
passes. The observed3019 call confirms C823BC→02ED4B1C, not the excluded
neighbor02ED6D56.

Seven additional observations separate the first3018 Thumb bridge, ARM entry,
ARM literal-load retirement, original upper selector leaf entry/store/return
and original handle-call return. The native STRH writes3018 to the original
SP+8 local; the following native slot claim returns status0 and actual handle59.
That handle is an observation, not an ABI constant or manufactured resource.
The30 guarded initializer events comprise6 entry+6 PUSH+5 pointer stores+
6 returns+7 bridge/leaf/handle boundaries, with zero observer errors. Existing
memory-import policy remains responsible only for its previously defined
primitive endpoints, including the two checked FF fills; v3 adds no HLE ABI.

Native scheduling records43 distinct initialized TCBs,52 runnable publications,
84 ready-queue entries (one head/83 tail),42 creator returns,24 selectors and
42 switch/save/restore paths. Twenty-five initial trampolines load saved entries,
but **only24 distinct first entries and following instructions execute**.
Seventeen noninitial saved-frame resumes plus next instructions span13 started
contexts and reach original scheduler return03B80F26. They are not17 new task
starts or evidence of IRQ-caused wakeup; natural IRQ entries/causes remain0.
C000 readiness/wait and generated-RAM entry remain unobserved; M3 stays partial.

The25th loaded target is odd02EC09D1 for TCB22FC, stack
[03156D80,03157580). Whole022 is **FAIL**, exit1, on protected fetch02EC09D0,
raw6C09D0,width2, Thumb SVC `CPSR=0x20000033`, `LR=0x03B80EF3`,
`SP=0x03157578`. Its first instruction does not execute. Terminal NOR mode and
complete calling ABI are uncaptured; the bounded128-byte frame is diagnostic,
not permission to map another executable page.

All1136 detailed events fit below2048 without truncation or observer errors;
the counter-only NOR census is12,697. Work is23,419 returned quanta /
23,420,000 requested instructions /8,911,010 pre-instruction entries. Imports
total17,224 calls/416,577 bytes. NOR has0 completed/pending operation or delta;
execute-view repair/retry is empty. The native128×160 logo retains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.

Ignored artifacts are under `m3-context-observation-022/`. Component PASS covers
the original3001 sequential initialization calls and returns under the named
policies. The ordinary CLI manifest's generic no-task-dispatch-pass wording is
preserved; scoped entries/noninitial continuations remain separate from full
M3. No natural IRQ wakeup, Home, gameplay, durable settings, full-regression or
current packaging acceptance follows.
