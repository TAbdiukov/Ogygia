# Task1008 error-log timestamp

Status: **22 controlled checks PASS**, with a separate **59 retained checks
PASS**. The new-policy checkpoint is **STOPPED/SAVED**; its restored
continuation confirms the first error log's primary/ring counter pairs, then
whole-run **FAILS exit1** at a separate task-origin queued25 write. The second
error caller remains controlled/static evidence only. Native No-SIM, Home and
SIM insertion remain unobserved. This contract supplies clock input; original
instructions retain the logging work and next decisions.

Confidence: **TENTATIVE virtual input**. Original callers and instructions are
**BINARY** evidence. The earlier serial-v7 continuation and passive probe014
are **NATIVE_PRETRAP** evidence for the first HIGH read, not a successful read
under this contract. The later first two pairs are **CONFIRMED —
RESTORED_NATIVE_CONTINUATION_WITH_HLE**. Controlled fixtures and native
continuation results remain separate.

## Boundary and value

The earlier [serial-v7 continuation](log-timestamp.md#latest-task1008-mode80-boundary)
retires the first task1008 E0 error query, then stops before halfword HIGH at
`03B72062`, address `06006004`, LR `03B5CF41`, SP `0314C864`. Passive probe014
corroborates this task, stack and initialized sparse ancestry. It supplies no
counter result. The second error caller is established by original code;
its execution has not yet been observed.

[`ErrorLogFrameTimestamp`](../../../src/ot756/error_log_timestamp.py), policy
`ot756-task1008-two-error-log-frame-pairs-v1`, uses the existing opted-in
source1 frame count modulo `0x297000`. The original leaf reads HIGH then LOW
at `03B72062/64`, merges the halves and returns. HIGH latches the complete
frame number; LOW returns that sample's low half even if an ordinary board
epoch crosses a frame boundary. Reads do not advance time, acknowledge an IRQ,
write a log record, invoke a callback or change guest CPU state directly.
Physical clock phase and frequency remain **UNKNOWN**.

Exactly four pairs are permitted, in this order:

| Pair | Outer return | Record | Leaf LR |
| --- | --- | --- | --- |
| 1 | `03B4A25B` | Dedicated record `503C` | `03B5CF41` |
| 2 | `03B4A25B` | Selected native ring record | `03B5CFB5` |
| 3 | `03B4A26D` | Dedicated record `503C` | `03B5CF41` |
| 4 | `03B4A26D` | Selected native ring record | `03B5CFB5` |

The native error logger's fixed tag/event are `C009/10`. The ring begins at
`5064`, has 40 records of `0x20` bytes, index byte `5564` in 0–39 and occupancy
byte `5565` in 0–40. Before each ring sample the guard checks the preceding
primary receipt against the native primary timestamp/tag/event and marker
`ABBA6556` at `556C`. Native instructions perform those stores and later ring
updates. No host bridge writes substitute for that publication.

## Ownership and lifetime

Each access requires the exact supplied image and current original caller,
leaf, literal and copied gate code; Thumb/SVC, gate1 outside an IRQ handler;
and the current initialized TCB pool slot with task1008 entry `03B476DD`,
stack `[0314C524,0314C90C)`, R10 and SP at profile end minus `0xA8`.
Only initialized words of the sparse `0xA0`-byte ancestry are read. Inherited
scratch words, unused stack bytes and record padding remain opaque.

The clock must already be armed or due, with no active source1 handler.
The existing task1002 mode0 logger and source0/source1 timestamp owners keep
their own guards. Board dispatch selects this owner only at its finite site;
the shared LOW validator accepts it only through the exact typed peer proof.

Pending state must resume the actual post-HIGH instruction at `03B72064`
with its retained HIGH result. A direct host read still at HIGH, or a consumed
LOW still at `64`, cannot stand for retired native instructions. Post-LOW
`66` checks the typed scalar receipt and CPU result. The four-entry journal
retains scalar chronology after retirement; it does not reread an expired
logger frame or record. Current original-code proof uses the existing typed
RomLibrary image/copy checks, with no separate image cache on this component.

## State compatibility and validation

The owner is `Board.error_log_timestamp`, explicitly registered in the state
graph. State identity adds `error_log_timestamp_policy`; it deliberately
rejects the older serial-v7 archive before replacement construction. Use a
fresh original reset and save a new normal checkpoint. No archive metadata,
configuration hash or graph is edited to bypass that boundary. Loading a
later compatible archive uses the returned replacement machine and rebuilds
the typed peers before checking pending shared-leaf ownership.

The22 [new controlled cases](../../../tests/test_ot756_error_log_timestamp.py)
pass with zero failures/errors/skips in24.26 pytest-console/26.6555836 host
seconds, unchanged fingerprint
`e3cba859d534170a31ad403c856a4559ffffe63078c8bd65bab6997f4d202f98`.
They execute both original logger callers from synthetic task/clock/ancestry
prerequisites, including all four pairs, native primary/ring publication and
four actual post-HIGH/post-LOW replacement archives. They also cover a later
frame epoch while HIGH remains latched, corrupted primary publication,
sparse unread fields, ownership/literal failures and policy rejection before
construction. These fragments are **FIXTURE** evidence, not cold-boot logging.
Report: [focused001](../../../artifacts/shared/ot756-port/ot756-20261018-error-log-focused-001.json).

The earlier retained batch separately passes25 task1002 logger and34 source1
snapshot cases:59 checks, zero failures/errors/skips,41.89 pytest-console/
43.1526131 host seconds, fingerprint
`d4a59b3bb6bbf2b00c692e9b1ef0290e89e5da137874c9a05e397e8e81a4df24`.
Only the new test file differs between the two reports; production hashes
match. This is not an81-case final-tree invocation or a full regression.
Report: [retained001](../../../artifacts/shared/ot756-port/ot756-20261018-error-log-retained-001.json).

Fresh `first-boot-error-log-v1-checkpoint-001` repeats original reset,
relocation, kernel entry, startup admission and the startup logo, then saves
before the source1 request at `03B72364`. Its formal result is **STOPPED/exit0**,
checkpoint **SAVED**, with no finalization errors. The archive is6,806,558 bytes,
SHA-256 `3b133297e858aaa1ae808a016333f16cb7d86f00a55cb048acd65ecc1856ac2e`,
configuration identity
`a93f093239de209fecfb36b5587d2700630e8c0d9b7d3ee2ebc18859af7c9d45`.
It uses the earlier `d4a59b3b…` fingerprint; the error-log owner is dormant
with calls0/pendingNone. Adding the new tests changes the tested fingerprint,
not this configuration identity. The checkpoint proves its cold prefix only.

The ordinary `run.py` launcher is also checked with explicit OT756/headless,
fresh NOR and a `KERNEL_ENTRY` stop. It reaches original reset/relocation/kernel
entry in399 quanta, exit0/formal **STOPPED**, and includes the dormant new owner
in both summary and run manifest. This is CLI integration and a kernel prefix,
not counter-input execution or completed startup. Its [run manifest](../../../artifacts/devices/alcatel-ot756/error-log-cli-kernel-001/run-manifest.json)
has SHA-256 `cb287c802ff148834b711674e64b84d0906d9fcab04617fbef413df165e97a54`.

## Restored native continuation001

`first-boot-error-log-v1-resume-001` uses the returned normal replacement from
that checkpoint. Fingerprint `e3cba859…` is unchanged before/after, with no
finalization or passive-observer errors. The first task1008 E0 cleanup is17;
the second E0 query is **NOT_REACHED**.

The new owner completes two pairs, both under outer return `03B4A25B`,
TCB `1EFC`, SP `0314C864`. Primary `503C` and ring `50A4` (index2/count2)
both latch frame406, HIGH0/LOW406, at ticks1041280/epoch32540. Reaching the
ring sample also verifies the original primary timestamp/tag/event and marker
publication. This confirms the first error log's native clock-input route;
the second caller `03B4A26D` remains fixture-only. It is not a claim that all
four pairs or both startup error logs execute in this run.

Whole-run **FAIL1** is the next halfword write of0 to `0600601C`,
PC `0001BD1E`, LR `03B7E175`, SP `0314C870`, CPSR `60000033`, in task1008.
The existing queued25 guard requires its source1 handler; the clock is armed
with handlerNone at this unrelated task-origin write, so that guard stays
strict. Binary call-chain analysis places it in the logger's diagnostic
branch; it is not proof of a normal initialization timer request. The live
diagnostic-flag value has not yet been captured. No new counter program is
accepted.

The normal returned opportunity reaches ticks1041312/epoch32541/frame407
and latches deadline18 due generation2, with source0 handlerNone. Native18
STATUS/collector/ACK has still not executed. Work is32,541 returned quanta,
32,549,000 requested instructions and11,719,826 instruction entries;
elapsed host time is10.4122459 seconds. NOR remains144 completed/noPending.
The native-written startup logo remains unchanged at SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.

Summary SHA-256:
`6fab6b843eb1a51dc64d379fc17d43aa4919558d0b36e493d9a697a615ebc592`;
run-manifest SHA-256:
`4eb5375306c2ed61ee99f30b88152d1540506d7587d55bfb2a09b0d0ccc253e7`.
This is a restored continuation with virtual clock input, not a fresh complete
boot, new LCD surface, No-SIM/Home/SIM result or G1 pass. Focused checks and
incremental commits are authorized; full regressions are deferred for the next
two milestones.

Sources: [component](../../../src/ot756/error_log_timestamp.py),
[Board](../../../src/ot756/board.py),
[state adapter](../../../src/ot756/state.py),
[shared source1 leaf guard](../../../src/ot756/frame_snapshot.py), and ignored
`artifacts/devices/alcatel-ot756/native-log-counter-probe-014/probe.json`.
Reference C remains evidence only and is not compiled.
