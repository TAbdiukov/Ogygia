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
