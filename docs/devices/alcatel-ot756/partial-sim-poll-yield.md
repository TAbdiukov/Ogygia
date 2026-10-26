# Passive partial SIM input during native polling

The native Source1 and Source0 busy-cycle optimizations may run while the local
test SIM holds a valid incomplete command header or payload. These fields are
transmitted input accumulators; their presence does not schedule completion.
This extends host poll eligibility only. SIM protocol, IRQ, timer, archive and
clock policies remain unchanged.

The production audit establishes both possible transport producers:

- `SimCard.transmit()` appends incoming header/data bytes. Completing a header
  may generate a procedure byte; completing its payload executes the command.
  `CardChannelTransport.advance()` calls it only while completing an existing
  pending TX operation. Pending TX work remains an absolute poll fence.
- A nonempty SIM receive queue can produce the next native RX event during
  an ordinary epoch. This proof originally kept the entire queue fenced; the
  later [already eligible RX proof](queued-sim-rx-poll-yield.md) admits only a
  byte whose receipt-age condition is already satisfied. Current events,
  staged/started TX bytes, reset phases outside `off`/`active`, invalid ownership
  or fields and every failure of `validate_live()` remain fences.

Consequently an incomplete input with no pending transport operation, event,
TX or RX cannot advance during an omitted LDRH/LSLS/BPL busy cycle. The new
admission removes only the three emptiness checks on `header`, `data` and
`pending_data`; it neither edits nor clears those buffers. Reset/presence
operations retain their separate guarded paths.

The original passive diagnostic at Q9590 found exact native poll registers,
IRQ depth zero, no eligible/pending IRQ and clear CPU.I. The failing peer guard
was the valid SELECT header `A0 A4 00 00 02`, waiting for two transmitted data
bytes. It was not a caller, flag, gate, deadline or IRQ defect. No such guard
was relaxed.

Validation configures external firmware. **31 new focused cases pass**, covering
native partial SELECT header, waiting payload and one payload byte at all three
Source1 and Source0 TX poll phases, complete CPU/storage/device comparisons,
independent archive replacements and genuine active pending/event/TX/RX fences.
The input bytes are transmitted through original native controller fragments;
these controlled fixtures are not a phone boot claim. The retained malformed
header negative now uses six bytes, since a valid one-byte prefix is passive.
Ten retained malformed/foreign/active-wire cases also pass: **41 distinct
focused passes, zero skipped**, across the three scoped batches.

A same-source native A/B proof executes Q9590 to Q9606: 16 ordinary q16000
epochs, 512 raw ticks (`512/32768` corrected guest seconds), no overrides or
guest edits. The old reference reproduces the previous passive probe's exact
final CPU and work counts. At **every epoch**, complete CPU banks/CP15, CPU
adapter, mapped bytes, all 46 blobs and the 928-node represented state agree,
including IRQ/timers and SIM header/data. Both final archives save, load into
independent replacements and preserve those joins.

| Observation | Previous peer guard | Passive input admitted |
| --- | ---: | ---: |
| Completed native instructions | 240385 | 179002 |
| Final native IRQ-entry count | 1952 | 1952 |
| Ordered native process seconds | 38.9375 | 3.21875 |

The 61383 omitted instructions are original complete fixed-point busy cycles.
They are not credited as completed work. Comparison excludes actual instruction
diagnostics and the bounded MMIO journal. The current SIM watermark follows
actual entries. A strict ledger checks ten newly created protocol records,
covering six entry values, against their actual creation-epoch delta. All those
deltas are zero in this interval, so **every protocol stamp also matches raw**.
Source-preexisting retained stamps remain raw, and active completion ages must
match. The proof never erases prior
protocol history or normalizes a pending event into readiness.

The loop's 52.3254 host wall seconds include two native runs and full state
audits while independent validation runs concurrently. The process observations
are scoped diagnostics, not a clean whole-boot speed ratio or physical timing.
Required fresh lifecycle/full-regression gates remain separate.

Ignored evidence is `clock-validation-20261027/partial-sim-native-equivalence-001/`.
Its report SHA-256 is
`e368546a9dd306b363c6c87c532ef6f82e56348a1caf340a86347fec4a2c5357`.
The old reference archive is
`101744028723b957bc408384c29f210f02265cd64884b1bff1f75089decf7b94`;
the candidate is
`f57cbf5acba5c5c2a794bed0a94d444a688b86524595726a3cd79bd6b6738de7`.
The measured `frame_clock.py` SHA-256 is
`2be2bae22f7c9c31a950093a9b90913f74e7ae0f8e84817b6d190b1c991c11e2`.
Firmware, snapshots and runtime captures remain outside commits.
