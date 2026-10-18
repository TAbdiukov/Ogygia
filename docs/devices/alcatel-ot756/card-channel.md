# Native card-channel initialization

**CONFIRMED — binary and restored native execution:** task1007's returning
channel-zero path calls `B46226`, then `BB9518`. It acquires the native gate,
writes halfword0200 to `06000800` at `BB9524`, waits through the original
`BB9BEE(64,0)` counter helper, releases the gate and returns to `B46236`.
This is separate from the noreturn cold-shutdown command10/poll/command1 path.
The channel's SIM role is a **STRONG INFERENCE** from surrounding code; the
physical0200 bit function, voltage and reset timing remain **UNKNOWN**.

Read-only probe030 records unchanged CPU, stack, current TCB, configuration
record and shadows, SHA-256
`b99513a499d0f3c3d75f332755f67a99871d672699ae68a738a5429784b93866`.
Its actual context is Thumb/SVC, current TCB1F7C, task stack314BC28+640h,
SP314C170, LRB46237 and native gate depth1. Original PUSHes retain channel0
at S+0, returnB46237 at S+4 and outerB453CD at S+14h. Auxiliary initialization
has retired all29 operations; the independent cold-power component is idle.

The [stateless endpoint](../../../src/ot756/card_channel_pulse.py) uses
`ot756-native-card-channel-prefix0200-observation-v1`, an explicit **virtual
policy** accepting only that original write. It checks the exact image/code,
live1007 frame, width/value/registers, current task, gate and peer state,
including the exact live Board write lease. It changes no guest data,
configuration, clock, IRQ, power state or card-presence input. Subsequent
accesses remain strict. There is no physical reset/completion or SIM claim,
new state class, serialized field or archive rewrite.

Selected `ot756-20261018-card-prefix-pulse-001` has **68PASS/0FAIL/0ERROR/0SKIP**:
15 new controlled cases,52 existing cold-power cases and one registry case.
The new cases retire the original29-step initialization, then enter the
original parent with explicit controlled prerequisites. Native PUSH/gate/
store/counter-delay/release/POP execute; two actual pre/post-store archives
resume replacement machines. Rejection and nonmutation cases include a
poisoned retired auxiliary frame that must not be reread. They do not run the
subsequent C300 configuration or establish boot.

Console/host times are11.51/13.2429675 seconds; unchanged tested fingerprint
`5f9fa515beb2c8c0e2c82f448807475567fbdc96ed7a49fe111e7db810f0f179`.
Report SHA-256 `286642b2f3b334650f0e89dff993001f40a17249f64dc31b6abee257f22b80e0`.
The source/test hashes are respectively
`1ef77d09f8b5df4f629117f6cc95ff2c2c571c2f2eb7fe57ddef233ba5603fde` /
`3f70094e75d48101841bba410dc702adc6a6b12b52affbec0428459d0579888a`.

Same-tested restored `first-boot-mailbox-v2-resume-005` loads probe030's closest
progress archive, completes this native helper and reaches C300 configuration.
Whole-run **FAIL1** is now the original STRH at `03BB9A26`, address `0600C300`,
width2, valueA352, LR `03B46241`, SP `0314C164`, CPSR60000033. Work is33093
quanta,33101000 requested instructions,11849035 entries,1058976 raw ticks/
epoch33093. Summary/manifest hashes are
`9adbb9f26f7113b0ff281a58cc1fdede219116bead3b6372d86f6b34d7e7b6e4` /
`65a227fcfe25af1103e0a62c4bb95dd98d6398d8dd50a94d831ae107b511b687`.
No finalization errors occur; native No-SIM/Home/new pixels remain unobserved.

The next bounded contract must cover original `BB98D4` configuration writes,
then `BB948C` reset/readback ownership and saved state. Static predictions for
the first three writes areA352/3000/031F; only the first has been observed at
its actual write boundary. The later native CLOCK8 RMW addresses `06000008`,
not the old proposal's `06000808`: instructions `BB94DA..BB94E2` and the C agree.
The historical proposal is retained; its address label is corrected here.
Ready/FIFO/source8 delivery, missing-card detection, SIM insertion and physical
timing remain unresolved. Full regression stays deferred.

## Live configuration bank


The [live bank](../../../src/ot756/card_channel_config.py) has the independent
policy `ot756-native-card-channel-stored-bank-v1`. Eleven finite original
halfword sites in `BB98D4` configuration and `BB948C` reset helpers own C300,
C310, C31C and CLOCK8 (`06000008`). Original instructions compute each value,
perform the CLOCK8 read/mask/store, wait and return. The bank checks canonical
image/code, task1007 geometry, initialized sparse callers, Thumb/SVC, gate0,
idle cold power and the exact current Board STRH lease.

`Board.card_channel_config` starts uninitialized with an empty dictionary. Its
first accepted access copies four values from the exact typed, completed Aux29
snapshot, then changes only its own bank. The old six-register auxiliary
snapshot remains an immutable initializer record. Loading, validating or saving
a dormant component does not seed it; initialized-state validation reads no
expired initializer or current task frame. The next native access reconstructs
its own frame proof. Idempotent stored reads/writes need no retained bus lease,
receipt or guest repair to resume a pre/post-access archive.

This is stored configuration, not an inferred C300 reset completion, C314
ready flag, C318 receive byte, C320 count, source8 IRQ, ATR or card-presence
input. Unknown callers and all unowned status/FIFO/reset accesses stay strict.
The physical purpose and timing remain UNKNOWN. The controlled and restored-native results below establish these accesses;
native005's A352 write remains a preserved pre-implementation failure. No-SIM, insertion,
Home and M4 completion are not established; full regression remains deferred.

Selected `card-channel-bank-focused-002` passes **165 checks, zero failures,
errors or skips**: new bank10/state12, existing mailbox compatibility10,
auxiliary initialization62, prefix15 and device-definition56. The original
configuration/reset helpers compute all eleven accesses and both native delays;
four actual pre/post-store/read archives continue returned replacements. The
compatibility cases cover Aux0/2/29 and full banked CPU, prior graph/blob and
backed-memory equality. Console/host times are81.11/81.8986002 seconds.
The unchanged executable fingerprint is
`9ff9fa298e736427a889a1ecd18bd6ccfa08c546e26cf4c569fab596f9261024`;
report SHA-256 `cd4517395c8dc382eea726fc29714dc600a69bc77eb66efb1c9e10b4fd71c778`.
Selection001 failed before collection because a registry test pathname did not
exist; zero tests ran. Corrected selection002 is a focused check, not a full gate.

**CONFIRMED — restored native execution:** resume006 normally loads probe030's
progress0003 with the declared pre-bank schema, executes the eleven configuration/
reset accesses and returns to native task1007. Its retained live bank is
C300=A343, C310=3000, C31C=031F, CLOCK8=8000. The old Aux29 snapshot stays intact.
Whole-run **FAIL1** is a later C300=A34B store at03BB9514/LR03B454F9/SP0314C1B0,
CPSR33; quanta33219/requested33227000/entries11865032. Two closer progress states
are saved. Summary/manifest SHA-256:
`2c179527f2bcb27a12833ed9bc0002048ab3f3b20212718d6bb3aece45b7d8b6` /
`f0be06bc8bd7da23f0b0db074a53fd33e180f592b11e0fb8c99f43c261f86b49`.
Probe032 confirms the latter boundary without changing CPU/stack/TCB/shadows
(SHA-256 `230a95ad4ff2cdc3a07fda781720d40462a5a77759e2e1760b88928957570373`).
The native activation leaf has already computed A34B in RAM56DC; gate depth0,
TCB1F7C and idle cold-power state are observed. No SIM outcome is inferred.

## Activation and native timeout progression

The same-policy finite activation site03BB9514 follows the initialized state1 /
message1A0E handler. Original BB9500 clears bit3, adds8, updates RAM56DC and
writes C300; host code only stores its low halfword. Probe032 establishes the
ordinary task1007 caller chain. The five activation controls execute the original
B454F0 fragment with explicit synthetic outer ancestry, stop before native timer
allocation and cover pre/post-store replacement archives plus caller/gate rejection.
They are not boot acceptance.

`card-channel-activation-focused-001` passes **15/0/0/0** (activation5 + bank10),
15.80 console /16.5996477 host seconds, unchanged executable fingerprint
`cf3f0a5a70553a3a0404a54a054c2bded92f673a0fbec9ed37eccfc59a8c67d9`.
Report SHA-256 `f474270008d1d2511d2d7d64a737a318f95cddb4002e19103f4aa22b31763c96`.

**CONFIRMED — restored native continuation:** resume007 loads probe032/progress4,
passes activation, schedules and dispatches its own later timer message, and enters
the native no-byte timeout cleanup B45580→B45410→BB9602. It supplies no incoming
card byte or source8 interrupt. Whole-run **FAIL1** is BASE0200 at03BB9612,
LR03B4541D/SP0314C198/CPSR33; quanta33603/requested33611000/entries11954548,
raw1075296ticks/epoch33603. Passive probe033 confirms gate1, the initialized
cleanup caller chain and unchanged CPU/stack/TCB/shadows, SHA-256
`3c26791d415774def69d1fb3d1be3b93d19bab825e39a438ad2151372e2bb3a6`.
Cleanup power pulses and live C30C require their own bounded contracts before
native code can send its final status. No-SIM/Home/insertion remain unobserved.

## Native no-byte cleanup

The live-bank v2 policy adds C30C (`0600C30C`) from the immutable Aux29
snapshot. It owns only three additional original STRH sites in BB9602/BB9572;
the stateless command-pulse v2 policy observes their three BASE0200/0100 writes.
The first actual caller is probe033's task1007, with SP=end−D0 and gate1;
the original nested PUSH creates SP=end−E0 and saves channel0 before using
that register as a gate/counter pointer. Exact image/code, initialized sparse
callers, channel provenance, gate and Board transaction ownership are required.
No status, FIFO, RX/IRQ, incoming ATR or card-presence response is supplied.
Physical electrical effects and timing remain **UNKNOWN**; this is bounded
stored configuration and **virtual policy** command observation.

`card-channel-cleanup-focused-001` passes **122/0/0/0**: new cleanup8 and
four-to-five compatibility10, retained pre-bank state12, mailbox compatibility10,
prefix15, bank10, activation5 and cold-power52. Original no-first-byte predicate,
six stores/four delay calls and nested returns execute in a controlled callback
fragment; four actual store/archive boundaries resume replacement machines.
The explicit fixture ancestry is separate from native boot acceptance. Hardware
C300=A350 is deliberately distinct from native logical shadow56DC=A250;
the host does not rewrite either to match the other.

Console/host times72.93/73.7645452 seconds; unchanged executable fingerprint
`5eca7c86c7ed2ea45562dc59792184fea256843529073f42fc294a6523e9768a`.
Report SHA-256 `491a2995d00fb99b83e87f37feebb3d0340a2b71cbd64685cfa3832af78c557f`.
The compatibility oracle normalizes only scalar dictionary item ordering;
all five values, other graph data, banked CPU, blobs and backed memory remain
exact. Current v2 states missing C30C reject; old v1 admits only the declared
current-mailbox configuration and derives only C30C from validated Aux29.

**CONFIRMED — passive restored native execution:** probe034 normally restores
033/progress1 through that exact four-register compatibility path. All six
cleanup stores execute in order:200/A400/200/A350/A200/100 at native gate depths
1/0/1/0/0/1. Three native attempts produce18 observations with unchanged guest
CPU/stack/TCB/shadows around the host callbacks. Probe SHA-256
`c86c437ab7d712bde9aff95e8ab87b3fb99c0435d7080ff55c8ff7322ec6bb84`.
Whole-run **BUDGET_EXHAUSTED2**, not boot success:35561 quanta,35569000 requested,
12273563 entries,1137952 ticks/epoch35561. Ten newer ordinary checkpoints exist.
No errors occur during finalization. LCD remains the original logo with20480
pixel writes; no native No-SIM/Home/SIM insertion is established.

Normal resume008 loads034/progress10 and advances to GUI task6000 initialization.
Its whole-run **FAIL1** is a separate finite clock-header caller at1565C/LR1BF83/
SP00036A90/CPSR20000033, with native packet033C1738/output+9. Work37371quanta/
37379000requested/12819212entries,1195872ticks/epoch37371. Two native GUI
observer points execute; the display has not yet changed. PC16122 in034 is
inside the original copy/initializer return, not proof of a wait loop. Neither
bounded elapsed work nor repeated cleanup is used as boot or No-SIM acceptance.
Summary/manifest SHA-256 `6646a356b97fb547b6f666de62ab37a9d511d00f48a05c7c6ef09d0a7bb461a3` /
`a48cc5f367b9cd78069642e59863bdfc7ad1fd16f512fb6f0428c0c9fabe27b9`.
