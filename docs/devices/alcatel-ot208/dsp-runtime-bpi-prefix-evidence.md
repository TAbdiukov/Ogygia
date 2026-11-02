# Native BPI output between receive-request prefixes

## Actual boundary and disproved assumption

**CONFIRMED controlled runtime:** after the first credit pause and three
guarded direct BSI outputs, the unlocked image reaches command request 549 at
`080EE04E`, H16 `3` to `5000008A`, CPU 116,354,670 / device 130,669,321.
The request owner still contains its original 548 pending records. BSI has
2745 native receive-control stores, as expected for the new request. BPI has
2751 aggregate data stores rather than the earlier formula's 2750.

The external checkpoint is
`cold-unlocked-runtime-debug-20261103/bsi-output-to-request549-checkpoint`.
Its diagnostic SHA256 is
`2fc498612e9700e034c0a0b41f28d7cdf421295799df55d33cf0ffb72ccf00a0`.
The exact exported `dsp-request-host-state.json` has SHA256
`b602bd6cc025598bd3e0637221c50f5487d9862d90f00ea6c6dd95aa17db8f2dc`.
Exports, firmware and supplied C remain external.

**DISPROVED:** every aggregate BPI data store after initialization belongs to
a five-store receive prefix. The component correctly counts a separate native
immediate-output write as data. Resetting that count, subtracting an unexplained
constant or dropping freshness checks would lose actual MCU history.

## Binary, supporting C and primary register evidence

**CONFIRMED raw:** `080EC46C` sets R0 to zero and `080EC46E` calls `081927B4`.
At `081927B6`, that leaf helper writes H16 zero to `802300AC`. Its base literal
is `802300A0`. Supplied original C `sub_192A50`, lines 431595–431599,
corroborates this separate immediate-output latch. The calling original
`sub_EC17C`, around line 254746, includes the same zero-output request.

MT6223 Rev2.10 section 4.2, Table 31, printed pages 211–212, identifies offset
`AC` as `BPI_BUFI`, separate from the 42 double-buffered event slots. An MCU
write changes its immediate digital output. It is not a receiver sample,
status, ready response or an extra receive-slot store. See the existing
[BPI register evidence](bpi-evidence.md) for the primary document and limits.

The same native interval contains the known `080E57F8` control/enable sequence
on either side of the immediate operation. Its exact ten bus writes are:

| Address | Width | Value |
| --- | --- | --- |
| `80230000` | H16 | `000E` |
| `802300B0/B4/B8` | H16 each | `FFFF/FFFF/3FFF` |
| `80230000` | H16 | `000F` |
| `802300AC` | H16 | `0000` |
| `80230000` | H16 | `000E` |
| `802300B0/B4/B8` | H16 each | `FFFF/FFFF/3FFF` |

Only the `AC` row advances the aggregate data count. The six enable writes
and three control writes have their own counters. Reserved enable bits retain
their existing opaque-capture contract; this change supplies no readback.

At `081985FA/602/60A/612/620`, the unchanged native parameter helper then
writes the five request-549 slots `[0,1,2,3,35]`, with captured values
`[0,48,48,0,0]`. Supporting C `sub_198B9C`, around line 437222, agrees with
the five-store layout. These are MCU-authored digital values. No physical RF
gain, measurement or successful operation is inferred from them.

## Initial request-549 proof

The original accepted request 548 anchors its previous strict absolute BPI
count at 2745. Its dictionary, original native job proof and five stored BPI
words remain unchanged; no old ring entry or previous count is reconstructed
from current hardware. A held pre-extension object can use that already
accepted contract without rewriting its first 548 records.

The first implementation admitted this observed gap only at request 549.
Admission requires the
identified job's new native state: issued 552, consumed 548, issue credit 1096,
issue/consume cursors 4/0, plus all existing caller/frame/queue/code/BSI guards.
Those are ordinary native software counters, not DSP completion evidence.
The immutable last request must still identify issued/credit 548 and cursor 0.

The BPI proof checks exactly 20 ordered recent bus records: the original
request 548's five stores, the ten-write interval above, and the current five
stores. Exact widths, values and ordering are retained. Absolute data count
must be 2745 + 1 + 5 = 2751; control/enable/opaque counts must be 15/33/11,
PETEV must select the write bank, and the captured immediate output remains
zero. Relevant native producer, caller and parameter-helper code must match
the selected external image. Missing, reordered or additional events stop
before admission. A visible immediate event cannot be hidden by restoring the
earlier 2750 formula.

The new record stores an absolute BPI cursor and flat provenance for this
specific gap. Subsequent records require exactly five more data stores from
that last accepted cursor and the exact fresh five-slot ledger tail. The
counter is never rebased. That initial implementation stopped on the next
independent event rather than applying a counter offset. The subsequently
confirmed recurrence and its bounded generalization are recorded below.

Capture work stays bounded: at most 20 ledger rows and one historical request
are inspected or hashed. Snapshot/query copies detach the new flat proof.
The first-four digest, mode baseline/callback identity, all prior record hashes,
public query metadata, retirement and pending-command rules remain unchanged.
No proof supplies a DSP read, acknowledgement, status, IRQ or result, and the
request owner does not alter BPI state.

## Validation scope

`tests/test_ot208_dsp_runtime_bpi_credit_gap.py` uses the actual external RAM,
registers and exported 548-record owner state. The unchanged request-549 store
is admitted with no device read, all prior record dictionaries/digests and mode
binding preserved, and all 549 commands pending. A second isolated native
parameter-helper execution writes the next five BPI slots and command 550
advances the real cursor from 2751 to 2756. Its ordinary dequeue/frame and
independent BSI-prefix state are explicitly declared fixtures; it is not a
whole-phone request-550 acceptance claim.

Negative cases cover hidden or extra counts, missing/reordered/changed bus
history, substituted old/new prefixes, wrong credit/code/counters and another
unproved extra event. Query mutation cannot alter retained cursor provenance.
The 13 focused checks pass with the external checkpoint configured and no
skips. Inputs are `OT208_UNLOCKED_FIRMWARE` and
`OT208_RUNTIME_BPI_GAP_CHECKPOINT`; missing evidence skips rather than passes.
Home, the physical-key transition and live continuation beyond this stop remain
separate acceptance work.

The configured focused request/fresh-mode/initial-underflow union passes492
cases without skips. A separate root request/second-batch/job/query/Board/
retirement subset passes412 cases without skips in35.42 seconds; these results
overlap and are not added together. Compilation and explicit whitespace checks
pass. Neither count establishes Home or physical-key acceptance.

## Confirmed recurrence and bounded generalization

**CONFIRMED controlled runtime:** the next same-form gap reaches request 1097
at `080EE04E`, CPU 138,914,731 / device 153,229,382. All 1096 previous commands
remain pending. Their last absolute BPI cursor is 5486; the next actual count
is 5492. Its 20-row suffix is identical to the first gap: the previous five
stores, the same ten control/enable/immediate writes, and the next five stores.
Control/enable/opaque counters advance 15/33/11 to 18/39/13. The BSI output
owner has independently retained six post-timed requests, rather than three.

The external `bsi-output-to-request1097-checkpoint/diagnostic.json` SHA256 is
`7d72e12192d9f1ce35b6a1ab5eed26b3e8bd5f1ac71969877a479870a9224763`.
Its exact 1096-record `dsp-request-host-state.json` SHA256 is
`5b51199ef667ee4c2631343cc5c28b696f7ede1438d564fa1e38683c6016b206`.
The retained previous job admission has issued/credit 1096 and issue cursor 0;
the new ordinary job state has issued 1100, consumed 1096, credit 1644 and
issue/consume cursors 4/0. This is native software progress, not an assertion
that the DSP commands completed physically.

**CONFIRMED raw, supporting C:** periodic callback `0819BA3C` loads the fixed
job through `6AE5C`, supplies its wrap-sized 548 credit to `0819A740`, and
reschedules itself using `6AE60`. The setter adds credit and clamps it to the
fixed target. C `sub_F03B0` around line 259271 and `sub_EF300` around line
258190 corroborate these operations. The original constructor `sub_F42F8`,
around line 264383, sets the target to five times the wrap. The selected raw
job/filler/credit code and globals remain pinned by the existing job proof.

The current capture contract therefore permits this exact recurrent interval
only after nonterminal credit boundaries **548, 1096, 1644 and 2192** of the
same job. Each one requires the actual immediately previous captured cursor,
an absolute increase of six, the exact ordered 20-row ledger suffix and a
fresh native job state `(issued, consumed, credit, issue index, consume index)`
equal to `(boundary + 4, boundary, boundary + 548, 4, 0)`. Its previous immutable
record must identify that exhausted boundary and cursor zero. Another job,
skipped credit increment, repeated boundary, partial/changed interval or an
event after target 2740 remains diagnostic.

The number of actually accounted immediate events is separate from the credit
ordinal. A boundary can continue with only five fresh stores if credit renewed
before an empty interval occurred. That normal case does not create a gap.
Conversely, each admitted extra event increments the retained count exactly
once. The three control, six enable and two opaque-enable writes per interval
must agree with the actual cumulative counters. No unexplained event or fixed
counter offset is accepted. New metadata is added only to the new record;
all earlier records, hashes, the first-four digest, mode identity and query/
retirement behavior remain unchanged. Capture work remains constant-sized.

`tests/test_ot208_dsp_runtime_bpi_credit_gaps.py` adds the actual unchanged
request-1097 store with the exact exported owner state, preserving all 1096
records/digests and the original mode baseline/binding. It reads no device,
changes no BPI state or ROM and leaves 1097 commands pending. Negative cases
cover lost/malformed cursors, missing or extra counts, changed gap/width/code,
old/new credit and control history. Future 1644/2192 cases, including skipped
empty pauses, are explicitly **synthetic prefix-predicate fixtures**. They
establish the bounded guard, not earlier native admissions, live scheduling or
arrival at those future gaps. No full future caller execution is claimed.

The new focused file passes 21 configured checks with no skips, alongside the
original 13. Its external input is `OT208_RUNTIME_BPI_SECOND_GAP_CHECKPOINT`;
missing evidence skips rather than passes. Home, the physical-key transition,
actual future credit-gap arrival and terminal behavior remain open.

The updated request/second-batch/job/query/Machine/retirement/fresh-mode/initial
underflow union passes 513 configured checks with no skips, including both real
BPI checkpoints. Compilation and explicit whitespace checks pass. This overlaps
the earlier focused counts and does not add a live GUI or future-gap claim.
The overlapping root request/second-batch/job/query/Board/retirement subset
passes433 cases without skips in59.97 seconds, with both real BPI checkpoints.

## Later controlled arrival at all four bounded gaps

The independent reset run at13c1002, followed by the separately recorded pure
FIR/AFE/receive-context model upgrades after frame2, reaches2220 captured
requests. Its `afe-start-to-vbi-request-checkpoint` retains the complete
request history and matching native RAM; diagnostic SHA256 is
`04833c3058215b772082def86bb7ab6688a6915d5e4c739dad56784e81a5a0f2`.
This establishes actual arrival and acceptance at1644 and2192 as well as the
two earlier gaps. The last retained BPI proof records four accounted gaps;
none was created by resetting a counter or changing prior history. All2220
DSP commands remain pending. This does not establish the terminal2740 context,
DSP execution, Home or physical-key acceptance.
