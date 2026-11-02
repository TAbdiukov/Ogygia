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

## Narrow request-capture proof

The original accepted request 548 anchors its previous strict absolute BPI
count at 2745. Its dictionary, original native job proof and five stored BPI
words remain unchanged; no old ring entry or previous count is reconstructed
from current hardware. A held pre-extension object can use that already
accepted contract without rewriting its first 548 records.

Only request 549 may introduce this observed gap. Admission requires the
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
counter is never rebased. A further independent data event remains diagnostic
until its own actual evidence is checked; later credit gaps are not admitted
automatically by this implementation.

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

The focused request/second-batch/job/query/Machine/retirement/fresh-mode/initial
underflow union passes 492 configured checks with no skips. Compilation and
explicit whitespace checks pass. Independent read-only review found no
remaining actionable issue in the cursor/gap proof.
