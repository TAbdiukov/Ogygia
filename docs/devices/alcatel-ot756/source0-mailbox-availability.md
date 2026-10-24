# Source0 mailbox availability and timer reuse

The general mailbox transport accepts opaque TX words independently of the
producer's task, timer index, packet opcode, or copy-chunk size. Source0 still
owns its actual interrupt protocol: a retained due event, native dispatcher
frame, original input instructions, body progress, and final status poll.
This is virtual transport readiness, not successful DSP execution.

This evidence uses the external image identified in [the device evidence
index](README.md), SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Addresses below are runtime addresses; code spans are half-open.

## An expired node can be reused before acknowledgment

Native run081 published the formerly rejected deadline-index6 callback:
nine words in three commands, beginning `013A`. It then reached the old final
ACK check, which incorrectly required the expired software node to remain
cleared after its callbacks had run.

The ordinary, read-only [probe082](../../../artifacts/devices/alcatel-ot756/native-general-mailbox-node-probe-082/deadline-node-probe.json)
captured the causal sequence without changing guest RAM, CPU state, time, or
the original failure:

| Native boundary | Node6 at `03167CA8` | Native list |
| --- | --- | --- |
| `000175A0`, after clear | active0, nextFF, kind1, target0, remaining0 | head6, count0 |
| `000175C0`, after unlink | same cleared node | headFF, count0 |
| `03CD22D8`, before the DSP copy callback | active1, nextFF, kind0, target586, remaining3 | head6, count1 |
| Final `00016BEE` poll | same newly armed node | head6, count1 |

The selected expiration was frame583. Original code in
`[00017592,000175C0)` retired and unlinked it; native insertion code in
`[00017384,0001751E)` could then reuse that slot. The probe report has SHA-256
`13d4ae2686efb5f50a34b929f99ff3665651a552b8113f609aa58f2002a9905d`.

The model now checks the cleared/unlinked node at the genuine collector's
counter read/store boundary, before callbacks execute. Final ACK uses the
existing typed deadline-counter journal: a later write sequence, collector
SP `0003C2B0`, gate0, the same interrupted TCB, and first/retired timestamps
within the selected IRQ. It does not reopen the reused node. No new serialized
field, guest write, timer program, or callback is supplied by this change.

Run083 subsequently reached `counter_serviced=8`, then exposed a separate
tail-caller restriction. Its [summary](../../../artifacts/devices/alcatel-ot756/native-general-mailbox-resume-083/summary.json)
retains that failure rather than treating it as boot completion.

## Callback LR is not a timing-register input

At run083's `00016DE2` H30 read, LR was `03CD1FA5`. The original body calls its
slot callback at `[00016DC8,00016DD4)` and conditionally skips the deferred-work
call at `[00016DD4,00016DE0)`. LR therefore depends on the callback that just
returned; the H30 instruction and final POLL do not consume it.

Counter ownership retains the actual event and IRQ frame, fixed instruction
PC/SP, Thumb/SVC mode, dispatcher R8, interrupted-task R10, gate depth, and
native body/header/read order. H30 and POLL receipts retain an opaque uint32 LR;
the immediately post-read CPU must still contain that captured value. Scalar
receipt proofs join the active or retired service and its timestamp bounds.
H30 must equal `frame_number // 1326`; POLL must match the selected status
(`1`, `4`, `8`, or the separately owned RX `2`) or its retired `8000` result.
Unrelated packet contents or deferred-queue entries do not authorize these
timing inputs.

Run084 [ended at its work budget](../../../artifacts/devices/alcatel-ot756/native-general-mailbox-resume-084/run-manifest.json)
with no new Trap: quanta40992, instruction entries13053751, and
`counter_serviced=23`. Budget exhaustion is not boot acceptance; no No-SIM
screen is established by this evidence.

## A queued acknowledgment survives journal aging

[Run086](../../../artifacts/devices/alcatel-ot756/native-general-mailbox-resume-086/summary.json)
exposed a separate scalar-lifetime error at ordinary copy PC `00016122`.
Queued program35 became due at frame1228 while its last completed ACK was34.
Source0 correctly selected generation35, but its32 retained service records
were all later `deadline18` services. The old queued record had aged out; the
selected generation was no longer an exact witness for the completed ACK.

Source0 policy `ot756-general-mailbox-source0-status-frame-v7` now retains
`queued_acknowledged_generation`, initialized0 and updated only by the genuine
queued final POLL alongside the counter's existing ACK. Queued-counter policy
`ot756-source1-inclusive-framegrid-queued25-counter-v3` validates their exact
mirror, independently of a newer selected generation. Retained queued records
still have to agree. No caller whitelist, timer advance, guest RAM write,
callback, or fabricated acknowledgment is added.

The exact preceding v6/v2 composition can restore only when Source0 is idle,
queued pending/due are absent, and typed old Source0 generation equals the
queued ACK, with zero serviced count exactly when ACK is zero. A future active
program may remain pending. The new scalar is mandatory in current saves;
old active owners are rejected rather than assigned an unproved completed ACK.
The ordinary086p15 archive met this proof with selected/ACK34 and future
program35.

[Run087](../../../artifacts/devices/alcatel-ot756/native-stable-queued-ack-resume-087/run-manifest.json)
resumed that archive normally, passed the new due event, and retired native
ACK35 in both components. Its summary ended idle at quanta61992,
instruction entries15743738 and1344 IRQ entries. The raw runner reached its
budget with status2 and no new Trap; the outer report returned1 because the
concurrent test fingerprint changed. This does not establish whole-tree
stability, boot completion, or a No-SIM screen. Manifest SHA-256:
`4cafceab836ed9da9644b7fcf242965a8fce1aa9b8fdaf7ad2a43584510f3625`.

## Focused validation

[Run035](../../../artifacts/shared/ot756-port/mailbox-availability-035.json)
passed73 selected transport, Source0, deadline, and rearm checks with no failures,
errors, or skips. Its global fingerprint changed during unrelated concurrent
work, so it does not establish whole-tree stability. Report SHA-256:
`50c758e9a1c5d20103fcfe4d49ae70be8007e35c372e7355bb487e2afe64b39f`.

[Run036](../../../artifacts/shared/ot756-port/mailbox-final-txready-source0-rx-focused-20261021-036.json)
recorded78 passes and8 failures across86 selected TX-ready, generic Source0,
and RX cases. The eight failures were obsolete fixture expectations that the
Source0 phase must remain idle after TX ACK: additional archive/return epochs
can legitimately make the independent A8 response due. The corrected checks
retain the completed TX receipt and require any pending RX event to remain
selected, unread, and unacknowledged with its interrupt cause intact.

Only those eight parameter cases were rerun in
[036-r2](../../../artifacts/shared/ot756-port/mailbox-final-failed-20261021-036-r2.json):
8 passes, no failures, errors, or skips,14.64 console seconds and
15.2404556 host seconds. Its tree fingerprint remained unchanged at
`f19d2c395b91ad3ae24f215b3eed66f2fa1bb0859d09e392e6e9212ad92f6467`;
report SHA-256 is
`b4d4c1ae70d3ce23ee3741c56a2b863a33d415e0ebac8c0eeb7deb82ae62fd93`.
This closes the86 selected identities across the original run and targeted
rerun, not a fresh86-case run. The full regression remains deferred.
Controlled fragments and native continuations above do not establish DSP job
success, a No-SIM display, or SIM insertion.

[Run038](../../../artifacts/shared/ot756-port/queued-ack-aging-focused-20261021-038.json)
recorded79 passes and1 failure across80 queued/Source0 checks. All seven new
cases passed, including a genuine queued ACK followed by32 native empty-TX
ACKs, a later queued expiry, two returned-replacement archives, and native
final-POLL retirement. The queued notification tail remains an explicitly
controlled protocol prerequisite. One older isolated synthetic-history test
omitted the new scalar; its corrected control input retained the original
overcount rejection. Only that failed node was rerun in
[038-r2](../../../artifacts/shared/ot756-port/queued-ack-aged-fixture-20261021-038-r2.json),
which passed1 with no failures, errors, or skips. This is an80-identity closure
across the original run and targeted rerun, not a fresh80-case run. The three
production files and new seven-case fixture remained unchanged during038;
its global fingerprint changed during concurrent work.

[Run039](../../../artifacts/shared/ot756-port/queued-ack-state-focused-20261021-039.json)
passed101 state checks, including20 new cases, with no failures, errors or
skips (156.74 console seconds;158.1286 host seconds). The five interacting
OT-756 source files and seven selected fixtures were unchanged. The global
fingerprint changed during unrelated concurrent work, so this is scoped
validation. Report SHA-256:
`4774161eca6de18bc67661e455e9902a1d65b16b23cc6597a585b5cb515d1d7b`.
Its selected-file pin report is
`f5c09090cba4835555f3e58d896cd6827950f81b9acc87c2e360bcab5e240cd7`.

Native088 normally resumed087p8, passed the same completed-generation
boundary, then stopped at quanta62312/instruction entries15853712/IRQ1354
on ARM fetch0400193C, LR16785, SP36958, CPSR13. Original wrapper16714 calls
this GIF-open-shaped import through11F50 and03C01664. This is the next missing
library boundary, not a mailbox failure or completed boot. Native087's two
text requests are Russian Personal/Professional category database labels;
they do not establish a No-SIM screen. Full regression remains deferred.

## Simultaneous pending events

Native092 later reaches two genuine timer expiries at the same frame1428,
ticks2086912/epoch65216: queued39 and deadline396. Source0 is idle after
queued ACK37/deadline ACK394. No TX/RX mailbox work is pending. Its historical
single-event guard stops before selection; the generic error wording mentions
mailbox work but this observed collision contains only timers.

**CONFIRMED — binary:** native16CF6 tests deadline status4 and16D06 calls17540.
Queued status8 is tested later at16D96, and16DA6 passes their separate flags
to12030/B7DCD8. A deadline-only service leaves the queued flag and queued
counter untouched. RX precedes these operations; the TX drain lies between
deadline and queued handling.

Source0v8 keeps the existing single-selected-service and ACK grammar. Its
explicit **virtual policy** selects the oldest real due tick, breaking ties
by native body order RX/deadline/TX/queued. This does not recover physical
interrupt priority or promise a hardware combined-bit status word. Every
contender is validated before selection; unselected events and their cause
survive. FIRST may admit the selected service with a pending peer. Final POLL
retires only its actual owner; another native IRQ handles the retained peer.
No event, callback, acknowledgment, guest queue or timer advance is synthesized.

The policy changes no serialized fields. Exact v7 active selected owners
retain their already selected event and full validators; they are not
reselected or assigned defaults on load. Prior complete identities stay in
order, and only the immediately preceding GIF-enabled v7 core is appended
(16 unavailable/5 available historical variants). Pre-v7 missing-ACK schema
migration still requires the earlier closed-owner proof.

Native093 normally loads092p0 (the ordinary re-save of091p8), services the
collision and retires queued ACK39 and deadline ACK396, then reaches later
deadline ACK408. It ends FAIL1 at66199Q/18119820 instruction entries/1475 IRQs
on the older NOR-property task/destination restriction: B4D664/LRD47E23,
SP03154A80, R4=030063FB. The hardware LCD now has40960 cumulative pixel writes
and displays an original red Russian warning, "Battery discharged! Charge it!"
This is the first visible GUI beyond the logo, not No-SIM or Home. Its PNG
SHA-256 is `40a237c7a657753fbb439b8bfdadf10a4666996b93079ab611a343f0478b66e4`.
The native Trap and concurrent test-fingerprint finalization error are both
retained. Native rendering was not supplied by the GIF host decoder.

Focused044-r5 passes29 checks (new10, deadline10, rearm7, mixed2), with no
failures/errors/skips:27.65 console/28.2774 host seconds. It executes both
original handler bodies, independent native final POLLs, real deferred
notification enqueues and three returned-replacement archives. Explicit
fixture prerequisites mask deferred dispatch and initialize original callback
and queue services. Four preceding first-failure attempts remain preserved:
constructor preemption, its native mask-shadow interaction, an uninitialized
default callback, then a CPU-only archive boundary before the next ordinary
epoch. Repairs affect only that new fixture; the approved runtime arbiter did
not change. The archive now observes the real next positive epoch and retains
the peer cause/selection instead of relaxing state validation.044-r5 report
SHA-256: `deaa40370e72ee9b1acd3f6a2c633c7d59bcdada1f9536ac8a092f5f156f662f`.

State045 initially has2PASS/1FAIL from a fixture expecting ACK-pending after
an ordinary stop had already advanced the board epoch. Its fixture-only
repair asserts the real elapsed epoch and ACK-ready state.045-r2 passes123
explicit state checks (new13 plus retained110), no failures/errors/skips,
183.50 console/184.3915 host seconds. Its report SHA-256 is
`78d8f63746a17746882621ade4114ad30d59b762cb55d5134f4aae65b065b746`.
These separate final selections close152 distinct cases. Both retain original
global changed-tree flags while scoped model source/fixture pins stay fixed.
They are not a full repository regression; that remains deferred.


## Nested native dispatcher frames

Source0 v9 retains the same native event, body, counter and final-POLL
ownership when a higher-priority Source0 interrupt preempts native deferred
work. The canonical stack addresses in the earlier evidence above are offsets
from the current Source0 handler SP, rather than permissions for one fixed SP.
The [nested IRQ evidence](nested-irq.md) records probe103's depth 2 handler at
`0003C294`, its unchanged outer task frame, and its separate 52-byte ARM return
frame. Native entry saves the interrupted R8 before loading the current
handler's dispatcher R8; the saved value is therefore opaque return state.
Both return frames remain byte-exact while active. No task, callback or return
address catalog is introduced.

Only nested owners add `handler_sp`, `irq_depth` and the active `irq_frame`;
retired Source0 records keep just the two geometry scalars. Depth 1 handlers
and records retain their exact earlier shapes. Deadline-counter v3 carries
those same two scalars for a nested collector. DSP/RX timing receipts resolve
their stack offsets through the matching active or retired Source0 owner,
without reopening an expired IRQ frame. The supported workspace is a
conservative virtual extent anchored by the original reset SVC and IRQ stack
tops; each additional native IRQ entry must fit its original 0x34-byte (52-byte) save.
This is not a claim about the complete physical IRQ stack capacity. Source1
nested-service support is a separate boundary.

[Run104](../../../artifacts/devices/alcatel-ot756/native-nosim-resume-104/run-manifest.json)
resumed the unmodified pre-FIRST checkpoint and passed the previous nested
frame restriction, including native body/header work. It then stopped at the
separate write-only power command `10`. It does not prove native final ACK,
architectural IRQ return or a No-SIM display.

[Focused013](../../../artifacts/shared/ot756-port/source0-nested-focused-20261023-013.json)
passed 72 checks at Source0 R3 (27 new nested, 37 retained Source0 and 8 generic
transport checks). After removing only the saved-R8 value restriction,
[013-r2](../../../artifacts/shared/ot756-port/source0-nested-opaque-r8-focused-20261023-013-r2.json)
passed 14 affected checks at R4, including two native-body/ACK positives with
arbitrary saved R8. The 73 intended check identities across those runs exclude
the obsolete saved-R8 negative; this is not a fresh 73-case run under one
fingerprint. All production and selected fixture hashes were stable within
each run; global fingerprints changed during concurrent fixture work.
The [scoped union audit](../../../artifacts/devices/alcatel-ot756/hle-investigation/nested-source0-2026-10-23/source0-validation-union-013.json)
retains both reports and their exact node identities. Full regression remains
deferred.

## Pending peer admission within one CPU quantum

**CONFIRMED — native saved-reset continuation and passive probe:** run110's
terminal summary obscures the failing boundary. Probe112 captures the original
Python call before rethrowing the unchanged Trap. At the second native FIRST
(`00016BD8`, Thumb/SVC, LR`214`, SP`3C2E8`), Source0 is idle with no selected
kind. Deadline320 has completed its original final POLL at93910Q. Queued39
has already been due since93905Q, and its peripheral cause remains asserted.
The original dispatcher starts the next service before the end-of-quantum
observer can select that retained event. Its eventual observer selects queued39
after the failed instruction, explaining the different terminal summary.

The repair admits an already due peer at the original FIRST. The existing
oldest-due/native-order **virtual arbitration policy** is shared by this path
and the epoch observer. A pure plan validates every contender before changing
selection. It requires the current clock grid, the asserted cause, a matching
stable acknowledged-generation scalar and the latest actual final-POLL
retirement receipt from this same epoch. Original image/copied code, IRQ frame,
task, execution state, gate, caller and overlapping-device ownership checks
remain in force. Mailbox-TX additionally checks its original helper before
selection. The complete contender plan is checked again after frame reads.

Only Source0's selected owner is then installed. No clock advances, event is
created, producer is acknowledged or interrupt cause is changed. The original
LDRH, handler body, native final POLL and return continue to execute. Malformed
or changed peers fail before that selection is committed.

Source0 remains v9: no serialized fields, event protocols or arbitration
settings change. State validation permits the same proven idle/post-POLL
boundary with a retained peer; loading validates it without selecting an event
or running an epoch observer. Admission still waits for the actual FIRST.

**CONFIRMED — controlled native fragments and replacement archives:**
[focused022](../../../artifacts/shared/ot756-port/source0-same-epoch-handoff-focused-20261023-022.json)
passes80 cases (19 new,61 retained timer/arbitration/ACK cases), and
[focused023](../../../artifacts/shared/ot756-port/source0-handoff-state-focused-20261023-023.json)
passes25 (15 new,10 retained active/nested/latch archive cases). Both succeed
on their first attempt with no failures, errors or skips, at unchanged global
fingerprint `f315736c39a536e8b82d99ea60c36651ea70b8cf8bd28bec7785403d26efd826`.
The reports retain exact pytest argument arrays, firmware identity and file
pins; their SHA256 values are respectively
`39c6b6c011892a6ceeb178c5329b4f67b1a35bc93cd24f7b1b7027ae4ad43f04`
and `f799b5f85799a5cad879338629859e35d90b84e4b976fad6b6fd8d0ecd70270c`.
Runtime positives execute the original next FIRST, body, collector, final ACK
and POP; controlled second entries do not establish a full architectural
vector-return sequence or reset-to-screen boot. Archives cover post-POLL,
returned and next-FIRST boundaries without running an observer on load.
These105 selected passes are not a full repository regression gate.

## Application activity does not authorize timer inputs

**CONFIRMED — passive native capture:** run115 reproduces114's later
`1762E` stop from its unchangedp20 checkpoint. All four initialized body words
and selected status4 match. The rejected software byte03167ACF is1; MEC at
03166AEC and packet count03167ACD remain0. The probe leaves CPU, work, Source0
state and sampled RAM unchanged and rethrows the original Trap. Report SHA256:
`22534f1b444db979a00938d4793d3fcc8af3f6f1539235d0a87d15f3c4e732a9`.

These three ordinary firmware activity bytes no longer gate passive timer
inputs. The real body frame, selected status, native collector, code identity,
IRQ/task ownership and transaction checks remain. Separate DSP accesses and
acknowledgments retain their own bus contracts. The endpoint supplies no
application result and changes none of those activity bytes. Policy v9 and
the serialized schema remain unchanged.

[Focused025](../../../artifacts/shared/ot756-port/source0-application-body-focused-20261023-025.json)
passes83 cases on its first attempt (17 new,66 retained), with no failures,
errors or skips. Native first LDRH and17540 collector instructions execute with
nonzero activity; two active replacement archives retain that state. Arbitrary
count fixtures stop after the first timer load and do not establish DSP or
application parsing. Global/source/test pins stay unchanged at fingerprint
`cfdb389f61d4510a68066914959ec3255ab26f6412cfec1fcd1ccf3600a47cca`;
report SHA256 `e95600f53944aa7e66c1705c28014044f3ec49e98de9e0019f93630ead8b7826`.

**CONFIRMED — native saved-reset continuation:**116 passes the original stop
and runs its full3000Q allowance to106699Q/42147520 instruction entries/2529
IRQs without a trap or finalization error. The No-SIM LCD image remains exact.
Its whole outcome is **BUDGET_EXHAUSTED2**, not completed boot. No full suite
is run.

## A nested keypad IRQ can suspend the captured owner

**CONFIRMED — passive native capture:** the language-setting continuation191
stopped before its Select was delivered. Probe196 rethrows that same Trap at
`03B5E6C6`, inside the original keypad delay. Native IRQ depth is2 while the
captured Source0 owner has depth1. The current TCB, root pointer, original
Source0 PUSH, interrupted frame, task stack and clock bounds all still match.
The [closed proof](../../../artifacts/devices/alcatel-ot756/native-source0-keypad-proof-196/closed196-proof.json)
retains those predicates, the unchanged CPU/work proof and original failure.

Captured-owner validation now permits a deeper current native IRQ depth while
the outer handler is suspended. Every actual Source0 timing/status operation
still requires its owner's exact depth, PC/SP, execution state and native
inputs. Original image/copied code, frame, TCB, transaction and clock checks
remain. Policy v9 and the saved grammar do not change; no IRQ, callback, ACK or
guest write is supplied.

[Focused088](../../../artifacts/shared/ot756-port/source0-preempted-focused-20261024-088.json)
retains38 passes and eight fixture failures: the new architectural IRQ fixture
omitted the dispatcher's installed in-service mask, causing repeated IRQ entry
before the keypad handler. After declaring that mask and the parent mask,
[focused089](../../../artifacts/shared/ot756-port/source0-preempted-focused-20261024-089.json)
passes all10 new cases with no failures, errors or skips. They execute original
ARM entry, keypad status/enqueue/delay and architectural return for outer
depth1/2 owners; two replacement archives resume while suspended. Changed
frames/TCB and a service attempted at the wrong depth remain diagnostic.

The36 retained cases from088 and10 new cases from089 give46 distinct selected
passes, not a fresh46-case run or full regression gate. The089 report SHA256 is
`61553388f8a0617aba7f6e21778657e350b747a412ee4c537a8db5c54eeea69e`.
Neither191 nor196 observes a language write or establishes settings durability.

## A nested Source1 handler can suspend the captured owner

**CONFIRMED — native215 failure:** the no-input IrDA timeout continuation
retains its original Trap after five ordinary opportunities. At copied
`16E5E`, SP`3C25C`, Thumb/SVC, the original Source1 handler owns native depth2
while Source0's deadline18 owner remains captured at depth1. Both owners are
ack-ready. The original task/root frames still match; snapshot, queued25,
deadline18 and free-counter partial leases are absent. Source0's additional
blanket rejection of any active Source1 handler caused this stop. The closed
proof `hle-investigation/native215-semantic-audit/closed-source0-source1-overlap-proof.json`
has SHA256 `0bc8c5c0c173a63fa6ea8538757dc25bfe18902e53af07283f299fec19be96ed`.
The invocation used the public1024-tick diagnostic allowance; its saved profile
was unchanged. No timer expiry or IrDA close was established by that run.

Epoch observation and archive validation now admit only an independently
proved descendant Source1 owner: greater native depth, the same TCB/task stack
and root interrupted frame, its original PUSH/immediate ARM frame, and a child
frame ending below Source0's retained PUSH. Source1's own full owner proof
still runs. Actual Source0 inputs and ACK proofs retain the overlap fence and
exact service context. This first change retained every partial-lease fence;
the following batch handles independently proved descendant leases.
Policy v9, saved fields and timing stay unchanged.

[Focused092](../../../artifacts/shared/ot756-port/focused-092-source0-source1-preemption.json)
passes **91/0FAIL/0ERROR/0SKIP** on unchanged fingerprint
`0ca0e24f424db34d0fa1abf1cbbfba90b51729220f4811086f315142e39c8328`:
18 new cases,10 prior preemption cases,28 nested Source0 cases and35 nested
state cases. The new cases execute original exception entry, Source1
PUSH/FIRST/POLL and architectural return, with the application-housekeeping
return explicitly declared. They include two simultaneous-owner replacement
archives, an attempted foreign Source0 service and12 atomic ownership/partial
lease negatives. Report SHA256 is
`d87f10e7b3a71afb2a220d49e2d3d7a7a25b06b78918ddbdf937d30b718734c0`.
This is controlled IRQ/archive coverage, not a completed IrDA scenario,
settings persistence or full regression.

## Descendant Source1 paired inputs keep their own leases

**CONFIRMED — native218 failure:** the corrected Source1 owner survives, then
the continuation stops after11 opportunities at original `176C0`, SP`3C21C`.
The child Source1 handler has depth2, SP`3C23C`, and owns the pending deadline18
LOW/HIGH pair. Its native generation, frame, controller, gate and current
instruction pass the deadline component's independent validator. Source0's
depth1 deadline owner is still suspended; its general partial-lease fence
causes the new Trap. The original failure is retained in
`hle-investigation/native218-semantic-audit/closed-descendant-deadline-blocker-proof.json`,
SHA256 `bcabd8ff88866e801aeed99115badeb560d96b9522e40363c4677f1dab78c39f`.

Passive Source0 owner validation now accepts deadline18, queued25 and frame
snapshot partials only when their full independent native validator succeeds
and their generation, TCB and dynamic frame geometry join the already-proved
descendant Source1 owner. Deadline18 must explicitly have Source1 origin.
Snapshot admission additionally checks its exact controller type/attachment
and full pending LOW-read context. Foreign, unknown and free-alarm leases
remain diagnostic. Actual Source0 input/ACK operations retain the original
overlap fence. No pending pair, IRQ, queue entry, timer result or CPU state is
created or completed by this ownership check; policy and saved fields stay
unchanged.

[Focused094](../../../artifacts/shared/ot756-port/focused-094-source0-child-leases.json)
passes **122/0FAIL/0ERROR/0SKIP** on unchanged fingerprint
`d960220d09100444ce520bfcebfaaf5d97f25a29175bdab3f24fa654863f72dd`.
Its34 new cases cover original snapshot/deadline/queued paired instructions,
active and disabled writes/readbacks, five replacement archives, conservation
of an already-due outer deadline, five strict Source0 service refusals and15
atomic ownership/code negatives. Helper entry and native list inputs are
controlled; both original IRQ frames are preserved. The retained selection is
18 Source1-preemption, seven deadline-rearm,35 nested-state and28 nested
Source1 cases. Report SHA256 is
`bbf1a7707b4022ec0c0bba169e8b066276b3db6193e1b4e567ae483b31471970`.
These are scoped component/IRQ/archive checks. Neither failed native run
establishes completed IrDA timeout, settings durability or full regression.
