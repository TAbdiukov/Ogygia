# OT-756 timer banks and free-counter comparator

Image: external raw 16 MiB, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
These are **BINARY** findings from original instructions, with confidence
qualified below. The original static investigation establishes no timer expiry,
native IRQ or task wake. A new bounded virtual free-counter alarm implementation
is described separately below; its225 focused checks pass and native027 completes
original programming, without expiry, natural IRQ or wakeup proof.
Bounded witnesses and code hashes are in
the ignored `artifacts/devices/alcatel-ot756/hle-investigation/timer-routes/`
directory; its audit inputs are not runtime dependencies.

## Current implementation and historical boundary

The later [bank0 card timer](card-timer-bank.md) adds a bounded gated counter,
separate compare latches and native source21 delivery.173 selected checks pass;
native118 executes129 original bank handlers and94 SIM commands, then stops at
a separate nested source1 frame guard. Physical rates/acknowledgement and active
bank1/2 remain unknown. The configuration-only boundary below describes the
earlier static investigation and implementation before this extension.

`ot756.timers.Timers` currently records halfword configuration at bank offsets
`0/8/10/14` and reads those fields back only after a write. It also records the
keyed `0x0600D01C` service command, without an expiry/reset effect, and advances
a separate virtual 48-bit free counter only through explicit board epochs.
Counter reads do not advance time. Zero reset count and the epoch/rate choice
are **virtual policy**, not recovered silicon values or frequency.

Bank current/status, running bank comparisons and bank peripheral causes remain
**unimplemented**. Stored bank controls do not establish a running timer. The
separate [free-counter alarm](free-counter-alarm.md) now implements exact
programmer staging/commit, causal source7 and guarded delayed virtual ACK under
`ot756-owned-25bit-staged-counter-source7-delayed-ack-v1`. This is TENTATIVE
virtual hardware policy with225 selected checks passed/native027 programming observed, not recovered ACK/clock
semantics or a native expiry/wakeup pass. `Timers` remains the sole counter owner.

The independent [source1 periodic diagnostic](frame-clock.md) is available only
with explicit `virtual_periodic_clock: true`(defaultfalse). Fixed1024 raw ticks
and status1/positive-epoch8000 ACK are virtual policy; it owns no6014/18/1C/20
counter aperture. After a model-only saved-count inclusion repair,81 focused
and190 disjoint retained checks pass on the repaired fingerprint. Opt-in
original-reset036 reaches the original vector/handler, status1 load and native
shadow publication, then FAILS at strict6006004 read. Its final ack-ready/cause0
comes from the positive post-trap epoch, with no native8000 poll or return.
Complete handler, queued-timer consumption/wakeup and physical frequency remain unproved.

The later [disabled18](deadline-timer.md)/[known-disabled25](queued-timer.md)
increment separately passes201 selected checks and native038 empty-pair,
known-readback and sampled source1 POP→214 joins. Historical038 rejects active25
write601C=9 before programming; source0 expiry/callback/task wake remains unproved.
These are independent stored disabled contracts, not general timer apertures.

The separately [owned active25/source0 contract](source0-timer.md) has390 OT756
plus22 shared/existing-device synthetic IRQ checks PASS. Seeded039 accepts
low9/high0 and updater POP with an inclusive10-frame deadline1031296, still
later than finalticks1021120. WholeFAIL at strict06000800=0080 precedes source0
service; no native due/ACK/callback/causal wake follows. Virtual frame timing is
not physical calibration or complete M3 acceptance.

## Code backing and lifetime

All intervals are half-open. Container-relative offsets equal raw offsets.
Upper code has immutable supported-image RX backing and Thumb state; C labels
are navigation addresses, not physical aliases. Copied code has independent RAM
backing only after the original scatter copy, with executable/writable lifetime
and current code identity separate from its source. See [reset mapping](reset-evidence.md).

| Role | Raw source span | C/decompiler reference | Runtime span / state |
| --- | --- | --- | --- |
| Bank initialization/IRQ installation | `[0xB41D3C,0xB41DA6)` | `sub_30B41D3C` | `[0x03B41D3C,0x03B41DA6)`, Thumb |
| Bank 0/1/2 handlers | `[0xB420B0,0xB42202)` | bank-1 `sub_30B42188`, bank-2 `sub_30B421BE` | `[0x03B420B0,0x03B42202)`, Thumb |
| Comparator programming | `[0xB5E378,0xB5E3B0)` | `sub_30B5E378` | `[0x03B5E378,0x03B5E3B0)`, Thumb |
| Source-7 copied handler | `[0xFD64E0,0xFD6510)` | label UNKNOWN | `[0x16F84,0x16FB4)`, Thumb plus literals |
| Copied callback bridge | `[0xFD16BC,0xFD16CC)` | label UNKNOWN | `[0x12160,0x12170)`, mixed state/literal |

The copied spans belong to the individually verified scatter source
`[0xFCC624,0xFE77A0)` → RAM `[0xD0C8,0x28244)`. The bridge executes
Thumb `[0x12160,0x12164)`, ARM `[0x12164,0x1216C)`, then reads its
literal from `[0x1216C,0x12170)`. No global C-address translation is used.
Bank-initializer SHA-256 is
`73533b21510c3fbec6dad4231688fac8185432c97be2f826785b7896e08c3f28`;
comparator-programmer SHA-256 is
`80296ddad086f14140f641b48cb8acaa1e545230edb51a39d7a657e1fd67a216`;
copied source-7 handler SHA-256 is
`5996cf6864df59ff50d8a614804dc2612711c893c40e601d54666bb1fa8cbb62`.
These are code identities, not physical clock/capacity measurements.

## Three sparse timer banks

**CONFIRMED — BINARY:** banks at `0x06009000/0x06009100/0x06009200`
use halfword accesses. Initialization writes controls `0x83/0x08/0x83`,
bank-1/bank-2 offset `8=0xFFFF`, and their compare-A/B values `1/0` and
`0/0`. No bank-0 initial reload/current store is established by this routine.

| Offset | Original software behavior | Confidence and remaining limits |
| --- | --- | --- |
| `0` | Compare A sets `0x0800` with mode selection `0x0400`; compare B sets `0x4000` with `0x3000`. Cancellation clears bits 8..11 or 12..14. | Masks/writes CONFIRMED; active/enable roles STRONG INFERENCE; other fields UNKNOWN. |
| `4` | Handlers branch on bit 1 for A, bit 2 for B. | Status role STRONG INFERENCE; latch/read-clear/acknowledgement UNKNOWN. |
| `8` | Bank 1/2 receive `0xFFFF`; bank-1 handler distinguishes zero. | Access CONFIRMED; reload/limit role TENTATIVE; bank-0 behavior UNKNOWN. |
| `C` | Deadlines subtract intervals from this value and use modular remaining distance. | 16-bit down-counter STRONG INFERENCE; physical reset, prescale and rate UNKNOWN. |
| `10/14` | Channel-specific compare values/rearm; bank-1 handler increments both by one. | Compare role STRONG INFERENCE; physical periodic/reload behavior UNKNOWN. |

The 16-bit inference bounds the observed software counter arithmetic, not a
complete chip aperture or timer capacity specification. Initialization stores
odd handlers `0x03B420B1/0x03B42189/0x03B421BF` into low slots
`0x3C35C/0x3C360/0x3C364`, with masks for sources **21/22/23**.
Installation is confirmed; actual timer expiry and exception delivery are not.

Bank 0 compare A owns two software deadlines and can rearm without clearing
active control bits. Compare B clears its channel before the original callback.
Bank 2 clears the serviced channel and queues an original deferred callback;
simultaneous A/B causes therefore need independent ownership. Native
`0x03B41E76` requests clock 5 off only when all A/B active bits are clear.
Admission reads current count before requesting that clock on, so a future
model must preserve a coherent stopped count. Bank-1 enable sequencing remains
UNKNOWN. Software enqueue is not task dispatch or an observed wake.

## Separate free-counter comparator and source 7

**CONFIRMED — BINARY correction:** `0x03B5E378` writes halfword
`0x0600D018=1`, programs all three compare halfwords `D00C/D010/D014`,
then writes `D018=0`. The supplied C omitted the first write; instructions
resolve that omission. The logical target is packed as
`(target<<15)&0xFFFF`, `(target>>1)&0xFFFF`, `(target>>17)&0xFF`.
Readback/remaining-time code uses the inverse and `1<<25` wrap.
Staging/commit is a **TENTATIVE** interpretation of `D018`, not proved hardware
semantics. This 25-bit software target does not redefine the implemented
virtual free-counter width or establish a physical bank/free-counter ratio.

Native `0x03B76A1C` masks/unmasks `0x80` and installs odd copied pointer
`0x16F85` at `0x3C324`: the software route is source **7**, not source 20.
The handler reads halfword `0x06004028`; if captured bit 15 is clear and bit 0
set, it calls copied bridge `0x12160`. Its literal at raw `0xFD16C8`
targets `0x03B5E4F7`. That callback checks alarm state and queues original
`0x03B5E3B1` through the native deferred queue/source-19 request machinery,
then performs native wake/power bookkeeping. This software chain is confirmed;
physical comparator-to-source-7 wiring is **STRONG INFERENCE**.

Before returning, source 7 polls `0x06004028` until bit 15 is set. The
meaning of bit 15, read/clear/completion protocol and source-level lifetime are
**UNKNOWN**. The bookkeeping prehook has no direct store to that register.
Adjacency of source 20 is not a comparator-route proof, and the comparator
must not borrow the bank sources 21..23.

## Future bank policy and remaining physical limits

A future **virtual policy** could advance bounded 16-bit down-counters only
through explicit board epochs under the native requested clock, preserving
per-channel comparisons/causes across controller masks. Compare rewrites or
explicit channel disable could acknowledge only the owned channel because
those are native handler transactions. This would be a declared virtual
acknowledgement rule, not recovered W1C silicon behavior. Reset values,
bank-to-raw-tick ratio, full wraps and coincident compares still need explicit
choices and validation; no OT-715 calibration transfers to this model.

Source7's new bounded virtual protocol selects status1 then a next-positive-epoch
ACK and one8000 poll, with copied-frame lifetime/source ownership/state checks.
This is neither recovered read-clear behavior nor a status aperture. Its225
selected checks pass; native027 completes seven original programming retirement
stages, native6026 publication and POP return under virtual policy. The armed
deadline598911221760 is far beyond finalcounter976960, with no expiry or IRQ.
The captured026 firstD018 write remains historical strict-stop evidence.
Physical cancellation/bit15/clock semantics
remain unknown. See the separate alarm contract for exact implemented limits.
Likely first bank reads are `0x0600900C` at `0x03B41DFE/0x03B41F04`,
or `0x0600920C` at `0x03B41F9E`; source-21 status is read at
`0x03B420B4`. These are static route predictions, not observed runtime order.
Expiry and causal task wake remain unproved. First native direct task dispatch
is separately observed in [original-reset context evidence](native-contexts.md);
the controlled source-19 fixture establishes native IRQ delivery in its own
scope. Neither proves timer-triggered task resumption; the
[IRQ contract](irq-evidence.md) retains those boundaries.
