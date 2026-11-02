# Initial native DSP calibration request

This request-only component remains disabled by default as a standalone helper.
The selected unlocked boot policy integrates it after the real native command
store was captured and accepted. It supplies no acknowledgement, measurement,
timeout, calibration result or RF response. Reaching the request does not
establish DSP measurement execution or a calibration-success milestone.

## Native command and consumer

**CONFIRMED raw:** unlocked helper `080EBA8C` (original referenceC
`sub_EB7D4`, lines254185ff) indexes the external table at`08236D54` using the
native statebyte at`459EC`. Its first record contains command7 and argument0.
The helper writes halfword command7 to`5000008A` at`080EBC20`, then writes
halfword argument0 to`58000038` at`080EBC28`. The native instructions execute
unchanged; these tiny command constants describe the observed protocol rather
than embedding firmware contents. The table and all code remain external input.

There is no acknowledgement/status poll in this helper. Its caller advances the
state and uses`080EBEAC` to queue an ordinary MCU callback. That routine bounds
a16-entry native callback FIFO; it is not a DSP timeout or completion service.
On the next calibration state,`080EB408/410/414` reads halfwords at`500000B0`,
`500000B6` and`500000B8` before testing the signed first value against1280.
Original `sub_EB04C`, lines253750ff, supports this native state machine.

Those addresses previously held MCU-authored boot patch staging words. Their
historical values are not DSP-generated measurements. A request admission must
invalidate their use as results before any old peer/shadow fallback can answer
the next reads. Other DSP measurements and commands remain unsupported.

## Capture contract

`DSPCalibrationRequestCapture` accepts only the initial command store, with
exact external unlocked image identity and unchanged live helper/caller/table.
The native registers must beR0=0, R1=`08236D54`, R2=7 andR3=`50000080`.
The bounded SRAM frame must retain the native return atSP+38=`080EB3FF`
and outer callback returns. State`459EC` must still be0. Metadata from the
separate setup guard must show all three native opaque stack windows complete,
with their unknown CALRCOUT lane preserved and the RO echo Board-validated.

The capture records only the MCU request. It never arms the common opaque
register gate (`sequence_pending` is alwaysfalse). The subsequent argument
store belongs to normal MCU-authored SHERIF data and is not claimed as observed
or as a completion by this component. After capture, any read overlapping the
three initial result words stops diagnostically. This invalidation persists if
the optional capture switch is later disabled. Boot command PCs still delegate
to the existing bounded boot protocol before the calibration request.

The complete prior command/staging window`[5000008A,500000FE)` is also
invalidated, including the final halfword at`500000FC`. The actual boot peer
contains12 post-ready table aliases in`8C..AE`, and its buffer path returns
historical MCU-authored halfwords through`FA`. Those old post-table zeros and
patch words cannot become fresh acknowledgements or data after a different
native command. Command`8A` itself has no newly established acknowledgement
contract either. Reads overlapping this full half-open extent stop before any
historical peer or shadow fallback, while the three measurement words retain
their more specific diagnostic. Old words remain available only as diagnostic
history. No automatic revalidation on a later write is implemented; fresh
writer/result provenance requires separate evidence.

## Narrow fresh MCU mode-word readback

**CONFIRMED runtime/raw:** after command7, the validated copied zero-mode
producer writes`0000 -> 500000A2` at`40002B7E`, then completes its other
three ordered native stores. The firmware's source is`BB42A &3`; the selected
native mode iszero. Later `080ED3DA` executes `LDRH R5,[R7,#2]`, with
R7=`500000A0`. It compares this word with cached RAM`B9F6C`, optionally logs
a change, then updates that cached word. It does not wait for an acknowledgement
or use this read as a DSP measurement. Supporting original referenceC
lines256088ff shows the same mode-word change observation. A2's physical field
name/layout is not established by the available family headers; the native
MCU store and later read of that store are the evidence for this exception.

Optional `configuration_snapshot` and `configuration_words` callbacks must be
configured together before command admission. Both default toNone, preserving
strict invalidation. At the command, the component captures the completed
zero-mode call/write counters. Only exacthalfword A2 at`080ED3DA` may read
the actual retained MCU wordzero after at least one subsequent complete native
four-store call, with matching counter progression and no partial producer.
The getter ROM, copied callback dispatcher/veneer, native registers and saved
return atSP+1C=`4000182B` must still match the selected image and caller.
Attaching callbacks after a request cannot reconstruct a baseline.

The result is known MCU data and does not arm an opaque-register gate. There is
no fallback to an old peer or generic shadow, no acknowledgement/completion
value, no generic revalidation of the buffer, and no measurement exception.
The capture alone keeps the three measurement addresses diagnostic regardless
of this option. The user separately approved the bounded
[virtual calibration-failure inputs](virtual-calibration-failure-candidate.md)
on2026-11-02. They use the explicit `calibration_policy=virtual-failure`
selection in the unlocked profile; component/default policies remain strict.
That separate input adapter is not a recovered DSP measurement or an effect of
the fresh-mode-word exception.

## Failure-path limits

**CONFIRMED static:** a signed first measurement greater than1280 branches
at`080EB422` to`080EB44C`, restores the saved BFE configuration, sets native
state12 and queues the next callback. The common exit at`080EBA42..60`
sets`BB5D4=15`, restores the native halfword at`BB5C2`, loads the default TX FIR
table, releases a reference-counted interface-clock request and calls RF serial
configuration at`080EC464`. A later `BB5C1` hypothesis is disproved by the raw
pointer arithmetic and captured frame described below.
The inspected path sends no explicit UI error message. No missing-DSP timeout
or unavailable-radio status code was established. RF-disabled operation and
continuation to a home screen remain **UNKNOWN**; the exit itself still writes
RF serial controls. Supplying an out-of-range measurement to select this path
is a separately approved virtual fault input, not recovered hardware behavior.

The supplied MCU decompiler and inspected family MCU driver/configuration
sources do not reveal the actual DSP command7 measurement producer. The
manufacturer datasheet establishes dual DSPs and shared command scheduling,
but does not specify this measurement algorithm. The inspected family DSP
download headers and compiled library do not establish a matching algorithm
for this exact image. No software algorithm or physical sample value is claimed.

## Validation

79 component checks passed with the external unlocked package configured.
They cover exact request provenance, disabled delegation, changed code/table/
frame/state, incomplete setup windows, stale-result rejection including
overlapping accesses, and independent snapshot copies. An isolated native
`080EBC18..2A` regression executes the actual command/argument pair using an
independently seeded caller/setup fixture. It observes the two native halfword
stores and verifies that the component supplies no DSP result. Complete native
startup and the three setup windows have separate integration coverage.
Additional checks cover every halfword in the invalidated command/staging
extent, overlapping boundary accesses, invalid widths, retained invalidation
after disabling capture, and the actual external post-ready-table alias path.
Fresh-mode checks cover pre-command baseline capture, complete post-command
producer counters, current-word provenance, changed getter/caller/frame/code,
missing/incomplete callbacks, and continued strict measurement reads. An
isolated external `080ED3D8..F6` execution reads the established MCU word and
updates its cached RAM field, with independently seeded producer metadata.
An additional real-CPU Board integration regression verifies that this known
value permits the native cache store without arming the opaque-register gate.
The capture/configuration/integration group passes215 checks with the external
package configured; this is distinct from the next complete cold boot.

## Raw state12 cleanup inventory and the current boundary

**CONFIRMED raw:** the state12 jump-table entry in `080EB304` targets
`080EBA42` directly. It skips `080EBA3A`, which is a second saved CALRCOUT
restore on the preceding success path. The approved failure path's one
restore at `080EB4AE/B4B0` therefore does not imply or require a second
read exception during state12 cleanup.

At `080EBA42..4C`, native code loads the ordinary saved pointer from `SP+2C`,
writes byte15 through it to `BB5D4`, loads a halfword from `459EE`, then stores
that halfword through the pointer at `SP+30` plus`1E`. The raw pointer is
`BB5A4`, so the actual two-byte destination is **BB5C2**, covering `BB5C2/3`.
Literal `080EB6B8` is `BB544`, and `080EB31A` adds60hex before saving that
pointer. The external cold virtual-failure capture independently has
`SP+30=BB5A4`. A later BB5C1 hypothesis is therefore **DISPROVED**; the actual
pointer arithmetic takes precedence over inferred C global types.

The remaining calls have the following exact request scope:

| Native call | Device accesses | Supported meaning and limit |
| --- | --- | --- |
| `080EBA50 -> 080EC6F0(0)` | Eleven H16 stores at `080EC706`, destinations `80410070..80410098` step4, external count/table at `0826DDD0` | Normal TX FIR coefficient upload; MCU ROM data, no device read or DSP result |
| `080EBA58 -> 08197EB4` | If the native client bitmap becomes0: H16 read/write `80000300`, setting`0040` | Clear one actual client bit in RAM`B9E24`; documented IRDMA clock-gate configuration, not proof of DSP completion or a physical DSP-core stop |
| `080EBA5C -> 080EC464` | H16 read `80000308`; writes AFC DAT0/CON, BPI CON/immediate, paired CON2/CON4 and BSI serial requests | Existing MCU-authored configuration/requests; no RF input, acknowledgement or algorithm result |

The FIR helper chooses the external normal table for argument0 and the other
table for argument1, reads its signed halfword count, and copies each source
halfword unchanged to successive four-byte-spaced coefficient ports. The
observed normal count is11. An isolated execution of the actual external
helper makes precisely those11 stores, no device read, and returns normally;
the existing BFE coefficient owner accepts every native signed10-bit bus
encoding. Reference C `sub_198FCC`, lines437484ff, supports this loop.

The clock-release routine checks its native client index, enters the ordinary
critical section, clears that client's bit in `B9E24`, and sets canonical
CON0 bit6 only if no clients remain. The current known field owner supports
the exact H16 RMW. Reference C `sub_198450`, lines436633ff, supports this
conditional request release. It supplies no ready/status flag.

RF serial cleanup first invokes `08192768(7)` and `081927B4(0)`. This loads
the ordinary saved AFC code from `45A3A`, writes it to `80240004`, requests
AFC control5, writes BPI control`000F`, clears the selected request bits in
CON2 and sends the same known request word to CON4, then writes0 to the BPI
immediate port `802300AC`. These exact digital controls are already modeled;
their physical radio/clock effects are not synthesized.

The current captured byte `45A2B=0` selects only two later immediate BSI
uploads: `(DWORD[45A24] << 8) | 1`, then`0184`. With current native RAM
`45A24=22`, the first payload is`2201`. Each upload uses the existing native
D0 control`177F`, actual32-bit data store and control-trigger sequence. The
alternative nonzero flag sends eight additional MCU-authored words and uses
native TDMA-counter delays; it does not read an RF reply. The final
`080E57F8` restores the established BSI/BPI event-enable requests. Reference
C `sub_EC17C`, lines254744ff, supports this whole serial helper.

The external metadata experiment is
`research/state12-cleanup-inventory.json`. Its actual FIR execution and raw
jump-table proof are independent of the full-machine outcome. It does not
force state12, skip its caller or supply any DSP measurement.

**CONFIRMED controlled continuation:** the approved virtual inputs and
[bounded read-only restore](bfe-failure-restore-evidence.md) reach native
state12. Before its next queued cleanup callback, however, the separate
[frame-control heartbeat consumer](frame-control-heartbeat-evidence.md)
at `08197418` reads the MCU-authored marker1 and reaches the native assertion
at `0819748A`, source `l1\l1d\m12160.c` line3912. State12 cleanup has not
therefore been accepted in the live machine. This consumer was explicitly
excluded from the earlier nonessential debug-marker projection. No value0,
value1234, boot-context override or assertion bypass is supplied here.
