# DMA global reset-idle status

**CONFIRMED runtime:** fresh unlocked boot with the separately approved virtual
ADC board conditions reaches the native IDLE task at69,920,761 admissions.
The next new hardware read is W32 `80030000` at copied PC `40000E9A`.
There has been no accepted DMA channel start. The existing configuration path
only retains six passive DMA bandwidth-limiter words.

## Primary register and native caller

The [MT6223 Rev2.10 datasheet, section3.4.2, printed page51](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=51)
defines DMA+`0000` as DMA_GLBSTA. Its defined RUNn and ITn fields are read-only
and reset0. `RUNn=0` means the channel is stopped or has completed its transfer;
`RUNn=1` means running. `ITn=0` means no interrupt, and `ITn=1` means an interrupt awaits
service. The channel set in the table is1,4–8,11–14.

**CONFIRMED raw:** actual SRAM `40000E74..40000F53` matches the corresponding
external unlocked ROM span `0827D404..0827D4E3`, SHA256
`de167b79811c503c4f2f57b1c64123e7224c65eb228415ab0cdb74f4dfb4a7b5`.
The copied native IDLE path does the following:

| PC | Effect |
| --- | --- |
| `40000E98` | Load literal `80030000`. |
| `40000E9A` | Read its complete32-bit DMA global status word. |
| `40000E9C` | Load literal mask`00055555`. |
| `40000E9E` | AND the global status with the native mask. |
| `40000EA0` | Branch to the non-deep-idle path if the result is nonzero. |
| `40000EA2` | Continue to other independent native sleep preconditions. |

The supporting original-image C is `sub_27D518`, lines599033–599071, with this
DMA predicate at line599047. The C and raw code agree on the mask. Only this
hardware read is newly modeled; native power/clock/shared-state checks and
sleep instructions continue to execute. Passing this predicate does not prove
that the entire IDLE function or physical sleep has completed.

## Narrow model

**EMULATOR POLICY:** `DMAIdleStatus` owns the `80030000..80030FFF` page so no
future DMA start or unknown channel configuration can silently preserve a
false idle claim. It admits only exact W32 reads of DMA_GLBSTA with value0.
This is justified by the documented stopped/no-interrupt reset fields and
the fact that every DMA start remains unsupported. It is not a transfer
completion response. The unspecified reserved read bits use an explicit
zero convention, not a claimed physical reserved-bit observation.

The existing six limiter addresses (`80030128`, `80030428`, `80030528`,
`80030628`, `80030728`, `80030828`) delegate to `StartupConfiguration`, which
retains its own exact width/value checks. The new model does not modify or
reseed their shared backing. It creates no ordinary RAM/MMIO page storage or
mutable status backing. Integration must route it before the existing passive
owner and unknown fallback.

DMA_GLBSTA writes are read-only errors. Every other read or write in the DMA
page remains diagnostic, including zero writes, channel start/configuration,
local status, interrupt acknowledgement and global-limiter accesses not
already supported, except for the later narrowly supported quiet channel5
stop/ack pair below. No DMA transfer, channel completion or interrupt is
generated. Supporting any future start requires replacing this idle-only
contract with evidence-backed channel behavior; it cannot just add a start
latch elsewhere and retain this reset reply.

## Validation

`tests/test_ot208_dma_idle.py`:48 checks passed with the external unlocked
image; combined with the41 existing startup-configuration checks,89 passed.
The native regression copies the external IDLE code into SRAM and executes
the unchanged word read, AND and branch through `40000EA2`. It observes one
W32 read0, R1=`55555`, R0=0 and no native memory writes. Other checks reject
wrong widths, unknown channel status/configuration, every tested channel start
even with value0, and status writes. The passive limiter owner remains intact
and other peripheral pages delegate. Firmware and reference C are external;
there is no compiled reference code, transfer result, full-sleep or GUI
acceptance claim in these component checks.

## Later observed quiet channel5 stop and acknowledge

**CONFIRMED actual arrival:** after the passive SIM IRQEN disable store passes,
controlled unlocked continuation64491 reaches W32 zero at `80030518`, PC
`08187C48`, after84,397,241 CPU admissions. R0=`80030500`, R1=0 and R2=500;
the caller loaded channel5 from its ordinary SIM driver state. This is an
unsupported control-write checkpoint before the extension's live acceptance,
not a transfer completion.

The same manufacturer section3.4.2 defines:

| Address | Primary contract | Accepted narrow write |
| --- | --- | --- |
| `80030518` = DMA+0518 | DMAn_START, R/W STRbit15, reset0;0 stops the channel | W32 value0 |
| `80030520` = DMA+0520 | DMAn_ACKINT, WO ACKbit15;1 acknowledges its pending interrupt | W32 value8000, after the actual stop |

Printed pages57–58 establish the STR field and its stopped/running meanings;
page58 establishes ACK. The primary explicitly says STR is **not** automatically
cleared when a transfer completes. The model therefore cannot use a zero STR
read or an accepted start latch to manufacture completion. Both channel5
control reads still trap in this slice, even though the primary specifies
ACK's write-only read convention. No additional read is needed by the observed
helper. Channel set1,4–8,11–14 includes5.

**CONFIRMED raw:** helper `08187C40` shifts the byte channel argument left8,
adds literal `80030000`, stores W32 zero at+18, then creates8000 and stores
W32 at+20. The actual ACK store PC is `08187C4E`; `08187C4C` is the preceding
LSL instruction. Supporting original C `sub_188034`, lines419924–419932,
expresses the same two word stores. The complete helper/literal span
`08187C40+18` has SHA256
`eede91ad1a0f080389689f1cdc1405ac2b857778f4f1d7517f11cb54391b2014`.

The extension requires the same known reset-quiet state that supports the
existing global status: accepted_dma_starts0 and known_quiet=True. Every
nonzero transfer start remains unsupported. An actual zero stop followed by
its actual ACK may be counted and repeated; an ACK without its stop, duplicate
stop before ACK, wrong channel/width/payload or unknown/nonquiet state traps.
This pairing restriction is the bounded observed software contract, not a
claim that hardware requires this ordering for every possible use.

The stop does not transfer data. Since this model has accepted no DMA start or
other source of a DMA interrupt, acknowledging its known-quiet channel has no
pending request to relinquish. No callback synthesizes a completion or changes
the interrupt controller. DMA_GLBSTA remains0 under its existing invariant;
limiter delegation, unknown reads and transfer-start diagnostics remain intact.

`initialize_quiet_channel_controls()` adds empty metadata to a held instance
of the earlier idle-only implementation. That earlier implementation rejected
every channel write, so no stop/start history is inferred or replayed. The
upgrade preserves existing global-read/rejection counters and recent records,
and does not overwrite existing nonquiet metadata. It is idempotent. A held
caller may bind the new `write_override` and `snapshot` methods directly;
the write method invokes its initializer through the new class, without
requiring a call to the constructor or an instance-class change.

Existing snapshot proof keys remain. New metadata includes
quiet_stop_writes, quiet_ack_writes, quiet_stop_pending, the two addresses and
known_quiet. A nonquiet or accepted-start state rejects the reset-idle read
and reports global_status=None instead of retaining a false idle claim.

All76 configured DMA component checks pass after this extension. They include
the unchanged native IDLE global-read test and an additional external-image
test executing the actual `08187C40` helper: exactly two W32 stores at
`08187C48/4E`, no DMA device reads, one stop/ACK pair, accepted_dma_starts0,
and unchanged global-status0. Independent inputs check both value/width guards,
unknown control reads, ordering, known-quiet preconditions and a held old
object's preserved counters. Source, tests and this evidence remain uncommitted
under the user's visible-milestone hold.
