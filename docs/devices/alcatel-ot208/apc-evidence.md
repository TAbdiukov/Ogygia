# APC passive startup mode

The active unlocked image reaches a halfword store of zero to `802500E0`
at native Thumb PC `081984F2`, after its BSI inactive-slot initialization.
`APCRegisters` preserves this mode selection. It does not generate an RF signal,
DAC output, transmit window, ramp or completion result.

## Evidence

- **CONFIRMED:** MediaTek's *MT6223 GSM/GPRS Baseband Processor*, Rev2.10,
  January 29, 2008, Table 5 (page 41) maps `80250000` to APC. BPI is the separate
  block at `80230000`; the initial BPI hypothesis for this store was disproved.
- **CONFIRMED:** Section 4.3.2, pages 218–219, defines `APC_CON` at offset `E0`
  as a 16-bit register. Visual inspection of page 218 places GSM at bit 1,
  reset 1, and FPU at bit 0, reset 0. Zero selects GPRS mode and does not force
  the APC DAC to power up. The APC profile bus is 32 bits wide; that does not
  change this observed halfword control access.
- **CONFIRMED:** The supported external unlocked ROM's `081984D8` routine
  clears R4, calls BSI initialization `08198558`, loads literal`802500E0`
  at `081984F0`, then executes `STRH R4,[R0]` at `081984F2`. The corresponding
  original-image C function is `sub_198A68` (reference lines 437124–437153).
  The C supports the address and value; raw instructions establish width.
- **UNKNOWN:** Phone-specific APC wiring, RF configuration, ramp contents and
  analog output. They are not required to retain this passive startup field.

The primary manual is available from the [manufacturer-document mirror](https://d148k72crfmm2d.cloudfront.net/wp-content/uploads/2019/08/MT6223C.pdf)
and the [searchable copy](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf).
The inspected external PDF has SHA256
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`.
External firmware identities are recorded in [unlocked-variant.md](unlocked-variant.md).

## Implemented boundary

Only halfword reads/writes of `APC_CON` are supported. Its reset value is `2`;
values `0` and `2` select the documented passive GPRS/GSM modes. Force power-up,
reserved bits, inexact widths and all other addresses stop diagnostically.
Reserved bits read zero as an explicit emulator policy. Ramp data has no
invented reset contents; all profile, scaling, offset and event accesses remain
unsupported until native runtime requires them and their contract is modeled.

Focused tests cover the native zero write, reset/readback, mode reversal,
strict widths, invalid addresses/values and state preservation on rejection.
