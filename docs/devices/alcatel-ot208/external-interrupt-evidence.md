# Passive external-interrupt controls

The nominal-clock unlocked cold run reaches a halfword read of `80020190`
at PC `080DD242`, after 62,868,815 instruction admissions. Its capture label
is `cold-unlocked-nominal-clock-20261102`. This register is EINT7's debounce
control, not a new external signal or result register.

## Primary and native evidence

**CONFIRMED documentation:** manufacturer MT6223 Rev2.10 section 3.5,
[PDF page 79](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=79),
defines eight `EINTn_CON` registers at `0x80020120 + 0x10*n` for n=0..7.
The visually inspected diagram defines `EN` bit15, `POL` bit11 and `CNT`
bits10:0, all reset0 and read/write. `CNT` is a duration in 32kHz clock cycles;
`POL=0/1` means negative/positive polarity. Bits14:12 are reserved.
Section 3.5.1.2, pages 64–65, distinguishes immediate polarity changes from
debounce changes taking effect no sooner than one slow-clock cycle.

**CONFIRMED raw:** unlocked routine `080DD204` indexes the selected control
by `channel<<4`. Its read at `080DD242` precedes polarity-bit clearing or
setting at `080DD24E/254`. Reads at `080DD25E/268` precede optional debounce
enable; `080DD26E` stores the result of ORing `87FF` when enable was clear.
The observed channel is 7, enable argument1, polarity argument0. Original
reference C `sub_DD04C`, lines 240054–240108, corroborates this registration
sequence; the unlocked raw instructions establish actual addresses and widths.

The matching primary tables on [pages 76–78](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=76)
define these separate word-register controls:

| Address | Register | Passive effect |
| --- | --- | --- |
| `80020104` | `EINT_MASK` | Low8 bits read/write; documented resetFF; one means masked |
| `80020108` | `EINT_MASK_CLR` | Write-one clears corresponding mask bits |
| `8002010C` | `EINT_MASK_SET` | Write-one sets corresponding mask bits |
| `80020110` | `EINT_INTACK` | Write-one acknowledges corresponding requests |

The native initializer writes the channel bit to `80020110` at `080DD2B0`,
then to `80020108` at `080DD2B2`. It acknowledges before unmasking.
The supplied reference C shows the same order. No new pin assertion,
measurement, peripheral completion or host-generated interrupt is inferred.

The inspected PDF SHA256 is
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`.
The external unlocked ROM SHA256 is
`bdc2237b8414675fae1ab4d6a78fcfdd8b738e7c7379d3268db7498f157e81c9`.

## Corrected earlier interpretation

**DISPROVED:** `8002010C` acknowledges a pending request, and `80020110`
is a mask command. The primary tables and native acknowledge/unmask sequence
identify them as `MASK_SET` and `INTACK`, respectively. The earlier model
incorrectly cleared retained pending bits on `MASK_SET` and only recorded
the acknowledge write. These passive effects are now corrected.

The historical Python attribute/snapshot names `mode` and `last_mask_command`
are retained as compatibility aliases for the mask latch and last acknowledge
command. Snapshots also expose `mask`, `mask_known_mask` and `last_ack_command`
with their documented meanings. These names do not introduce sensitivity or
signal-generation behavior.

## Model boundary and held upgrades

**EMULATOR POLICY:** exact native halfword control writes are retained and
read back immediately. Reserved control bits14:12 read zero; writing them
remains diagnostic. Mask and acknowledge registers retain exact word widths;
reserved source bits and command reads remain diagnostic. No debounce engine,
elapsed-time activation, pin-to-pending conversion or CIRQ request is generated.
The existing explicit `external_pin_levels` status input is unchanged; it is
not reinterpreted as a newly proven physical pin or dynamic pending model.

Fresh objects use documented mask resetFF and zero control resets. The earlier
held object lost mask-clear/set history, so `initialize_documented_control()`
does not replay commands or guess that history. It marks every mask bit unknown.
Native direct mask writes establish all bits, while set/clear commands establish
only the bits they explicitly command. A full mask read remains diagnostic
until every bit is known. A fresh cold boot is the accepted integration path.
Configuration, explicit status input and retained requests are not reset by
this upgrade, and initialization is idempotent.

Validation covers all eight control registers, the native channel7 registration
sequence, independent mask/ack effects, wrong widths and reserved bits, plus
the non-reconstructing held upgrade: 36 component tests pass. Combined with
clock-domain, GPT and timer-delivery checks, 84 tests pass. The configured
original-image power-contact/UART initialization regression also passes without
a skip. Native unlocked cold-boot continuation is recorded separately.
