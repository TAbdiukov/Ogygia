# OT-715 native wired accessory and AT attachment

The optional virtual cable enables the original wired serial/AT route through
the phone's board detector. It does not call the AT interpreter, alter a UI
flag, fabricate AT responses, or replace the Infrared stack. The raw image is
the supported6MiB image with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Addresses below are actual executable addresses; the decompiler's032/034
code names are relocated and can misrepresent constants and conditional code.

## Original producer and consumers

| Original firmware point | Established behavior |
| --- | --- |
| `03C20D7E` / `03C1B74C` | Registers callback1=`03C20FDB`. Existing PMIC statusE0.bit6 also invokes it during initialization. |
| `03C20FDA`, read `06008084` at `03C20FE0` | Requires native GPIO mode low3bits zero, then queues message1987 if detection is not already pending. |
| `03C2034E` | Consumes1987, rechecks E0.bit6 and issues original logical ADC9 request at `030842CC`, with reply1988 and a generation byte. |
| Descriptor `03C46BEC` | Original bytes `00 00 00 00 09 07 00 00` map logical ADC9 to hardware channel7. |
| `03C08BCE` / `03C08C68` | The original delayed ADC callback writes the sample and logical selector into its reply packet. It can start the next conversion before this reply is consumed. |
| `03C20442` / `03C2046C` | Checks generation/cancellation, caches the result at `030842B8` and calls original selector2 classifier `03C209FE`. |
| `03C20A3C` / `03C20A4A` | Original halfword loads consume lower bound116B and upper bound116A; a matching sample produces original class14. |
| `03C20842` / `03C209E0` | Native pin configuration and `06008090.bit15` input determine whether class14 is accepted. |
| `03C206B6` / `03C20648` | Updates and reads the masked cached physical status; accepted wired state supplies bits4000 and8000. |
| `03D0C53C` | Both status bits are required to produce accessory bit0400. |
| Global UI eventE1 → `03DAD8D0` | Reads original accessory bit0400 and calls wired initializer `03DF1ABC`. |
| `03E2426A(1,0)` → message4500 → `03E243F2` | Original logical transport1 opens physical UART0 through `03E25CA6`, with2048-byte RX/TX buffers and512-byte threshold. |

This control flow and the raw access widths are **CONFIRMED**. The electrical
identity of the detected accessory and the missing physical calibration are
not recovered.

## Explicit virtual-cable policy

`serial_cable` is false by default. The host serial option explicitly selects
this OT-only virtual board configuration and requires the factory-resource
adapter. It supplies E0.bit6 and hardware ADC7 sample1023. Missing factory
thresholds116B/116A are provisionally the closed interval `[1023,1023]`.
This interval is **PROVISIONAL compatibility data**, not a recovered resistance
or ADC calibration. The default channel6 detection policy is unchanged.

`SerialAccessoryGuard` authorizes these two halfwords only after the real ADC7
transaction completed and original logical ADC9 callback recorded the matching
packet. It checks packet ownership, selector, sample, generation, cancellation,
original classifier/getter callers, bound order and source instructions.
It preserves completed-result provenance while a different ADC conversion is
in flight; requiring the shared ADC still to be channel7 at the later consumer
would incorrectly serialize original asynchronous work. No native class14
result is inserted by the emulator.

`SerialAccessoryPins` retains native three-bit pin modes for8084/8090 and supplies
the explicit virtual input at8090.bit15. Reads are bounded to the original
detector and original pin-mux read/modify/write consumer `03CF06EC`; access
widths, unsupported modes and other readers still fail. An unwritten pin-mux
mode zero is local provisional initialization, not a global GPIO reset claim.
Boot connection is modeled; hotplug GPIO interrupts are not implemented.

The host **Interfacing** menu therefore changes cable presence through a complete
reset. Its first row is **Attach cable and reset…** when absent, and **Detach cable
and reset…** when present. Both retain committed NOR and card data; a successful
replacement closes host endpoints and leaves them Off. Detach changes only the
next machine's `serial_cable` profile input, without forcing UART status or
accessory results. Initial CLI endpoint requests are applied once, so detach is
not undone by a repeated automatic attachment. Removing an attached cable does
not require factory-resource compatibility; enabling that route retains its guards.
PMIC EA.bit5 dispatches callback1 in the raw firmware, but the cable adapter
does not invent an event or a universal PMIC completion flag.

## DSR and fixed-baud attachment

The native AT attachment helper `03C647E6` reads modem state through
`03E2844C` / copied `7F12`. Raw `03C1F160` inverts UART flag bit1 before
the helper's condition at `03C64804..03C6480C`. It requires the DSR input
asserted, in addition to the supported modem mask. CTS alone lets the UART
consume bytes while the AT attachment waits. The virtual wired endpoint
therefore supplies CTS+DSR, flag bits0+1. DCD is not asserted without evidence.

Missing factory byte130B chooses the native wired baud policy in `03C05C54`.
Zero enters timer-based auto-baud acquisition using06009100/06002858 andIRQ22.
Nonzero selects the existing fixed-divisor switch. For the explicit virtual
cable,130B=`07` selects divisor29 and the nominal19200 setting already used
by original opener `03E25CA6`. This is **PROVISIONAL fixed-baud host-cable
configuration**, not recovery of the original handset's factory byte or its
physical serial clock. Default profiles still reject130B. Its byte replaces
existing inaccessible alignment padding, so other synthetic pointers do not
move.

`SerialCableBaudGuard` checks the exact original getter return `03C05C89`,
stack output, wired caller return `03E25FE9`, port0 mapping, unchanged original
and copied driver instructions, byte load and original configuration arguments.
The original selector branch and UART writes execute, including line control70
and control79; no auto-baud success flag or guest branch is fabricated.

### Configuration access widths

**CONFIRMED from original bytes and an isolated native reproduction:** the
fixed-baud setter can legitimately enter `03C41430` with registers
`(0,00010001,60000029,3)`. The earlier guard incorrectly required the whole
R2 word to equal `29`. Its high halfword comes from the two bytes at `03081F70..71`,
adjacent to the divisor, and does not change the baud in this native path.

`03C05DEA..DEC` writes divisor `29` with `STRH` at port+1E. It leaves port+20/+21
untouched. `03C05E24` copies the twelve-byte configuration to stack+4;
`03C05E2A` loads three complete words into R1/R2/R3. The `03C41430` veneer enters
copied `75F8`. Its `7612/7638` `LDRH` instructions use only the saved divisor's low
halfword for buffer thresholds; hardware setter `7524` likewise uses `LDRH`
at `7536/753E` before the byte-wide divisor stores `75AA/75B2`. R3 remains 3 and
controls the line format; it is not the varying argument in the reported trap.

The later reported tuple `(0,03010001,00000029,3)` exposed the same whole-word
assumption in R1. Its high byte is configuration padding at `03081F6D`.
Original `7524` overwrites the first flag byte with 1 at `7596`, reads the
remaining two flag bytes at `75B6/75B8`, and never reads the fourth byte.
Its `7546/7564/7582` byte loads likewise consume only the three line-format
bytes in R3. The original copy retains the fourth byte of that word too.
The C lists the source as `unk_3081F6A` and omits the veneer arguments;
the original copy, LDM and byte/halfword loads establish this layout.

| Native configuration field | Port offset | Checked argument bits |
| --- | --- | --- |
| Established three flag bytes `01/00/01` | `1A..1C` | R1 low 24 bits |
| Padding retained by the original copy | `1D` | R1 high byte is bound to the copy, without a value requirement |
| Fixed divisor `0029` | `1E..1F` | R2 low 16 bits |
| Retained alignment padding | `20..21` | R2 high halfword is bound to the copy, without a value requirement |
| Established line-format bytes `03/00/00` | `22..24` | R3 low 24 bits |
| Retained trailing padding | `25` | R3 high byte is bound to the copy, without a value requirement |

The guard validates those fields and binds all three complete register words
to the original stack copy and port record. Exact caller, phase, code, selector
and native return checks remain. Padding is preserved rather than zeroed or
interpreted as an extra configuration field. No firmware, UART timing, factory
layout, save-state format or other-device behavior changes.

Observe readiness after original `03C64888`, rather than the UART enable write.
Registering the RX callback deliberately drains preceding input at
`03E280F0..03E28100`. Sending a command during initialization can therefore
legitimately lose it. At64888, the original callback registrations, fixed-baud
setup and `03E2848E` have completed, and the AT helper's active byte is set.

## Original AT and Infrared are separate routes

Original wired AT input `03C4C1E0` appends the received bytes to the original
RX ring and queues8014. Dispatcher `03C64CFA` calls line reader `03C4D57C`
and parser `03C4C0A4`. Original output `03C4B938` and drain `03C4C244`
return bytes through UART0. The serial bridge carries those bytes; it has no
command parser or result strings.

Fresh native wired validation has produced firmware-generated `OK`,
`ALCATEL`, `ONE TOUCH 715`, `V:10 3`, and the same numeric equipment identity
as the native IMEI path for `AT`, `AT+CGMI`, `AT+CGMM`, `AT+CGMR`, and
`AT+CGSN`. Native RX, parser and TX observations accompany each response.
These are query examples, not a claim that cellular calls or data networking
work.

Tools menu entry109 is Infrared activation. Entry23 is the voice recorder,
and entry110 is an editable text facility. The original `03DF1BD0` rejects
Infrared activation while wired state `030AB153` is active. Re-selecting109
while already active shows a notice and does not toggle it off. Infrared
UART1 bytes normally feed the original IrDA/TinyTP/IrCOMM stack; sending
raw `AT\r` to that controller is not equivalent to a wired connection.

Native activation obtains settings60E1 and arms `03DED3C8(delay,4,0,0,62)`.
Its24-byte6000 packet carries event3E, and handle `030AAE2C` owns the original
one-shot timer. Expiry consumer `03DB0F76` calls native `03DF1944` /
`03E24792`, clears the handle and produces the native deactivation notice.
The decompiler incorrectly collapses03DF1944 to `return1`; its original
instructions perform the asynchronous close.

`scripts/ot715_infrared_expiry.py` is a **test-only** helper for explicitly
shortening that already armed timer. It validates the image, original
instructions/table, packet, timer handle and delta-list ownership; moves only
that timer forward; preserves unrelated deadlines; and sets the native
rearm flag. Expiry processing, IRQs, message delivery and serial close remain
original firmware execution. Production timeout settings and firmware are
unchanged. Native unit4 converts delay to `floor(delay*650/3)+1`; this is a
firmware timing relationship, not an independently established second or
ARM frequency.

## State and validation

Virtual input mode, ADC in-flight/completed state, native queued result
provenance and fixed-baud guard phase/counters are serialized. Host socket
handles are excluded. A reset state saved before copying low driver code
validates the unused guard without assuming that copy already occurred;
active/completed consumers additionally validate the copied instructions.

External-image component tests exercise the original ADC callback, resource
getter/classifier and fixed-baud selector/configuration on Python and native
hook paths, plus strict negative cases and unchanged default layout. The
accessory/baud/detection/battery run passed **161 tests, no skips**. Test-only
expiry list and guard tests passed **14 tests**. Whole-phone serial evidence
and final package/milestone results belong to the accompanying serial
validation report; component tests alone do not establish native UI boot.

The configuration-width correction's final accessory/baud/UART-state run
passed **91 tests, no skips**. Original-code cases reproduce the exact reported
`60000029` word and preserve nonzero `6000/A5A5/FFFF` adjacent bytes on Python
and native hook paths, all retaining divisor `29`, line `70` and control `79`.
Negative cases reject changed consumed arguments, unbound padding and
disagreements between the registers, stack copy and native port record.

A fresh deterministic reset with the virtual cable and SIM present completed
native attachment and all five identification/query commands listed above.
The original fixed-baud call at `03C05E2E` was observed with
`(0,00010001,00000029,3)` in that clean-state run; the component reproduction
separately covers the reported nonzero padding. Original RX, line reader,
parser and TX ran for every reply. A complete save/load and a reconnected
host client returned native `AT` → `OK` again. Protected NOR and external
firmware hashes were unchanged. Private evidence is under
`artifacts/devices/alcatel-ot715/serial-baud-padding-20261006/`; this focused
validation does not claim a broad multi-device or Infrared-expiry rerun.

The complete configuration-padding correction passed **123 tests, no skips**
in one accessory/baud/UART-state run. An original-code test reproduced the exact
reported `(0,50397185,41,3)` failure before the fix by changing only the padding
byte, then retained that byte and the native `29/00/70/79` register writes after
the fix. Python and native hook cases cover independent and combined padding
values, every established flag/divisor/line-format byte, and copy mismatches.
Changed fields are rejected even when registers, stack and port copies agree.
Private raw disassembly and the before/after logs are under
`artifacts/devices/alcatel-ot715/serial-format-20261006/`.

A separate OT reset and native-pipe selection passed **16 tests**; the LG pipe
case was explicitly deselected. Original-image attach/detach resets retain NOR
and card files and return to PC/time zero. Fresh native wired AT returned 34
original response bytes for `AT` and `AT+CGMI`, with original ready/RX/line/parser/
TX counts `1/2/2/3/11`. The pending reply completed after host input EOF.
Protected NOR and the external image remained unchanged. These focused runs
do not constitute a new broad UI/game/persistence or multi-device suite.
