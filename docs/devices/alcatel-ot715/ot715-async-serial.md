# OT-715 A800 byte-port initialization

The offline OT-715 profile supplies a narrowly scoped idle/configuration model
for `0x0600A800`. The observed blocker was a byte read at original PC `0x7700`,
tick `7536`, with no preceding writes to this block. The same driver selects
`0x0600A000` for its other channel, but that block is not handled by this model.

## Evidence

**CONFIRMED from raw firmware:** copied routine `0x766C` selects channel zero or
one from literals `0x7A48=0x0600A000` and `0x7A4C=0x0600A800`. At `0x7700`
it waits for bit three of byte offset `+0x18` to clear. Then `0x7708..0x770E`
reads control `+0x14` and clears bit zero. Configuration routine `0x7524`
writes bytes to `+0x10` at `0x75AA`, `+0x0C` at `0x75B2`, and `+0x08` at
`0x75F2`; `0x77C6..0x77EA` subsequently sets control bits zero, three, four,
five, and six. The observed initialization wrote divisor `0x29`, format `0x70`
(including the FIFO-enable bit), and control `0x79`.

The transmit helper `0x790C` waits while flags bit five is set (`0x791C`) and
writes a byte to offset zero (`0x792A`). Receive code `0x7B34` tests flags bit
four, reads data at zero and receive-error status at four, and checks interrupt
bit zero at `+0x1C` (`0x7C76`), clearing it with a zero write (`0x7C7E`).

**STRONG INFERENCE:** this register layout and flag interpretation match the
[ARM PL010 Technical Reference Manual, DDI 0139B](https://documentation-service.arm.com/static/5e8e246dfd977155116a54be),
sections 3.2 and 3.3.6–3.3.8. Its empty transmit/receive flags are bits seven/four;
busy and full flags clear at reset. Its control resets to zero, and control bit
five enables transmit interrupts. This supports a PL010-style interface, not
a confirmed physical chip identity. The three low flag bits describe external
modem inputs; their absence here is **PROVISIONAL offline policy**.

The upper native caller opens channel one with two 128-byte buffers while
handling event `0x1982`. Its later receive path recognizes ASCII `A` and has a
native timeout/close path. Accessory or external-serial purpose is tentative;
no SIM or network identity is assigned.

All raw-code claims use image SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`,
with copied-code offset `0x00507188 + PC`. The C representation agrees on the
poll and configuration sequence; original byte instructions determine widths.

## Implemented boundary and remaining IRQ question

`AsyncSerialPort` exposes offline flags `0x90` only while it has accepted no
data transactions, describing empty TX/RX buffers and provisionally absent
external pins. It retains guest configuration writes, initializes only the
needed control register to zero, and rejects reads of other unwritten controls.
Only the observed byte widths/register addresses are accepted. Data transfers,
receive errors, interrupt identification/clear, IrDA, loopback, and break remain
explicit blockers. There are no received bytes, successful transmissions,
completion events, host serial traffic, or generated IRQs.

Retaining control `0x79` **does not mean its interrupt behavior is implemented**.
In particular, transmit-empty interrupt generation after enabling bit five is
unresolved. The bounded native TX path did not reveal a control-bit-five clear:
it changes separate control-register and queue state on exhaustion.
Native channel-one initialization passes `3` through
`0x77AE -> 0x2EF48 -> 0x03CEFA60`, whose original shift/store sets bit three
at `0x06000010`. That is outside the confirmed interrupt-controller block at
`0x06002800` and is currently generic shadow storage; a peripheral-clock gate
is one possible interpretation. This write does not establish a UART IRQ
identity. No speculative interrupt source mapping or `IIR=4` is supplied.

This is a diagnostic initialization boundary, not complete UART support.
Snapshots and trace events state the interrupt limitation. The next actual
data/IIR access must establish the corresponding transaction before expansion.

The retained-guest continuation executed the original initialization at tick
`7536`, recording two configuration reads, five writes, one flag read, and no
blocked device access. Its next blocker was missing typed resource `0x131E`,
the native baud-selector field. This confirms the local initialization boundary,
not complete serial operation or a fresh-reset boot.

Validation: 25 focused serial and machine tests passed with the external image
in 10.53 seconds, no skips. They
cover local cold policy, stateful byte configuration, unknown/strict reads,
rejected transactions/special modes, width and address isolation, trace context,
and execution of unchanged original `0x7700..0x770E` polling/RMW instructions.
Machine-routing tests check both default and strict profiles, A800
byte extents, rejected wide/cross-lane accesses, unhandled A000 reads, and the
separate C300 route. Existing reset/vector, alias, scatterload, and Thumb
bootstrap machine tests also passed.
