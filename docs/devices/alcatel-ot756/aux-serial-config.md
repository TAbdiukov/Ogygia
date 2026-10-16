# Native1007 auxiliary configuration sequence

The new OT-756-owned endpoint permits only the original1007 startup
configuration sequence. Its physical function remains **UNKNOWN**; the C300
address family and comparison with another handset do not establish a working
SIM, serial transport, card backend or radio service. Native instructions keep
their gates, delays, masked stores, RAM caches and callback registration.
The62 affected checks pass on the final repaired tree. Original-reset024
separately completes all29 accepted transactions and14 native observations;
the whole run remains FAIL at a later protected task entry.

Policy: `ot756-native-1007-aux-config-virtual-zero-snapshot-v1`.

## Actual stopped context and binary consumers

**CONFIRMED — NATIVE_RUN_WITH_HLE / STRICT_STOP:** original-reset023 reaches
halfword write06000800=0200 at03BB93A0, LR03B45FE9, SP0314C1E0,
Thumb SVC CPSR33. Current TCB1F7C has entry03B3D6A1 and native profile1007:
stack[0314BC28,0314C268), initialSP0314C260, priority14. Original task
PUSH10/SUB48, wrapperPUSH10 and helperPUSH18 explain the captured stack.
Saved returns at S14/S24/S7C are B45FE9/B3D769/B80EF3. The first0200 store
has not completed in023; later configuration work is binary-only evidence.

The exact external16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Original upper instructions and literal pools, not decompiler addresses or
OT-715 constants, establish the following accesses. Address intervals use
exclusive ends; there is no new alias.

**CONFIRMED — BINARY:** B45FDA copies native byte03169D90 to0315F59F.
HelperBB938C enters this sequence only when that byte equals1, acquires the
native gate and writes0200. It delays through originalBB9BEE(0x40,0), releases
the gate, then reads and rewrites configuration. Later it writes0100, delays
again, reads configuration itself into low RAM and returns. Neither command
is the existing cold-shutdown10/1 protocol.

| Native access | Original consumer | Scope |
| --- | --- | --- |
| C300 read atBB93B0 | Its low12 bits feed native A000-adjusted masked stores; final readback is cached at56DC | Configuration halfword |
| C31C read atBB93B2 | Initial value is discarded; final readback is cached at56D8 | Configuration halfword |
| C30C read atBB93B4 | Its low12 bits feed native A000-adjusted stores; final readback is cached at56DE | Configuration halfword |
| C310 read atBB93B6 | Initial value is discarded; final readback is cached at56DA | Configuration halfword |
| 06000008 | Original helper saves/rewrites/reads this separate field and caches at56E0 | Separate stored system configuration |
| 0600081C | Original helper sets bit3 with a halfword RMW; this is BASE+1C, not C31C | Separate stored system configuration |
| 06000800 read atBB9484 | Original STRH atBB9488 writes the returned value to56F0 | Consumed hardware input; no recovered readback semantics |
| C314 read atB46028 | The following gate-acquire LDRH overwrites r0 without a branch or store | One discarded startup read |

C300 abbreviates0600C300; the other C3 entries have the same prefix. The
first helper also updates native shadows56D8..56E2/56F0 and0315F580 itself.
Those outputs remain guest instructions, not host assignments.

After the helper returns, originalB461DA registers four callbacks from literal
words03B45059/03B451B9/03B44D6B/03B44DA5. The outer wrapper then performs
another0200/delay/release, the discarded C314 read, and0100/delay/release.
No status-dependent polling branch exists in that second pair. Callback
registration alone does not authorize event delivery or executing unproved
callback/data paths.

## Explicit virtual inputs and strict service boundary

**TENTATIVE — VIRTUAL POLICY:** the four listed C3 configuration registers
start at zero. Separate06000008 and0600081C fields also start at zero.
These are selected cold configuration inputs, not recovered factory/reset
values. Only justified retained configuration stores may subsequently be read
back at the guarded native sites; writes do not manufacture ready bits.

The consumed BASE read atBB9484 returns a separately named virtual snapshot0.
It is not derived from the preceding0100 command, the stored startup14
configuration, nor a ready/completion assertion. Original code writes that
input to56F0; its eventual meaning and consumers remain unresolved.
One exact discarded C314 read returns virtual0 at the outer startup stage.
This is not a readable status aperture, event queue or general no-events policy.

The29 permitted MMIO operations retain exact original code/image, Thumb SVC,
caller/frame, native phase and gate ownership. Widths, values and configuration
RMW lineage remain bounded. The existing `PowerControl` implementation and
cold-OFF contract are unchanged; configuration commands do not power off the
phone or update that endpoint's preparation state. Foreign/overlapping owner
contexts and incomplete bus transactions stop diagnostically. Live writes alone
accept the exact current typed `(Board,address,address+2)` architectural STRH
marker unchanged; direct accesses may have no marker. Reads and active-state
validation require no unfinished transaction. Primary frame ownership retires
at step26; outer ownership retires at step29. Retired state does not reread
expired frames. Step29/done records accepted MMIO, not a native function return.

Data/status registers, TX/RX/FIFO, interrupts, card insertion/ATR, callback
events and peer replies remain unsupported. There is no fabricated payload,
task wake, timer arm, completion delay or allocator/resource result. Fixed
lower fill callers from worker4002 remain unimplemented and unreached.

## Focused validation and native024

Initial `aux-config-v1-focused-001` records **314 PASS /19 FAIL /0 SKIP**,
127.63pytest seconds, fingerprint
`5c958dd0794bb0355c6cf22541a453481b689b86ec71d44ec15344908cc3ca2d`.
Its55 new cases expose a live bus-marker mismatch: CoreMachine marks the
current Board STRH before dispatch, while the initial guard required no marker.
All278 existing selected risk cases pass on that earlier tree. The initial
failure remains retained; it is not relabeled a final-tree regression pass.

The repair admits only the exact typed current Board halfword-write marker;
reads/state validation remain strict. `aux-config-v1-repair-001` passes
**62 affected cases /0 SKIP**,19.64pytest seconds, on final fingerprint
`7065aba2c26af0766058b997406dc11d6e6b212c1773de7fc43aee3f111da6a5`.
Only the new component and its test file change between reports. The other
eight selected files were not rerun on the final tree. Commands, complete
file selection and external-image configuration are retained in the ignored
JSON/log/XML reports; the affected command is:

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_aux_serial_config.py --junitxml=artifacts/shared/ot756-port/aux-config-v1-repair-001.xml -q
```

**CONFIRMED — NATIVE_RUN_WITH_HLE / PASSIVE_OBSERVER:** original-reset024 on
the final fingerprint completes29 accepted configuration transactions and all
14 independently observed native boundaries. These include native cache stores,
helper POP return, four callback registrations, discarded C314 read and outer
POP return at03B3D768. Native caches contain A150/0300/A000/0100/8000 and
the separate BASE snapshot0; configuration081C is8. The guest performs those
stores and returns. Endpoint step29/done has no owner; native returns are
proved by separate events, not inferred from the component step.

The component passes; whole024 is **FAIL**, exit1, before a later task's first
protected fetch02EFA6FC/raw6FA6FC, width2, Thumb SVC CPSR20000033,
LR03B80EF3/SP03158A90. TCB23BC loads odd02EFA6FD with stack
[03158138,03158A98), but that33rd target does not execute. There are43
initialized TCBs,60 runnable publications,84 queue entries,42 creator returns,
32 selectors,66 switches,32 executed first-entry-plus-next paths and33
noninitial resumes plus next instructions across22 started contexts.

All1,414 events fit below2,048 with zero observer errors. Natural IRQ/causes
remain0; generated-RAM entry and wakeup causality remain unproved. Work is
24,010 returned quanta /24,011,000 requested instructions /9,492,685 entries;
imports17,236 calls/418,866 bytes. Fresh writable NOR has no completed/pending
operation or delta; the native logo is unchanged. Artifacts remain ignored
under `m3-context-observation-024/`, observer SHA-256
`da03aa3740637dc188f1e0705a31007b678514bb60540d1936f50a3993d1e969`.
Native023 is preserved unchanged. M3/Home/game/settings/current packaging remain
unpassed; full regressions remain deferred. Fixed lower fills remain unreached.
