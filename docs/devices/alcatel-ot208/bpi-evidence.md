# MCU-authored BPI digital configuration

CONFIRMED runtime: the unlocked continuation writes halfword `F@80230000`
at `0819278A`, after62,565,060 admitted instructions. Raw `08192768` sets this
value when argument bit2 is set. Original reference `sub_1929D0`, lines431559–
431582, supports the branch; the actual Thumb `STRH` supplies the width evidence.

The manufacturer [MT6223 Rev2.10 section4.2 and Table31](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=210)
was checked visually on pages210–214. CON bit0 selects write/active buffer
access; bits3:1 configure three output-pin drive selections and are write-only.
There are42 ten-bit data slots, at offsets04..A8 with stride4. OffsetAC is a
separate immediate digital output. No buffer reset data is specified.

`BPIRegisters` accepts exact halfword CON writes within maskF. PETEV selects
distinct write/active slot banks; changing that selector does not copy a bank
or change the immediate output. Slot and immediate writes accept mask03FF.
Only MCU writes define their values. Unknown initial data stays diagnostic.
Full CON reads stay diagnostic because the PINM readback is unspecified.
Configured drive capacity is metadata, not a measured current or RF result.

No TDMA validation pulse or BPI event is generated. No input, transfer status,
measurement or external RF reply is supplied. All accesses outside this narrow
digital configuration contract remain diagnostic.

## Deferred enable-register evidence

The primary enable-register tables and prose disagree on reset values for
offsetsB4/B8. Native `080E57F8` writes `FFFF/FFFF/3FFF` to B0/B4/B8;
the last value also extends beyond the table's ten defined event bits. Those
registers remain unowned by this initial component. The contradiction must be
resolved or scoped explicitly at a real access, rather than hidden by a reset
guess or a range-wide success handler.

## Validation

30 configured checks pass. They cover all42 slots, separate banks, unknown
initial data, immediate MCU output, strict widths/reserved bits, write-only
control readback and unowned enable registers. An external-image regression
executes actual `08192786..0819278C` instructions and records the single
halfwordF store. No firmware bytes are bundled. This isolated fragment and
the actual control arrival do not establish RF operation or a GUI key event.
