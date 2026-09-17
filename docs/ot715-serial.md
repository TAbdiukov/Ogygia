# OT-715 synchronous serial FIFO

`ot715.serial.SerialFIFO` models the bounded transfer sequence reached after
the optional [factory resource fallback](ot715-factory-resources.md). The
controller and attached board-control endpoint are separate objects. The
endpoint currently provides an explicitly limited HLE write sink; it does not
invent external power, ADC, identity or calibration responses.

## Raw instruction evidence

All addresses below are executed physical aliases of the supplied KK188451
image. The C representation explains caller relationships, but drops actual
FIFO reads in several loops and corrupts the live descriptor pointers.

| Address / access | Behavior | Confidence |
| --- | --- | --- |
| `06009800`, halfword | Control: native code writes zero before staging, one to start this client's transfer, and `0200` after completion | CONFIRMED sequence; general control-bit meanings UNKNOWN |
| `06009804`, halfword | Low three bits count received bytes; bit `8000` prevents further TX enqueue | STRONG INFERENCE from the native drain/fill/completion loops |
| `06009808`, halfword | Enqueue a transmitted byte | CONFIRMED access width and byte source |
| `06009814`, byte | Pop a received byte | CONFIRMED by the original drain and reply-copy loops |
| `06009804`, bit `0800` | Another completion-loop exit condition | UNKNOWN cause; the model does not assert it for success |

At `03C1BA88..98`, control is cleared and a byte is read before the native
loop tests RX count. This first read is unconditional even on cold boot.
`03C1BAA2..B6` fills TX until either the request ends or bit `8000` is set.
`03C1BAC0` starts the transaction; `03C1BAE0..EE` waits for bit `0800` or
RX count equal to the number of queued bytes. The separate receive routine
`03C1BB24` also queues zero dummy bytes to clock a requested response, discards
the command-phase RX samples, then copies remaining RX bytes to caller memory.

The native synchronous client masks source 4 around transfers. Initialization
`03C1B87C` and completion paths write `0200`, then unmask that source.
Interrupt enable, assertion and acknowledgement details are not established,
so this initial model does not raise source 4. The native polled path can still
complete using received-byte count.

## Finite transaction model

TX and RX are separate bounded FIFOs. Control zero prepares TX and retains RX
for the original drain loop. Starting an empty transaction, staging TX while a
transaction is active, overwriting unread RX or overflowing TX stops explicitly.
Only observed control values and access widths are accepted.

Transfers complete through `advance(ticks)`, never by reading status. One
abstract device tick per transfer and capacity four are **TENTATIVE** defaults;
they are not measured bus frequency or proven physical FIFO depth. Observed
boot packets contain two or three bytes. RX count changes only on completion
and byte pop; bit `0800` remains clear.

An empty RX read returns zero as a separately traced **TENTATIVE** discarded
sample (`serial/empty_rx_discard`). This local choice is required by the native
unconditional drain read. It creates no response bytes and cannot complete a
transaction. Unknown registers still trap.

## Board-control endpoint boundary

Native `03C1AEEA` initializes byte-write commands `C0`, `C4`, `C6`, `CC`,
`CE`, `DE` and word-write command `82`. The implemented endpoint accepts only
these commands with their exact packet lengths, retaining their values for
inspection. Word data is big-endian, consistent with native byte ordering.
Chip-selection callbacks `03CF077C`/`03CF0792` operate through `06008040`;
multiple endpoint selection and other serial modes remain unimplemented.

The synchronous write caller never consumes the returned sample values; its
next transaction drains them. The model supplies one provisional zero sample
per known write byte to represent this discarded duplex stream. These samples
are a documented HLE choice, not a device response used to choose a firmware
branch.

Native wrappers `03C1AF94` and `03C1AFC0` establish read commands `E0|reg`
for one byte and `A0|reg` for two big-endian bytes. All endpoint reads currently
stop with the exact transmitted packet and transaction-start PC, including
reads of previously written registers: register identity alone does not prove
that a status read equals a prior control write. Unsupported commands and
packet lengths likewise stop without advancing RX count or claiming completion.

`serial` traces report TX enqueue, start, delayed completion, RX pop and endpoint
blockers. Snapshots expose queues, pending transfer, tick deadline, completed
count and retained endpoint writes.

## Validation

Seven narrow tests cover reset drain, delayed completion, stable repeated
status reads, byte-by-byte RX draining, finite TX/full behavior, malformed
packets, unknown reads after related writes, exact widths and unknown controls.
They passed with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:faulthandler tests/test_ot715_serial.py
```

The integrated firmware run starts at the original reset vector with optional
factory resource data. Native code completes `82 50 44`, `CC FF` and `C0 0D`
transactions, then completes original timer calibration and
[baseline clock-resource initialization](ot715-clock-resources.md). Its next
blocker is unsupported resource `1A00` at original getter `03C215BC`.
This demonstrates the staged FIFO lifecycle through native firmware, not a
completed scheduler, working endpoint reads or serial IRQs. Final integrated
progress is recorded in [OT715_STATUS.md](../OT715_STATUS.md).
