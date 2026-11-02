# Native interrupt routing and the rejected CTIRQ1 FIQ hypothesis

The current unlocked image routes TDMA CTIRQ1 through ordinary IRQ hardware
line0. No FIQ routing or delivery behavior is added to the controller.

## Primary register evidence

The [manufacturer manual, section3.5, pages69–75](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=69)
defines programmable source selection and separate FIQ control. The following
are CONFIRMED documentation facts, including visual checks of the register
diagrams:

| Register or source | Documented meaning |
| --- | --- |
| CIRQ+18 `FIQ_SEL` | Five-bit source selector; reset0 selects MFIQ source0 |
| TDMA CTIRQ1 | Source code1, separate from MFIQ source0 |
| CIRQ+38 `FIQ_CON` bit0 | Mask: reset1 disables FIQ;0 enables it |
| CIRQ+38 bit1 | Sensitivity: reset0 is active-low edge;1 is active-low level |
| CIRQ+3C `FIQ_EOI` bit0 | Separate write-only FIQ acknowledgement |

An enabled FIQ cannot be inferred from an unmasked IRQ line. Its source,
mask and acknowledgement are separate registers. The current bounded model
keeps accesses to18/38/3C diagnostic, rather than selecting a source or
inventing an acknowledgement policy.

## Current native routing

CONFIRMED from the external `live-unlocked-patch-20261102` capture and the
exact ALNL1 composed-image SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`:

- Native `IRQ_SEL0=0C520C41` assigns source1 to hardware IRQ0. The
  firmware-created inverse map at `E5D8` independently maps logical1 to0.
- IRQ mask `77FF5C08` leaves line0 unmasked; sensitivity `8000A374` selects
  edge sensitivity for line0. No write configuring or enabling the separate
  FIQ registers reached the strict model.
- The native IRQ table at `40005FA4` contains line0, Thumb handler
  `40000E5D` and the ROM label `CTIRQ1`. The handler calls native prework,
  kernel work at `40000CC8`, and postwork. Its existence disproves an
  inference of FIQ routing based on the later installation of handlers only
  for other sources.

The low-vector callback at `330` uses `4000524C` and `400052A0`; these hold
selector0 and the NOR-overlay callback `2281` in the captured state. This is
a flash-safety callback, not evidence of a CTIRQ1 FIQ handler. The subsequent
FIQ path reaches `0819283C`, which reads controller mask/status/selection and
FIQ control, then calls the native assertion routine at `081D3EAC`. Its ROM
assertion text is `FIQ_Enter==0`. The44-hex-byte routine at `0819283C` has
SHA-256 `cd14566ae698c4220e30ed3bc23f3a21835394260393becf05007e50f3e3fe69`.
These are static native dataflow facts, not a claim that an FIQ was delivered.

## Disproved hypothesis and limits

TENTATIVE legacy-family `FIQ_CODE=CTIRQ1` naming prompted an FIQ hypothesis.
For this image and captured initialization state, its transfer is DISPROVED:
the programmed IRQ selection and native handler establish ordinary IRQ0.
Future native writes could change routing, but remain unsupported until their
actual register contract and execution are evidenced. Physical interrupt
latency, nested arbitration and a working FIQ service remain UNKNOWN.

Validation keeps the existing controller and CPU delivery behavior unchanged.
The controller regression suite covers ordinary line claims, bitmap EOI,
levels, edge capture and strict rejection of the unestablished FIQ registers.

## Bitmap and binary EOI are commands for the selected line

**CONFIRMED primary:** section3.5, pages72–73 defines `CIRQ+2C IRQ_EOI` as a
write-only bitmap command. Pages75–76 defines `CIRQ+44 IRQ_EOI2` as its
binary-coded counterpart: writing a line code issues EOI to that line. The
manual pairs status`+40` with binary EOI`+44`; it does not require software to
prove that the selected line remains active before issuing an EOI command.

**CONFIRMED runtime:** unlocked continuation `live-unlocked-audio-20261102`
claimed hardwareline9 through status`+40`. Its device handler masked that line,
read GPT status, issued bitmap EOI`200@+2C`, then unmasked`200@+20`. The common
dispatcher subsequently executed wordstore`9@+44` at `081002C2`. The prior
bitmap command had already released the active line. Rejecting the later
binary command for `active=None` was an incorrect emulator precondition.
The capture came from a held machine predating the latest timing-gate changes;
this ordered pair is evidence for EOI semantics, independently of that timing
limitation. A fresh complete boot remains a separate integration check.

**CONFIRMED raw:** `081002C0` loads the `80020040` base, `081002C2` storesR0
atbase+4 with exact32-bit width, and `081002C4` returns. Supporting original
referenceC `sub_FFD20` atlines276895ff performs that same binary EOI. Its caller
`sub_1270B0` atlines319490ff reads the cause, invokes the installed native
device handler, and calls the common EOI helper afterwards. A device handler's
earlier bitmap EOI therefore does not invalidate the common native epilogue.

The bounded model accepts only exactword writes and binary codes0..31. Each
binary EOI clears the selected pending bit and releases only a matching active
line, matching the bitmap command. Repeated EOI for an already released line
is idempotent; another active line is preserved. A sustained device level is
not deasserted by either command, so it can become eligible again until the
device itself withdraws its request. Reserved codes and wrong widths still
stop diagnostically. No interrupt source, device completion or guest return
value is fabricated by accepting this documented command.

Regression checks cover both EOI forms, duplicate commands, unrelated active
and pending lines, sustained levels, reserved codes and exactwidth. An external
native-helper regression executes the actual `081002C0..C4` instructions after
bitmap EOI and observes the single expected wordstore at`081002C2`.
