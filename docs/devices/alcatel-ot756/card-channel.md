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
