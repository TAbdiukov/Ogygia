# Alcatel OT-756

## Status and scope

This is an **incomplete instruction-level bring-up**, not a playable phone port.
Original reset, scatterload/clear, banked stack initialization and entry to the
native kernel execute on the shared ARM/Thumb engine. Original startup now
produces a headless LCD capture of the ALCATEL logo through native display
instructions and an explicit virtual logical projection. Native queues now select initialized
tasks and all43 observer-recorded created contexts enter through original
context restore/trampoline plus a next instruction;53 noninitial frame resumes
also continue. The C000 initializer, two directory
operations and six native3001 initializers return; worker4002 executes its
entry and reaches the original group-barrier indefinite wait. Its initializer
has not returned. Native1007 auxiliary configuration/cache/callback work and
both wrapper returns complete. Native8001 entry/list/heap/barrier stages are
observed. A separate corrected-observer run accepts its barrier wait and bounded
8002 filesystem progress. Native027 completes seven original alarm-programming
stages under explicit virtual policy, then8002's initializer returns/barrier entry;
Native033's scoped byte-lane assists let original instructions complete144
boot-metadata NOR operations and11 requests' native queue retirements, then
stop on an unimplemented halfword MMIO read. Independent035 loads only those
completed NOR deltas into a new reset session and passes the native command012B
stored-control RMW through original POP and followup timer call. It exhausts
its budget polling a zero native flag, with IRQ/causes0. Seven of nine EC40
caller families execute; EE5D/EEF3 remain unobserved. Startup barriers are still incomplete.
The prior budget run and its observer error remain preserved; no boot pass follows.
Native043 passes the scoped M3 scenario: a timer IRQ reaches original deferred
work, native waiter resumption, callback/free/poll and architectural IRQ return.
Supporting IRQ contracts have an unchanged source closure. Full G1 regression
is deferred; Home, interactive input, games and settings remain unproved.
The separate [opt-in source1 diagnostic](frame-clock.md) has81 new plus190
retained selected checks PASS after a model-only saved-count repair. Fresh
original-reset036 executes the original vector, handler, first status load and
shadow store under its explicit1024-tick virtual cause. Whole036 FAILS at the
strict6006004 read; no final ACK poll, full handler return or task wake follows.
The new [coherent frame snapshot](frame-snapshot.md) has34 focused plus101
retained current checks PASS after a fixture-only in-service mask repair.
Original-reset037 then retires both reads, native cache1/flag2→0 and wrapper
return under virtual FN1, before strict6006014=0 at176BE. The18-bit write is
not accepted; complete timer service, final ACK poll and wake remain unproved.
The separate [disabled18](deadline-timer.md)/[known-disabled25](queued-timer.md)
contracts have201 selected checks PASS. Native038 completes both empty pairs,
known25 readback and sampled original handler POP→214, then FAILS at the first
active25 write601C=9. This establishes scoped disabled operation and handler
return under virtual policy, not expiry, callback/task wake, startup release or
complete M3. The current increment is held for milestone acceptance.
The [active queued25/source0 increment](source0-timer.md) has390 OT756 plus22
shared/existing-device synthetic IRQ checks PASS on one unchanged tree.
Seeded original-reset039 accepts native low9/high0 and updater POP; deadline
1031296 is later than finalticks1021120. WholeFAIL at strict halfword06000800=
0080/PC03B429EE occurs before source0 service, deferred callback or causal wake.
M3 stays partial and the milestone-only commit requirement remains in force.
The subsequent [source1 command80 component](frame-power.md) has127 selected
checks PASS on cbb5e0c2…. Observation040 stops on a passive-emitter field
collision, with no final guest outcome or command80/M3 proof. Separate041
observes native command80/flag/delay/gate/POP, then the source0→source19→1003
resume/callback/free/1002-poll chain. Whole041 FAILS at a later frame-snapshot
caller, PC03B72062/LR03B5CFB5. Two passive return-site predecessor expectations
are preserved; the scoped chain is observed, while production scenario checking
and current supporting IRQ contracts remain pending. M3 stays partial.
The preceding412 selected checks and039 result remain historical a75c… evidence.
The [production native-M3 scenario](native-m3.md) now **PASSES** on fresh-NOR043,
with99 current host/tool checks and20 earlier supporting contracts whose
hardware/test closure is unchanged. All eight native criteria pass. The
pre-instruction diagnostic boundary is STOPPED0/`native_m3_observed`, with no
guest-completion status. Composite M3 passes under the named virtual policies;
G1 remains deferred and this is not Home. Historical042 still FAILS on ten
mislabelled getter returns; its failed journal is never relabelled as043.
The supplied decompiler C is investigation evidence only; it is never compiled.

The new [v5 protected-tail execute policy](flash-execute.md#v5-virtual-permission-contract)
permits original ARM/Thumb bytes throughout the existing protected lower-NOR
tail under explicit virtual permissions. Exact image/idle-ARRAY/store-repair,
MMIO and memory-import guards remain. Its351 selected checks pass with zero
skips. The new [free-counter alarm](free-counter-alarm.md) has225 selected checks
PASS and scoped original-reset027 programming proof. The separately guarded
[NOR byte lanes](nor-byte-tail.md) preserve196 v1 checks/028 proof; v2 has53
affected checks PASS plus118 unchanged risk checks on its prior tree, with the
initial167PASS/4FAIL fixture result retained. Native029 completes the bulk
writer/seven total NOR operations. Historical pre-repair030 adds new/old markers
and first-request retirement, then FAILS at54A/next odd-target count1 request.
The current v6 contract has58 focused plus273 retained checks PASS
on unchangedba1006d1… and native033 evidence for128 CPU effects,
144 completed NOR operations and11 count/free/return sequences. Detailed tail
captures hit their cap; all128 scalar policy events remain in the bounded trace.
V5's273 selected checks/native032, V4's223 selected
checks/native031 and V3's99
coherence checks and historical170/native030 retain their separate identities.
The default-route runs do not establish expiry or IRQ wakeup; opt-in036's
native IRQ entry is the separate partial diagnostic described above.
026's earlier D018 stop and025's BUDGET_EXHAUSTED evidence/error remain
preserved. No Home or IRQ acceptance follows.
The original ROM contains the identified GulosTale MIDlet and executable frame,
input and cleanup callbacks; native VM/game execution remains NOT_RUN.

The supported external raw image is 16,777,216 bytes, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Other images are rejected. Filenames and extensions do not authorize execution.
Automatic selection is disabled. An exact OT-756 image selected as another
registered model fails before launch; unrecognized images retain the existing
loader behavior. A modified/unsupported OT-756 image must not be assumed safe
for any other model's loader.

## Run and configuration

From the repository root, with the documented Python environment installed:

```powershell
$env:OT756_FIRMWARE='C:\external-firmware\ot756.bin'
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --fresh-nvram --output artifacts/devices/alcatel-ot756/reset-check --stop-at RUNTIME_RELOCATION --max-quanta 10000
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --fresh-nvram --output artifacts/devices/alcatel-ot756/kernel-check --stop-at KERNEL_ENTRY --max-quanta 10000
```

These stop at their named milestones. Exit zero does not establish a later
milestone. Without a power-on input profile, the current cold baseline follows
the native no-admission path to `POWER_OFF`. A named OFF stop establishes that
shutdown route, rather than startup/Home. See [startup inputs](startup-inputs.md)
for the separate physical-contact investigation profile.
Exit 1 is a diagnostic, 2 is budget exhaustion, and 130 is interruption.
`RESET_VECTOR` denotes reaching the original reset vector instruction;
`RESET_HANDLER` establishes its native transfer. `RUNTIME_RELOCATION` verifies
all copied ranges and native clear ranges before later setup changes them.
`KERNEL_ENTRY` denotes entry only, not initialized tasks or scheduler dispatch.

For the native startup LCD frame, save this explicit JSON profile outside
committed inputs, for example as `C:\external-config\ot756-startup.json`:

```json
{"machine":"alcatel-ot756","startup_latch":16,"hold_startup_contact":true,"counter_ticks_per_opportunity":32}
```

Then run the named capture gate:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario lcd-startup --config C:\external-config\ot756-startup.json --output artifacts/devices/alcatel-ot756/lcd-startup --max-quanta 10000
```

This scenario enables LCD capture and stops at `LCD_STARTUP_FRAME`; inspect
`lcd.png`, `summary.json`, `run-manifest.json` and `milestone-report.json` under
the selected output folder. The 32 raw ticks per returned CPU opportunity are
virtual diagnostic timing. The startup contact is held through native checks
and released at observed admission. The captured pixels come from original
instructions; logical LCD wrapping and RGB channel projection remain virtual
policy, with physical panel orientation/wiring UNKNOWN. This gate establishes
the startup frame, not Home or interactive menus.

To continue original startup beyond that capture boundary, use a fresh isolated
output directory and omit the named stop:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --config C:\external-config\ot756-startup.json --fresh-nvram --output artifacts/devices/alcatel-ot756/startup-continuation --max-quanta 60000 --lcd-capture
```

The latest original-reset diagnostic033 rejects halfword read06004008 at native
PC03B726C6/LR03B726B9/SP0314F558/CPSR40000033, after144 NOR
operations and11 request retirements. That historical run supplied no readback
value. The new [stored mailbox-control RMW](mailbox-control.md) has54 new and73
retained selected checks PASS. Observation034 was STOPPED before mailbox
evidence; independent035 starts from reset with only completed033 NOR deltas
and no CPU/RAM state restored. Its nine mailbox stages pass, but the whole
run is BUDGET_EXHAUSTED exit2 at native flag wait03CD6736, with no IRQ or
delivery observed. No Home or later boot result follows. Earlier smaller-budget runs can
exhaust work during initialization.
Consult [status](status.md) for the tested source and exact stop. Exit 1 remains
a diagnostic failure; exit 2 remains budget exhaustion. Neither establishes
Home, and a captured startup logo does not change that result.

The profile accepts `machine`, `quantum`, `virtual_reset_remap`, `rom_library_hle`,
`virtual_revision_id`, `hold_startup_contact`, `startup_latch`,
`reset_cause`, `counter_ticks_per_opportunity`, `virtual_startup_sample` and
`virtual_periodic_clock`;
unknown fields and wrong types fail. The default quantum is
1,000 requested instructions, a diagnostic budget with no physical MHz meaning.
The startup latch defaults to virtual cold zero; optional `0x10` is an explicit
virtual source choice, without an automatic startup-key admission claim.
Reset cause bit zero defaults to one as a virtual cold-reset policy, separately
from that latch. The free counter advances one raw tick per returned CPU
opportunity by default; this explicit diagnostic policy is neither a completed
instruction count nor a physical work/clock ratio. Timer-bank status/countdown
and bank IRQs remain unsupported. The new bounded free-counter/source7 alarm
uses explicit virtual staging/ACK policy;225 selected checks pass and native027
completes original programming. Natural expiry/task wakeup remain unproved.
Host elapsed timing is unavailable. OT-715 polling/odd-load/store assists and
factory substitutions are never enabled for this model.

`rom_library_hle` defaults to `true`. It enables guarded virtual byte fill/copy
and halfword move contracts at three original copied import veneers. The
missing `0x0400xxxx` instructions do not execute. Set it to `false` in a JSON
file passed to `--config` to reproduce the original unmapped-library stop.
See [ROM-library contracts](rom-library.md) for binary evidence, guards and
the separate virtual ABI policy. Other imported services remain unavailable.

`virtual_revision_id` defaults to decimal `8387` (`0x20C3`), one of two
identifiers explicitly recognized by original code. This is a selected virtual
board variant; the physical factory identifier is UNKNOWN. Decimal `4163`
(`0x1043`) selects another recognized branch, including an unverified timing
window later in startup. JSON `null` restores a strict unresolved-identity stop.
The [serial and board evidence](serial-evidence.md) separates these choices from
observed instructions and hardware facts.

`virtual_startup_sample` defaults to `true`, selecting a bounded delayed
command-80 completion and type-one/payload-zero sample for one original startup
caller. These are virtual inputs; physical hardware values are UNKNOWN. Setting
it to `false` restores a strict diagnostic at that caller. See
[platform services](platform-services.md) for its guards and validation limits.

## Controls and host features

Only headless diagnostics and native LCD captures are exposed. A window, interactive host keys, direct
typing, SIM, audio, AT, radio and ordinary power-key shutdown are unavailable.
The cold no-admission shutdown route and a polling-only contact matrix are
implemented separately. AT channel discovery
returns no channels; endpoint requests fail clearly. No OT-715 controls, games,
language instructions, Cyberpoint option or media paths are imported.

| Service | Implemented scope | Unavailable or unverified |
| --- | --- | --- |
| CPU/bootstrap | Original reset, native relocation/clears, banked stacks, initialized tasks, native ready queues and first task dispatch; controlled native IRQ/return fixture | Natural IRQ wake/resumption and Home |
| Resources | Native reset-path open/get/close and essential startup, metadata inspection and ABI fixtures | Unconsumed catalogue paths; native public length API remains fixture-only |
| IRQ/time | Counted gate, owned causes, native vector delivery boundary, coherent free counter | Native timer IRQ/wake, calibrated clocks, FIQ routing |
| Serial transport | Guarded native channel-1 TX loop; initial E0/F0/twelve-EA errors and two proven synchronous API caller/control pairs with native cleanup | Physical protocol/peer, successful RX and other API callers |
| Platform initialization | Native reset-to-E2/sample startup under bounded E2 and delayed virtual type-one/payload-zero policies | Physical identity/readings, IRQ11 causes and acknowledgement |
| External port | Exact startup configuration RMW and virtual unavailable input; native error return and continuation observed | Physical peripheral identity, commands, uploads, replies and IRQ10 service |
| NOR | Selected status protocol, protected volume, completed-operation deltas | Native filesystem/settings persistence acceptance |
| State/reset | Diagnostic round trips, committed NOR retained on reset, native cold no-admission OFF | Active menus/gameplay and ordinary power-key shutdown |
| Display/input | Guarded virtual LCD probe, native startup capture, tagged 16/18-bit GRAM with virtual logical projection; polling contacts and native startup admission | Window, keypad IRQ acknowledgement and interactive menus; physical panel wiring |
| SIM/audio/AT/radio/typing | Clear unavailable behavior; no AT channels | All handset service routes |

The independent default storage identity is `ot756.nv` under the selected output
directory. The selected native status-register software family and volume
`[0x02800000,0x02EC0000)` are implemented with 54 × 128 KiB sectors. Metadata,
factory records and code remain protected. Program/erase uses explicit virtual
completion ticks; only completed operations atomically persist image-bound NOR
deltas. Native identification/CFI queries remain unavailable. The current boot
stops before native settings writes; storage primitive tests do not pass settings
persistence. See [storage evidence](storage-evidence.md).

`--fresh-nvram` ignores existing deltas for the selected diagnostic baseline;
ordinary reset retains committed deltas. `--read-only-nvram` permits loading
existing deltas and reports native errors for guest program/erase requests.
It does not manufacture successful native filesystem initialization.

The model owns a version-2 adapter for diagnostic save/load through the shared
state container. It covers CPU banks, mapped RAM, remap phase, pending NOR,
committed sectors, import history, pending serial/power work, physical contacts,
LCD controls/wire history, raw 16/18-bit cells and format tags, logical cursor,
projection validity, pending paired sample and current board state; host hooks
are reconstructed. Restoring a partial pixel pair does not complete its transfer.
Original protected NOR/calibration bytes and policy
identity are checked before accepting a replacement. Coverage before/after
scatterload does not establish save/load during native menus or gameplay.

## Validation and limitations

Use `scripts/validate_ot756_milestones.py` with `--scenario reset` and a named
`--output` folder for a repeatable M1 gate. `startup-admission` accepts the
explicit `--config` profile documented in [startup inputs](startup-inputs.md);
`cold-off` checks the separate default no-admission shutdown route. `lcd-startup`
checks the original startup frame with the explicit profile above.
`all-supported` currently runs only
that reset scenario and explicitly lists later scenarios as NOT_RUN.
`cold-home` runs until the current diagnostic/budget and reports failure until
native Home is actually validated. Menu/game/persistence/lifecycle scenarios
report NOT_RUN instead of reusing reset success.

`scripts/inspect_ot756.py` reports all eight vectors and key-table metadata.
`scripts/inspect_ot756_resources.py` follows bounded native record links and
reports metadata without dumping private field contents. Production modules
depend on neither the supplied C nor the external vector scanner.

Tests use external `OT756_FIRMWARE`; unset means SKIP, while a configured missing
or wrong image fails. The focused HLE checkpoint configures the locally
available LG and OT-715 images as well as OT-756. The historical lower-initializer
selection passes239 cases with zero skips. Original reset022 independently
confirms the six sequential native3001 initialization calls and returns. It
executes24 first entries and17 noninitial frame continuations, then stops
before the25th loaded task entry can execute. These are not41 distinct task
starts or proof of IRQ wakeup. Later031 has41 first entries and49 noninitial
resumes across32 contexts, with natural IRQ/causes still0. Historical v4
passes203 focused plus20 disjoint lifecycle checks on its unchanged tree.
Current v6 passes58 new plus273 retained cases in two batches. Its144
boot-metadata NOR operations and11 request retirements do not pass
Home, native settings or NOR-only cold restart. The operator
postponed full regressions for this checkpoint and the
next milestone. Remaining conditional skips
cannot establish coverage of their skipped scenarios.
See [milestones and validation](status.md) for exact commands, results and blockers.

An independent persistence validation procedure remains an acceptance test to
implement: cold process A must change a native setting, retire its native queue
and complete protected NOR operations; process B must cold boot from the external
image plus only process A's saved deltas, with no fresh flag or save-state load,
and read that setting natively. No successful procedure is claimed today.

## Evidence index

- [Reset, vectors and mapping](reset-evidence.md).
- [Resource ABI and native record inventory](resources.md).
- [Native bootstrap context observations and startup continuations](native-contexts.md).
- [Bundled GulosTale identity and original VM callbacks](games-evidence.md).
- [IRQ gate and owned causes](irq-evidence.md).
- [Native interrupt-initializer configuration pair](irq-setup.md).
- [Native command012B stored mailbox control](mailbox-control.md).
- [Opt-in source1 periodic clock diagnostic](frame-clock.md).
- [Source1 coherent frame-number snapshot and native037 boundary](frame-snapshot.md).
- [Disabled18 deadline pair and native038 return](deadline-timer.md).
- [Known-disabled25 queued pair and active-write boundary](queued-timer.md).
- [Owned source0 timer IRQ and coherent frame fields, native validation pending](source0-timer.md).
- [Source1 command80 observation and historical039 pre-store boundary](frame-power.md).
- [Native M3 validation scenario, explicit profile and evidence limits](native-m3.md).
- [Timer-bank instructions and unresolved comparator/IRQ protocol](timer-evidence.md).
- [Guarded free-counter alarm and virtual source7 ACK contract](free-counter-alarm.md).
- [NOR software family and durable primitive operations](storage-evidence.md).
- [Original protected lower-NOR execution and bus coherence](flash-execute.md).
- [C000 lower-NOR worker, interworking and current permission boundary](lower-worker.md).
- [Native3001 sequential lower initializers and v3 contract](lower-initializers.md).
- [Native4002 entry/barrier wait and bounded v4 scope](worker4002.md).
- [Native copied and transformed code RAM](runtime-overlay.md).
- [Two resource-backed initialized-data fields and owned v7 contract](copied-data.md).
- [One empty directory-list prefix and owned v8 contract](directory-prefix.md).
- [Unbacked library target and mapping audit](mapping-blocker.md).
- [Guarded virtual memory imports](rom-library.md).
- [Bounded serial and board configuration](serial-evidence.md).
- [Native1007 auxiliary configuration and explicit virtual inputs](aux-serial-config.md).
- [Startup external-port configuration and native failure boundary](external-port.md).
- [Native sparse channel configuration and shared E800 ownership](channel-config.md).
- [Native startup address-field configuration and bounds](window-config.md).
- [Bounded E2 initialization and explicit virtual startup sample](platform-services.md).
- [Additional native configuration and LCD dependencies](board-config.md).
- [Native startup-contact admission and cold OFF](startup-inputs.md).
- [Binary keypad matrix, numeric codes and unresolved IRQ routing](keypad-evidence.md).
- [Milestones, tests and current blocker](status.md).
- [Shared device contracts](../../shared/device-contracts.md).
- [Shared CPU limits](../../shared/cpu-backend.md).
- [Shared state container](../../shared/save-states.md).

Evidence labels distinguish CONFIRMED, STRONG INFERENCE, TENTATIVE and UNKNOWN.
Evidence kind (C, BINARY, FIXTURE, NATIVE_RUN) is recorded separately. Physical
reset visibility/remap, reset RAM contents and clock calibration remain unknown;
the bounded virtual policies are documented rather than claimed as factory facts.
