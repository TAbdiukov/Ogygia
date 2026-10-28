# OT-756 day-wrap evidence

This is an early bring-up record. Its "latest" continuation and gate status
refer to the captured revisions below. Later [Home acceptance](home-acceptance.md),
[SIM initialization](sim-card.md) and [language persistence](settings-evidence.md)
supersede its unresolved startup status. Use [compatibility status](OT756_STATUS.md)
for supported routes and remaining limits.

The last continuation in this record is **FAIL1**, not a completed phone boot.
Native No-SIM, SIM insertion and Home were **NOT_OBSERVED** in these runs. The native startup
logo was the only display surface established here. Existing M2/M3 scoped
acceptance is preserved; no new milestone follows from endpoint-only work.

Latest011 passes the [fourth finite header caller](startup-task-config.md#finite-task5001-header-field-caller)
after38 selected checks PASS at9dc60595… (new6+retained32). Probe026 matches
all9 initialized ancestry/14 original-code identities; cursorF0/free550 binds
the last24-byte4018 packet033C13D8. WholeFAIL1 then occurs at a different20-byte
CP14 senderFC967C/LRFC9543/SP3154B58 in ARM/SVC. No new stream permission,
LCD/No-SIM/Home or complete boot/M4/G1 follows.

Preceding010 passes the [finite task5001 CP14 stream](debug-channel.md#finite-task5001-sender)
after31 selected checks PASS. Native framing, signed bytes and escaping run;
24 writes include the four initializer markers. WholeFAIL1 is the separate
task5001 header caller1565C/LR1BF83/SP3154B00. No-SIM remains unobserved.

Preceding009 passes the [four guarded CP14 marker writes](debug-channel.md)
after21 selected checks PASS at32e9dfa6… . WholeFAIL1 is the next, unimplemented
native stream caller atFC967C/LRFC9543/SP3154AC0 in ARM/SVC. Original status
polls/interworking/returns execute, and the exception timestamp guard remains
unchanged. No new LCD or No-SIM screen follows.

The preceding [finite task5000 header caller](startup-task-config.md#finite-task5000-header-field-caller)
passes32 selected cases at5845c693… . Its original descriptor/4018 direct
allocation proof preserves023's three prior-annotation mismatches. Same-tree
resume008 passes the5000 header route but wholeFAIL1 is timestampB72062/
LRB5CF41/SP315F510/CPSRBB, in Thumb/UND rather than the admitted SVC context.
Cause was UNKNOWN at008 closure. Later same-tree exception tracing records
vector4 at the originalARM CP14 debug-data writeFC967C after valid Thumb
interworking; it is an unimplemented coprocessor transfer, not evidence of a
native task fatal condition. No assist or new timestamp input was implemented
at that stage. The timestamp guard stays strict; no new LCD/No-SIM/Home/M4/G1 follows.

The preceding [finite task1008 header route](startup-task-config.md#finite-task1008-header-field-caller)
passes24 selected checks on496d80a0… . Same-tree resume007 proceeds past its
native header path, then wholeFAIL1 is1565C/LR1BF83 under a different task/frame
atSP031523D0/R1003150D38. No task identity or header result is supplied for that
new caller. The direct native24-byte allocation/4016 guard does not read
future output or either optional-ring flag;022's raw high-address flag label
and the corrected low-address static annotation remain separate evidence.
No No-SIM/new LCD/Home/M4/G1 acceptance follows.

The preceding [finite selector gate alias](mailbox-control.md#finite-task2001-selector-gate-alias)
passes17 selected checks, and native resume006 uses that same c035ab71… tree.
It proceeds beyond stored0/AND0/write0 control ownership without replacing the
retired012B record. Both task1008 E0 native RX/cleanup paths now retire
(querycalls2/idle); virtual0 still has no recovered SIM meaning. WholeFAIL1
moves to task1008's different header-field read1565C/LR1BF83/SP314C81C,
gate1/causes0. There is no complete callback, new LCD/No-SIM surface, complete
cold boot or M4/G1 pass. Exact selector flag/POP assertions remain controlled
fixture evidence rather than a complete native per-instruction trace.

The preceding [task2001 callback-drain reader](task-frame-fields.md#finite-callback-drain-caller)
has27 selected checks PASS. Initial22PASS/2FAIL, repaired24 and the prior
wrong-B5 diagnostic remain preserved. Resume004 rejects before the first read
because the separate queued timer is active and not due. A callback-only
coexistence guard leaves the original producer scope strict. Resume005 on that
production guard, before the three new tests, progresses into native callback
selector enqueue and then wholeFAIL1 at06004008/2, PCB725EE/LRB725E1/
SP314FDB8/CPSR40000033. Final27 and native005 use distinct full fingerprints;
neither is a full regression, complete callback, No-SIM/SIM/Home or M4/G1 pass.

The subsequent [mixed timer ACK proof](queued-timer.md#mixed-timer-ack-provenance)
preserves a two-case failure reproducing the old last-mixed-record bug, then
passes13 selected cases after selecting the latest queued25 receipt by kind.
Queued generation2 and deadline generation1 remain independent; no record,
state field, wire value or policy version is rewritten. The aged fallback is
bounded and scalar-only. This controlled validation supplies no new native
progress beyond resume005's06004008 stop and does not alter G1 or M4 status.

The later [mailbox TX contract](dsp-mailbox.md) has final38 selected passes on
the final e9098a0d… tree. Earlier30 metadata-only transition,37 and registry5
closures remain separate. A fresh checkpoint is STOPPED/exit0 and SAVED.
Historical resume001 publishes then fails at16DE2; repaired final resume003
repeats native words/readback/header0400/strobe0101 and retires deadline18 ACK.
Native source19 cause clears, then wholeFAIL1 is task2001's distinct15538/
SP314FDF8 callback-drain clock query. No callback completion, second-query RX/
cleanup, DSP reply/result, No-SIM or complete cold boot is established.

The later [optional task1008 query-status input](task-query-status.md) is now
implemented with a fresh-reset policy boundary. Initial20 checks preserve
19PASS/1FAIL;4 revised archive cases PASS with production unchanged and16
unaffected passing cases retained separately. The earlier51 serial integration
checks and registry5 are separate reports, not one final combined invocation.
A fresh-policy cold-prefix checkpoint is STOPPED/exit0 and SAVED. Its first
guard failure is preserved. Removing one unused fixture-derived condition has
29 selected checks PASS; resume002 then completes the first native E0 reply0
and cleanup. The second transport completes but is preempted before RX/cleanup.
Native18 status/collection/disable execute; wholeFAIL1 is the distinct mailbox
write06003804=045D atB5D1FE, before final ACK. No No-SIM/Home surface appears.
The default-negative native limits below remain historical observations.

## Latest native limit

The fresh timerV2 original-reset run saves a diagnostic checkpoint before the
source1 request. Its restored resume001 programs native deadline18 target407
at frame405, preserving cache404/prior3→loaded2. Later continuations pass
task1007 frame fields, task1005 E000 cold stores and task1008 configuration0810.
Resume004 then FAILS at an unsupported task1008 serial query at1632A, frame406.
That historical pre-deadline failure is preserved. These restored runs are not
fresh cold boots. See [task configuration](startup-task-config.md)
and [deadline18](deadline-timer.md#active-v2-and-source0-selection).

The subsequent [ReceiveError v7 extension](serial-evidence.md#task1008-finite-e0-tail-extension)
admits only two finite native E0 tail contexts with the same error/no-payload
policy. Fresh `first-boot-serial-v7-checkpoint-001` STOPPED/SAVED/exit0 before
the source1 request. Its resume001 completes only the first tail, taking
cleanups16→17, then **FAILS exit1** at06006004 HIGH/B72062,
LR03B5CF41/SP0314C864 in task1008's distinct mode80 logger. The second tail
is **NOT_REACHED**. That historical primary-record/ring timestamp boundary
required a separate contract; the mode0/source1 guards remain preserved. See
[the exact logger blocker](log-timestamp.md#latest-task1008-mode80-boundary).

The subsequent [error-log contract](error-log-timestamp.md) has22 controlled
checks PASS and a separate59 retained checks PASS. A new-policy original-reset
checkpoint saves the cold prefix, then its restored resume001 completes only
the first error log's two counter pairs at frame406. Whole-run **FAIL1** moves
to a task-origin queued25 write0 at0600601C/PC1BD1E/LRB7E175/SP314C870.
The second error caller is fixture-only; no new native18 service, No-SIM,
SIM insertion, Home or G1 result is established.

At returned terminal ticks1041312/frame407, the existing virtual timer epoch
latches deadline18 due2 and source0 becomes due/kinddeadline18, handlerNone.
No native18 STATUS, collector, ACK or corresponding callback/task wake is
observed. A latched model event must not be counted as an executed IRQ service.

SIM C300 reset/FIFO/IRQ ownership has a static ignored proposal only. A generic
card backend, a guessed presence flag or a fabricated GUI event is not enabled.
No-SIM and insertion require their own native message/UI/LCD evidence.

## Selected validation, with separate closures

The linked reports are ignored local artifacts, not committed runtime inputs.
Rows use their recorded unchanged source/test fingerprints; they must not be
added into a claim of one current-tree execution.

| Scope | Recorded result | Ignored report |
| --- | --- | --- |
| Reusable SDK |41PASS/0skip|[SDK41](../../../artifacts/shared/ot756-port/m4-native-sdk-memory-focused-001.json)|
| Task2001 frame fields |12PASS/0skip|[Fields12](../../../artifacts/shared/ot756-port/m4-task-frame-fields-focused-001.json)|
| Deadline18/source0 V2 core |38PASS/0skip|[Core38](../../../artifacts/shared/ot756-port/m4-deadline18-v2-core-focused-001.json)|
| Active18/collector fixtures plus aged journal |10PASS/1FAIL/0skip; all10 new cases pass|[Initial11](../../../artifacts/shared/ot756-port/m4-deadline18-v2-active-focused-001.json)|
| Corrected aged synthetic journal only |1PASS/0skip; production unchanged, other10 checks byte-identical|[Repair1](../../../artifacts/shared/ot756-port/m4-deadline18-v2-aged-repair-001.json)|
| Task1007 header fields |10PASS/0skip|[Header10](../../../artifacts/shared/ot756-port/m4-task-header-fields-focused-001.json)|
| Task1005 E000 cold configuration |7PASS/0skip|[E0007](../../../artifacts/shared/ot756-port/m4-e000-config-focused-001.json)|
| Task1008 configuration0810 |10PASS/0skip|[0810-10](../../../artifacts/shared/ot756-port/m4-pin810-config-focused-001.json)|
| Task1008 finite E0 tails plus retained risk |12PASS/0skip (8 new,4 retained)|[Tail12](../../../artifacts/shared/ot756-port/m4-task1008-error-tail-focused-001.json)|
| Same explicit-seed tail cases rerun |8PASS/0skip; test/production hashes unchanged|[Tail8](../../../artifacts/shared/ot756-port/m4-task1008-error-tail-explicit-seed-001.json)|

The aged fixture repair adds the typed counter kind/deadline-generation fields
and clears kind/counter_program in its artificial idle state. It does not
weaken production ownership or replace native collector behavior. The initial
failed report remains preserved. Earlier fixture corrections and their exact
selected provenance remain in the individual component guides.
The two successful tail selections overlap; they are not20 distinct cases.
Their report hashes establish no intervening fixture change or failed run.
They supply errors rather than successful serial replies or a SIM result.

## Diagnostic persistence procedure and limits

For a local diagnostic launch, keep `OT756_FIRMWARE` set to the supported
external image. The preserved private profile below remains an external
runtime input; it is not distributed with the emulator. Choose a new output
directory for each run:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --config artifacts/devices/alcatel-ot756/first-boot-source1-checkpoint-002/profile.json --fresh-nvram --output artifacts/devices/alcatel-ot756/day-wrap-logo-reproduction --stop-at LCD_STARTUP_FRAME --max-quanta 40000 --lcd-capture --trace bootstrap,assertion,cpu
```

This requests only the established native logo boundary. Removing `--stop-at`
allows further diagnostics; it does not make No-SIM/Home a supported route.
For another checkout, supply the preserved profile at its actual external path
using the [documented configuration schema](startup-inputs.md).

The latest saved archive is6,806,480 bytes, SHA-256
`e2f66e86bd3d958649285ce6650aee05ae7247bdac73a74867a947233bb771ac`,
configuration identity
`3ab9ac4868f9b487dbcd58bfe1ee1bacdeb12717d5de62cd92145bd4c8b33442`.
It is a full diagnostic CPU/RAM/device snapshot, not a settings-only export.

1. Preserve the ignored checkpoint directory, archive, checkpoint/manifest,
   external firmware/profile and NOR delta together; keep private inputs out
   of commits. Verify image, archive and configuration identities before load.
2. Use the validated diagnostic resume harness with a new output directory.
   Load adopts the returned replacement machine; it does not repair CPU/RAM
   or mutate the original snapshot. Keep origin labelled restored continuation.
3. Do not hand-edit an archive/profile to bypass policy rejection. The v7
   receive-error policy requires its new compatible checkpoint; old v6 states
   reject before replacement construction. Avoid overwriting the saved source.
4. A normal returned diagnostic opportunity advances the board clock once;
   a pre-instruction STOPPED/exit0 checkpoint is not guest completion. Native
   settings commit/cold-restart persistence, No-SIM/Home and hot insertion are
   still unproved. Restoring first-boot progress does not establish them.

Independent native-settings validation remains **NOT_RUN / blocked by native
menus**. Its required procedure is to change a setting through original
keypad/menu execution, observe its native write queue retire with no pending
NOR operation, exit the process, and start a separate process with the same
image/profile and only the completed `ot756.nv` deltas. Use a new output
directory and `--nvram` pointing to that preserved file; omit
`--fresh-nvram` and load no save state. Verify the setting through the native
UI. The existing completed-delta reopen tests and boot-metadata writes do not
complete this settings procedure.

## One requested full-suite gate

**G1 NOT_PASSED.** The requested repository-wide gate has
two preserved failed attempts and a selected repair closure; it has not passed.
All three external firmware images are configured in both full attempts.

| Closure | Result and time | Tested fingerprint / ignored evidence |
| --- | --- | --- |
| Full001, four workers |11FAIL/12060PASS/34SKIP/0ERROR;12105 total;1819.28 pytest /1820.7579817 host seconds|Unchanged `280c5d3cefda80d375eb13a09d9e01e3c4f14dd857cb605f4269023ef8da3a5f`; [report](../../../artifacts/shared/ot756-port/ot756-day-wrap-full-001.json), [log](../../../artifacts/shared/ot756-port/ot756-day-wrap-full-001.log)|
| Four affected modules after test-only repairs |215PASS/0FAIL/0ERROR/0SKIP;61.60 pytest /62.6055479 host seconds|Unchanged `66fc38d146880eafb0853b1c6bf16af5c033e6396a3509bf44b1b6c77f24d508`; [report](../../../artifacts/shared/ot756-port/day-wrap-gate-repair-focused-001.json)|
| Full002, eight workers, same full roster |1FAIL/12070PASS/34SKIP/0ERROR;12105 total;1601.85 pytest /1603.3842775 host seconds|Unchanged `66fc38d146880eafb0853b1c6bf16af5c033e6396a3509bf44b1b6c77f24d508`; [report](../../../artifacts/shared/ot756-port/ot756-day-wrap-full-002.json), [log](../../../artifacts/shared/ot756-port/ot756-day-wrap-full-002.log)|
| Exact failing Composer node, unchanged code/tests |1PASS/0FAIL/0ERROR/0SKIP;65.26 pytest-console /66.0076977 host seconds|Unchanged `66fc38d1…`; [recheck report](../../../artifacts/shared/ot756-port/day-wrap-full002-composer-recheck-001.json); not a full-suite substitute|
| Full003, four workers |STOPPED after256.3058198 host seconds; incomplete, no XML/case totals|Unchanged `66fc38d1…`; [explicit stop record](../../../artifacts/shared/ot756-port/ot756-day-wrap-full-003-stopped.json)|
| Deterministic Composer provisional300-second watchdog |81PASS/0FAIL/0ERROR/0SKIP;296.38 pytest-console /297.1448218 host seconds|Unchanged `e02fd2591a4bc265c83decd3014ba63de8e4e8c343d1fdd51b5dbc8fac2a6d61`; [focused report](../../../artifacts/shared/ot756-port/day-wrap-composer-deterministic-focused-001.json)|
| Final1800-second watchdog80 host checks |80PASS/0FAIL/0ERROR/0SKIP;1.26 pytest-console /1.9852622 host seconds|Unchanged `79f21aa680bbde418a39d65ec808b926a8a6dd073562a552d6124ba6f8f00c8b`; [final host report](../../../artifacts/shared/ot756-port/day-wrap-composer-watchdog-focused-001.json)|
| Full004, four workers, all three images/full roster plus4 timing units |STOPPED by explicit user request to skip testing and commit;363.2530467 host seconds; incomplete|Unchanged final `79f21aa6…`; [explicit stop record](../../../artifacts/shared/ot756-port/ot756-day-wrap-full-004-stopped.json); no completed full-suite result|

Full002's sole failure is the existing LG
`test_original_composer_preview_stop_repeat_and_native_cleanup` case in
`tests/test_composer_firmware.py`. Its child reports wall-budget expiry before
firmware/menu readiness, with0 of12 expected steps reached. The result does
not establish an exclusive cause. The unchanged-code isolated recheck passes
all12 expected steps. Its JUnit case time is55.952 seconds and suite time56.123
seconds, separate from console/host durations above. The case also passed in
full001 (JUnit69.496 seconds), but failed in eight-worker full002
(JUnit78.031 seconds). Workload sensitivity is **STRONG INFERENCE** from these
closures; no timeout/assertion or implementation was changed to obtain the
isolated PASS. Full003 returned to four workers, then was stopped at the user's
request before changing the harness. The native OT-756 logger stop remains
separate.

The [normalized child comparison](../../../artifacts/shared/ot756-port/composer-wall-budget-review/comparison.md)
retains only bounded validation/process logs for full002 and the isolated
recheck. Full002 reaches3851 guest quanta with6228 completed native tick
callbacks and9652 pending; the isolated run reaches5542 quanta with11760
completed and17 pending. Both use the same image/provider/configuration apart
from output paths, emit all due ticks at the existing650/3 rate and report
zero clock anomalies. This supports the workload inference without claiming
lost ticks or a fixed-work/FPS comparison. Full001 child figures are from a
prior bounded read of now-pruned temporary files; no fresh raw-child audit or
invented backing hash is claimed. Its retained JUnit still proves the case PASS.

The explicit full003 closure is **STOPPED**, not a completed gate or test-case
failure. Forced process termination gives its raw wrapperFAIL/exit4294967295
and raw zero totals because no XML was produced; those are not executed-case
counts. All10 verified owned pytest descendants were stopped. Source/tests
were unchanged during that incomplete attempt.

The subsequent repair belongs to the [LG Composer validator](../lg-w5200/composer-audio.md#deterministic-composer-regression),
not an OT-756 or emulator-runtime change. An explicit deterministic mode uses
existing QPT1/native virtual time and `Machine.run(..., realtime=False)`;
key hold22 ticks/route dwell325 derive from configured650/3. Guest work stays
bounded at20,000 quanta, independently of a host liveness watchdog. Default
real-time75-second behavior is unchanged. The external test retains all12
steps/24 callbacks, preview/Stop/replay, native score/PCM/cleanup assertions and
additionally proves actual snapshot mode/host_clockNone/QPT1.

The provisional81-case closure uses300 seconds and passes the complete native
route in13371 quanta/13370 ticks/286.8549523 child wall seconds with no budget
exhaustion. Its margin is too small for a parallel full gate. The final
watchdog becomes1800 seconds (outer1830), leaving native pacing, score
durations,20,000-quantum bound and success assertions intact. The final80 host
checks pass. Full004 started all three images and the full roster with four
workers, then stopped under the user's later explicit instruction to skip
testing and commit. All10 verified owned pytest processes were stopped.
Forced termination gives raw wrapperFAIL/exit4294967295, noXML/rawtotals0;
the explicit STOPPED record is authoritative. This is not a
new test failure, a completed gate or a full pass. The
provisional81 is not a final-tree81-pass claim. The bounded
[provisional native-child summary](../../../artifacts/shared/ot756-port/composer-wall-budget-review/deterministic-focused-001/summary.json)
retains its actual timing and strict lifecycle proof without bulk snapshots,
saved NOR, WAV, RAM or frames.

The first11 failures comprise six copied-data spies expecting the older
per-byte flash path, four clock fixtures lacking the PC-only dispatch adapter,
and one real-audio EOF wait that mistook idle for completed native detachment.
Only three test files change. The copied-data test now verifies the exact
owned two-byte ARRAY span against an independent legacy byte oracle, while
retaining CPU/NOR/neighbor assertions. The clock fixture exposes only PC for
the dormant route. The audio wait requires both channel idle and the native
done flag, retaining its timeout, final assertion and reap/weak-reference
checks. The [audio ordering review](../../../artifacts/shared/ot756-port/audio-eof-done-wait-proposal.md)
explains why SDL can publish idle before its effects' done callbacks run.
Production files are unchanged by these repairs; the tested fingerprint changes
because the three test files change.

The initial34 skips remain skips:23 optional native-export cases (17 pending
group and6 sparse-code),8 Windows privileged-symlink checks and3 platform
collection skips. None is caused by a missing firmware image. The selected
repair report's older `full_regression: DEFERRED` boilerplate is preserved as
closed metadata; the requested wrap-up gate supersedes that scheduling label.

The full002 failure and isolated PASS must remain separate; the latter does
not turn full002 into a pass. Full003 stopped for the requested harness repair;
full004 stopped under the later instruction to skip testing and commit. Neither
is a completed full-suite result. At the `948ae86` wrap-up closure, the operator
had instructed that no further tests or audits run before that commit. This is
historical scheduling, not the current instruction: subsequent focused checks
and incremental commits are authorized, with full regressions deferred for the
next two milestones. The
provisional81 and final80 are separate fingerprints/rosters. A selected PASS does
not close G1. M4 remains blocked at the
distinct task1008 mode80 timestamp owner; No-SIM/SIM/Home are unobserved and
G2/G3 remain NOT_RUN even if the regression gate passes.
