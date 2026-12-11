# Wired AT and raw UARTs

Open **Interfacing → Wired AT** in the shared window and select Console,
Command line or TCP socket. The unlocked firmware initializes UART0 and its
L4 parser during boot. The endpoint retains early input until native display
updates have advanced beyond the logo and the firmware has initialized its
identity table.
Send a command followed by CR and wait for the firmware's final result before
sending another. Startup notifications and echo may appear before the reply.

```powershell
python run.py --machine alcatel-ot208 C:\external\OT208_ALNL1_Unlocked --config profiles/ot208-unlocked.toml --headless --max-quanta 0 --at-socket wired=127.0.0.1:2080
python examples/at-client.py 2080
```

`--at-stdio wired` uses stdin/stdout and sends diagnostics to stderr.
`--at-list-channels` lists interfaces without loading an image. The equivalent
`--serial-*` options remain available. The `uart0` raw channel shares ownership
with `wired`. The independent `uart1` endpoint carries raw bytes with native
receive interrupts and guest polled transmit. Its DMA transmit path remains
diagnostic. Rebooting or loading a state rebinds the interfaces with endpoints Off. New endpoints
skip historical TX bytes. Already accepted FIFO data and pending device timing
resume with the phone state.

## Runtime evidence

**CONFIRMED.** Normal loopback endpoints were tested against original unlocked
firmware resumed at no-SIM Home and virtual NTS **Searching**. The firmware
returned `OK` to `AT`, `+CGMI: Alcatel` to `AT+CGMI`, `OT-208` to `ATI`, and
`ERROR` to an unknown command. `AT+CPIN?` returned a `+CPIN:` response and
`OK` with the NTS test card, and `ERROR` without a card. The no-SIM native probe
also returned the firmware's local identifier to `AT+CGSN`. The source launcher
exchanged `AT+CGMI` through inherited stdin/stdout pipes.

**CONFIRMED.** An earlier cold probe allowed input as soon as L4 had registered
UART0. It produced `+CGMI:` with an empty name before native identity data was
available. The manufacturer handler at `080BAD54` reads the first slot at
`[6C798]+FC`. The accepted standby archives have native pointer `6C79C` and a
populated slot. The production adapter now retains early input at the logo and
until the native identity table is ready. A command queued over TCP at the
saved logo checkpoint stayed in the endpoint while the logo was displayed.
It returned `+CGMI: Alcatel` and `OK` during the native continuation.

**CONFIRMED.** Raw unlocked UART0 IIR `08101F5A` selects RX threshold cause4,
RX timeout cause12 and TX-empty cause2. The RX path reads H16 RBR at `081AC480`,
stores bytes in its native ring and sends message `1EB5` to its UART owner.
The L4 handler at `0820B2AC` reads the ring, the manufacturer formatter uses
the original string at `0826D1A8`, and native TX at `0810274C` / `0810279E`
writes the halfword data register. Both ISR masks and code windows descend
from the original binary. The earlier capture established the discarded IIR
upper bits and documented the reference-C discrepancy.
[Native receive lookahead](uart-native-receive-lookahead.md)

**CONFIRMED.** The native UART1 RX branch delivered six raw bytes to its own
driver ring. A separate TX-empty experiment reached native DMA word write
`80030418` at `08187C48`, after the original UART1 handler at `08102098`.
This disproves sharing UART0's interrupt-driven TX path with UART1. The
UART1 DMA model and its transfer completion remain open.

**Virtual timing policy.** On explicit host input, the selected port uses the
firmware-installed level IRQ. The supported 8N1 FIFO selection raises RX at
six bytes and takes a 12,000-device-tick idle gap for shorter batches. Host
backpressure limits the accepted FIFO to 16 bytes per port. UART0 TX drains
immediately as in the existing model. An IIR read acknowledges TX-empty, which
rearms when the native driver writes IER or puts a byte in THR. Native and
virtual ownership remain diagnosable across state restore. Physical baud, flow
control, errors, UART1 DMA and network services have separate support limits.

The native socket, raw receive, pending-input archive and component checks are
in `tests/test_ot208_native_at.py`. They use `OT208_UNLOCKED_FIRMWARE`,
`OT208_HOME_RETURN_RUN`, `OT208_NTS_STANDBY_RUN` and
`OT208_NTS_SIM_NATIVE_STATE` with external captures.
