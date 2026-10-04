# OT-715 startup sound cleanup parameter

This compatibility boundary applies only to the supported external OT-715 image
with SHA256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
It belongs to the default OT-715 factory compatibility profile. The strict
profile does not install it; LG W5200 and the generic CPU are unchanged.

## Observed boundary and original behavior

**CONFIRMED:** after the original startup sequence's eight data transfers,
acknowledged `02B7` completion and `0225,0002` stop, the native state8 cleanup
publishes `0437,0001,1CBA,0001`. At tick7842, while that release transport is
still active, the original sound task handles event1919 and produces another
parameter. Release finishes at7844. At7848 the original sender reaches PC6022
with **`0243,E0E7,035E,8300,0000`**, using five consecutive halfwords beginning
at `0307ECDE`. The relevant capture is
`artifacts/devices/alcatel-ot715/ot715-baud-probe/stream-release-continuation-summary.json`; passive
entry/copy/return observations are in `cleanup-parameter-observations.json`.

Original `C04672` obtains the event and compares its payload ID against byte
`0307EBA7` at `C04692..98`. The observed event carries ID0. The matching
branch increments the global to1, then executes `C0469E MOVS R1,18hex`,
`C046A0 MVNS R1,R1`, `C046A2 MOVS R0,0`, and `C046A4 BL C029E2`.
Thus the producer arguments are R0=0 and R1=-25, with LR=`C046A9`.

Original `C029E2` packs `(E0 | R0) << 8` with the low byte of R1 and stores
the two halfwords **0243,E0E7** on its stack. This is distinct from the
earlier mode11 initialization's **0243,E100** and caller `C052CD`.
`C029FC` calls the original queue routine through `C413D0`; no return,
queue contents, instructions or event state are replaced by this observer.

## Successful-copy authorization

`SoundCleanupGuard` owns three observers: producer entry `C029E2`, successful
native copy return `57C6`, and outer producer return `C046A8`. Other producer
callers retain their existing policies. The entry requires the exact original
supervisor/Thumb caller and arguments, bounded aligned stack/message pointers,
event1919, the matching ID and its original increment, sound mode11, and the
already acknowledged startup/stop lifecycle. The release must have been
accepted; requiring it to have completed here would contradict the live order.
The saved state is checked as a byte: original `C383D8 -> C41B30 -> 9DB8`
stores it with `STRB` at9DCE, leaving adjacent stack padding unspecified.

For entry SP=P, original5754 has SP=P-40 at57C6, `[SP+4]=P-8` (source),
`[SP+8]=2` (halfword count), and `[SP+28]=C02A01`. R4 is the actual queue
destination. Source and destination must both contain `43 02 E7 E0`, and
the destination must lie within the original halfword queue `0307EC98` to
`0307EF90`. The observer records that destination only after the native copy.
An unrelated task's enqueue cannot consume this candidate. The original outer
return must be0 after a successful copy, or `10003800` on the full-queue path;
a failed enqueue provides no authorization even if matching bytes appear later.

The mailbox binds its observed parameter source to this recorded token and
reserves it once. The delayed transfer retains that reservation while original
tasks change sound state, free allocations or reuse queue storage. Original
code remains checked through completion. The helper never grants a second
startup token or borrows mode11 initialization authorization.

**PROVISIONAL:** the surrounding DSP compatibility transport remains a silent,
delayed peripheral implementation. This producer evidence establishes the
queued values and lifecycle, not the physical meaning or audible effect of
the signed parameter. Unknown packets and other callers remain unsupported.

## Native continuation and UI reply distinction

After the parameter call, original cleanup cancels a timer when valid,
invokes its cached optional-feature path, and calls `C0318E(1)`. That routine
performs the original halfword path-control update at `060068C0` and uses
`C02A94` to queue **035E,8300,0000**. Original timer, allocation cleanup,
message handling and scheduler execution remain native.

Successful sound start sends **100A** through `C03AEE`. The controller's
100A case at `D193CE` can reply to the deferred operation90 request through
`D19452 -> D186A8 -> D0AE22 -> D0A4D0`; the latter loads **5011** from
literal `D0A8E0`. End cleanup instead sends **100B** through `C0430C`,
handled by the different branch `D1938A..CC`. A retained request copy does
not establish that the UI is still waiting for5011 at sound completion.

## Validation scope

The focused tests execute the unchanged matching-ID branch, signed producer,
native queue/copy/critical-section instructions, full-queue failure and queue
wrap. They also cover mismatched IDs, unrelated callers/tasks, altered source,
destination, count, stack, lifecycle or code, strict-profile absence, one-use
reservation, and mutable cleanup during the delay. Queue production runs on
both Python and native hook backends; no producer return is stubbed. These
isolated tests are not a substitute for the subsequent fresh-reset run.

External-image validation passes100 helper/mode11 cases and242 combined
transport/shared-mailbox cases, with two later source-boundary cases also
passing; none skipped. The transport deliberately admits the observed
contiguous five-word batch only. A batch whose tail wraps the ring remains an
explicit boundary even though the native parameter observer can record a
successfully wrapped producer allocation.

Retained-guest diagnostic continuation completes this transfer at7850 and
original1922/1005 processing at7874. It reaches8891 before the next unrelated
channel6 ADC boundary. The old guest's token was reconstructed solely from
the previously recorded successful native entry/copy/return, with original
CPU, RAM and staged TX verified unchanged. Fresh-reset validation is separate.

Validation with the external firmware: **100 passed, no skips** across the
62 cleanup tests and38 existing sound-resource tests (58.56s). After correcting
the fixture's displayed queue address to the captured `0307ECDE`, all six
original success/full/wrap cases passed again on both hook backends (5.25s).
The earlier mode11 authorization tests remain unchanged. Full-reset validation
and the later UI milestones are recorded separately in `OT715_STATUS.md`.
