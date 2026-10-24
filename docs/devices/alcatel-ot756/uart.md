# OT756 native UART ports

The Interfacing menu exposes **UART 0** and **UART 1** as raw bidirectional
byte ports. Choose Console, Command line, or TCP socket; each port has one host
endpoint owner. Both ports start Off. An endpoint can attach before firmware
opens its UART; its bounded host input waits until the bank is enabled. The
9800 counted SPI controller is a separate device.

The equivalent launcher options are:

```powershell
w5200emu firmware.bin --serial-list-ports
w5200emu firmware.bin --serial-console uart1
w5200emu firmware.bin --headless --max-quanta 0 --serial-socket uart1=127.0.0.1:9000
w5200emu firmware.bin --headless --max-quanta 0 --serial-stdio uart1
```

The existing `--at-*` spellings remain aliases. They do not add an AT parser.
Native AT service identification is **unverified**: the host never supplies
`OK`, echoes a command, or substitutes an OT715 parser. A port carries only
bytes actually received or transmitted by the OT756 UART model and firmware.
Console Enter sends CR; TCP is an uninterpreted byte stream. In Command line
mode stdout is reserved for native bytes and emulator diagnostics use stderr.
Headless budget 0 keeps the session running until a native stop or host interrupt.

## Original binary contract

The original B719A0 driver selects byte banks 0600A000/0600A800 and publishes
them at 031645E8 + channel*10DC. B77D18 installs receive wrappers 14040/1404C
on IRQ24/26, and transmit wrappers B71988/B71994 on IRQ25/27. The receive
wrappers execute copied 13EAC. Its DATA reads, original B711E4/B71308 ring
operations and deferred B7152C callback remain native instructions. Hardware
FIFO bytes are not copied into those software rings by host code.
The original 13D7C buffered transmitter fills the hardware FIFO from its native
software ring; the original TX interrupt handler drains the remaining ring.
First-level interrupts retain the ARM return frame in the interrupted task's
allocation, while nested interrupts save it inline below the IRQ-stack top.
Both layouts, the original saved-PC offset and task-stack lifetime are checked.

Byte registers are DATA+00, receive status/error clear+04, line control+08,
divisor high/low+0C/+10, CONTROL+14, FLAGS+18, and interrupt status/modem
acknowledgement+1C. The original driver consumes FLAGS busy bit3, RX-empty
bit4 and TX-full bit5. It reads DATA before receive error bit2, discards an
errored byte, and clears the receive error register. Reading interrupt status
never consumes a receive byte or acknowledges transmit progress.

The decoded FIFO policy is virtual: a 16-byte FIFO when line bit 4 is set
(otherwise one byte), half-full receive and half-empty transmit thresholds,
and a receive timeout of 32 bit periods. No modem transitions, electrical cable state, loopback,
IrDA PHY or physical clock frequency is inferred. The supported native
framing/divisor determine byte duration; default divisor 29h/8N1 takes 32
board ticks. Clocks 2/3 and UART enable pause wire progress without catch-up.
Host polling and register reads advance no guest time. Input first enters a
bounded 4096-byte wire queue and reaches the hardware FIFO only at subsequent
ordinary device epochs. TX bytes reach the host only after transmission.
Interrupt levels follow their native enable bits and FIFO state; masking a
source or stopping the wire clock preserves the owning cause.

## IrDA/SIR register route

Original B49096/B490FA tails program channel 1's byte prescale A820=6 and
set/clear CONTROL bits 1/2. These sites are admitted with their own original
code, bank and native stack/handle proof. The existing initialized UART/FIFO
state remains authoritative; no separate optical peer or IrLAP response is
supplied. Controlled tests execute the real PUSH and register tails over an
already native-configured UART, including disable, native UART close and
re-enable. They do not claim a full allocator/power sequence, visible Infrared
activation or a natural timeout callback. The mode bit is stored faithfully;
the host transports remain decoded byte streams.

## State and ownership

The current state identity explicitly includes the two-port UART policy and
its exact queues, phases, accounting and four lazy IRQ owners. Construction
and old-state adoption do not arm a port or replay a byte. Old archives may
omit the controller only under an exact prior identity with IRQ24..27 unowned
and cause-clear, without new A000 or IrDA prescale storage. The complete old
28/17 configuration catalogs retain their exact order, with the preceding
current core appended once to produce 29/18. Existing A800 configuration,
including control 79h, survives unchanged. Its first genuine native DATA store
can adopt that framing; loading performs no transfer or IRQ replay. Host sockets,
terminals and their staging buffers stay outside archives; reset and load
close endpoints and rebind fresh model-owned adapters. Disconnecting an endpoint
does not clear already accepted hardware/wire bytes.

## Validation

The external supported image was used for the following focused runs. Counts
overlap retained checks and must not be added together.

| Run | Result and scope |
| --- | --- |
| [076](../../../artifacts/devices/alcatel-ot756/hle-investigation/uart-native-2026-10-24/076-host-interruption.json) | Host-interrupted slow controlled BUSY fixture; no firmware pass/failure claimed. Its CPU allowance was reduced without changing the wire clock. |
| [077](../../../artifacts/shared/ot756-port/ot756-uart-focused-20261024-077.json) | 246 passed, 5 failed: malformed live configurations were correctly rejected at save before an older corruption fixture could forge an archive. |
| [078](../../../artifacts/shared/ot756-port/ot756-uart-state-focused-20261024-078.json) | 130 passed: 50 current/old UART archive cases and 80 selected historical checks. |
| [079](../../../artifacts/shared/ot756-port/ot756-uart-repair-focused-20261024-079.json) | 37 passed, 2 failed: all 12 IrDA and five repaired corruption cases passed; two new TX fixtures lacked the dispatcher in-service mask. |
| [081](../../../artifacts/shared/ot756-port/ot756-uart-tx-focused-20261024-081.json) | 2 failed: native TX returned and drained its ring, exposing an incorrect declared ARM-frame location. The original first/nested frame geometry and saved-PC offset were then corrected. |
| [083](../../../artifacts/shared/ot756-port/ot756-uart-irq-state-focused-20261024-083.json) | **86 passed, 0 failures/errors/skips**: 36 UART cases, including both banks, first/nested IRQs, bootstrap-frame proof and atomic frame negatives, plus all 50 UART archive cases. |
| [084](../../../artifacts/shared/ot756-port/ot756-uart-registry-focused-20261024-084.json) | **5 passed, 0 failures/errors/skips** after the descriptive metadata update: bundled discovery, state-adapter registration and raw UART capabilities. |

Run 083 retained unchanged fingerprint
`72a8d51ac0b68ea508944874453b8eb31042b3f48645b2e7c2b8840d8e4af54c`.
Its report SHA-256 is
`4c70a003feba1d0790e7326d382f02b1f04a85dc01f2e52f63ec506f52d7d955`.
The earlier failures and interruption remain in their original reports.

These controlled fragments and real TCP-byte checks are separate from a
natural boot-to-UART, native AT-service or optical-peer acceptance claim.
The handler fixtures declare task/ring allocations, in-service masks and ARM
frames; they do not claim a natural UART vector entry or architectural unwind.
Full regression remains deferred.
