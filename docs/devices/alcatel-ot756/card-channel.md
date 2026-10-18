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

## Native idempotent PIN81C setter

**CONFIRMED — original instructions, passive capture and native continuation:**
the status handler copies native channel0/status7, then calls B44B44 before
examining the status. This is a configuration setter, not a presence query.
AtB44B4A it reads0600081C, clears bit3, shifts argument1 by3, ORs and writes
8 back atB44B66. Incoming R3=700 is overwritten; it is not a presence mask.
The completed Aux29 snapshot already stores8, and no later changed PIN write
is admitted. Original arguments, mask/shift/store and returnB43324 remain guest
instructions. Probe037 SHA-256
`251adcdbae689c4926f72c74818567f7571c56abfffddc8f43185eadfc2dc85d`
confirms task1007/gate0/SP0314C1A8/LR03B43325 and the five initialized returns,
with CPU, stack, TCB and sampled fields unchanged.

The [stateless pair](../../../src/ot756/card_pin_mode.py) uses policy
`ot756-native-channel0-pin81c-idempotent8-v1`. Exact image/code/literal, original
read/write registers, mode, task/profile, sparse callers, typed Aux29 snapshot,
consumed copied channel0 and current Board transaction lease are required.
Read8/write8 changes no backing or old snapshot. Other arguments/selectors,
non-idempotent stores and the separate bit3 getter remain strict. No card status,
presence, voltage, IRQ, completion or physical insertion effect is supplied.
The preserved configuration baseline remains **virtual policy**.

`card-pin-mode-focused-002` passes **72/0/0/0**: new PIN9, oldAux62 and registry1.
Four actual pre/post read/store archives continue returned replacements; negative
code/frame/argument checks and a consumed-channel-only spy prevent reading the
future copied status, upstream slot or uninitialized fields. The fixture declares
its callback ancestry and input; it stops before native status handling, not at
boot. Console/host times42.90/43.6772165 seconds.
Unchanged executable fingerprint `a351697b0cacf21476f6374ac697f84c9b5535b110604b6bf020620e992927be`;
report SHA-256 `961f00f8a2cd6503badb3e7af68c5516f6b0bba264d1d8338e42f50a42c631b3`.
Selection001 collected zero tests: a frozen draft hash changed during promotion,
so the hash guard stopped before Board/fixture installation. It is preserved;
selection002 validates the completed exact promotion.

Normal resume011 loads037/progress2 and completes the native idempotent PIN
pair/status handling. Whole **FAIL1** is then CLOCK8 read06000008 at03B42AEC,
LR03B42B79/SP0314C180/CPSR33, task1007. This native manager RMW clears bit15;
it needs a separate live-bank caller contract. Work38088Q/38096000requested/
12955928entries,1218816ticks/epoch38088. Probe038 corroborates the new gate0
caller without guest repair (SHA-256
`bc803082821fc829be2d27be400312d843a38fee114c8c79d49f0bead9dcb61b`).
No No-SIM/Home/new LCD or insertion is established; full regression stays deferred.

## Terminal clock clear and command pulse

**CONFIRMED — binary, passive boundary and restored native continuation:**
task1007's terminal manager reads CLOCK8 atB42AEC and writes its original
clear-bit15 result atB42AF2. The live bank changes8000 to0; this is stored
configuration, not a physical clock-disable model. Probe038 owns the exact
seven initialized returns, gate0, LR B42B79 and SP=end−E8.
`card-clock-clear-focused-001` passes **26/0/0/0** (clock7, bank10, PIN9),
24.49 console /25.5116906 host seconds, unchanged fingerprint
`70049ab5082cd533e9ab2f54a995376386d9eeea0f6c67e265af3d2240935f3a`.
Report SHA-256 `305dfcebc878e1e08f3a33c1d3e82d70d14e3fa1fb4b25db20255395c3b41c39`.

Normal012 passes that RMW, then stops at the original BASE0100 command at
BB953E, LR B44B97/SP0314C180/CPSR33. Probe039 observes its native gate1 and
nine initialized frame words without repair (SHA-256
`c22773b3065b0772b189529e494a1827131d61a9dea780ead87119bb51448c94`).
The existing stateless pulse policy now observes only this additional exact
store. Native PUSH, gate, store, counter delay, release and POP execute.
No power transition, time advance, status, IRQ or card-presence effect is added;
the physical command remains **UNKNOWN**, command observation **virtual policy**.

`card-terminal-pulse-focused-001` passes **87/0/0/0**: terminal5, prefix15,
cleanup8, cold-power52 and clock7. Controlled original fragments and actual
pre/post-store replacement archives are separate from native boot evidence.
Console/host times32.46/33.5147310 seconds; unchanged fingerprint
`65732377a5d3b465b81c6a17209e5513e56660923cd269e3c329e7a4402746b3`.
Report SHA-256 `22632e28b8548b94f80e554b17479422cbe1d302a9b1118f76ff15c437279c59`.

Normal013 passes the terminal pulse and normal014 continues another10000
ordinary opportunities. Both end **BUDGET_EXHAUSTED2**, without an unsupported
access or finalization error. Latest014 work is53086Q/53094000requested/
14855419 entries,1698752 raw ticks/epoch53086. Native task5001 is scanning
real directory records for voice-reference initialization; sampled paths advance.
The77-record catalogue copies match their sources. GUI6000 is suspended in
native wake/dispatch handoff to that higher-priority worker, not a demonstrated
DSP-reply wait. The inner WID loop has50 probes; the complete outer-work bound
is still under investigation. No resource result or GUI screen is synthesized.
LCD remains20480 original logo writes; No-SIM/Home/insertion remain unobserved.
