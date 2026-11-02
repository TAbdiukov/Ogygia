# AFC passive startup configuration

After APC mode selection, native unlocked L1 initialization writes halfword
zero to `80240000` at `08198504`, followed by halfword `8125` to `80240014`
at `0819850A`. `AFCRegisters` retains the documented configuration and later
immediate digital code. It does not produce an oscillator correction, analog
voltage, calibration result or TDMA event.

## Evidence

- **CONFIRMED:** Table 5 of MediaTek's *MT6223 GSM/GPRS Baseband Processor*,
  Rev2.10, January 29, 2008 (page 41), maps `80240000` to AFC.
- **CONFIRMED:** Section 4.4.2, pages 222–224, defines halfword `AFC_CON`
  at offset `00`, with six control fields at bits 0–5, all reset zero.
  `I_MODE`, `FETENV`, `F_MODE`, `RDACT`, `H_MODE` and `ALY_ON` enable immediate,
  active-buffer, force-power or hold behavior. The bounded slice supports
  control zero and the later observed immediate/force-power request `5`.
- **CONFIRMED:** Page 224 defines `AFC_PUPER` at offset `14` as a 13-bit R/W
  power-up-period configuration, range 0–8191 and reset 255. The native value
  `8125` is within this range. Storing this field does not establish that the
  emulator has modeled the DAC power duration or its clock.
- **CONFIRMED:** Raw unlocked routine `081984D8` loads literal `80240000`
  and executes `STRH R4,[R0]` at `08198504`, with R4 previously cleared.
  At `08198506` it loads literal `00001FBD`, reloads the AFC base into R1,
  then executes `STRH R0,[R1,#14]` at `0819850A`. The original reference C
  `sub_198A68`, lines 437124–437153, independently identifies both writes;
  native instructions determine the exact widths.
- **UNKNOWN:** Phone oscillator characteristics, clock calibration and analog
  output. Native runtime has not requested these from this configuration slice.

The [primary manufacturer-document mirror](https://d148k72crfmm2d.cloudfront.net/wp-content/uploads/2019/08/MT6223C.pdf)
and [searchable copy](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf)
contain the register tables. Pages 222 and 224 were visually checked against
the external PDF SHA256
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`.
Firmware identities remain in [unlocked-variant.md](unlocked-variant.md).

## Implemented boundary

Only halfword accesses to the documented startup configuration registers and
the four passive `AFC_DAT0..3` write buffers are
accepted. The period retains all 13 defined bits; reserved read bits are zero
by explicit emulator policy. Control values other than `0` and `5`, reserved
write bits, wrong widths or other addresses stop diagnostically. Data buffers have no
specified initial value in the manual. Every unprogrammed data-buffer read
remains diagnostic, as does all active-buffer access.
No fake buffer contents, analog power state or completion result is returned.

## Native DAT0 store and immediate digital output code

**CONFIRMED runtime:** after BFE coefficient programming, native PC `08192778`
stores halfword zero to `80240004`. **CONFIRMED raw:** unlocked helper
`08192768` corresponds to original `sub_1929D0`, reference lines 431559–431584.
It reads a halfword from guest RAM `00045A3A`, stores it to `AFC_DAT0`, then
immediately attempts `AFC_CON=5` at `0819277C` when argument bit 0 is set.

The visually checked manufacturer page 223 defines `AFC_DAT0` as a 13-bit
data field. With `AFC_CON=0`, `FETENV`, `RDACT` and `I_MODE` are clear, so
the APB operation accesses the write buffer. Page 222 distinguishes this
digital write buffer from the active and output buffers, and page 224 states
that its initial contents are unspecified. The model retains the defined
field only after a native store and permits readback in this passive mode.
Before an immediate-mode request it does not transfer the field to an output
buffer or synthesize an event.

The following control value `5` sets `I_MODE` and `F_MODE`: it requests
immediate DAC output with forced power. This is a causal digital state
transition, not another passive configuration latch. Manufacturer pages
222–224 define a direct path from DAT0's write buffer to the output buffer in
this mode, with no status, acknowledgement or interrupt register. The model
therefore accepts `5` only after DAT0 has a known native value and records that
digital code together with the immediate and force-power requests. Later DAT0
writes in mode `5` update both the write buffer and the immediate digital code.
Reads still select the write buffer because `RDACT` is clear.

Returning control to `0` clears these request bits and retains the last
immediate code as diagnostic history. The write buffer can then change without
altering that history. No assertion is made about DAC voltage, settling,
oscillator correction or the timed analog power interval on return to timer
mode. Active buffers, event-triggered transfers and other force/hold modes
remain unsupported. There is no invented ready or completion response.

Focused tests verify native writes and readback, documented reset/field limits,
strict active-control rejection, width/address checks and no state mutation
when an operation is rejected. The external-image regression executes the
unchanged native helper through its data store and immediate/force-power
request, then stops at the next unmodeled BPI operation at `0819278A`, with
exact recorded halfword accesses. This isolated check establishes digital
buffer/control behavior, not full-boot or analog operation.

## Native frame writes to all four data buffers

**CONFIRMED runtime:** after the initial DSP command7 request and RX0 digital
timing setup, PC`4000355C` writes halfword`1004` to`80240008` at62,989,261
instruction admissions. The immediately preceding accepted native writes set
`AFC_CON=0` and `AFC_DAT0=1004`. This is MCU configuration, not a DSP result.

**CONFIRMED primary:** section4.4.2, pages223–224 defines DAT1/2/3 at
offsets08/0C/10 as the same13-bitR/W field type asDAT0. WithRDACT andFETENV
clear, APB reads and writes address the write buffers. All four write buffers
have unspecified initial contents and require programming before use. Immediate
mode selectsDAT0 only; programmingDAT1/2/3 does not select a new immediate
output code. Active-buffer copies, TDMA-triggered output and analog effects
are separate behavior.

**CONFIRMED raw:** runtimeSRAM `4000354E..66` is copied from external unlocked
ROM`0827FADE..FAF6`, with its PC-relative literal pool copied alongside. It
reads five halfwords from `BB54E..BB556` and writes CON/DAT0/DAT1/DAT2/DAT3
at`40003554/58/5C/60/64`, all at exact16-bit width. The initial calibration
frame executes this sequence withCON0. Supporting original referenceC's
frame-generator function atlines601056ff lists those same five transfers.

The model retains each valid13-bit MCU write independently and reads it back
only in the supported write-buffer modes0/5. An unwritten buffer remains
unknown. DAT1/2/3 do not alter the retained DAT0 immediate-request code or
generate an output event, ready flag, IRQ, oscillator correction or calibration
measurement. RDACT/FETENV and other unmodeled controls remain diagnostic.
`initialize_data_buffers()` adds unprogrammed DAT1/2/3 state to a stopped older
model while preserving its existing DAT0/control/request history.

162 AFC checks passed with the external unlocked package configured. They
include all buffer widths/ranges, unsupported active modes, uninitialized reads,
snapshot independence and DAT0-only immediate selection. An isolated external
native SRAM-fragment test performs all five real stores using independently
seeded source fields and verifies that no immediate/output event is generated.
