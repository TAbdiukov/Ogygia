# TDMA counter, inactive interrupts and passive startup timing

The explicit unlocked image executes these accesses. Physical clock calibration
remains **UNKNOWN**. The default component retains passive configuration; the
explicit timed slice also generates MCU CTIRQ pulses and records digital AFC
and ADC timing requests. DSP processing, RF/ADC results and changed wraps remain
unsupported.

## Native receive-setup BSI/BPI position programming

**CONFIRMED runtime:** the continued unlocked run reaches exact halfword
`FF1E` to `802000B0` at `080EDF72`, admission96,583,864 /
device tick108,108,946, after127,176 native flash writes. The immediately
preceding native store programs `REGBIAS=0100`. The external diagnostic SHA256
is `314ae204ff793aa11c73cc88fd7101382f89d0d21a587cf2b8f55b159aad39f8`;
its capture is preserved under the external run's
`tdma-receive-window-checkpoint`, outside the repository. There is still one
startup-logo frame and no accepted native key/UI-transition milestone.

**CONFIRMED raw/native:** native code `080EDF62..080EDFD2` loads each
halfword from external ROM and each destination from two external ROM tables.
The first seven-word table at `0826E988` is selected by the native receive
window index; the following three-word table is at `0826E9F8` in this capture.
Its ten writes are:

| Native PC | Destination | Source address | Raw H16 request | Position with prior bias256 |
| --- | --- | --- | --- | --- |
| `080EDF72` | `802000B0` | `0826DD24` | `FF1E` | 30 |
| `080EDF7C` | `80200100` | `0826DD26` | `FF0D` | 13 |
| `080EDF86` | `80200104` | `0826DD28` | `FFE7` | 231 |
| `080EDF90` | `80200108` | `0826DD2A` | `0000` | 256 |
| `080EDF9A` | `802000B4` | `0826DD2C` | `0100` | 512 |
| `080EDFA8` | `8020010C` | `0826DD2E` | `0106` | 518 |
| `080EDFB2` | `802001DC` | `0826DD30` | `0107` | 519 |
| `080EDFBA` | `802000D0` | `0826DD32` | `FFAC` | 172 |
| `080EDFC4` | `80200030` | `0826DD34` | `FFD0` | 208 |
| `080EDFCE` | `80200034` | `0826DD36` | `0100` | 512 |

The following native store at `080EDFD2` restores bias0. These are timing
positions, including signed source offsets; **DISPROVED:** a negative source
halfword alone means an inactive out-of-frame event. The programmed sums above
all fall in the current0..4999 frame. No read, ready poll or RF result appears
in this native fragment. The signed-offset arithmetic remains the existing
**STRONG INFERENCE**, bounded to an in-range14-bit sum.

The primary [MT6223 Rev2.10 map, PDF pages266–268](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=266)
was visually checked: B0/B4/D0 are BSI0/1/8 event positions;100/104/108/10C/1DC
are BPI0/1/2/3/35 positions. Their defined fields are14-bit R/W and their reset
values are unspecified. Section7.1 describes write/active buffering, event
comparisons and the separate enables. EVTENA2/3 gate BSI and EVTENA4/5/6 gate
BPI. REGBIAS applies to their position programming. **DISPROVED:** B0 is
BSI14; that initial hypothesis came from the local text extraction losing row
alignment and is contradicted by the visual register map.

The supplied original C and analysis were searched before implementing this
slice. Unlocked helper entry `080EDE10` matches original binary `000EDC4C`.
Original C `sub_EDC4C`, lines256807–256818, corroborates the bias store, seven
stores through `826EA9C`, three stores through `826EB0C`, and bias0. The
original tables match the unlocked tables above. The generated supplied
`c_absolute_memory_accesses.csv` and `c_numeric_constants.csv` index the
original table/source constants but add no register semantics. The C does not
establish physical reset contents or readback, and is never built.

The first implemented `TDMAClock` slice retained only the eight group0 BSI/BPI position ports;
the two BDL0 ports continue through their existing owner. For each new port,
the diagnostic ledger preserves the **exact unsigned16-bit bus request**, the
bias at that request, and its bounded14-bit sum. Reserved high-lane readback
is not supplied or silently masked. All reads of these new ports remain
diagnostic, including after a write. Invalid widths, unestablished encodings,
overflow/underflow and validation-copy collisions stop before mutation.

This ledger adds no active-buffer transfer, compare deadline, BSI transmission,
BPI pin waveform, completion, interrupt or RF/DSP result. The existing Board
path admits only zero to EVTENA2..6 and rejects nonzero activation; this
extension must preserve that guard. BSI/BPI peripheral enable captures alone
do not activate these separately gated TDMA comparators. Other position ports
remain diagnostic. `initialize_offchip_event_programming()` adds an empty
ledger to a held object without advancing time, reconstructing history,
inventing reset values or clearing previously recorded writes.

External-image fragment SHA256 evidence:

| Range | SHA256 |
| --- | --- |
| `080EDF62+72h` | `ec26b12dd6f478904185426836d20faaa17cb5f0935491e6f1f8ca412eba3534` |
| `0826E988+1Ch` | `86f06933aad2491f878ce6673741a27365c161c47b337ecfae5c9238272aaf59` |
| `0826E9F8+0Ch` | `ba397fef4f2b586c769f636393d0467424872a791acd0d5a1916357fcf4af5fb` |
| `0826DD24+14h` | `88d2b6a87fea85d22d804dfe3cdc47b188014a5cc4968e2af162b395eb3018d2` |

Validation:495 configured TDMA checks pass with no skips, including the
unchanged native ten-store fragment, exact external-ROM payloads/destinations,
zero hardware reads, unchanged ROM, no generated off-chip events/results,
strict activation/read boundaries, bias/error cases, unchanged existing timed
chronology and idempotent held-state initialization. Compile and whitespace
checks pass. This historical slice was completed under the user's then-active
major-milestone commit hold, subsequently lifted.

### Remaining finite receive-setup groups

**CONFIRMED runtime:** after accepting the first native command3 request
without producing a DSP response, execution reaches exact H16 `FF1E` to
`802000B8` at `080EDF72`, admission96,584,319. This is the same native
parameter fragment with the next table index, rather than a new device
operation. **CONFIRMED raw:** the unchanged caller bounds the current row to
four groups. The external first destination table has four seven-word rows,
and the second has four three-word rows:

| Group | First seven destination offsets from `80200000` | Last three offsets | Prior native bias |
| --- | --- | --- | --- |
| 0 | `B0,100,104,108,B4,10C,1DC` | `D0,30,34` | 256 |
| 1 | `B8,110,114,118,BC,11C,1E0` | `D4,38,3C` | 1762 |
| 2 | `C0,120,124,128,C4,12C,1E4` | `D8,40,44` | 3012 |
| 3 | `C8,130,134,138,CC,13C,1E8` | `DC,48,4C` | 4676 |

The group source values remain the same ten H16 words from `0826DD24`,
already listed above. The selected row `0826E924` gives slot indices0..3 and
timing indices0,2,4,6; native `LDRH` selects the four bias values from
`0826DD16`. Each group resets bias0 after its ten native stores. Source
offsets plus bias remain bounded14-bit sums. Group3's last sum4932 remains
within the current4999 wrap; no wrapping rule is added.

**CONFIRMED primary:** visual register maps on PDF pages265–268 identify
BSI0..11 at `B0..DC`, BPI0..15 at `100..13C`, BPI35..38 at `1DC..1E8`, and
BDLON/OFF1..3 at `38/3C,40/44,48/4C`. These are separate families even though
the native table writes them together. The signed-offset arithmetic remains
the existing **STRONG INFERENCE**; no new physical input is supplied.

The extended BSI/BPI ledger admits only those32 finite ports. A separate
`passive_receive_event_programming` ledger retains the six BDL1..3 ports,
with their exact bus requests, bias and computed position. This does not
extend the timed BDL0 owner. All new-port reads remain diagnostic, including
after writes. BDL1..3 activation, other windows, off-chip enables, active
buffers, comparators, receiver samples, DSP execution/results and physical
waveforms remain unsupported. Existing timed BDL0 behavior is unchanged.
Both ledgers initialize empty and preserve held history without replay.

The supplied C `sub_EDC4C`, lines256807–256818, supports the table strides
28/12 and common payload sequence. Raw `080EE050/52` advance both indices;
`080EE054..5C` checks the row terminator9. After the bounded batch,
`080EE074` calls `080D78C8`, whose raw callee `080EBEAC` appends ordinary
software queue entries. It is not an inline hardware enable or evidence
for command3 completion. A later nonzero essential enable remains a new
diagnostic boundary.

Validation:738 configured TDMA component checks pass with no skips. Four
external-image native-fragment cases execute all40 parameter stores plus
their eight bias stores, with exact runtime widths, external-ROM destination
and payload tables, no hardware reads, unchanged ROM and no generated
off-chip/BDL1..3 events or results. Further checks cover unknown reads,
activation rejection, exact widths, separate ledgers and unchanged BDL0 timing.
These bounded component executions do not claim the ongoing real run has
already traversed the later three groups or reached Home/key acceptance.

The subsequent controlled real-image continuation does traverse all four
groups and captures four pending command3 requests. Board routing passes18
configured checks with no skips, including separate passive BDL1..3 retention,
unknown reads, exact widths and unchanged activation guards. The next stop is
the mode-word debug read at `080ED3DA`, H16 `500000A2`, admission96,586,257 /
device tick108,111,339. No DSP response is supplied. Frames remain1/startup
logo and UI key callbacks0. The external
`runtime-dsp-four-requests-a2-checkpoint/diagnostic.json` SHA256 is
`61ec283bd154fcaf25146f34459370cbc0af919306551f4f39fd738af1843afe`.
This is a controlled model upgrade, not a full corrected-source cold run.

The complete external destination tables `0826E988+70h` and `0826E9F8+30h`
have SHA256 `a7e7e22bb97926b3ce8619968d6cbe3630990d162d49fce5a0f4516cc0ff2d0a`
and `766983b98936942b278387ab18dc0b39c9044eba4946847428edcc8f2c2ea62a`.
The seven-entry bias table `0826DD16+0Eh` has SHA256
`a4286ff4e36969a11a6d764ddedc4a975496d6682a8c8ffe3c0235e30b8f3c94`.

## Native counter sampling

**CONFIRMED runtime:** the live unlocked run reaches halfword read `80200000`
at copied SRAM PC `40001B66`. Its getter starts at `40001B50`, matching unlocked
ROM `0827E0E0` and original ROM `0827E1F4`. The getter disables IRQ/FIQ through
native ARM code and combines the prior interrupt mask with the sampled counter
in the high halfword. Already-disabled callers receive the native `FFFFFFFF`
sentinel. The matching restore routine `40001B74` samples again, handles a wrap
through `80200004`, restores the prior mask and reports long critical sections.
Original reference C `sub_27E1F4/sub_27E218`, lines599850–599900, supports the
raw interpretation; its types and optimized reads are secondary evidence.

The manufacturer [MT6223 Rev2.10, section7.1 and register map](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=258)
describes continuous counting through the wrap value, inclusive. The map on
PDF page265 identifies `TQCNT` at+00 as a 14-bit read-only counter, and
`WRAP/WRAPIMD` at+04/+08 with reset4999. TQCNT's reset phase is unspecified.
Section7.2's map on PDF page272 separately identifies the 24-bit RTC-domain
`RTCCOUNT` at+230. These are distinct clock domains.

**EMULATOR POLICY:** `TDMAClock` advances using the shared monotonic instruction
count, initially32 instructions per qbit, with fractional instructions retained.
Counter phase starts at zero when constructed. Repeated reads at the same
instruction count do not advance time. These choices establish neither handset
frequency nor a calibrated ratio to RTCCOUNT. Reasserting the existing4999 wrap
is supported; changing the wrap remains diagnostic.

## Inactive interrupt positions

**CONFIRMED runtime:** native PC `080EDC94` writes halfword10000 to `80200014`.
**CONFIRMED raw:** the next stores at `080EDC96/98` write the same position to
+18/+10. Original C `sub_EDADC`, lines256623–256655, shows the matching disable
branch and its subsequent wrap/event-latch setup. The other branch programs
in-frame positions3381/2756 and enables events; it requires additional behavior.

The manufacturer map identifies+14/+18 as MCU and+10 as DSP interrupt positions.
Section7.1 describes counter/event equality comparisons and separately latched
event values. Position10000 exceeds the current0..4999 range, so it cannot
match. The implementation retains this exact observed inactive position for
+10/+14/+18 and exposes readback after programming. It supplies no guessed reset
value for an unprogrammed position and makes no active-buffer or IRQ claim.
The native sequence next reads+0C (`EVTVAL`), adds2, reasserts wrap4999 and
writes4939 to+0C before waiting for the counter to leave and revisit its target.
The model retains documented EVTVAL reset0 and this exact4939 write as passive
configuration. With the wrap unchanged and interrupt positions out of range,
this requires neither an active-buffer transfer nor generated interrupt.
In-frame or other unobserved positions, event enables, changed wraps and pause
behavior remain diagnostic.

## Passive baseband startup timing

**CONFIRMED runtime:** after the two AFC configuration writes, unlocked L1
reaches halfword `2F00` to `80200188` at PC `08198512`.
**CONFIRMED raw:** the same native routine reads three external-image halfwords
at `0826DBDC/DE/E0`, then stores them to `80200188/18C/190` at
`08198512/18/1E`. Its next store at `08198520` writes halfword zero to
`80200180`. Original reference C `sub_198A68`, lines 437143–437146,
supports this sequence; the native stores establish their widths.

Manufacturer section 7.1.1, PDF page 264, and Table 35, page 269, identify:

| Offset | Register | Retained fields |
| --- | --- | --- |
| `020/024` | `AFC0/AFC1` | 14-bit programmed event positions; no event/enable propagation |
| `180` | `DTXCON` | Four transmit suppression flags, bits 0–3 |
| `184` | `RXCON` | RX interrupt interval, bits 0–9; repetitive modes stay unsupported |
| `188` | `BDLCON` | RX ADC setup bits 8–15 and hold bits 0–5 |
| `18C` | `BULCON1` | TX DAC setup bits 8–15 and hold bits 0–7 |
| `190` | `BULCON2` | APC hysteresis bits 0–7 |

Page 264 was visually checked from the external primary PDF (SHA256
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`).
The broad 16-bit `BDLCON` row in Table 35 does not define its reserved bits
6–7; the detailed field table establishes the implemented `FF3F` mask.
The map provides no reset values for these four registers, so an unprogrammed
read stops diagnostically. Programmed defined fields are retained for readback;
reserved bits read zero by explicit emulator policy. No window, ADC/DAC signal,
event-latch propagation, transmit activity or interrupt is generated. All event
enables remain unsupported, preserving the boundary around this passive slice.

## Receive interrupt configuration

**CONFIRMED runtime:** following ten native BSI transmissions and the BSI/BPI
event-enable configuration, unlocked L1 writes halfword `026F` to `80200184`
at PC `080EDB6E`. **CONFIRMED raw:** helper `080EDB68` loads this constant,
stores it with `STRH`, then writes AFC event positions at `80200020/24`.
Original reference C `sub_ED9E4`, lines 256471–256475, supports that sequence.

The visually checked primary register table on PDF page 263 defines `RXCON`
bits 0–9 as `RXINTCNT`, an interrupt interval in quarter-bit units. Bits
10–15 select repetitive rather than single-shot receive interrupts for six
receive windows. The map on page 269 gives no reset value. `026F` therefore
programs interval 623 with all six windows in single-shot mode; it neither
opens a receive window nor enables its event.

Only the interval field with all repetitive flags clear is retained. A read
before native programming remains diagnostic. Repetitive-mode requests,
receive windows, receive data and interrupt/event generation remain unsupported.
The existing instruction counter continues independently; this configuration
does not invent physical timing, data or an IRQ.

The following AFC position stores are `0` to `80200020` at `080EDB74` and
`2756` to `80200024` at `080EDB7A`. Table 35 on PDF page 265 defines these
as the 14-bit R/W `TDMA_AFC0/AFC1` positions, with no specified reset value.
They program positions without enabling the event or starting an immediate
operation. The model retains only their programmed configuration/readback;
it does not copy an active buffer at EVTVAL, trigger a DAC, or generate an IRQ.
Event enables and other AFC position registers stay diagnostic. The board also
rejects nonzero event-enable requests before they can imply unmodeled timing.

The external native-helper regression executes all three exact halfword stores,
performs the rest of its ordinary-RAM initialization, then returns normally.
There is no hardware read, polling completion or injected CPU result in this
helper. Unit checks cross the configured positions on multiple counter cycles
without creating an event or analog result.

Validation: TDMA unit checks cover counter progression, inclusive wrap,
fractional timing, widths, monotonic clock checks, inactive-position readback
and rejected active/unknown behavior. Passive startup checks cover the native
store order, independent readback, detailed field masks, exact halfword widths
and uninterrupted counter progression. Real-image evidence records the actual
getter, inactive-position and first baseband-configuration arrivals; it does
not establish later event delivery or GUI interaction.

## Native timed MCU interrupts

**CONFIRMED runtime:** after the complete native DSP boot exchange and parent
configuration, unlocked L1 waits for TQCNT4941, then reaches halfword3381 to
`80200014` at `080EDC7E`, instruction admission62,878,117.
**CONFIRMED raw:** helper `080EDC60(1)` next writes2756 to+18,2 to+10 and
`3006` to+150, at `080EDC82/86/8C`. Original C `sub_EDADC`,
lines256629–256640, supports this sequence. The external helper regression
executes these four stores and its normal return without supplied CPU results.

The primary manual section7.1, visually checked PDF pages258–260, defines
double-buffered event positions and one-qbit active-low MCU/DSP interrupt
pulses. Writes reach the comparator only after EVTVAL+1 finishes. For EVTVAL4939,
the copy completes at entry to4941. The native wait therefore deliberately
places these new writes after that frame's copy. They become active at the next
4941 boundary. The documented undefined event/copy collision at4940 is rejected.
`3006` enables CTIRQ1/2 and AFC0/1; the DSP interrupt enable remains clear.

**EMULATOR POLICY:** `timed_events=True` explicitly enables this slice. The
continuous instruction/qbit ratio and initial phase remain virtual. Position
write/readback and active comparator banks are separate. Exact deadlines cover
copy completion, event comparisons and pulse ends. Chronological advancement
across multiple wraps preserves each edge, including pulses while masked.
`on_irq(logical_source, asserted)` reports logical1/2; machine integration must
use the inverse map initialized by the guest, preserving native controller
sensitivity, masks, acknowledgement and CPU exception handling.

The manual gives R/W enable gates but does not explicitly settle their own
double-buffer timing. Immediate enable gating is labelled emulator policy.
Prior CTIRQ positions10000 make the observed initial enable safe from premature
MCU pulses under either interpretation. AFC occurrences record only a digital
DAC power request; they supply no voltage, RF result, ready flag or CPU reply.
DSP, receive and other RF enables remain diagnostic. Enabling an event with an
unprogrammed position also stops, rather than inventing a reset value.

The default `timed_events=False` retains the earlier strict passive boundary.
`enable_timed_events()` can preserve a held counter's epoch/phase, but does not
reconstruct prior event history; full-run validation requires a fresh boot.
Component checks cover fractional deadlines, exact copy boundaries, delayed
position changes, one-qbit pulses, masked edge retention/acknowledgement,
disabled requests, bulk-versus-stepped advancement, width/error invariants and
the real external native enable helper. These establish digital timing behavior,
not calibrated physical frequency or successful later native interrupt handlers.

## Auxiliary ADC timing requests

**CONFIRMED runtime:** after the native timed-interrupt setup, unlocked L1
reaches halfword2323 to `80200400` at `081B3858`, instruction admission62,878,147.
**CONFIRMED raw:** helper `081B3854`, called with R0=4675/R1=2323, then stores
halfword4675 to `80200404` at `081B385A`, and3 to `8020016C` at `081B3860`,
before returning. The external helper regression executes precisely these
stores and a normal return; no ADC input or completion is injected.

Primary Table35 on PDF page268 documents `AUXEV0/1` as14-bit R/W positions
without specified reset values. The detailed EVTENA7 table on page262 defines
only AUX0/1, both resetzero. Its broad `[11:0]` map row conflicts with that
detailed table; the model accepts only the two defined enable bits. Section7.1
applies the same buffered position/counter comparison rules to these events.

Section3.13, page135, distinguishes the downstream request selectors: AUXEV1
uses CON0's synchronous-channel selection, while AUXEV0 uses CON2's separate
SYN7 selection for channel0 and its separate DAT7 result. These selectors and
measurements are not supplied by the TDMA component. Each enabled comparator
match records only `auxadc_timing_request`, with event index and time. It does
not start an emulated conversion, assign channel data, clear sampling flags,
assert completion/status, generate an ADC interrupt or manufacture a battery,
temperature or identity value. An essential later result remains diagnostic.

Only `timed_events=True` owns the exact halfword positions and enable register.
Unprogrammed position reads stop. Programmed out-of-frame positions such as
the earlier native6000 cannot match; in-frame writes enter the active bank
only at the next validation copy. Copy collisions, undefined field bits,
wrong widths and enables lacking a programmed position stop before mutation.
The deadline API also covers these request times, even when MCU CTIRQs are
disabled. Immediate enable gating retains the previously disclosed uncertainty.
Tests exercise copy delay, gating, chronology, no synthetic ADC/IRQ effects,
held-state initialization and the native helper. Fresh-boot evidence remains
separate from upgrading a held object without reconstructing its prior history.

## Register bias, not a ninth event-enable register

**CONFIRMED runtime:** unlocked L1 reached halfword `0100` to `80200174`
at `080EDCF4`, admission62,989,198, after the bounded DSP command7 capture.
The initial `EVTENA9 bit8` hypothesis is **DISPROVED**. The generic family
`EVENT_ENA(n)` address macro is insufficient evidence outside its valid register
range. The [manufacturer table, page263](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=263)
visually confirms `TDMA_REGBIAS`, a14-bit R/W field with reset0. The matching
fixed-revision family `l1d_reg.h` names it `TQ_BIAS_CONT/TDMA_REGBIAS` too.

**CONFIRMED primary:** this offset is added when programming AFC, BDLON/OFF,
BULON/OFF, APC, AUXADC, BSI and BPI event positions. It does not bias TQCNT,
WRAP, CTIRQ or DTIRQ. The separate `174` register is not an event enable and
its write generates no request. `170` is a distinct fractional counter-offset
control and remains unsupported.

**CONFIRMED raw:** helper `080EDCDC` receives argument1. At `080EDCF4` it
writes bias256. Its next store at `080EDCFC` targets BDLON0 `80200030`
with source halfword `FFD0` from external ROM `0826DCE6`. Interpreting that
canonical signed offset as-48 gives an in-range biased position208. It then
writes bias880 at `080EDD02` and targets BDLOFF0 `80200034` at `080EDD08`
with source0 from `0826DCF2`, giving880. The later `EVTENA0 OR40` requests a
receive window and remains separate essential behavior; this bias slice does
not admit it. Original C `sub_EDB58`, lines256659ff, supports the operation
sequence but loses the initial bias store; raw/native execution takes priority.

The bias latch accepts only exact halfword writes0..3FFF and returns its
retained documented field. `initialize_register_bias()` gives a held earlier
object the documented reset0 without time changes or history replay; repeated
initialization preserves a previously programmed value. It is not a reset of
the counter or active event banks.

`bias_event_position(raw_halfword)` applies the narrow addition contract. It
accepts unsigned14-bit positions or canonical sign-extended14-bit offsets,
only when the sum lies within0..3FFF. The signed-offset interpretation is a
**STRONG INFERENCE** from the actual negative native payload and bounded
timing arithmetic. Overflow, underflow and other payload encodings remain
diagnostic; no modulo-WRAP or modulo16384 result is invented. The method reads
no device, advances no time and returns no measured result.

Existing AFC and AUX position writes use this addition before their ordinary
validation-collision checks. Active-bank validation timing is unchanged.
Changing bias affects future programming only; prior buffered positions are
preserved. Other documented position owners can use the method when their own
native arrival is established. BDL/BUL position and receive/transmit engines
remain unsupported by this slice, and no RF/ADC result or completion is added.

Validation:335 configured TDMA checks pass, including the actual native first
bias store, zero device reads in that isolated fragment, exact widths/fields,
signed in-range additions, rejected wrap/underflow, collision checks after
addition, unchanged interrupt/counter semantics and held-object initialization.
Source and evidence remain uncommitted under the user's milestone hold.

## Native receive-window0 position programming

After native bias0100 was accepted, the live image reached raw halfword
`FFD0` to `80200030` at `080EDCFC`, admission62,989,203. Primary Table35
defines BDLON0/BDLOFF0 at30/34 as14-bit R/W event positions without reset
values. Section7.1 identifies them as receive-window assertion/deassertion
requests; a terse TX-slot description in the broad map does not override
that detailed signal description or the native register sequence.

The timed model now retains only these two MCU-programmed position fields.
The validated bias helper gives208 for FFD0+0100, then880 for0+0370.
Unprogrammed reads remain diagnostic. Every write checks its adjusted position
against the existing validation-copy collision rule. Their active bank copies
at the same end-of-EVTVAL+1 boundary as the other modeled event families;
later write-bank updates do not change an already active position. Changing
EVTVAL also checks both BDL banks for collisions. Held-state initialization
creates empty banks without replaying elapsed receive activity.

That position-only checkpoint did not accept receive enable40 or generate a receiver operation.
The primary page260 table identifies EVTENA0 bit6 as the enable for both
BDLON0 and BDLOFF0. Page259 specifies a DSP RXWIN request at BRXFS deassertion
in single-shot mode; the623-quarter-bit interval applies to repetitive mode,
whose MOD0 bit is currently0. These are evidence for a possible later digital
request slice, not permission to supply ADC/RF samples, processing results,
readiness, measurements, acknowledgements or a CPU interrupt.

Validation:351 configured TDMA checks pass. A raw external-image fragment
executes the two native position stores and intervening bias change with zero
device reads, stopping before EVTENA0 is read/enabled. Independent tests cover
write/active bank separation, exact widths, validation collisions, unknown
initial positions, held-state initialization and strict receive-engine boundary.

## Single-shot window0 digital timing requests

The next actual native store was `3046` to EVTENA0 `80200150` at
`080EDD10`, admission62,989,214. It preserves the accepted `3006` CTIRQ/AFC
bits and adds only documented BDL0 enable40. An external native fragment
performs the original read/OR40/store, rather than replacing it with a forced
return or changing a task/register outside normal execution.

The timed slice now accepts this bit only with both prior native positions,
known single-shot RXCON and known BDLCON setup. Other receive windows,
repetitive modes, additional DSP/radio event bits and unsupported geometry
remain diagnostic. The supported geometry is a same-frame ordered window whose
setup interval finishes before deassertion, or two inactive out-of-frame
positions. Equal, overlapping and cross-frame windows are not inferred.

At the active-bank BDLON0/BDLOFF0 comparator matches, the model records
`bdl0_timing_request` with transition on/off. At OFF it separately records
the documented `rxwin0_single_shot_request`. These are digital requests,
not assertions of a physical receiver/ADC signal or DSP execution. No sample,
measurement, readiness, completion, acknowledgement or CPU/DSP interrupt is
supplied. Essential later receiver/DSP outputs remain diagnostic.

RXCON623 is retained. With MOD0=0, this interval is inactive: no request is
generated623 qbits after assertion. The single-shot request is at deassertion.
Positions still enter the active bank at the existing validation-copy boundary;
deadline bounds include their comparator times only while bit40 is enabled.
Changing enables uses the same disclosed immediate-gating policy as existing
timed requests. A disable generates no synthetic completion or deassertion.
The original CTIRQ/AFC/AUX counts, effects and tie order are unchanged.

`initialize_receive_window0_requests()` gives a held object zero request
counts without changing phase, active/write banks, validation count or replaying
past activity. Snapshots expose separate on/off/rxwin counts, not physical data.
Fresh native execution remains the acceptance criterion for events that might
have happened before such an upgrade.

Validation:362 configured TDMA checks pass. New checks cover validation delay,
request/deadline chronology at208/880, no repetitive request at the623 interval,
single-shot OFF requests, multi-frame advance, disable gating, invalid mode/
geometry/prefix rejection, held upgrades and original native3046 programming.
All firmware/source/capture inputs remain external; no commits were made.

## DTIRQ digital DSP timing request

The next native enable arrived as `3047` to `80200150` at copied SRAM
PC `400036EE`, admission62,989,294. This adds only EVTENA0 bit0. The
primary page260 table identifies that bit as DTIRQ; its position register is
`80200010`, already programmed and validated by this image as2. Section7.1,
pages258–259, identifies the destination as the DSP and defines MCU/DSP TDMA
interrupt requests as active-low pulses lasting one qbit. This is not MCU
CIRQ hardware line0, which is separately mapped to CTIRQ1 by native code.

CONFIRMED raw `400036D6..36EF` reads the current EVTENA0 value and MCU
flag `BB544` bit1. It ORs bit0 when that flag is set and clears it otherwise.
Original C `sub_27F9F0`, lines601125–601129, supports this flow. The unlocked
immutable source span `0827FC66..0827FC7F` has SHA-256
`297cc7449c16bc52a4600be3021d71b1d2d6b883ec4396ca12da1c7a0d4b3c22`.
The native instructions are copied by the existing scatterload; no reference
C is compiled or substituted.

The timed slice admits only this additional enable bit, after a prior native
DTIRQ position write. It uses the same write/active bank and validation-copy
timing as existing TDMA interrupt positions. The comparator records
`dtirq_timing_request` assertion, then withdrawal exactly one modeled qbit
later. Both edges enter the deadline calculation. Their separate counts and
request level leave the existing CTIRQ/AFC/AUX/BDL dictionaries unchanged.
Withdrawing the documented pulse is not a DSP acknowledgement. Clearing the
enable prevents later assertions; an already started pulse retains its
one-qbit withdrawal policy, consistent with the existing MCU pulse model.

No MCU IRQ callback is invoked. The model does not execute a DSP ISA, consume
a SHERIF command, clear firmware flags, supply a measurement/completion, or
manufacture a DSP response. Any separate finite command-capture policy retains
its own contract. Unknown DSP output remains an essential diagnostic boundary.

`initialize_dtirq_requests()` adds inactive request bookkeeping to a held
timed object, without replaying earlier pulses or changing phase/history.
Snapshots identify the DSP destination, active-low polarity, one-qbit width,
counts and current pulse deadline. Physical clock calibration remains UNKNOWN.

Validation:368 configured TDMA checks pass. New tests cover validation delay,
fractional instruction phase, exact assertion/withdrawal deadlines, multiple
frames, inactive positions, disable during a pulse, unknown enable bits and
held upgrades. An external-image regression executes the actual SRAM fragment
with an independent ordinary MCU-flag fixture, reads3046 and stores3047.
It supplies no DSP/MMIO result beyond existing programmed enable readback.

## EVTENA1 disabled-bank readback

**CONFIRMED documentation:** the visually checked manufacturer section7.1.1
table on [PDF page261](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=261)
identifies `80200154` as `TDMA_EVTENA1`. Defined fields are APC0..6 bits0:6,
BUL0..3 bits8:11 and GPRS bit15, all read/write and reset0. Bits7 and14:12
are reserved. The summary map on page268 also gives the full register
reset `0000`. The earlier lookahead description of this bank as BSI enables
is **DISPROVED**: BSI event enables are at `80200158/15C`.

**CONFIRMED raw and runtime:** unlocked PC `080ED4F0`
loads halfword `80200154`, compares it with the cached halfword at R6+12 and
updates that cache at `080ED512`. The optional logging branch does not establish
an RF result. Original reference C around lines256138–256143 corroborates the
debug-read/cache purpose. The cold capture `cold-unlocked-debug-windows-20261102`
confirms this read returned0 before reaching the later `58000172` boundary.
The existing variant timing latch already supplied zero reset/readback and
accepted only zero writes. Moving ownership into TDMA consolidates that
behavior; it did not unblock a failed read. The earlier claim that all accesses
would have trapped overlooked this existing fallback and is rejected.
No prior nonzero native write is established. Static later write sites in the
reference C are not executed-history evidence and do not justify supplying
their future values.

The component therefore exposes only documented zero reset/readback and a
native zero-disable write, using exact halfword width. Every nonzero or invalid
write remains diagnostic. No transmit, APC, GPRS or BSI event engine, RF output,
result, completion or interrupt is added. Existing TDMA counter, validation,
request counts and other enable banks retain their behavior.

`initialize_event_enable1()` adds the documented disabled reset to a held
object without advancing time or replaying event history. It is idempotent and
leaves phase, buffers and prior request counts intact. Prior compatibility
accepted zero writes only, so no nonzero bank state needs reconstruction.
Snapshots report `event_enable1` and its disabled-only scope explicitly.

Validation:401 configured TDMA tests pass; with the clock-domain and timer
delivery suites,419 tests pass. New tests cover all16 nonzero field/reserved
bits, invalid values and widths, held upgrades, and unchanged timed-event
chronology while zero read/disable accesses occur. An external-image regression
executes `080ED4EE..080ED513` using independent ordinary RAM cache/debug fixtures.
It observes the native halfword read and zero cache update without writing
TDMA controls or supplying any DSP/RF result. The separate cold-run capture
establishes actual main-firmware arrival at that read.
