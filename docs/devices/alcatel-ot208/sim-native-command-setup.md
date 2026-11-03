# Later native TEST SIM command setup

The local TEST SIM still requires a fresh reset and its actual controller
activation. This slice adds CPU programming and opaque diagnostic handling;
it does not supply another card response, DMA start, authentication or network
service.

## Runtime observations — 2026-11-04

**CONFIRMED:** after the first SELECT, GET RESPONSE, native deactivation and
continuously observed second ATR, firmware stages a third five-byte header
`A0 A4 00 00 02` with outgoing ordinary bytes `7F 20`. The original capture
`test-sim-cold-20261103-224812/third-command-setup/pre-store.ppst` stops before
the W32 DMA5 STOP0 at `08187C48`, CPU87,949,433/device99,474,515. Two completed
transfers and all original request/activation histories are retained.

**CONFIRMED:** unchanged firmware executes its setup STOP0/ACK8000 pair, native
tide/IRQ staging, configure STOP0/ACK8000 pair and three W32 stores:

| Address | Value | Native PC |
| --- | --- | --- |
| `8003052C` | `0002476D` | `080DC22A` |
| `80030514` | `00000014` | `080DC3BC` |
| `80030510` | `00000002` | `080DC3C0` |

The next boundary is the original nonessential `80140074` H16 logger read at
`081A9482`, CPU87,950,431/device99,475,513. The coherent external
`third-command-debug/pre-read.ppst` restores normally with nine programming
records, two starts/completed transfers and no active transfer or deadline.

Between the two quiet pairs, the real six-operation suffix is TIDE read/low4
clear at `081A9B8A/081A9B94`, tide selection at `080FFE9E/080FFEAC`, STATUS0
read at `081A939C` and IRQEN19C store at `081A93A4`. The guard preserves the
whole remaining card identity, exact header/P3 and status-read progression;
these deliberate configuration changes are not mistaken for a card result.

**CONFIRMED:** the next original logger follows the same 84-instruction path,
performs 26 native ordinary-memory stores and reaches the real INS producer
`081A94A6`, CPU87,950,542/device99,475,624. The external
`third-command-ins-current/pre-ins.ppst` retains all three diagnostic epochs: six opaque
reads, 78 stores, 20 genuinely overwritten prior unknown bytes and ten current
unknown bytes. Their five low-halfword locations remain guarded at caller SP
offsets `0,-24,-64,-68,-100`; an ordinary read, code fetch or DMA functional
read cannot treat them as known zero. The essential `081A94B0` consumer remains
unsupported. Native R7=0 skips that branch in this observed command.

The final setup-to-INS continuation records `source_changes=[]` for its
imported emulator source manifest and stops before the third INS is issued.
Its archive SHA256 is
`6be1fc0e0fa52662f8a6eade1b5725f6db8062746d6a836bd3047fb27424005e`.
This is a continuation of the genuine earlier archive, not a claim of another
full source-frozen reset run.

## Evidence and bounded implementation

The supplied original C around lines455,788–455,920 supports the native T0
routine's five-byte FIFO header, P3 store, receive-versus-send descriptor,
IRQEN412, DMA configure, disabled logger, INS store and optional essential
poll. Its addresses differ from the unlocked binary; actual unlocked code
and execution determine the guards. The C remains reference evidence only.
The MT6223C primary DMA description, printed pages55–58, distinguishes retained
START/STR from actual CPU STOP/ACK and byte/increment/direction configuration.
No transfer follows merely from these programming writes.

`SIMDMAChannel` now records append-only next-command setup metadata inside the
actual previous completed transfer. Every command requires the next positive
serial (bounded by512), a new complete native header/P3, second ATR, exact
task/caller/frame and complete previous STOP/ACK. Direction, pointer and count
come from the native descriptor. It preserves the first six programming rows
and both old transfer records; no offset, counter reset or reconstructed age
makes a new request eligible. The later programming route is prepared for the
same source-code loop, but later commands remain **UNVISITED** until executed.

`OpaqueSIMT0Diagnostics` retains each previous completed epoch and requires its
ten unknown stack bytes to have been overwritten by real CPU stores before a
new epoch can begin. The old first SELECT seven-byte payload and first GET
RESPONSE guards remain exact. The current command's header, argument, queued
descriptor and prior completed transfer determine the new logger context.

**UNKNOWN/open:** the third INS/DMA start, its result and later APDUs are outside
this slice. The saved boundary is before that store. A SIM-present Home screen
has not been established. Physical electrical timing, undocumented diagnostic
register meanings and network service remain unknown.

## Validation

The focused tests execute the original setup/configuration/logger through the
actual Machine and full archive loader, compare the complete round trip, and
check stale serial/header/P3, native task/frame/code, descriptor direction,
wrong widths, replay, missing quiet stores, unknown-memory lifetime and old
history retention. Isolated metadata fixtures are explicitly labelled test
doubles; their results are not runtime card or physical-input acceptance.
