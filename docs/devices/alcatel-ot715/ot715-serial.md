# OT-715 synchronous serial FIFO

`ot715.serial.SerialFIFO` models the bounded transfer sequence reached after
the optional [factory resource fallback](ot715-factory-resources.md). The
controller and attached board-control endpoint are separate objects. The
endpoint provides known board-control writes, an optional synthetic ADC
profile and an optional explicit status0 input. Without explicit channel
samples, ADC reads remain unknown. Identity,
other external device reads and calibration values are not fabricated here.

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
for one byte and `A0|reg` for two big-endian bytes. Reads other than the optional
ADC/status0 protocols below stop with the exact transmitted packet and transaction-start
PC, including reads of previously written registers: register identity alone
does not prove that status equals a prior control write. Unsupported commands
and packet lengths likewise stop without advancing RX count or claiming completion.

## Optional ADC transaction profile

The standalone constructor `SerialFIFO(adc_samples=None, adc_conversion_ticks=2)`
preserves strict ADC behavior. An explicit mapping from hardware channels `0..15` to
samples `0..1023` enables only the protocol below. The machine must supply that
mapping as an intentional OT-715 HLE profile; the endpoint supplies no default
voltage, temperature, battery state, chip ID or factory calibration.
The OT-715 machine enables its factory HLE profile by default;
`--no-factory-resource-fallback` selects strict mode instead.

| Native evidence | Implemented causal behavior | Classification |
| --- | --- | --- |
| `03C1AF22..24` initializes command `CE`; `03C1B5AA..C8` preserves control bits `E0`, combines the channel and sets bit `10` | Exact two-byte `CE control` with bit `10` starts a configured low-nibble channel and latches its sample | Command/bit sequence CONFIRMED; low-nibble channel decode STRONG INFERENCE |
| `03C1B556` sends `EA`; `03C1B70E..710` exits the loop when response bit 0 is one | Exact two-byte `EA dummy` returns bit 0 clear before/while a conversion is pending and set after its deadline | Ready polarity CONFIRMED; other status bits provisionally clear |
| `03C1B5E6` reads register 8 through `03C1AFC0`; `03C1AFE4..EC` assembles high byte first | Exact three-byte `A8 dummy dummy` returns the latched sample in big-endian order only after an actual completed conversion | Access width/byte order CONFIRMED; sample is explicit HLE data |

Conversion duration is a positive number of abstract device ticks, default
two, and is **TENTATIVE**. Serial transfer completion applies the start command
at its own deadline before advancing the endpoint through any remaining time.
Batching ticks therefore produces the same conversion state as individual
ticks. Register/status reads never advance conversion time. Conversion
completion does not create unsolicited FIFO bytes or assert an interrupt:
only an actual subsequent read transaction supplies a response.

A `CE` write without start is retained without starting a conversion. Starting
an unconfigured channel or replacing an in-flight conversion stops explicitly.
A later start after completion is accepted and clears the previous readiness,
even if the old sample was unread. `EA` and `A8` reads do not clear readiness;
this retention until the next start is **TENTATIVE**, because no independent
hardware acknowledgement behavior has been established. An `A8` read before
completion stops rather than returning a guessed value. Strict mode still
accepts the previously supported write-only `CE` command, but creates no ADC
completion state and rejects both read commands.

The synchronous pre-RTOS sampling path `03C09604` selects channel entries from
the compiled eight-byte table at `03C46BAC`. Its byte at +5 maps logical inputs
0/1 to hardware 0, input 2 to hardware 3, input 3 to hardware 1, and inputs 4/5
to hardware 2; inputs above 4 use table index `input-1`. Subsequent entries map
6/7/8 to hardware 4/5/6. This establishes selection, not the physical meaning
or correct sample for every channel. Only explicitly configured channels can
convert. The original queue, status polling, result assembly and callbacks
remain firmware execution.

## Explicit status0 input

`board_status0=None` is the standalone constructor's strict default. The optional parameter accepts only
the two established input positions, bits 6 and 7, and enables the exact
two-byte `E0 dummy` read. `03C1B2B2` tests response bit 7, while `03C1B1E6`
tests bit 6. The first feeds power/analog initialization and later boot/shutdown
decisions. Their physical signal identities remain **TENTATIVE**.

This is not control-register readback: writer `03C1B288` preserves cached upper
bits `E0` while updating the low five bits of the `C0` write. No instruction
establishes that those control bits produce the external status bits. The
model keeps the explicit input state independent of all `C0` writes. A profile
value of zero means the two modeled inputs are deasserted; it does not claim
the values were recovered from the supplied handset. Other status0 bits are
locally, provisionally clear. Unsupported input positions, packet widths and
other read commands remain explicit blockers.

The machine enables this provisional zero status only with the OT-715 factory
fallback. Replies still require a normal delayed FIFO transfer; the endpoint
does not create an unsolicited event or patch the native boolean result.

`serial` traces report TX enqueue, start, delayed completion, RX pop and endpoint
blockers. ADC traces add start, deadline completion, status and result events.
Snapshots expose queues, pending transfer, tick deadline, completed count,
retained endpoint writes and the explicit ADC samples/conversion state.

## Validation

Twenty-two narrow tests cover reset drain, delayed completion, stable repeated
status reads, byte-by-byte RX draining, finite TX/full behavior, malformed
packets, unknown reads after related writes, exact widths and unknown controls.
ADC checks cover strict-mode rejection, start/ready/result ordering, explicit
channel bounds, retained samples, busy restart rejection, FIFO response byte
order, absence of unsolicited replies, and bulk versus split advancement.
Status0 checks cover each supported input combination, independence from C0
writes, strict/unsupported reads, exact packet lengths and delayed replies.
They passed with:

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:faulthandler tests/test_ot715_serial.py
```

The original reset boot with optional factory data already completes
`82 50 44`, `CC FF` and `C0 0D` write transactions. The ADC tests establish the
bounded endpoint lifecycle; they do not establish recovered calibration,
end-to-end native ADC boot progress, a completed scheduler or serial IRQs.
Final integrated progress is recorded in [OT715_STATUS.md](../../../OT715_STATUS.md).
