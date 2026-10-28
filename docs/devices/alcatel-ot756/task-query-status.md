# Task1008 serial-query status

`SerialFIFO.query_reply` supplies two finite E0 wire replies under an explicit
virtual input. The native request, RX loads, buffer stores, bit tests, cleanup
and return remain executable firmware. A new-policy original-reset checkpoint
is saved. After one guard correction, restored resume002 completes the first
positive query and starts the second; a native deadline18 ISR then stops at a
separate mailbox write before the second RX/cleanup. Those runs did not establish
No-SIM, SIM insertion, Home, a complete cold boot or M4 acceptance. Later
[Home acceptance](home-acceptance.md) and [compatibility status](OT756_STATUS.md)
document the independently accepted routes.

## Input and original consumers

`OT756Profile.virtual_task_query_status` defaults to `null`, preserving the
existing negative/error transport in diagnostic construction. [Ordinary launch
defaults](launch-defaults.md) enable value `0`. An exact integer `0`, `64`, `128` or `192`
enables the two task1008 transactions. Zero is enabled data; Booleans, other
integers, floats and strings are rejected. This is one field in an external
diagnostic profile, not a complete boot configuration.

**CONFIRMED — BINARY:** the first wrapper `B4A8EE` consumes bit7 at `B4A90E/10/12` and
performs its own Boolean store at `B4A916`. The second wrapper `B4A822`
consumes bit6 at `B4A83E/40/42` and stores its Boolean at `B4A844`. Both belong
to task1008, entry `03B476DD`, stack `[0314C524,0314C90C)`; copied receiver SPs
are `0314C84C` then `0314C85C`. Input0 produces two native false results;
`0x40/0x80/0xC0` select the original bit-dependent branches.

**TENTATIVE virtual policy:** the byte's physical meaning is UNKNOWN. It is
not recovered SIM presence, RF calibration, identity or a ready flag. Host
code supplies no Boolean result, function return, task flag or screen event.

## Guarded wire and lifetime

Policy `ot756-task1008-two-owned-e0-query-replies-v1` requires the original
TX1/RX1 request and native clocks `[E0,00]`. Control1 at `16378` starts the
transfer; after an existing positive transport epoch, RX contains one discard
token followed by the configured byte. Reads do not advance time. No error,
IRQ, TX-full or unrelated status bit is added. Physical latency is UNKNOWN.

Original `163BE` discards the token; `163D0` loads the byte and `163D2` stores
it in the wrapper buffer. Deselection, descriptor release, control0200,
clock/gate release and the received-count return execute natively. Exactly
two ordered queries are admitted; later repeats stay strict. This does not
enable a general E0 peripheral or a SIM/RF transport.

Admission checks the exact image/copied code, current pool-backed task and
stack/R10, initialized sparse ancestry, descriptor, pins, clocks, registers
and exact native Board write lease. Opaque receiver scratch `S+0x41` and the
second caller's future output `S+0x50` are not read as admission evidence.
The scratch byte already contains opaque data saved by the earlier native
PUSH of caller R3; the receiver's original LDRB/STRB later publishes the actual
reply there. Generic TX, material reply and negative receive ownership cannot
overlap the active transaction.

The fourteen startup plus two queued negative queries remain intact.
Positive task1008 replies have their own two-call journal and leave
ReceiveError's16 counters unchanged. Active ownership is rechecked against
live initialized frames; completed history is scalar-only. Immediate CPU
retirement checks expire by instruction-entry provenance, so later reuse of
the copied receiver cannot revive an old lease.

## State identity and validation

The profile snapshot, FIFOv9 and independent `serial_query_policy` enter
archive identity. `ot756.serial_query_reply.SerialQueryReply` is registered
explicitly. Older archives are rejected before replacement construction;
use a fresh original reset/checkpoint. No archive migration or digest/CPU/RAM
patch is used to enter this policy.

Selected reports have distinct source/test fingerprints:

| Scope | Result and attribution |
| --- | --- |
| Initial new20 | **19PASS/1FAIL/0ERROR/0SKIP**, fingerprint `e74ab215…`. One archive fixture assumed opaque scratch `S+0x41` remained its poison byte. The failure is preserved. |
| Corrected four archive cases | **4PASS/0FAIL/0ERROR/0SKIP**, fingerprint `a91e6878…`, 20.23 console/22.2274086 host seconds. Native execution stops before the RX LDRB, restores the returned replacement, confirms its CPU/data remain unchanged, then executes the original STRB. Production is unchanged; the other16 new cases retain their initial passing scope. This is not one final-tree20PASS invocation. |
| Retained serial integration | **51PASS/0FAIL/0ERROR/0SKIP**, fingerprint `b0b626a3…`, 54.89 console/57.5144488 host seconds: FIFO38, negative task1008 tails8, pending TX1 and material4. This separate report is not added to the repaired run as one71-case execution. |
| Device registry and metadata | **5PASS/0FAIL/0ERROR/0SKIP**, fingerprint `506d82ff…`, 1.81 console/4.1604254 host seconds. Separate discovery, backend/memory-authority and state-adapter checks after the serial metadata update. |
| Actual-handle guard correction | **29PASS/0FAIL/0ERROR/0SKIP**, fingerprint `889efb2e…`, 39.51 console/40.2734983 host seconds: final21 new query cases plus8 retained negative-tail cases. This is the current selected invocation; earlier51/5/4 reports remain separate and overlapping. |

Ignored reports are
`artifacts/shared/ot756-port/ot756-20261018-query-focused-001.json`,
`ot756-20261018-query-archives-repair-001.json`,
`ot756-20261018-query-retained-001.json`,
`ot756-20261018-query-registry-001.json` and
`ot756-20261018-query-handle-repair-001.json`.
These are controlled native fragments/save-restore checks with explicit
synthetic prerequisites, not a positive-query boot or a native SIM result.

## Fresh checkpoint and first restored attempt

`first-boot-query-status-v1-checkpoint-001` saves the fresh original-reset
prefix with diagnostic **STOPPED/exit0, SAVED**, under explicit status0.
The source/test/definition fingerprint is `506d82ff6af48f7e91ff395e6151a41db4d522985c3444990901457bdec347e9`.
The 6,806,747-byte archive has SHA-256
`beaddbe8cc8c08289f8ea3236e88c9ddafa5d1223e2067c71db822f99fc85146`,
configuration identity
`ebe3f5d3d06366a6a3154d61e546d5675f4d7ff34bfe1a486e72ca3c0f7babd4`
and checkpoint metadata SHA-256
`f6a1f4c06c1486aae531355c86590f7d5f5ee55fb26a9b32caedb67990c686b0`.
Saving that cold prefix does not complete either task1008 query.

Ordinary returned-replacement `first-boot-query-status-v1-resume-001` is
**FAIL1** at the first `1632A` halfword control write, LR `16327`,
SP `0314C84C`, CPSR `40000033`. The native channel1 handle/descriptor guard
rejects before accepting the transaction: query calls0/idle/pendingNone,
ReceiveError attempts/errors/cleanups16, frame406/ticks1041280. No positive RX
byte, query cleanup, second query or native deadline18 service is observed.
Its summary SHA-256 is
`8e22d2a2c9bccbe8a2f84c9eb28d6548b009a512efb5bb407a29195bce903e22`;
run-manifest SHA-256 is
`350635ed490253818814d555d57496947eac4d9a20683dd3ee6c3e22bf286fd9`.
This failed admission is preserved separately from later guard investigation.

Passive probe017, SHA-256
`bbdbb6de6a415a56dcd92bd5aaa58f60a612799b9f0b5ecc929749dd0f6248cf`,
confirms the original consumed handle at `03168244=1`; unrelated
`0315F4E0=0` is not an input to this request. The correction removes only the
unsupported latter predicate inherited from a synthetic fixture. Exact
descriptor/handle/frame/code proofs remain. No state fields or policy change;
the same idle calls0 checkpoint is reused with its archive and configuration
identity intact, without migration or archive mutation.

## Native first reply and second-query preemption

Restored `first-boot-query-status-v1-resume-002` preserves fingerprint
`889efb2e3641dfa4ffac3c6bdce665cc3d36fd7ae0ca630ee734c0de61e4ea01`.
The first E0 request returns configured byte0 through the original RX loads,
stores and cleanup: calls1 at ticks1041280/epoch32540, taskTCB1EFC,
SP0314C84C. The original negative prefix remains16 and error-log calls remain0.
This is **CONFIRMED native execution with virtual input**, not recovery of a
physical status value.

The second original E0 transaction starts at the same ticks/epoch. Its virtual
transport completes at1041312/32541, leaving two RX tokens and phasecomplete;
deadline18 interrupt service preempts the task before its second RX loads or
cleanup. Native deadline18 STATUS4, collector and disabled0/8000 stores now
execute. The final acknowledgement has not executed: source0 is ack-ready,
counter_serviced0/acknowledged_generation0, and its old generation2 due witness
remains retained. Model ACK readiness is not a retired native final poll.

Whole-run **FAIL1** is the distinct mailbox halfword write
`06003804=045D` at `03B5D1FE`, LR `03CD22E5`, SP `0003C270`, CPSR `33`.
Final work is32546 quanta/32554000 requested instructions/11721899 entries,
ticks1041472/epoch32546/frame407, host12.5486125 seconds, with no diagnostic
finalization errors. Logo pixels remain unchanged; no new No-SIM/Home surface
is observed. Summary SHA-256 is
`24868812dd67ebf25999aef7fe9fcd725627f03a5892b260fc5e72a96cd6003f`;
run-manifest SHA-256 is
`03416469e71ae5b89339030ac9b26427a0395f87a7f36850047611f3e5bdac43`.
The restored segment is not a fresh complete boot; first-query scoped success
does not convert this whole-run failure into a pass.

The earlier default-negative run and its first error log remain historical
evidence in [the error-log guide](error-log-timestamp.md). Clean passive
probe016 captures native startup flag `031680C0=1` at the subsequent diagnostic
task-origin queued25 write; the new query input leaves that flag untouched.
The normal timer-create path performs native RAM list insertion, so this
feature does not widen the source1-only queued25 programmer permission.

Only the first native positive-query cleanup was observed in this continuation;
the second remained pending after preemption. Full regression was deferred at
that checkpoint, whose G1 status was NOT_PASSED. Those failures/stops remain
closed history; [validation status](OT756_STATUS.md) tracks the broader scope.
Reference C is evidence only and is not compiled.
