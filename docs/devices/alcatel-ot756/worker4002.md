# Native4002 worker: bounded initialization and receive route

Policy `ot756-protected-nor-worker4002-interworking-idle-array-retry-v4`
adds ten original Thumb bodies and eight split ARMv4T bridges. It follows
the actual022 task entry and its initial direct services; the worker's
application/physical role remains **UNKNOWN**. No title, game, GUI, audio or
radio behavior follows from selector4002 or its software status bytes.
**CONFIRMED — BINARY / MODEL POLICY / CONTROLLED ORIGINAL FRAGMENTS.**
The272 selected cases pass across an initial run and one-case repair.
Original-reset023 executes the entry and reaches the original group-barrier
indefinite wait in eight separate observations. The initializer has not returned;
the whole run is FAIL at a later strict register write in another context.

## Actual022 entry and binary registration

The exact external raw16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Ranges are half-open, with no container offset. Lower sources use the verified
bank `[0x02800000,0x03000000)`; C labels do not grant a physical alias.

**CONFIRMED — NATIVE_RUN_WITH_HLE / STRICT_STOP:** profile record30 at
runtime `[0x03B84AAC,0x03B84ABC)`, raw `[0xB84AAC,0xB84ABC)`, contains
selector0x4002, stack bytes0x800, base0x03156D80 and priority field0x0F.
TCB22FC's original trampoline loads odd saved entry02EC09D1, then protected
fetch02EC09D0/raw6C09D0,width2, Thumb SVC, stops before execution:
`SP=0x03157578`, `LR=0x03B80EF3`, `r10=0x03156D80`, `CPSR=0x20000033`.
Its native stack is `[0x03156D80,0x03157580)`. This is the25th loaded target
but not a25th executed entry;022 has24 entry-plus-next observations.

**CONFIRMED — BINARY:** the initial task table contains parent4000 at
`[0x03B83CF0,0x03B83CFC)`, with entry03AE1329, selector4000 and word4.
It has no direct4002 entry. Original parent code03AE1328 calls wrapper03AE12F0
at03AE1372 using selector4002 and the odd entry loaded from raw literalAE1390;
the wrapper calls native03B7C3F0. The C navigation anchor is
`sub_306C09D0`, source line56015. These are static registration/call identities,
separate from the actual022 trampoline/blocked-fetch observations. Terminal
NOR mode and complete new-task ABI were not captured. See [native contexts](native-contexts.md)
for the unchanged022 whole-run failure and earlier native initialization proof.

## Original instructions and early stopping points

The worker's first PUSH uses0x14 bytes; first-PUSH retirement at02EC09D2 would
leave SP03157564. A separate `SUB SP,#0x14` at02EC09D4 makes the full0x28-byte
frame, SP03157550, before original initializer BL02EC09DA. Native STRB writes
software byte0x11 to032F3658. This is a software publication, not a host-ready
bit or evidence of a peripheral protocol.

The initializer sets up an original profile/heap reference, registers group4002
and three native endpoint records, then calls the existing original group
barrier `B5D382(0x4002,0)` through02ED1AA4. That service may schedule another
task before later setup executes. Native allocation/registration, error returns
and task switches remain instructions; the host supplies no handle or readiness
result. Endpoint stack metadata consumes an original word plus three flag
bytes; no recovered hardware meaning is assigned to those fields.

Later direct setup initializes native resource/list/message state, registers
odd callback02EC09B5, calls upper03CF08AC and clears native arrays. Registering
that original pointer does not authorize executing its uninvestigated body.
The ten listed bodies below are executable permission boundaries, not proof
that all their branches or transitive services complete.

After successful initialization, original STRB publishes software byte0x12.
Receive BL02EC09F8 reads the native u16 handle at032F4042 and reaches copied
receive1B838 through the already admitted02ED1A34 bridge, with output at
workerSP+8. Its empty path uses the original indefinite wait/scheduler routines
B6A0A8/B7FCB8/B81240. Message/type bits and actual native service returns decide
subsequent work. No message, wakeup, timer, IRQ or callback result is manufactured.

| Raw file interval | C/decompiler entry | Runtime Thumb interval | Binary role |
| --- | --- | --- | --- |
| `[0x6C09D0,0x6C0AA2)` | `sub_306C09D0` | `[0x02EC09D0,0x02EC0AA2)` | worker4002 |
| `[0x6C0AA2,0x6C0AFC)` | UNKNOWN | `[0x02EC0AA2,0x02EC0AFC)` | worker initializer |
| `[0x6C0AFC,0x6C0B5A)` | UNKNOWN | `[0x02EC0AFC,0x02EC0B5A)` | register three native endpoints |
| `[0x6C0B70,0x6C0BA2)` | UNKNOWN | `[0x02EC0B70,0x02EC0BA2)` | initialize list object |
| `[0x6C06EC,0x6C06F4)` | UNKNOWN | `[0x02EC06EC,0x02EC06F4)` | clear list links |
| `[0x6D2198,0x6D21D4)` | UNKNOWN | `[0x02ED2198,0x02ED21D4)` | register native cleanup callback |
| `[0x6D3190,0x6D31BC)` | UNKNOWN | `[0x02ED3190,0x02ED31BC)` | claim native slot |
| `[0x6D320C,0x6D3232)` | UNKNOWN | `[0x02ED320C,0x02ED3232)` | clear native arrays |
| `[0x6E67DE,0x6E680E)` | UNKNOWN | `[0x02EE67DE,0x02EE680E)` | initialize native message context |
| `[0x6E69D4,0x6E6A02)` | UNKNOWN | `[0x02EE69D4,0x02EE6A02)` | initialize native message fields |

All rows retain original protected lower-NOR backing for the fixed image's
lifetime, readable in idle ARRAY and executable only in Thumb SVC under the
exact state/width/byte guards. Only the entry C label above is separately
established here; remaining labels stay UNKNOWN rather than being calculated.
Literal pools/padding remain data. Full per-instruction call/literal and code
hash records remain ignored under `lower-native-code/native4002-worker/`.

## Bridges and existing memory-import limits

Each16-byte bridge has Thumb `[entry,entry+4)`, ARM `[entry+4,entry+12)` and
nonexecutable odd-target data `[entry+12,entry+16)`. The new bridges are:

| Raw bridge start | Runtime Thumb entry | Original odd target | Binary route |
| --- | --- | --- | --- |
| `0x6D1A44` | `0x02ED1A44` | `0x00013AB9` | work/poll service after flags |
| `0x6D1A54` | `0x02ED1A54` | `0x03B7D891` | work/poll service after flags |
| `0x6D1A74` | `0x02ED1A74` | `0x03B7D745` | work/poll service after flags |
| `0x6D1AB4` | `0x02ED1AB4` | `0x03B776CD` | initial setup/receive |
| `0x6D1AC4` | `0x02ED1AC4` | `0x03CF08AD` | initial setup/receive |
| `0x6D1C4C` | `0x02ED1C4C` | `0x00010E99` | initial setup/receive |
| `0x6EBCA4` | `0x02EEBCA4` | `0x03C8376D` | initial setup/receive |
| `0x6EBCB4` | `0x02EEBCB4` | `0x03C83655` | initial setup/receive |

Existing constructor/C000/3001 bridges retain their earlier contracts. In
particular, ED1C4C's actual raw6D1C58 literal is odd00010E99, the copied fill
import veneer. It is not odd00023C21; that target belongs to the separate,
already admitted EEB894 checked-fill bridge. The original bytes resolve this
scout-prose contradiction. Under the current memory-import caller guard, a BL
to ED1C4C is not automatically an authorized fill caller. If reached without
its own proved caller contract, it stops diagnostically. V4 adds no missing-ROM
endpoint, HLE caller relaxation or fabricated fill result.

Three new0x1000-byte pages begin at02EC0000/02ED2000/02ED3000. Other required
body/bridge pages already exist under v3. The total is89 Thumb intervals,
33 ARM intervals and18 backend pages; exact constants live in
[flash_execute.py](../../../src/ot756/flash_execute.py). The first new page
starts at the exclusive user-volume end02EC0000; existing user-data extents and
protected code/factory bounds do not change. Backendrwx supports interception
of bus command stores and is not writable RAM/code policy.
The frozen source SHA-256 is
`447ad607b62e7c5ab8a7de9f2d617563d6aa15c6308586477fea448b5af192f3`.

## Strict scope, state and pending validation

Cleanup callback02EC09B4, separate helper02EC0BA2, payload handler02EC0D46,
later message paths02EE680E/02EE6A02 and future8001 entry02EFA6FC remain
unlisted. Nonempty message predicates do not authorize those targets. There
is no direct D018/comparator/source19 producer in these ten decoded bodies;
that is not an exhaustive result for upper transitive services or other tasks.

V4 preserves exact image/NOR owner/byte identity, SVC/state/width checks,
live idle ARRAY/no command phase/no pending operation/no unfinished bus
transaction, protection, uncancellable-store restoration/invalidation,
unchanged-successor retry and public CPU `finally` repair. All18 canonical
page blobs/descriptors must validate before state adoption; changed policy
rejects v3 archives and fresh hooks bind the restored owner. See
[protected execution](flash-execute.md) for the unchanged bus/state contract.

## Focused validation and preserved repair

The first explicit selection, `worker4002-v4-focused-001`, reports
**271 PASS /1 FAIL /0 SKIP**,139.26pytest seconds(140.09host), on fingerprint
`ca5c66a1a69a19b32d51211edfae63649968fdb1e1775fbd5b5fe062d1cbd4c9`:

```powershell
$env:OT756_FIRMWARE = 'C:/firmware/OT756/TH4_010_KT18EK00_355178001642896_TH42V-3EALRU1_full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_worker4002.py tests/test_ot756_lower_initializer.py tests/test_ot756_lower_worker.py tests/test_ot756_flash_execute.py tests/test_ot756_flash.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_machine_selection.py tests/test_ot756_directory_prefix.py --junitxml=artifacts/shared/ot756-port/worker4002-v4-focused-001.xml -q
```

Its33 worker4002 checks,26 lower-initializer,34 C000,51 protected-execute,
20 NOR,36 machine,20 lifecycle,10 selection and42 directory-prefix cases
are a focused selection. The sole failure was an old assertion that
02EC0034 lacked an executable backend page; v4 intentionally needs page02EC0000.
The instruction allowlist still rejects that neighboring original PUSH.

The only repair replaces that stale descriptor assertion with an actual Thumb
branch and public `cpu.run(1)` strict-guard check, including unchanged
architectural/NOR/page/transaction state. Production source is unchanged.
`worker4002-v4-repair-001` reports **1 PASS /0 SKIP**,0.79pytest seconds
(1.4204host), on final fingerprint
`e4ad64b398933d1aa150f492995b4aa3ea6195aecf9d8f7a5e52748b0b89b61d`:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_flash_execute.py::test_exact_pages_retain_the_eight_original_constructor_bodies --junitxml=artifacts/shared/ot756-port/worker4002-v4-repair-001.xml -q
```

The repaired test file SHA-256 is
`3386e47641d69fc38a26f20bce9a98df14714a26c0309a25e8d10454ad6ee178`.
Thus272 unique current selected cases pass across the two batches; this is not
one272-pass run or a full regression. The initial FAIL report remains retained.
All eight controlled bridges stop before their original callee bodies; the
controlled prologue stops before the initializer BL. Their successful checks
do not claim native whole-worker initialization or empty-queue wait.

## Original-reset023: entry and barrier wait

**CONFIRMED — NATIVE_RUN_WITH_HLE / PASSIVE_OBSERVER:** on the final fingerprint
above, original reset reaches TCB22FC's registered entry and the following
eight boundaries, each once. Original instructions perform the stack changes,
software-byte store, profile/endpoint setup and group-barrier call.

| Observed boundary | Original PC | Native SP | Separate evidence |
| --- | --- | --- | --- |
| Before entry PUSH | `0x02EC09D0` | `0x03157578` | Saved-entry/registration/profile identities |
| First PUSH retired | `0x02EC09D2` | `0x03157564` | Original PUSH consumes0x14 bytes |
| Full local frame ready | `0x02EC09D6` | `0x03157550` | Separate SUB consumes another0x14 |
| Native status11 store retired | `0x02EC09DA` | `0x03157550` | Native byte032F3658=11 before the4-byte BL |
| Initializer entered | `0x02EC0AA2` | `0x03157550` | Original BL return LR02EC09DF |
| Initializer PUSH retired | `0x02EC0AA4` | `0x03157548` | Its separate8-byte frame |
| Group barrier entered | `0x03B5D382` | `0x03157548` | Native selector4002/argument0, LR02EC0AD3 |
| Indefinite wait entered | `0x03B7FCB8` | `0x03157530` | Original B6A0B4 call, LR03B5D3CF, r1FFFFFFFF |

The last event belongs to the group barrier, not the later receive loop.
No barrier return, initializer return, status12, copied receive1B838 candidate
or lower fill candidate is observed. In particular,023 does not reach the
remaining ED1C4C import-caller guard. The eight-stage component is **PASS**;
complete worker initialization/receive/wakeup is **NOT_RUN**. No host task,
handle, endpoint result, scheduler call or wakeup is inserted.

The whole original-reset023 run is **FAIL**, exit1, on the same unchanged source:
halfword write `0x06000800=0x0200`, original `PC=0x03BB93A0`,
`LR=0x03B45FE9`, `SP=0x0314C1E0`, Thumb SVC `CPSR=0x33`.
The existing bounded cold-power endpoint rejects this different context.
This is not an observed power-off or completed boot.

Overall there are43 initialized TCBs,55 runnable publications,84 queue entries
(one head/83 tail),42 creator returns,27 selectors and51 switch/restore paths.
All28 loaded saved entries execute with their next instructions;23 noninitial
resumes plus next instructions occur across17 started contexts. Natural IRQ
entries/causes are0; those resumes do not prove IRQ wakeup causality. C000
readiness/wait and generated-RAM execution remain unobserved. All1,242 detailed
events fit below2,048 with zero observer errors;12,697 NOR-source candidates
are a separate counter-only census.

Work is23,474 returned quanta /23,474,000 requested instructions /8,957,085
pre-instruction entries; memory imports are17,233 calls/418,809 bytes.
Completed instruction count remains unavailable. Fresh writable NOR has zero
completed/pending operation and no saved delta; execute-view repair/retry is
empty. The native128×160 logo and its projection hash are unchanged.

The new terminal timer snapshot records stored model configuration only:
9000=83,9100=8,9108=FFFF,9110=1,9114=0,9200=83,9208=FFFF,
9210/9214=0; requested clock mask800, counter751168.
It proves no timer arming, expiry or IRQ. The bounded terminal128-byte stack
snapshot does not establish its complete ABI.

Ignored artifacts are under `m3-context-observation-023/`; observer SHA-256 is
`409d940930e67e84fb6f8a10e07e2fc08e3e75a155294c59de2627096d9063ba`.
The ordinary manifest retains its generic no-task-dispatch-pass limitation;
these separate passive observations establish only their named native scope.
M3 remains partial, with no Home, game, durable-settings or current-packaging
acceptance. Full regressions remain deferred.
