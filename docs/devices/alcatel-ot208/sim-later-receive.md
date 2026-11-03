# Fourth native TEST SIM receive

## Confirmed runtime — 2026-11-04

After the [third SELECT](sim-later-select.md), original firmware stages
`A0 C0 00 00 16`, its receive descriptor and the next diagnostic epoch. The
fourth INS=C0 is accepted only with that fresh header/P3, native frame and
12 actual DMA programming stores. The synthetic local card privately plans
exactly22 bytes; INS alone publishes no data, IRQ or completed transaction.

The native DMA_RUN quiet pair precedes the actual W32 START8000. After a
positive virtual character interval the first16 response bytes become visible;
the DMA moves them one byte per positive virtual step. It waits for the actual
model's next positive refill deadline, then moves the remaining6 bytes. The
final destination is247A8..247BD. P3 follows exactly the remaining known bytes;
no expected length creates missing response data. T0END is deferred until all
22 bytes reach ordinary memory. No DMA interrupt is supplied because ITEN is
clear; the original SIM IRQ/HISR/driver consumes the resulting SIM event.

The unchanged CPU reaches native cleanup at08187C48 with SW9000,
commands4/dataReads48 and no asserted SIM IRQ. It executes its own STOP0/ACK8000
before preparing the fifth SELECT. START is retained until native STOP, not
automatically cleared after bytes move.

These are explicitly virtual TEST SIM bytes and timing conventions, not
physical card/bus accuracy, subscriber credentials or network authentication.
No guest callback, MMI message, native return or assertion is substituted.

## Coherent captures

`runs/fourth-receive-20261104-013437/proof.json` records an unchanged imported
source manifest (`source_changes=[]`) and no injected contacts:

| Boundary | CPU / device ticks | Archive SHA256 |
| --- | --- | --- |
| `pre-start.ppst` | 88,097,006 / 99,622,088 | `c3ff95de5380579a03af788aa9a6e7c0354d589289737d52c0931506d8d0749a` |
| `pending.ppst` | 88,097,008 / 99,622,090 | `750d99b9c0db8d5fbb4b0dc7ec236bac376d918f371df1a195bb29cf3ebffb3a` |
| `pre-cleanup.ppst` | 88,194,089 / 99,719,171 | `f54a469f6428bf215231cae26788d7ac3ead7b33a18130f610b366189be4194a` |
| `fifth-pre-setup.ppst` | 88,198,046 / 99,723,128 | `e8418782f6af017000b1aa85865b4041112a22982577c02bba97a75e10631b0b` |

These continue a genuine earlier full archive; they do not claim another
source-frozen full reset. Firmware and all captures stay external.

## Retained request proof and limits

The fourth request is appended to the existing request ledger. It retains its
actual INS timestamp, DMA configuration hash, command serial, exact planned
response/hash, native START tick, byte prefix/count and current phase. Both
native DMA_RUN observations bind that exact token. The same older-owner
retirement receipt, historical configuration projections and native cleanup
guards used by the send route remain in force.

Visible FIFO bytes, uncommitted response, remaining P3 and any saved partial
prefix must match this exact plan. A short/long/error response is diagnostic
before its INS plan commits; it is never padded to P3. CPU DATA reads, flushes
and conflicting configuration cannot steal/discard an owned receive. All
earlier send/receive/activation histories remain unchanged. Functional DMA
reads still reject persistent unknown logger bytes.

**New actual blocker:** the fifth SELECT enters the same native setup helper
with SP245F4/header24784, instead of the earlier SP245D4/header24768. The
current frame guard rejects it. The coherent pre-store archive captures that
context; no stack patch or additional fixed-SP exception was enabled. Its
caller and task-stack provenance need investigation before a further transfer.
SIM-present Home and later protocol behavior remain open.

The primary manual's DMA direction/DREQ/remaining/retained-STR descriptions
and the supplied C T0 receive branch support this interpretation; original
unlocked code and actual execution determine the addresses and widths. The
receive mechanism reuses the proven first GET RESPONSE byte/refill path with
fresh per-request records, rather than borrowing its old token.

Validation:33 focused checks passed with zero skips, including actual native
pending/result full-state round trips, exact16+6 byte progression, no early
T0END, complete old-history retention, short/error-response refusal, changed
plan/FIFO/P3, stale run/INS/start and byte-stealing negatives. Isolated metadata
and time/port doubles are explicitly labelled separately from native runs.
