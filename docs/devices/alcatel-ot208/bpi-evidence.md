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

## Enable-register gaps and optional programmed capture

The primary enable-register tables and prose disagree on reset values for
offsetsB4/B8. Native `080E57F8` writes `FFFF/FFFF/3FFF` to B0/B4/B8;
the last value also extends beyond the table's ten defined event bits. Those
registers remain unowned by default. No reset value is selected for any enable
bank. The optional `enable_registers=True` extension records MCU-authored values
only after an actual halfword write. ENA0/1 can return those documented16-bit
fields; an unprogrammed read remains diagnostic. The later native `080ED15E`
store of `FF8F` has the same narrow configuration meaning.

ENA2 has ten documented field bits. Its full-register read remains diagnostic,
even after a write. Values within03FF program those known fields. The exact
native3FFF bus payload requires an additional verified unlocked ui-first image
and immutable/live code guard. The full payload is retained in diagnostics;
only its known low10 bits are retained as defined fields. Bits13:10 have UNKNOWN
semantics. Their capture establishes no extra slots, events or readback value.

| Store PC | Live guard window | Immutable source | Bytes | SHA-256 |
| --- | --- | --- | --- | --- |
| `080E5818` | `080E57F8` | `0E57F8` | `34` hex | `c113d3c30ea37f214689c647d163a4aea516dd73f8afd9048a38866c5ac10329` |
| `40002A74` | `40002A62` | `27EFF2` | `18` hex | `5bc9637f11b9894d34b63bf1a7e67100f80054d5fe26b3e96ac8df7bbd655377` |
| `40003436` | `40003424` | `27F9B4` | `18` hex | `10c2d4f5ea4e5ea940961d1e270e001b98e144b3521c3b83429b59c40410c497` |

These guards support exact bus capture, not an enable engine or a hardware
reset conclusion. No TDMA validation pulse, automatic bank transfer, event,
output read or response is added. The component default remains off. The active
unlocked profile reached the guarded native store at `080E5818` and accepted
ENA0/1 `FFFF` and ENA2 `3FFF`. It then stopped at the next unsupported TDMA
halfword store, `026F` to `80200184` at `080EDB6E`, after62,721,434 instruction
admissions. This confirms only native digital configuration capture.

## Validation

40 configured checks pass. They cover all42 slots, separate banks, unknown
initial data, immediate MCU output, strict widths/reserved bits, write-only
control readback and unowned enable registers. An external-image regression
executes actual `08192786..0819278C` instructions and records the single
halfwordF store. No firmware bytes are bundled. This isolated fragment and
the actual control arrival do not establish RF operation or a GUI key event.
The extension checks additionally cover programmed enable-field retention,
strict unknown resets/readback, complete3FFF payload capture, image/PC/code
guard failures and the actual external `080E57F8` leaf routine's four BPI stores.
The isolated routine test supplies no device reads or RF responses. The active
profile's later native arrival confirms the same programmed enable values;
neither check establishes an RF result or a GUI key event.
