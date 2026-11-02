# Auxiliary ADC control and first channel request

**CONFIRMED runtime:** the active unlocked continuation reads H16 `80270000`
at `08108B66` after 63,471,359 admitted instructions. R1 is `80270000` and R4
points to the native descriptor at `1049C`; its channel byte at +8 is6.
The existing startup path has already written CON3 `8027000C`=`0B98` (2968).
This is a control/request boundary, not evidence for any ADC sample value.

## Manufacturer and native evidence

The selected [MT6223 Rev2.10 datasheet, section3.13, printed pages134–137](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=135)
describes seven input channels, immediate versus timer-triggered operation,
and the following relative register definitions:

| Offset | Register | Defined fields and reset |
| --- | --- | --- |
| `0000` | AUXADC_CON0 | SYN6..SYN0, R/W bits6..0, each reset0. |
| `0004` | AUXADC_CON1 | IMM6..IMM0, R/W bits6..0, each reset0. |
| `0008` | AUXADC_CON2 | SYN7, R/W bit0, reset0. |
| `000C` | AUXADC_CON3 | AUTOSET, PUWAIT_EN, AUTOCLR1/0 R/W fields and STA RO bit0, defined resets0. |
| `0010..002C`, step4 | AUXADC_DAT0..DAT7 | Eight RO sampled-data registers. |

**CONFIRMED primary:** SYNn selects channels for the TDMA_AUXEV1 timer event.
SYN7 instead selects channel0 for TDMA_AUXEV0. With AUTOCLR1 enabled, CON0's
SYNn bits clear only after selected-channel samples have been stored. STA
reports module idle/busy. Neither a channel request nor the documented data
register reset bits establish a completed analog measurement.

**CONFIRMED raw:** external unlocked ROM `08108B20..08108B9F` has SHA256
`59dd62fcb207ffcca183670ff9648b232b0de38122e0bef2176be634c6ffe8d9`.
At `08108B64` it loads the literal base `80270000`, reads its halfword at
`08108B66`, loads the descriptor channel byte at `08108B68`, constructs
`1 << channel`, ORs it into the control, and writes H16 at `08108B70`.
For the current native channel6, this is a request value`0040`.
The original-image supporting C `sub_108524`, lines286173–286200, describes
the same CON0 read/modify/write. Its following sample consumer
`sub_1085A4`, lines286204–286253, waits for the channel bit to clear before
reading the selected data register. The corresponding unlocked raw consumer
polls CON0 at `08108C3A` and reads the data at `08108C44`. Clearing the bit
would therefore claim sampling progress and must not be fabricated.

The native original C `sub_184078`, lines415898–415905, writes the exact CON3
word2968. Available N65 family code corroborates `AUXADC_base=80270000`
(`inc/reg_base.h`, line419; `l1/l1d/l1d_reg.h`, line515), the offset layout
(`interface/hwdrv/adc.h`, lines200–204), and CON3's calibration/test controls
(`adc.h`, lines237–243). Family `drv/src/adc.c`, line396, constructs the same
`0B98` request from AUTOCLR0/1, PUWAIT_EN, TESTDACMON and calibration bits`18`.
That supplied/public family evidence is supporting evidence, not compiled
emulator code or an observed ADC result.

The base address is established by actual native accesses and corroborated by
the family definitions above. The primary control definitions are relative
offsets. No address remap or conventional peripheral placement is assumed.

## Strict executable slice

**EMULATOR POLICY:** `AuxiliaryADC(backing_dict)` shares the existing Board
configuration dictionary. It preserves the actual native CON3`0B98` value and
unrelated entries. Defined control reset fields begin clear. Before a request,
reserved read bits follow an explicit zero convention; this is not a physical
observation of complete reserved-bit reset words. The exact MCU-authored CON3
configuration, including family-defined calibration/test fields, is retained.
There is no generic MMIO page storage or unknown-read default.

Only exact H16 accesses at the defined four-byte-spaced registers are admitted.
Before a conversion request, CON0/1/2 read reset0; CON3 reads its established
reset/native configuration. Passive zero selector writes and the exact native
CON3 write are retained. Nonzero CON1 immediate starts and CON2 dedicated starts
remain unsupported until actually required and examined.

By default, the first nonzero CON0 request may select only the seven defined channel bits,
and requires the preceding actual CON3 configuration. It records the request
mask, selected channels and native PC, retains the authored mask, and then
invalidates every modeled control/status read. Later control writes also
remain diagnostic pending their native evidence. It never returns an old
reset, unchanged selector or invented busy/idle/autoclear value as a response.
No timer event, conversion, sample, completion or interrupt is generated.

All eight data registers remain diagnostic even before a request. The manual's
RO data reset bits are deliberately not supplied as battery, charger,
temperature, RF or other measured input. Physical inputs, conversion timing,
event arrival and post-request register state remain **UNKNOWN**.

## Optional causal pre-trigger accumulation

**CONFIRMED runtime:** the first channel6 request is followed by another native
CON0 read at the same `08108B66`, after 63,472,374 admissions. This descriptor
is `104B4`, channel0. It is accumulating channels before a timer trigger;
it is not the sample-consumption poll at `08108C3A`.

The actual timer state at that second read is enable3, active AUXEV0 position
2323, active AUXEV1 position4675, counter3511, total qbits1,983,511 and phase22
at32 admissions/qbit. AUX event counts are `{0:4,1:393}`. The most recent
AUXEV1 was at63,349,600 admissions, total qbits1,979,675; the most recent AUXEV0
was at63,434,336. There was no AUXEV1 between the first channel6 request and
this read. Its next matching active event is at63,509,600, not at the old boot
position0. In particular, `(4675-3511)*32-22 = 37,226` admissions remain.
Write-bank changes cannot replace the active comparator until native event
validation. CON3 AUTOSET is0, CON1 IMM is0, and CON2 SYN7 is0, so the unrelated
AUXEV0 cannot trigger these CON0-selected channels.

**EMULATOR POLICY:** an optional lazy constructor callback
`AuxiliaryADC(backing, timing_snapshot=tdma.snapshot)` enables only causal
pre-trigger CON0 configuration. The callback is not evaluated at construction;
the machine can create the ADC before its TDMA clock. The first actual CON0
write captures the existing TDMA epoch, divisor, qbit/phase position, active
event1 comparator and cumulative event counts. An enabled, known active
AUXEV1 comparator is required. Callers must forward actual existing
`auxadc_timing_request` notifications to `observe_tdma_event(record)`.

Before each later CON0 read/write the timing snapshot synchronizes the same
TDMA owner, emitting any due notifications. Epoch, divisor, wrap, counter,
phase, monotonic instruction/qbit history and both event counters are checked.
Only the actual retained MCU SYNn mask may be read, and subsequent writes may
only accumulate defined channel bits. The native two-descriptor sequence thus
reads0, writes`0040`, reads`0040`, writes`0041`. CON3 remains the exact native
configuration and both independent conversion selectors must remain0. Other
control/status reads and all sample reads remain diagnostic.

The first matching AUXEV1 notification after the request makes all subsequent
control/status reads diagnostic. It does not clear SYN bits or create a sample,
busy/idle flag, completion or interrupt. A changed event count without its
notification also invalidates the history permanently, preventing a missed
callback from exposing stale configuration. AUXEV0 cannot consume CON0 while
SYN7 remains known0. The active/write-bank distinction is owned by TDMA and
is not reconstructed from a fixed deadline or current programmed position.
This is tied to the already selected virtual timer clock; physical ADC timing
and analog input remain UNKNOWN.

Without the callback, the original first-request strict behavior is unchanged.
There is no late-enable/history-seeding API. Constructing a new ADC over an
inherited nonzero CON0 is rejected, so the current held request cannot acquire
an invented earlier timing epoch. The subsequent reset run
`cold-unlocked-pretrigger-adc-20261102` confirms the native requests40/41,
first epoch63,471,364 with event1 count393, and the actual matching trigger
at63,509,600. It stops at the real sample-consumption CON0 poll`08108C3A`,
63,631,177 admissions, with valid timing history and no supplied analog data.

## Validation

`tests/test_ot208_auxadc.py`:93 checks passed with the external unlocked input.
The native regression executes the unchanged `08108B64..08108B70` control
sequence with a channel6 descriptor and verifies the exact reset read and
`0040` MCU request; the next CON0 poll remains diagnostic. Unit checks cover
preserving existing CON3/native configuration, all seven channel selectors,
multi-channel requests, all eight sample ports before/after a request, every
post-request control read, exact widths and register spacing, reserved bits,
unobserved starts, malformed inherited state, and shared-backing mutations.
The optional timing tests use the actual TDMA event producer, checking the
instruction immediately before/at/after the matching event, unrelated event0,
write-bank reprogramming before active-bank copy, missing notifications, changed
clock/epoch/history, malformed events, strict non-CON0 accesses, rejected late
adoption and a second native regression executing both descriptors (`40→41`).
No firmware bytes, ADC result fixture or decompiler C are embedded. Component
verification does not establish completed sampling or a later GUI frame.
