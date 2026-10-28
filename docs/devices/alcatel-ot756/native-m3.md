# Native M3 validation scenario

**M3 PASS within the documented virtual scope: native043 plus supporting
contracts.** This records the diagnostic dispatch/timer scenario, which does
not classify Home. Later [Home acceptance](home-acceptance.md) and
[compatibility status](OT756_STATUS.md) describe broader device coverage.
The recorded M3 batches supplied no full G1 regression result.

This guide describes the `native-m3` scenario of
`scripts/validate_ot756_milestones.py`. It starts at original CPU reset with
fresh writable NOR and a passive collector. Native041 already observes a
scoped timer→source19→waiter resume→callback/free/poll chain, but its later
strict stop and two preserved observer predecessor mistakes do not constitute
a result for this production scenario.

## Explicit diagnostic profile

The milestone tool uses diagnostic profile defaults, where the periodic clock
is disabled. Ordinary runtime defaults are [different](launch-defaults.md).
This scenario uses an explicit
opt-in profile: fixed period1024 virtual raw ticks,32 ticks per ordinary run
opportunity and quantum1000. These are named virtual policies, not a physical
clock frequency or a period adjusted to force startup completion. No saved CPU
or RAM state, imported screen or host routine call supplies the native chain.

```powershell
New-Item -ItemType Directory -Force artifacts/shared/ot756-port | Out-Null
@'
{
  "quantum": 1000,
  "hold_startup_contact": true,
  "startup_latch": 16,
  "counter_ticks_per_opportunity": 32,
  "virtual_periodic_clock": true
}
'@ | Set-Content -Encoding utf8 artifacts/shared/ot756-port/native-m3-profile.json
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario native-m3 --config artifacts/shared/ot756-port/native-m3-profile.json --max-quanta 40000 --output artifacts/devices/alcatel-ot756/native-m3
```

The external firmware path must be configured in `OT756_FIRMWARE`; firmware,
profile/captures and phone storage stay outside commits. The scenario requests
fresh NOR and uses the ordinary CLI's writable default. It does not reuse041's
seed. All normal scenarios retain their existing behavior when no collector
factory is supplied.

## Evidence and diagnostic stop

The bounded journal must join original reset/verified relocation to initialized
native task entry, an owned queued timer generation, source0 service, the
original software-source19 producer/record/dispatch, the exact wait owner,
native admission, saved-frame restoration and actual resume plus next
instruction. Later native relative work, callback flag store, node free and
the waiting client's poll exit must belong to that same chain. Pending-list
direct selection is a valid native scheduler route; it need not enqueue the
worker in the ready queue. Shared IRQ dispatch does not imply one new vector
entry for every serviced source.

The production collector also records the native architectural IRQ-return
frame/window and actual CPU continuation. Same-hook wait/resume emissions are
joined by exact context and instruction counters. Typed identities, immutable
program provenance, generation/switch IDs, bounded omissions and a fresh run
UUID prevent unrelated or stale records from satisfying the checker.

Once all required native joins are complete, a passive hook may request the
existing diagnostic stop before the next guest instruction. It cancels that
instruction without changing registers, RAM, milestones, scheduling or time.
The ordinary run opportunity still advances its configured epoch once; the
observer supplies no extra advance and does not convert a caught guest trap
into success. The stop's code identity, unchanged CPU and evidence reference
are reported separately from completed guest work.

`native-m3-events.json` holds detailed evidence; `native-m3-report.json` keeps
`join_status` separate from scenario `status`. A scenario PASS requires the
validated `native_m3_observed` diagnostic boundary with run exit0 and unchanged
executable fingerprint. This is a host validation stop, so guest completion
and guest exit status are unset. Budget2, interruption130, strict guest errors
and instrumentation/report failures remain distinct outcomes. A chain observed
before a later failure may retain its join result without making the scenario
PASS. `summary.json`, `run-manifest.json` and `milestone-report.json` retain
the ordinary run outcome and provenance.

## Acceptance limits

Host-only synthetic journal/tool checks test report logic and failure handling;
they are never native boot evidence. A separate small supporting selection
covers masked pending causes, ACK arrivals, balanced nested gates, original
source19 IRQ delivery with FIQ masked, timer wrap/cancel/replacement and stable
counter reads. Those supporting contracts remain distinct from the reset-run
join and from the deferred full G1 regression.

`native-m3-v1-focused-001` passes93/0FAIL/0SKIP in16.24 pytest seconds
(17.7499616 host seconds), on unchanged fingerprint
`31e56b38aced8051920c22f192475d6f8bffa8b9b96df05c166b82baf43683fe`.
Its51 report/35 native-tool and7 retained milestone-tool cases are synthetic
host checks. Separate `native-m3-v1-support-002` passes20/0FAIL/0SKIP in99.11
pytest seconds (100.6227458 host seconds), on the same fingerprint. Its exact
selection covers five controller/gate, one original FIQ-masked source19,
five periodic-clock, four alarm, four queued-counter and one stable-read case.
At that historical fingerprint, the disjoint reports give113 selected passes,
not a full regression.

Native042 completes from original CPU reset with fresh writable NOR,
using the explicit profile SHA-256
`9a06ca23c90cfb5e9478281932776158f962b7e17decc170e82519afb586c35d`
and max40000. No earlier NOR seed or CPU/RAM state is used. Historical041/cbb5
and its127 selected checks remain separate evidence.

## Native042: preserved collector failure

Whole042 and the production scenario both **FAIL exit1**. The collector labels
ten later getter returns at16EE6 as program-updater returns. Their actual
predecessor is1BD30/2, while the label asserts1BD18/2. The first active-program
return does follow1BD18; the ten getter records1335..1344 are preserved
separately. The strict checker rejects the first contradiction at record1335,
so both `status` and `join_status` are FAIL and `stop` isNone. Empty
`observer_errors` does not erase these incorrect assertions.

The detailed journal nevertheless records all28 generation-bound timer-route
stages: source0 status/notification/POP, type2/source19 record, the exact1003
wait owner, pending direct selection, native restore/resume/next, callback,
free and1002 poll exit. It also records architectural IRQ-return candidate1402,
actual CPU/frame/window match1403 and next original instruction1404. These are
bounded observed facts, not a filtered or retroactive scenario PASS. A fresh
043 run is required after the narrow collector-condition repair.
The dedicated head-delta-zero witness is also absent: its collector checks r4
where the retired native store exposes the node through r0. That coverage gap
must be repaired separately; deleting the getter contradictions would not make
the original journal a complete successful validation.

All1,405 detailed records fit below4096;124 background records are omitted,
with no critical omission and zero observer_errors. All43 created tasks have
entry plus next records. Counts report53 noninitial resumes, while46 remain
in the bounded detail; they must not be described as53 complete traces.
Work32,162returnedQ/32,170,000requested/11,494,542entries; finalticks1029184,
source1 serviced395, source0 serviced1. Fresh NOR completes144 operations with
no pending work; its final delta happens to match the earlier seed digest,
but no seed was loaded. The later ordinary stop is the unsupported06006004
snapshot caller at03B72062/LR03B5CFB5/SP0314F538/CPSR40000033.

At042, complete M3 remained pending a successful production scenario on repaired code.
No Home,
interactive UI, settings persistence, physical timing, current packaging or
complete handset boot follows from a scoped M3 scenario. The user's next four
commits remain milestone-only; no endpoint-only commit is authorized by this
guide.

## Narrow collector repair for043

After the frozen042 integrity audit, only the collector and its host-tool test
file change. Programmer-return observations now require the actual1BD18 POP,
so later1BD30 getter returns are skipped. The dedicated head-zero witness binds
r0=node/r4=0/r7=controller and reads the relative delta at node+4. No guest,
timer, interrupt, scheduler, HLE or hardware endpoint implementation changes.

`native-m3-v1-fix-focused-003` passes99/0FAIL/0SKIP, with3.981966999999713 host
seconds, on unchanged fingerprint
`f75f6da54961f7c943d97230f3c98ec306eb21d9f722f4eef2961f54d37f6112`.
It reruns51 report/41 tool/7 retained tool cases, all synthetic host checks.
The20 supporting contracts retain their earlier31e56b38… fingerprint and are
not automatically rerun. Comparing their recorded source/test map with the
current report finds only the collector and host-tool test changed; the other99
recorded files, including the covered hardware implementation and tests, match.
This is explicitly joined prior evidence, not119 tests executed on the new tree.

## Native043 and composite M3 acceptance

Native043 starts at original CPU reset with fresh writable NOR and the same
profile/max40000, on unchanged f75f6da5… . The production scenario and all eight
native criteria **PASS exit0**, result`native_m3_observed`. The ordinary CLI
manifest says **STOPPED exit0**, recording the diagnostic boundary rather than
guest completion. Run UUID is`e5ec77cd4193477d86f63c77e6863ead`.

The evidence joins original reset/scatter/kernel entry to native task creation,
source0 generation2/frame395 expiry, original type2/source19 work, the exact
1003 waiter, pending direct selection, saved-frame restore/resume/next, native
relative work/head-delta0/callback/free and1002 poll exit. The architectural
IRQ-return frame/window and actual CPU/next instruction also match. The head
zero witness and the single actual program return are now captured correctly;
there are no false predecessor assertions.

The stop receipt binds final record1396 at03CD673C/LR03B5D635/SP0314F580/
CPSR20000033, before that instruction executes. CPU before/after stop equals
the ordinary final CPU. The collector samples ticks1029152/epoch32161; ordinary
run accounting advances that same opportunity once to1029184/32162. No extra
observer time, PC/RAM/milestone write, host handler or scheduler call supplies
the result. Guest result and guest exit status remain unset.

All1,396 detailed records fit below4096, with zero errors,124 background
omissions and no critical omission. All43 created TCBs have native entry plus
next records;53 resumes are scalar totals, with46 retained across35 contexts.
Work32,162returnedQ/32,170,000requested/11,494,236entries; imports23,412calls/
978,509bytes. Source1 serviced395, source0 serviced1; fresh NOR completes144
boot-metadata operations with no pending work. These are not settings or Home.

The scenario deliberately reports`complete_m3=false`: it establishes its native
join and leaves supporting IRQ contracts to separate evidence. Composite M3
acceptance joins this PASS to the20 earlier supporting cases whose hardware
and test source closure is unchanged. The99 current host/tool cases validate
the checker/repair. Those are separate fingerprints and evidence kinds; they
are not119 tests executed on the current tree. M3 passes under the named
virtual reset/import/timer/board policies. G1's full regression remains deferred
by the user, and physical timing, Home/M4 completion, settings and current
packaging are unproved. Historical040 interruption and041/042 failures remain
preserved; no failed artifact is reclassified.
