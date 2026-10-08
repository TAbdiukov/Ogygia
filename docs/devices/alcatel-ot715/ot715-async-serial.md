# OT-715 asynchronous UART and Infrared

The OT-only AsyncSerialPort now models both native byte-register banks:
UART0 at `0600A000` for the wired accessory, and UART1 at `0600A800` for
Infrared/accessory traffic. It replaces the preceding A800 idle-only model.
The controller is PL010-compatible on the exercised paths; that does not
identify the handset's physical ASIC.

## Original register and interrupt evidence

Copied original routine `766C` selects the two bases. Native byte accesses use
DATA `+00`, RSR `+04`, LCRH `+08`, divisor high/low `+0C/+10`, CR `+14`, FR
`+18`, IIR/ICR `+1C` and ILPR `+20`. The raw transmit/receive helpers are
`790C` and `7B34`. Original registration at `03F0DB16` establishes separate
TX/RX controller sources: **25/24** for UART0 and **27/26** for UART1.

The flags, FIFO and interrupt semantics follow the
[ARM PL010 manual, DDI0139B](https://documentation-service.arm.com/static/5e8e246dfd977155116a54be):
16-byte FIFOs when FEN is set, RX/TX level interrupts, a 32-bit-period receive
timeout and separately latched modem changes. Controller masking and pending
state remain independent. Native DATA reads consume received bytes; register
reads never advance guest time. Divisor bytes stage until the LCRH strobe.

## The reported Infrared trap

Original `03C1F208` opens channel1 and writes ILPR=6, then changes CR to
`(old & F9) | 02` at `03C1F264`. This sets **SIREN**, while clearing the
low-power SIR bit. `0600A814` is UART1 CR. The normal native open yields CR=7B.
Close at `03C1F26E` clears the SIR bits and invokes the original UART close.

Decoded-byte SIR mode is supported. Optical pulses, IrLAP, TinyTP and IrCOMM
are not supplied by the host bridge. The firmware contains its own IrDA stack;
sending plain AT text to UART1 would bypass the protocol that stack expects.
See [native AT transport and validation](ot715-infrared-at.md).

One additional native initialization issue was proved: `03C1F304` reads empty
DATA before checking RXFE, then immediately overwrites the discarded value
with FR. An exact original-code/Thumb-PC guard permits the retained bus latch
for that discarded read only. It neither queues a byte nor reports reception.
Other empty DATA reads remain explicit blockers.

The wired opener `03E25CA6` and later factory130B selector7 setter both strobe
LCRH70/divisor29. Bytes arriving during initialization used to trigger an
artificial buffered-data exception at copied `75F2`, despite the second strobe
changing no framing or baud. Identical active line/divisor commits now preserve
RX/TX FIFOs, in-flight phases, receive timeout and IRQs. Actual configuration
changes with buffered TX/RX or an active character still stop; mid-transfer
reconfiguration semantics are not silently invented.

## Timing, strictness and save states

TX shifting, RX arrival and receive timeout progress on board time with
fractional deadlines; elapsed catch-up respects those boundaries. CPU work
scaling does not change baud. The existing nominal19200/BAUDDIV29 compatibility
anchor sets the UART timing relation. It is **not an independently measured
UART oscillator**, and IR baud accuracy remains uncertain.

Only established byte-register extents are routed. Unknown cold controls,
wide accesses, loopback, break and low-power SIR still stop explicitly. Absent
external modem pins are an offline policy; the explicit virtual wired cable
asserts CTS/DSR at reset. Unsupported electrical behavior is not accepted.

Complete states include registers, staged/active divisor, FIFOs, shifter,
fractional deadlines, RX latch, modem lines and IRQ state. Host sockets are
excluded. Successful Reset/load closes the host listener and client; reopen
the desired [AT endpoint](../../shared/at-interfaces.md) afterward. Guest UART
state restoration is separate from host endpoint attachment. Old idle-only UART archives are rejected
with a configuration mismatch; persistent NOR files are unaffected.

Raw-code evidence uses image SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`;
copied code comes from file offset `00507188 + PC`. The external image and
protected code/resources are not patched.
