# Corrected-clock lifecycle validation, 27 October 2026

The three separately checked stages now reach visible cold Home, a physical
native menu, and normal power-off. Cold Home retains its partial stability
scope below; these results do not establish an uninterrupted final-tree cold
cycle. Runtime defaults now select the corrected counter grid, instruction-budget
epochs, q2000 and four raw ticks, with an explicit complete `--legacy-clock`
opt-out. High cold-Home-to-menu host latency remains a documented limitation.
The additional ready/array shortcut is rejected after its full-route regression;
the previously validated implementation is restored. Native Camera application
acceptance and the final regression remain outstanding. Native
MIDI investigation remains cancelled.

The user's repair workflow now has three independent stages: power-on to
Home, Home to menu, and menu to shutdown. Shutdown repairs use nearby healthy
checkpoints, then repeat only Menu264 to shutdown with a new physical End
gesture. Earlier stages are not cold-restarted during this repair loop.

## Healthy cold and Home checkpoints

Fresh009 executes original reset with fresh NOR, the explicit test SIM and the
candidate runtime defaults: counter32768, instruction-budget epochs, q2000 and
four raw ticks. It passes the startup writer and queued-IRQ reload boundaries.
At Q56000 its complete manifest and all48 physical blobs match fresh008 except
archive creation time. This also confirms that the early unsupported-stack
rejection changes host cost without changing native work or device state.

Fresh009 is stopped normally for focused iteration at Q58286/T233144,
7.114990234375 virtual counter seconds,58,785,251 actual completions and3031
IRQ entries. Its native Home is visible, with4473 of the required8001 safe
observer samples,27 native top returns and no observer errors. This is a
healthy checkpoint, not the full Home stability or lifecycle acceptance.
Full CPU/banks/CP15, adapter, represented graph, all48 blobs and genuine
replacement load pass. Final archive SHA-256:
`29700e59b636dd9da147cf911094defbd9b7a24105bedd6497ff6e2f4515c768`.

## Shutdown reaches its normal request, then a different sampler caller

Shutdown002 normally loads the earlier healthy005 checkpoint with its exact
captured q16000/32 profile. Only future invocations explicitly use q2000/four
ticks; existing clocks, deadlines, CPU and RAM are not retimed. The original
physical Select, C and End observations remain pinned to005; no new contact or
borrowed API is used by this continuation.

The original normal request at`03E12260`, R0=1, executes at Q82916/T724560.
The run then **fails** at Q83038/T725048 on the one-shot StartupSample guard:
REQUEST1 at`03B72364`, LR`03B72361`, SP`3C260`, CPSR`33`. There is no flush,
normal-cleanup or power-off acceptance. No failed CPU is saved or resumed.

The active owner is Source0 mailbox-TX generation9, header3, ACK-ready with
its native body complete, on IRQTask TCB`1AFC`. Source1 is armed but has no
handler; its generation4447 is fully serviced. The prior power-command record
has flag6, whereas the separate Source1 quiet-sample contract requires flag4.
Relaxing either StartupSample or Source1Sample would misattribute this call.

Original code identifies the live chain:
`1C90E → 1252C/12530 → 03CA9DB2 → 03CD2484 → 03B42922 → 03B428D2 → 03B72358`.
The callback holds gate1 before the sample acquires gate2. Five original PUSHs
construct exactly56 live bytes at`[3C260,3C298)`, independently of the expired
Source0 body frame. The retained returns at offsets C/1C/24/2C/34 are
`B428E3/B4293B/CD248B/CA9DB9/1C913`; offset14 holds the actual outer token1.
Other initialized saved words remain opaque.

Healthy pretrap003 replays from005 under the checked Main-task
[busy-cycle optimization](performance.md), with a full normal checkpoint every
2000 epochs. Its final Q82880/T724416 archive has full CPU/graph/all55-blob and
replacement joins, plus all15 durable NOR sectors. It completes4,199,176 actual
instructions in501.80 wall/443.66 process seconds, including checkpoint costs.
Its final archive SHA-256 is
`436fa67272f4feb9c8f739d2bf0b8253e121eb67a774caca4c6231ef3035183c`.

Passive probe002 normally loads that healthy archive and reproduces the same
unsupported call after158 epochs. All five callback captures verify unchanged
full CPU/work, RAM, represented state and every represented blob. The probe supplies no
input, return, event, timer change or CPU edit. Its diagnostic exit0 means
**failure reproduced**, not lifecycle PASS. Probe001's observer accidentally
counted ordinary Source1 visits and stopped early; that harness failure remains
preserved separately.

Ignored evidence under`clock-validation-20261027/` includes
`shutdown002-startup-sample-failure-evidence-001.json`,
`shutdown-pretrap-q2000-ticks4-003/report.json`, and
`shutdown-source0-sample-live-probe-002/report.json`, SHA-256
`a8e8ca4103463ee96bfa38336063c5a89ba5e3150ec934d5cf587d492198bbb1`.
Firmware, native captures, checkpoints and reference inputs remain outside commits.

## Separate Source0 cleanup sample

Policy`ot756-source0-mailbox-tx-irqtask-reset-quiet-sample-v1` owns only this
finite original Source0 callback, with its exact IRQTask constructor, current
TX event and live five-PUSH frame. StartupSample and Source1Sample keep their
preceding contracts. The explicit virtual output is8000/type0/payload0; no
physical sensor meaning or calibration is claimed. REQUEST1 schedules readiness
only after a positive later existing epoch. Native polling, REQUEST0, decode,
stores, gate release and returns remain original execution. The endpoint
changes no guest RAM, IRQ cause, callback or time counter.

The dedicated owner has bounded scalar/packet state and a32-entry history.
Pending/ready/clear/returned states retain full CPU and hardware joins.
All16 predecessor configuration catalogs remain exact, with their previous
complete core appended as a new predecessor. Old identities may adopt only a
pristine dormant attachment at their existing captured clock origin. Hidden
new owners, storage aliases and post-request Source0 states reject before
memory preparation. A legitimate nested Source1 sample can use the same low
SP; typed caller ownership keeps both routing and migration distinct.

The final focused protocol/archive selection005 passes91 checks with external
firmware/native backend and no skips. It includes55 protocol/owner cases and36
archive/migration cases. The earlier retained selection004 passes165 checks
(overlapping53 protocol cases plus72 Startup/E2 and40 Source1 cases).
The subsequent collision selection008 passes10 checks, including three actual
nested Source1 pending/ready/observed replacement continuations at SP`3C260`.
Their initial failures were controlled-fixture staging overlapping the declared
ARM return frame; setup now preserves that frame before native helper work.
No Source1 production guard is relaxed. A shared manual test-epoch helper also
needed the new observer; affected Sound/SIM/UART checks pass after that fixture
repair. These focused results are not a new full regression or native shutdown
acceptance. Reports are under`artifacts/shared/ot756-port/`, named
`source0-quiet-sample-final-20261027-005.xml`,
`source0-quiet-sample-retained-focused-20261027-004.xml`, and
`source0-sample-nested-owner-repair-20261027-008.xml`.

## Correct native power-byte predicate

After the quiet sample completes, continuation004 reaches a later Source0
first-body H30 guard at Q89690/T751656, PC`16C48`. Its registers and native
body order are correct. The model instead used the wrong byte`03163DCE` and
tested its low nibble to predict a conditional timestamp.

Original`B42752` loads literal`B42810 = 03163DF4`, then reads byte+E at
`03163E02`. Its shifts test the high nibble. High nibbles0/1 skip; values2..15
take the timestamp path unless FLAG is1. The actual native byte is`0E`, while
the unrelated legacy byte is`B7`. Passive replay from the healthy Q88880
checkpoint confirms the native branch goes directly to`B4276A`, without the
store or timestamp call. Probe002 reproduces the exact old fault after810
epochs with unchanged full CPU/work, represented state and all six physical
memory spans. Probe001's host persistence setup error occurred before guest
execution and remains separately preserved. Probe002 report SHA-256:
`89ca11416435eb15ed0dd9d5df50b985d202ab5a5c1d2e12545026ad01640369`.

Source0 policy v10 pins both the actual literal and its previously guarded
adjacent literal, and records the correct byte as`power_native_before` in new
14-field handlers. The original`power_before` byte retains its legacy meaning.
Existing active13-field handlers and copied sample packets remain exact and
retain their recorded legacy interpretation until retirement. No missing
pre-read value is invented or silently reinterpreted. All previous catalogs
and complete v9/Sample-v1 configurations remain supported. Old identities
cannot introduce the new field; packet provenance and types are checked
before memory preparation.

The27 new guard checks include1,024 original native byte/flag combinations,
actual high/low timestamp reads and the observed0E/B7 skip. The retained211-case
selection has210 passes and one stale13-field fixture assertion; that assertion
is updated for new14-field captures and its affected rerun passes. Final30
power-state checks pass, overlapping28 cases in the136-case integration pass
(those28 plus40 sample and68 historical cases). A separate372-case historical
state selection passes. All final selections have no skips. Their detailed
rosters and initial fixture failures remain under`clock-validation-20261027/`
and`artifacts/shared/ot756-port/`; these are focused results, not the full suite.

Diagnostic005 then normally restores healthy004 and completes the actual
future flush return/done, normal cleanup, prepare16, ready0 and off1 sequence.
It reaches Q90381/T754420 after1501 epochs/6004 ticks
(0.1832275390625 virtual seconds),1,792,298 completed instructions,
127.35 wall/116.375 process seconds. Physical long-key/admission chronology,
three stopped-state quiescence calls, durable NOR and full off-archive
replacement pass. Final archive SHA-256:
`3e153e1de8c576e43dce85cae4f19e59a29d4ea7638853125cf24c0affd490ce`.
This is a checkpoint continuation with authenticated prior admission. The
separate Menu264 to shutdown stage still requires its own new End gesture.

Subsequent state integration passes108 checks in251.15 seconds:40 Source0
archive/migration cases and68 retained queued-latch, factory and Camera state
cases. The40 cases include all16 exact predecessor catalogs, six actual native
sample boundaries with full CPU/graph/blob replacement and resumed execution,
three old nested Source1 sample continuations at the same low SP, and dedicated
storage/hidden-work rejection before memory preparation. These overlap earlier
protocol/archive selections and must not be added to their counts.

The complete selected historical-state rerun passes320 checks in255.88 seconds
with four workers. It covers Sound, SIM, UART, battery, card configuration,
bank timers, Source1, UI-leaf policy and time grids. Both final selections use
external firmware, with zero failures, errors or skips. A separate repeat of112
Source1/Startup platform cases also passes without skips; those cases overlap
the earlier retained selection004.

The initial historical selection had312 passes/eight failures, followed by317
passes/three failures before the final320-case rerun. Manual test-epoch helpers
had omitted the new dormant sample observer or the existing Sound observer;
they now advance those observers in coherent device order. The first new-state
attempt also exposed a flat-register fixture and guard reading the wrong CPU
export shape. Both now use the actual SVC bank's SP/LR and saved PC/CPSR, with
Source0-specific caller qualification. The corrected old hidden-request test
rejects before memory preparation, while valid nested Source1 states restore.
No Source1 guard, archived guest byte or captured clock is relaxed.

Ignored reports under`clock-validation-20261027/` are
`source0-sample-state-integration-final-014.xml` and
`source0-sample-retained-state-final-015.xml`. Their closure record,
`source0-sample-state-focused-closure-016.json`, has SHA-256
`0ffc48879cc50dd0ec5a6179717668f79e12c58ab409c789b634b11419288749`.
These are focused results; the final full regression and native lifecycle
acceptance remain separate gates.

## Main-task write-only requests

The separate Menu-to-shutdown stage first follows the original End-to-Home
route in 007. Continuation 009 normally restores that advanced Home, observes
the original key-up, waits at least 2,048 raw ticks, then sends a second physical
End hold. The original 174-frame timer delivers long event1681 at Q58726.
The genuine normal request executes at Q93557/T767124; only then is End
released. No earlier stage or cold boot is replayed.

009 subsequently fails at Q95014/T772952 on halfword value3 to `060028DC`,
PC `03B426DC`, Main TCB `1FFC`, SP `0314F560`. This is the original returning
routine `B425F6`, not final power-off routine `B42790`. Its gate acquisition,
literal `B42820 = 060028C0`, `STRH R6,[R5,#1C]` and gate release are original
instructions. R4=16/R7=1, and the native branch inputs at `3C3FC` and
`3163DF4` are both zero. The live 32-byte frame retains caller `03CD69BB`.

The healthy post-release checkpoint at Q93558/T767128 passes all 52 raw-blob,
full CPU/adapter/graph and genuine replacement joins. Its archive SHA-256 is
`b7e5bfc7e28e242c969aca3e8d1a9caa1e0283024b2919cf5cd0e3da0fbc8aee`.
The failed CPU is never saved or reused. A bounded passive replay reproduces
the exact full-CPU/work failure after 1,456 epochs. Both captures leave all
represented state, 46 blobs and six physical memory spans unchanged.
`stage3-native-28dc-passive-probe-001/report.json` has SHA-256
`96f9c517288be39ccfc053f2e048a6369dd643cc512e924edef15729e484bd77`.
Its diagnostic exit0 means failure reproduced, not shutdown acceptance.

Board policy v10 records two bounded write-only requests in existing board
configuration storage: `060028DC` accepts only halfword0/3, and `06003000`
only halfword0/1. Original stores are `B426DC/B426FA/B427E4` and
`B4241C/B42746/B4280A`, respectively. No original reads have been found.
The latter request is decoded on the captured next path; its actual retirement
is recorded in continuation 010 below. This is explicit virtual request storage,
not recovered physical sleep/wake behavior. It supplies no readback, IRQ
mask/cause/depth change, callback, CPU suspension, readiness or time advance.
The original instructions, branches and existing device epochs remain active.

The endpoint/retained-power/IRQ/clock selection passes 153 checks with external
firmware and native helpers, no failures or skips, in 9.80 seconds. It includes
all six original Thumb store fragments, pending real IRQ preservation, exact
write leases, width/value/image refusals and unavailable readback. Report:
`artifacts/shared/ot756-port/write-only-request-focused-20261027-002.xml`.
The state extension retains all 16 predecessor catalogs and their exact complete
v9 cores. Old identities cannot retain either request latch, a request receipt
or hidden request storage; those checks run before memory preparation. Current
archives keep the actual bounded values through full CPU/graph/blob replacement.
The initial 117-case state selection has 113 passes and four new fixture
failures: the fixture incorrectly required every historical Board policy to be
v9, although several exact older catalogs correctly retain earlier policies.
The pinned catalog digests already match. Correcting that assertion requires no
production or expected-hash change. Its affected 16 cases and 27 disjoint older
catalog cases then pass, with no skips. All 47 new request-state cases and 70
retained Source0 cases pass across those checks. Reports are
`board-request-state-focused-20261027-001.xml` and
`board-request-historical-catalog-focused-20261027-002.xml` under the shared
artifact directory. Resumed native shutdown, the final full suite and Camera
application acceptance remain separate requirements.

## Separate Menu-to-shutdown stage passes

Continuation 010 normally loads the healthy Q93558 checkpoint under frozen020,
commit `9c2d9c9`, without new input. The approved Board v9-to-v10 capability
identity is the only configuration change. Full CPU/banks/CP15, execution
adapter, work, captured profile, clocks, existing graph and all 52 source blobs
remain exact. This does not retime the archive's captured q16000/32 profile;
future invocations explicitly use q2000/four ticks.

The formerly unsupported native `B426DC` store of3 now retires at Q95014;
`B42746` subsequently retires the native `06003000=1` request. Bounded passive
before/after observations leave full guest state unchanged while observing it.
No request is intercepted, replayed by the host or converted into an IRQ,
completion or CPU return. The original future flush return/done, normal cleanup
reason70, prepare16, zero-busy read and off1 execute in order.

The result is native `POWER_OFF`, process exit0, PC `03B427B0`, at
Q96506/T778920. From its healthy source, 010 adds 2,948 epochs, 11,792 raw ticks
(0.35986328125 virtual seconds), 3,185,898 true completed instructions, 69 IRQ
entries and 572 model-completed NOR lanes. Host wall/process times are
142.34945/137.359375 seconds, including observations and checkpoint costs;
this is functional evidence, not an isolated throughput measurement.

Three stopped calls preserve full CPU, work, clocks, IRQs and NOR. All 13
committed sectors match durable storage; off/final archives pass complete
53-blob, represented-graph and genuine replacement checks. Final archive
SHA-256: `0fa46f2f89f588d84846201f00bc6525cbf4f8d8d65b52d038777d6a2724ef03`.
`stage3-010-native-normal-off-closure.json` has SHA-256
`d61bc52c21cbdc148a4dab53b6f0298a073a7492ffce11ea34f312ec2f7bca22`.

The authenticated 007 → healthy009 → 010 trajectory covers 63,143 epochs,
252,572 ticks (7.7078857421875 virtual seconds) and 48,576,333 true completed
instructions from the accepted Menu checkpoint. The first End closes Menu to
Home; after a real release and settling, the second End requests shutdown.
009 remains a failed run; only its healthy prefix contributes, and its failed
tail is not counted or resumed. The original empty/interrupted008 attempt and
all other failures remain preserved. This completes Stage3 as checkpoint
continuations, with no replay of power-on or Home-to-menu and no uninterrupted
final-tree cold-cycle claim.

## Isolated timing exposes additional host cost

The final-menu pair `fine020-staged-v4-002` uses the same frozen020 code and
physical Select at tick0/release at tick2048, after 20 matching-profile warmup
epochs. Both legs finish normally and their 128×160 captures show coherent
native main menus. The profiles and native histories differ: legacy302 is a
warm English Home, while corrected fresh009 is the recorded Russian Home.
Their saved profiles and clock domains are loaded exactly, without retiming.

| First native menu | Legacy | Corrected q2000/four ticks |
| --- | ---: | ---: |
| Device epochs | 1,264 | 19,328 |
| Raw board ticks | 40,448 | 77,312 |
| Virtual counter seconds | 1.234375 | 2.359375 |
| True completed instructions | 838,373 | 4,359,822 |
| Model-completed NOR lanes | 0 | 152 |
| Host wall seconds | 21.5181 | 582.8893 |
| Process CPU seconds | 20.625 | 527.046875 |

This is a material host regression, not a speedup: wall latency is 27.09× and
process CPU 25.55× higher, with 5.20× more completed work and 15.29× more
epochs. Different checkpoint/language histories and background NOR work prevent
attributing the difference solely to the clock. Host cost per completed
instruction also increases. Subsequent [focused profiling and the complete
route](performance.md#rejected-readyarray-candidate-27-october-2026) reject the
additional ready/array shortcut and restore the preceding implementation.
Corrected defaults adopt the validated time grid with the explicit legacy
opt-out; these measurements do not establish a whole-route host speedup.

Both legs require at least 16,000 additional raw ticks after first Menu, plus
native key-up and new pixels. Legacy needs 29,184 post-menu ticks before those
criteria all retire; corrected needs 16,000. Their complete intervals therefore
cover 69,632/93,312 ticks, 1,574,210/6,725,173 true completions and
36.4940/687.8141 wall seconds. These stability endpoints are separate from
first-menu latency. Saving and hashing are outside measured intervals.

`final-menu-pair-fine020-staged-v4-002/metrics-and-audit.json` has SHA-256
`daa940781a6c32eeacd410c166afcbb98267a0c5d15de2d910a78128e5793fcb`;
its inspected visual closure has SHA-256
`443439ad780acd3025c3ac49ee3d3db9a5e89fa5edb0dde39fae6562513ea904`.
The corrected Menu archive is
`4d0abf959abc737a398f73b1f7538dd606d7ade5d1c42ef438d72269d02e4987`.
These measurements preceded the [native Camera trials](camera.md), whose
application acceptance remains separate from the completed clock stages.
