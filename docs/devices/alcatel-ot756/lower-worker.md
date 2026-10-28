# C000 worker in protected lower NOR

The original task entry at `0x02EEF534` has a bounded instruction-permission
closure under policy
`ot756-protected-nor-c000-interworking-idle-array-retry-v2`.
**CONFIRMED — BINARY** identifies the initializer, direct helpers, methods owned
by the original constructors, registration and empty-queue wait path.
**MODEL POLICY:** only the listed original ARM/Thumb instructions may execute
through the protected NOR view. The current 251 selected cases pass across the
initial and repair batches below. Original-reset020 executes the C000 entry,
its initializer and an original interworking/zero-return path; the complete run
remains **FAIL** at the next unsupported import. Readiness/wait and noninitial
resumption are not observed.

This worker's physical/application role is **UNKNOWN**. Selector `0xC000` is a
native software identity; it does not identify a recovered hardware device.
No task, queue, callback, message or service result is supplied by the host.

## Entry and native019 boundary

The exact external 16 MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
All ranges here are half-open; the input has no container offset.

| Evidence | Raw file offset | Runtime address or extent | Observed fields |
| --- | --- | --- | --- |
| Task record5 | `[0xB83CE4,0xB83CF0)` | `[0x03B83CE4,0x03B83CF0)` | Entry `0x02EEF535`, selector `0xC000`, diagnostic byte `0x0C` |
| Profile record26 | `[0xB84A6C,0xB84A7C)` | `[0x03B84A6C,0x03B84A7C)` | Selector `0xC000`, stack bytes `0xFA0`, base `0x031553B8`, field `+0xC=0x21` |
| Native stack | Not file-backed | `[0x031553B8,0x03156358)` | Native019 SP `0x03156350` |

**CONFIRMED — BINARY:** the profile root at `0x03B84B7C` names table
`0x03B848CC`, 42 records of 16 bytes. The stack extent above follows the actual
record, not another handset's constants. These data records have no separately
established C entry labels.

**CONFIRMED — NATIVE_RUN_WITH_HLE / STRICT_STOP:** native019 restores TCB
`0x1BFC` and its original trampoline loads the odd saved pointer `0x02EEF535`.
The next fetch stops at `0x02EEF534`, raw `0x6EF534`, width2, Thumb SVC,
LR `0x03B80EF3`, SP `0x03156350`, CPSR `0x20000033`. This is the seventh
saved-entry load but only six saved-entry-plus-next-instruction pairs executed
in that run. No C000 entry instruction executes in019. The terminal NOR mode
was not captured. See [native contexts](native-contexts.md) for the unchanged
whole-run failure and [status](OT756_STATUS.md) for M3's partial acceptance.

## Original instruction closure

The entry calls initializer `0x02EEF4A2`, original native group-state services
and loop `0x02EEF350`. The initializer sets up selector `0xC000`/`0xC001`
subobjects, queue storage, the current-selector field at `0x033C11BC`, two
constructed objects and 32 six-byte records. Three of its service bridges
target original `MOVS r0,0; BX LR` instructions; this is executable binary
behavior, not a host successful-getter policy. Native message receive/free,
registration and group operations remain original instructions.

The new Thumb bodies are recorded below. The C column contains labels actually
located in the supplied C; an absent label stays UNKNOWN. The executable source
of truth is `CODE_RANGES` in [flash_execute.py](../../../src/ot756/flash_execute.py).
All rows use original protected lower-NOR backing for the supported image's
lifetime, with read permission in idle ARRAY and guarded Thumb SVC execution.
The raw/runtime relationship is verified for this lower-bank mapping; C labels
do not authorize another alias.

| Raw file interval | C/decompiler label | Runtime Thumb interval | Binary role |
| --- | --- | --- | --- |
| `[0x6EE994,0x6EE9B2)` | `sub_306EE994` | `[0x02EEE994,0x02EEE9B2)` | object table lookup |
| `[0x6EE9B2,0x6EEA28)` | `sub_306EE9B2` | `[0x02EEE9B2,0x02EEEA28)` | object initializer |
| `[0x6EEA28,0x6EEA4C)` | `sub_306EEA28` | `[0x02EEEA28,0x02EEEA4C)` | native message dispatch check |
| `[0x6EEA4C,0x6EEA88)` | `sub_306EEA4C` | `[0x02EEEA4C,0x02EEEA88)` | pending queue unpack |
| `[0x6EEA88,0x6EEAF2)` | `sub_306EEA88` | `[0x02EEEA88,0x02EEEAF2)` | empty queue prewait |
| `[0x6EEB62,0x6EEB88)` | `sub_306EEB62` | `[0x02EEEB62,0x02EEEB88)` | linked slot lookup |
| `[0x6EEB88,0x6EEBE6)` | `sub_306EEB88` | `[0x02EEEB88,0x02EEEBE6)` | linked native registration |
| `[0x6EF306,0x6EF310)` | `sub_306EF306` | `[0x02EEF306,0x02EEF310)` | initializer wrapper |
| `[0x6EF310,0x6EF350)` | `sub_306EF310` | `[0x02EEF310,0x02EEF350)` | native message wait |
| `[0x6EF350,0x6EF378)` | `sub_306EF350` | `[0x02EEF350,0x02EEF378)` | worker loop |
| `[0x6EF39A,0x6EF3BC)` | `sub_306EF39A` | `[0x02EEF39A,0x02EEF3BC)` | queue object init |
| `[0x6EF3C2,0x6EF3EE)` | `sub_306EF3C2` | `[0x02EEF3C2,0x02EEF3EE)` | queue nonblocking poll |
| `[0x6EF484,0x6EF4A2)` | `sub_306EF484` | `[0x02EEF484,0x02EEF4A2)` | group setting |
| `[0x6EF4A2,0x6EF534)` | `sub_306EF4A2` | `[0x02EEF4A2,0x02EEF534)` | worker initializer |
| `[0x6EF534,0x6EF57E)` | `sub_306EF534` | `[0x02EEF534,0x02EEF57E)` | actual worker entry |
| `[0x6EF5B4,0x6EF5E8)` | `sub_306EF5B4` | `[0x02EEF5B4,0x02EEF5E8)` | selector object init |
| `[0x6EF61A,0x6EF65A)` | `sub_306EF61A` | `[0x02EEF61A,0x02EEF65A)` | selector c000 subobject |
| `[0x6EF65A,0x6EF698)` | `sub_306EF65A` | `[0x02EEF65A,0x02EEF698)` | selector c001 subobject |
| `[0x6EF76A,0x6EF79E)` | `sub_306EF76A` | `[0x02EEF76A,0x02EEF79E)` | 32 record native init |
| `[0x6EFADC,0x6EFAE8)` | `sub_306EFADC` | `[0x02EEFADC,0x02EEFAE8)` | object0 registration method |
| `[0x6EFB3C,0x6EFB56)` | `sub_306EFB3C` | `[0x02EEFB3C,0x02EEFB56)` | native diagnostic set |
| `[0x6EFB56,0x6EFB6C)` | `sub_306EFB56` | `[0x02EEFB56,0x02EEFB6C)` | native diagnostic clear |
| `[0x6EFB6C,0x6EFB86)` | `sub_306EFB6C` | `[0x02EEFB6C,0x02EEFB86)` | native diagnostic fields |
| `[0x6EFDEC,0x6EFE00)` | `sub_306EFDEC` | `[0x02EEFDEC,0x02EEFE00)` | heap api getter |
| `[0x6EFE24,0x6EFE46)` | `sub_306EFE24` | `[0x02EEFE24,0x02EEFE46)` | native message free |
| `[0x6F33EC,0x6F33F0)` | UNKNOWN | `[0x02EF33EC,0x02EF33F0)` | status one method |
| `[0x6F33F0,0x6F33F2)` | UNKNOWN | `[0x02EF33F0,0x02EF33F2)` | no op method c |
| `[0x6F33F4,0x6F33F6)` | UNKNOWN | `[0x02EF33F4,0x02EF33F6)` | no op method 8 |

The eight earlier constructor bodies remain listed separately in
[protected NOR execution](flash-execute.md). Together with the bridge Thumb
prefixes below, v2 lists 57 Thumb intervals and 21 ARM intervals in six backend
pages: `0x02ED1000`, `0x02EEE000`, `0x02EEF000`, `0x02EF1000`, `0x02EF2000`
and `0x02EF3000`, each size `0x1000`. Page backing does not grant execution to
unlisted bytes.

## ARMv4T bridges and constructor-owned methods

Each of these 21 original 16-byte bridges has verified Thumb `BX PC`/NOP in
`[entry,entry+4)`, ARM `LDR ip`/`BX ip` in `[entry+4,entry+12)`, then a
nonexecuted odd target word in `[entry+12,entry+16)`. The table gives separate
raw and execution addresses. `ARM_CODE_RANGES` admits only the ARM pair in
ARM SVC, width4 and four-byte alignment. Thumb execution of that pair and
execution of target words/padding remain strict.

| Raw bridge start | Runtime Thumb entry | C/decompiler label | Original odd target |
| --- | --- | --- | --- |
| `0x6D1A34` | `0x02ED1A34` | `sub_306D1A34` | `0x0001B839` |
| `0x6D1A64` | `0x02ED1A64` | `sub_306D1A64` | `0x0001B975` |
| `0x6D1A84` | `0x02ED1A84` | `sub_306D1A84` | `0x03B7CEF5` |
| `0x6D1A94` | `0x02ED1A94` | `sub_306D1A94` | `0x03B7D3E1` |
| `0x6D1AA4` | `0x02ED1AA4` | `sub_306D1AA4` | `0x03B5D383` |
| `0x6D1AD4` | `0x02ED1AD4` | `sub_306D1AD4` | `0x03B7D5ED` |
| `0x6D1AE4` | `0x02ED1AE4` | `sub_306D1AE4` | `0x03B7BF4D` |
| `0x6D1AF4` | `0x02ED1AF4` | `sub_306D1AF4` | `0x03B7DC95` |
| `0x6D1BAC` | `0x02ED1BAC` | `sub_306D1BAC` | `0x03B5CD71` |
| `0x6D1CB4` | `0x02ED1CB4` | `sub_306D1CB4` | `0x03B6AD83` |
| `0x6D1D5C` | `0x02ED1D5C` | `sub_306D1D5C` | `0x0001B5A1` |
| `0x6F2FFC` | `0x02EF2FFC` | `sub_306F2FFC` | `0x03B5D7D1` |
| `0x6F300C` | `0x02EF300C` | `sub_306F300C` | `0x03B5D83B` |
| `0x6F302C` | `0x02EF302C` | `sub_306F302C` | `0x03B7C189` |
| `0x6F303C` | `0x02EF303C` | `sub_306F303C` | `0x03B7BEED` |
| `0x6F304C` | `0x02EF304C` | `sub_306F304C` | `0x03B7CF75` |
| `0x6F305C` | `0x02EF305C` | `sub_306F305C` | `0x03B7D335` |
| `0x6F306C` | `0x02EF306C` | `sub_306F306C` | `0x03B5D2A1` |
| `0x6F307C` | `0x02EF307C` | `sub_306F307C` | `0x03B5D30F` |
| `0x6F308C` | `0x02EF308C` | `sub_306F308C` | `0x03B5D401` |
| `0x6F309C` | `0x02EF309C` | `sub_306F309C` | `0x03B7BE7D` |

The bridge at `0x02EF2FFC` crosses a backend page: its ARM pair starts at
`0x02EF3000`. Its containing page is needed for original interworking, not a new
physical mapping or a whole-page instruction allowlist. Copied low targets
retain their independently proved scatter identity and lifetime.

**CONFIRMED — BINARY:** the original constructors store vtables `0x02EF3354`
and `0x02EF3368` in objects `0x033C105C` and `0x033C1074`. Both relative `+4`
methods resolve to odd `0x02EF33ED` (`MOVS r0,1; BX LR`), so the unchanged
constructor state avoids the conditional status2 recursion. Relative `+8`
methods resolve to odd `0x02EF33F5` (`BX LR`). Object0 relative `+0xC` selects
odd `0x02EEFADD`, whose original code reaches linked registration
`0x02EEEB88`; object1 selects odd `0x02EF33F1` (`BX LR`). The vtables and
pointer table `[0x02EF3408,0x02EF3410)` remain nonexecutable data.

These resolutions use original constructor instructions and immutable table
words. Native019 did not capture the current RAM vtable words; it does not prove
that the methods or registration executed. Worker argument literal
`0x02EEF588=0x033C11AC`, loop literal `0x02EEF378=0x033C11A8` and selector
literal `0x02EEF37C=0x033C11BC` are separate fields.

## Strict limits and lifecycle

The promoted loop may reach copied native receive `0x1B838` on the empty-queue
route. No queue result or wakeup is forced. Nonempty-payload targets
`0x02EEF0E2`, `0x02EEF1E2`, `0x02EEFA26` and status2/recursive targets
`0x02EEEC50`, `0x02EEED24`, `0x02EEEFA6` remain unlisted. Other worker
initializers `0x02ECA998` and `0x02EE05F6` remain unpromoted. Reaching a branch
to an excluded target stops diagnostically; the decoded call graph is not a
claim that every branch is supported.

V2 retains exact image/backing ownership, live idle ARRAY/no command phase/no
pending operation/no common bus transaction, byte identity, original NOR
protection and the uncancellable-store repair/retry contract. Public CPU calls
still repair in `finally`; no successor instruction may consume command bytes.
All six protected page blobs and mapping descriptors are validated before a
restored machine is adopted. The changed execute policy rejects older-policy
states; fresh hooks bind to the restored NOR owner. See
[bus coherence and restoration](flash-execute.md).

Detailed body/veneer hashes, literal records and the019 register capture are
ignored investigation evidence under `lower-native-code/`; source-derived
payloads remain outside commits. V2 controlled execution and restoration
checks pass within the selection below; native020 separately passes only the
entry/interworking/initializer boundaries recorded below. Full regressions
remain deferred. Native IRQ/wake/resumption, generated-RAM execution, Home, games and
durable native settings remain unproved; M3 is partial.

## Focused validation and fixture-only repair

The first selection is **250 PASS / 1 FAIL / 0 SKIP**, 209.85 s, unchanged
fingerprint `32716936ec14792bc7473407397d986bf48c554d63d49f4a18a07108ba1e871c`.
It includes 34 new lower-worker, 51 protected-view, 20 NOR, 36 machine,
20 lifecycle, 10 selection, 59 copied-data, two native IRQ-dispatch and
19 targeted memory-import cases. The one failure is the synthetic permission
helper's register-write order: writing an even PC after setting Thumb CPSR
changed the engine context to ARM before the guard call. Actual original
interworking, command repair/retry, restoration and previous-view cases pass.

With `OT756_FIRMWARE` set to the exact supported external image, the recorded
initial command is:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler `
  tests/test_ot756_lower_worker.py `
  tests/test_ot756_flash_execute.py `
  tests/test_ot756_flash.py `
  tests/test_ot756_machine.py `
  tests/test_ot756_startup_lifecycle.py `
  tests/test_ot756_machine_selection.py `
  tests/test_ot756_copied_data.py `
  tests/test_ot756_irq_dispatch.py `
  tests/test_ot756_rom_library.py::test_state_roundtrip_retains_helper_ownership_and_rejects_foreign_policy `
  tests/test_ot756_rom_library.py::test_nor_source_must_fit_the_exact_array_extent `
  tests/test_ot756_rom_library.py::test_nor_exclusive_end_is_the_separate_ordinary_main_ram_source `
  tests/test_ot756_rom_library.py::test_nor_source_never_bypasses_status_busy_suspended_or_foreign_ownership `
  tests/test_ot756_rom_library.py::test_nor_source_history_and_exact_owner_roundtrip_without_persistence `
  tests/test_ot756_rom_library.py::test_backing_cache_is_omitted_and_recreated_for_the_fresh_restored_owner `
  --junitxml=artifacts/shared/ot756-port/protected-worker-v2-focused-001.xml `
  -q
```

The fixture-only repair establishes the final CPSR after the PC write. It does
not change a production guard, interval, native opcode, expected permission or
assertion. All 15 cases using that helper then pass, **0 SKIP**, 4.00 s,
unchanged final fingerprint
`709e756a471d4d129d5e7b6fbe12b2df26e93c6dc3d65ba941a6a9276d2723ad`:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler `
  tests/test_ot756_lower_worker.py::test_exact_state_intervals_leave_every_veneer_literal_and_other_code_unlisted `
  tests/test_ot756_lower_worker.py::test_worker_permission_guard_rejects_other_states_data_and_unproved_bodies `
  --junitxml=artifacts/shared/ot756-port/protected-worker-v2-repair-001.xml `
  -q
```

Both report sets remain under ignored `artifacts/shared/ot756-port/`, named
`protected-worker-v2-focused-001` and `protected-worker-v2-repair-001`.
Only `tests/test_ot756_lower_worker.py` changes between them: SHA-256
`5a397d82774aa0676daf5bd90f15804ca3e67bad518561009cc684bdc124da65` becomes
`8e00ecbdd812d0b6e4cc930df4daf00b9ab735e5be1a385f5b9d506482ec4679`.
Production `flash_execute.py` remains SHA-256
`e3396b47dcc9c87f5b983574585d47f3de8ae5956753b66dc392e257196fa2ee`;
all other recorded production/test hashes are unchanged.

The **current 251 selected cases pass across these batches**, with the repaired
15 replacing their earlier outcomes. This is not a single 251-pass invocation
or full repository regression. Controlled original veneer/vtable calls are
routine fixtures, not original-reset worker execution or a complete M3 pass.
Native020 separately confirms entry/interworking/initializer return below;
readiness, wait and noninitial resume remain unobserved.

## Original-reset020: entry and initializer, then another strict import

**CONFIRMED — NATIVE_RUN_WITH_HLE / PASSIVE_OBSERVER:** unchanged final
fingerprint `709e756a471d4d129d5e7b6fbe12b2df26e93c6dc3d65ba941a6a9276d2723ad`
continues from original reset with fresh writable NOR, startup source16/contact
and32 virtual counter ticks per returned opportunity. The independently
captured pre-instruction boundaries are:

| Original boundary | Separate observation |
| --- | --- |
| `0x02EEF534` | Candidate before first PUSH: TCB1BFC, SP03156350, LR03B80EF3, original profile/entry identities |
| `0x02EEF536` | First PUSH retired; SP03156348, before original four-byte initializer BL |
| `0x02EEF4A2` | Original initializer entered with native return LR02EEF53B |
| `0x02EF303C` | Original Thumb bridge candidate, native SP03156340/LR02EEF4A9 |
| `0x02EF3040` | Original `BX PC` entered ARM SVC, before the ARM literal load |
| `0x02EF3044` | ARM literal load retired, `ip=0x03B7BEED`, before original `BX ip` |
| `0x03B7BEEC` | Original upper-ROM Thumb `MOVS r0,0` entered |
| `0x03B7BEEE` | Original MOVS retired, `r0=0`, before native `BX LR` |
| `0x02EEF4A8` | Native stub return reached in Thumb SVC with SP03156340 |
| `0x02EEF53A` | Original initializer POP returned with SP03156348; readiness call has not returned |

Each boundary occurs once and has matching original bytes, state and prior
instruction; no observer error occurs. The upper zero-return instruction and
its flags execute natively. There is no host service-return or task/queue
replacement. The return at02EEF53A establishes the completed initializer, not
completion of the following readiness service or whole worker loop.

The observer records37 distinct initialized new TCBs/runnable publications,
71 ready-queue entries (one head/70 tail links),36 public creator returns and
seven ready-queue selector entries. Nine native switch/save/restore/trampoline/
saved-entry paths have nine distinct executed saved entries and nine following
instructions. First entries are separated from repeat entry-address visits;
there is no noninitial saved-frame resume event. The initial creator remains
unfinished. C000 readiness return, group/context returns, queue-loop entry and
native wait are **NOT_OBSERVED**, not successful wait/wakeup coverage. Natural
IRQ/pending-list publication and generated-RAM entry remain unobserved.

All672 events fit below the1024-event cap, with zero observer errors. The earlier
five lower constructors, native RAM copy, four hash finalizers/transforms,
loader return and two copied-data returns recur. Whole020 is **FAIL**, exit1,
at the still-strict original copy8 veneer `PC=0x10E8E`, `LR=0x15D2B`,
`SP=0x03158CE8`, `CPSR=0x33` (Thumb SVC), with destination `0x0300E4B4`,
source `0x0304F4A0`, count0 and target `r3=0x0400E769`. This caller's zero-copy
contract is unproved; the guest output/return is not forced. Its128-byte
terminal stack capture is explicitly an incomplete ABI, not a new guard.

Work is22,079 returned quanta /22,080,000 requested instructions /
8,475,057 pre-instruction entries; completed instructions remain unknown.
Imports total16,228 calls/324,460 bytes, including the unchanged12,680
NOR-source candidates. Natural IRQ entries/causes are0, and protected-view
repair/retry is empty. NOR has no completed operation, pending operation or
saved delta. The native128×160 logo remains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.

Ignored artifacts live under `m3-context-observation-020/`. The ordinary CLI
manifest retains its generic no-task-dispatch-pass limitation; the passive
observer establishes only the scoped paths above, not a complete M3 acceptance.
The [status](OT756_STATUS.md) remains M3 PARTIAL; Home, games, durable settings,
full regression and current packaging acceptance are not claimed.
