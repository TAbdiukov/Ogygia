# Verified keypad route and queued native LSK record

**2026-11-03 correction:** the LSK interpretation in this historical capture
was disproved by the executed unlocked driver-to-UI conversion. Contact7
produces driver10, then UI18/Star. Its IRQ and ring observations below remain
valid. See [the corrected unlocked mapping](unlocked-keypad-mapping.md).

## Routing hypothesis disproved

The keypad source remains8, resolved through the firmware-installed inverse
map to physical IRQ line7 in the current unlocked image. No routing behavior,
mask, status value or native queue is changed by this investigation.

The complete external checkpoint is
`runs/cold-unlocked-playback-observer-20261103/headless-lsk-route-checkpoint`.
Its diagnostic SHA256 is
`965c078ff27f191397ca99a7697eb40ac64a803cc4bfe016d08e8009fc383d63`.
Matching RAM/SRAM, trace and UI observation are retained outside the repository.
It contains a held internal contact7, matrix wordFF7F, status1 and a captured
line7 request/acknowledgement. No native UI-key callback had yet been observed.

**DISPROVED hypothesis:** line7 was tentatively suspected to be EINT because
later native operations masked/acknowledged physical line9 with word200.
Actual native registration and dispatch labels disprove that interpretation:
line7 is KBD, line9 is GPT and line10 is EINT. The later GPT operations alone
do not show an incorrect keypad route.

## Primary and native registration

**CONFIRMED primary:** supplied MT6223 Rev2.10 section3.5, Table12 on printed
pages69–70 names source8 as KeyPad, sourceA as GPT and sourceB as EINT.
Source identity and physical priority-line index are distinct; the programmable
IRQ selection maps the former onto the latter. The binary cause register
reports the selected physical line.

**CONFIRMED raw:** unlocked initializer `080E9248` loads the Thumb handler
`080E92C5` and label `KBD handler`. At `080E9272` it passes source8 into native
registration helper `08192BE4`. That helper reads the executed inverse map at
`E5D8+source`, indexes a twelve-byte record and stores its physical line,
handler and label. The initializer subsequently configures and unmasks source8
through the same native mapping.

The exact external image's selection table at `0822DA74` has source8 at
physical position7; the actual inverse map at `E5D8+8` contains7. The captured
native table at `40005FA4+7*12` is:

| Field | Captured word |
| --- | --- |
| Physical line | `00000007` |
| Thumb LISR | `080E92C5` |
| ROM label pointer | `082330A4`, `KBD handler` |

The EINT record resolves to line10 and handler `080DD0C9`; it is a different
record. The native common dispatcher at `0812704A..08127066` indexes the
physical cause by twelve bytes, loads that installed handler and calls it.
Thus physical cause7 selects the KBD LISR directly.

The supplied C registration/common-dispatch routines and matching family
`drv/src/kbdmain.c` corroborate this structure. The family initializer registers
`IRQ_KPAD_CODE` with `Kbd_LISR` near line2131 and configures/unmasks it near
lines2170–2171. The native image and installed table are the controlling
evidence; the host does not seed or replace their routing.

## LISR, worker and buffered event

**CONFIRMED raw:** `080E92C4` schedules native driver HISR/event work and
activates it through `08127088`. This low interrupt handler does not itself
read keypad matrix banks. Their absence from a bounded recent-MMIO list is
therefore not evidence that the interrupt missed its handler.

The actual trace dispatches native task `DRVKBD` at TCB `29B4C` after the
keypad request. Native worker `081D4700` retrieves `KBDEVT`; its bank reads
occur at `081D4728/081D472A/081D4732`. Captured RAM independently confirms it
processed the held contact:

| Ordinary native state | Captured value |
| --- | --- |
| Cached low/middle matrix at `42DF0` | `FFFFFF7F` |
| Press count at byte `42DD2` | `01` |
| Last mapped key at byte `42DD3` | `0A` |
| First two-byte ring record at `42DF8` | `00 0A` |
| Ring read/write indices at `42E38/42E39` | `00/01` |

**CONFIRMED raw:** native consumer `080E9194` compares those read/write bytes,
loads the two-byte event/key from `42DF8+2*read_index`, and advances the read
index modulo32. The captured0/1 therefore identifies an unconsumed native
down record for key10. The initialized keymap maps contact7 to10; the existing
factory-label evidence identifies this as LSK. No host queue write or semantic
key event was substituted.

The supplied C `sub_1D4984`, around lines502960–503056, supports worker
matrix comparison, cache update, mapped-key storage and press bookkeeping.
Some ring constants are folded in that C representation; actual bytes and
raw consumer instructions govern. The worker had returned to its ordinary
event wait. Delivery/consumption of the buffered record and later UI callback
remain downstream runtime work at this checkpoint.

## Keypad status and acceptance limits

**CONFIRMED primary:** section3.10 printed page106 defines `KP_STA[0]` as
read-only, reset0,0 meaning no key pressed and1 meaning key pressed. It is
not cleared by an APB read. The native scanning registers are active low.
Consequently the current model's held status1 has primary support; no polarity
inversion is justified by this checkpoint. Physical electrical wiring and
debounce timing remain separately unknown.

This was an explicitly internal, headless contact test. It is not a physical
host-key acceptance test. At the frozen checkpoint no native UI callback or
key-caused visible transition had been accepted. No desktop, cursor or OS key
action is performed by the investigation or regression.

## Validation

Six new routing checks and the existing keypad/controller/IRQ-eligibility
suites pass88 checks with zero skips in2.34 seconds. A synthetic permutation
test proves publication still uses the native inverse map rather than a
hardcoded physical line. Disabled delivery, missing installed mapping and
duplicate publication preserve the native mask and pending-contact ownership.

The external regression verifies the exact image/captured inverse map,
registered KBD/EINT records, held matrix and native ring state. It executes
the unchanged native dispatcher indexing fragment with the actual controller's
claimed physical cause7 and proves selection of the KBD record. This isolated
fragment is not represented as a complete IRQ or GUI transition test.

The only change inside `publish_keypad_irq` is an evidence comment; behavior
remains source8 plus the firmware's own validated inverse map. External tests
use `OT208_UNLOCKED_FIRMWARE` and `OT208_KEYPAD_ROUTE_CHECKPOINT`; missing
optional evidence skips rather than passes.
