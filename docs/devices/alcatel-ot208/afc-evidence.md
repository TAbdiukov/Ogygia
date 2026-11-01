# AFC passive startup configuration

After APC mode selection, native unlocked L1 initialization writes halfword
zero to `80240000` at `08198504`, followed by halfword `8125` to `80240014`
at `0819850A`. `AFCRegisters` retains the documented passive configuration;
it does not produce an oscillator correction, analog output or TDMA event.

## Evidence

- **CONFIRMED:** Table 5 of MediaTek's *MT6223 GSM/GPRS Baseband Processor*,
  Rev2.10, January 29, 2008 (page 41), maps `80240000` to AFC.
- **CONFIRMED:** Section 4.4.2, pages 222–224, defines halfword `AFC_CON`
  at offset `00`, with six control fields at bits 0–5, all reset zero.
  `I_MODE`, `FETENV`, `F_MODE`, `RDACT`, `H_MODE` and `ALY_ON` enable immediate,
  active-buffer, force-power or hold behavior. This slice accepts only the
  observed passive zero control value.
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

Only halfword accesses to the two documented configuration registers are
accepted. The period retains all 13 defined bits; reserved read bits are zero
by explicit emulator policy. Any active control flag, reserved write bit,
wrong width or other address stops diagnostically. The four data buffers have
no specified initial value in the manual and remain unsupported; no fake
buffer contents, analog power state or completion result is returned.

Focused tests verify native writes and readback, documented reset/field limits,
strict active-control rejection, width/address checks and no state mutation
when an operation is rejected.
