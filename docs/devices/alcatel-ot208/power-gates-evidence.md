# Canonical power-down configuration

**CONFIRMED runtime:** unlocked L1 startup reaches halfword read `80000300`
at `080EA922`, following native SHARE1 control12 and patch initialization.
It clears bit6, writes the result at `080EA928`, updates PLL configuration,
delays, clears DSP mailbox `50000000` and writes SHARE1 control13. Original
C `sub_EA77C`, lines253488–253499, supports this exact raw sequence. The
power-gate model supplies configuration state, not a DSP acknowledgment.

## Manufacturer fields and reset values

The [MT6223 Rev2.10, section8.1](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=273)
tables were visually checked on pages273–276, using this accessible
[copy of the manufacturer PDF](https://d148k72crfmm2d.cloudfront.net/wp-content/uploads/2019/08/MT6223C.pdf#page=273).
The downloaded PDF SHA-256 is
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`.
Only documented fields contribute to these values:

| Bank | CON address | Defined field mask | Reset fields |
| --- | --- | --- | --- |
| 0 | `80000300` | `B84D` | `B04D` |
| 1 | `80000304` | `4DFF` | `4DF7` |
| 2 | `80000308` | `FFFF` | `FFFF` |
| 3 | `8000030C` | `0001` | `0001` |

Bank0 CLKSQ bit11 and bank1 UART1 bit3 reset0. Bank0 bit6 controls IRDMA.
SET aliases at CON+10 set selected bits; CLEAR aliases at CON+20 clear them.
Writing0 to either alias preserves state. A set power-down field gates its
clock; none of these registers reports peripheral completion.

## Implemented boundary

`PowerGates` exposes exact halfword canonical reads and direct/set/clear writes.
**EMULATOR POLICY:** reserved fields read0, and writes selecting any reserved
field stop diagnostically. Alias reads remain diagnostic because no modeled
read value is established. The optional shared dictionary stores canonical
state; old diagnostic alias entries never imply an operation order.

The native bootstrap CLEAR0 `B800` changes bank0 reset `B04D` to `004D`.
The isolated L1 read/modify/write clears `0040`, leaving `000D`.
This derivation does not require an invented all-ones reset or a zero read.
An independent fresh native release regression observes `000C`: the native
path also clears DMA bit0 before release. A held-state continuation that added
the canonical model later did not reconstruct that prior command. Canonical
reset/alias state is therefore accepted from fresh boot, not inferred by
replaying only the last diagnostic alias value.
Other peripheral side effects remain board-owned, including the existing
seed/ADC policy associated with a native CLEAR2 store. Gate writes alone
produce no timing event, ready flag, DSP response or RF result.

Initial validation:115 focused checks passed, covering reset-field positions, canonical
alias behavior, the bootstrap/L1 sequence, shared state, exact widths and
diagnostic reserved/unknown accesses. Integration and resumed-image findings
are recorded separately by the machine's runtime evidence.

## Native paired CON4 write

**CONFIRMED runtime:** the native immediate-mode helper writes halfword
`F4C2` to `80000330` at PC `0819279E`, after its AFC and BPI setup.
**CONFIRMED raw:** helper `08192768` reads `PDN_CON2` (`80000308`), clears
selected AFC/BPI/BSI power-down request bits, then writes the result to CON2
at `08192798` and the identical result to `80000330` at `0819279E`.
Original reference C `sub_1929D0`, lines 431559–431584, supports this pair.

The MT6223 Rev2.10 power-down table omits `330`, so it does not establish that
register's reset, readback, bit layout or physical timing. The external N65
family source [l1d_reg.h, line 1891](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L1891)
names it `PDN_CON4`; [IMM_MODE_BEGIN, lines 2243–2270](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/m12190.c#L2243)
performs the same CON2/CON4 paired write for the applicable chip family.
This is supporting family-source evidence, not a recovered OT-208 schematic.

The older manufacturer [MT6205B Rev1.03 manual, section 9.4, pages 174–175](https://manuals.plus/m/914fc12ecb8a1f280213707e880a18e5b3bde5db0b5a5ac285c3170b3f32c04b.pdf)
documents a CON4 related to TDMA-aligned power-down requests. That related
chip has different control fields; its layout and reset are not transferred
to MT6223. The external PDF's page 175 was visually checked; its SHA-256 is
`0d217abcea9f9ec4f831f2e54bc3c454dba1abbcab320cf04b040054180e9932`.
The initial hypothesis that `330` was simply another full CON2
alias was rejected: the native write sequence alone does not establish this.

**STRONG INFERENCE:** `330` is a related power-control port receiving the MCU's
known CON2 request word. The bounded implementation records that exact native
payload only when preceded by the CON2 write at `08192798`, followed by the
CON4 write at `0819279E`, with identical halfword values and unchanged canonical
CON2. Another owned power-control write invalidates the pending pair. A pair
can be consumed only once. Both PCs are supplied by the board's native access
context; all ordinary documented CON0–3/set/clear behavior stays independent.

No reset value or readback is supplied for CON4, even after a successful write.
It does not alter the canonical CON2 value, infer unspecified fields, propagate
a TDMA latch, ungate a physical device, or generate readiness, IRQ or RF output.
Its last bus payload and accepted pair count are diagnostic evidence only.
Unexpected CON4 callers, widths, values or order stop diagnostically; adjacent
`334` accesses remain unowned. The later bounded `338` request is described
separately below.

Extension validation: 138 checks pass with the external unlocked package
configured. The native-tail regression executes the exact two unchanged
halfword stores and returns normally; no register read or peripheral response
is supplied for CON4. Unit checks also cover missing/wrong PCs, mismatched
payloads, consumed/interrupted pairs and strict reads/widths/values.

## Native mode-3 CLR4 request

**CONFIRMED runtime:** after the native DTIRQ configuration, the unlocked image
writes halfword `023D` to `80000338` at PC `080EBEA0`. The immediately preceding
native stores are `0000` to `80000318` at `080EBE94`, then `023D` to
`80000328` at `080EBE9A`. The current canonical CON2 already has those `023D`
bits clear. The final store therefore has no additional established canonical
CON2 effect.

**CONFIRMED raw:** helper `080EBE88` indexes the external table `08230B94`
by four bytes per mode. Its clear/set halfword pairs for modes 0–3 are
`033D/0440`, `0011/076C`, `0000/077D`, and `023D/0000`. It writes the set
halfword to SET2, writes the clear halfword to CLR2, and writes that same clear
halfword to `338` only when mode is 3. It performs no device read and returns
directly. Original reference C `sub_198774`, lines 436865–436875, supports the
sequence; the raw selected image determines the actual widths and addresses.

The external family header [l1d_reg.h, line 1901](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/l1d_reg.h#L1901)
names `80000338` `PDN_CLR4`. The related family
[m12190.c, lines 2242–2244](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1d/m12190.c#L2242)
writes the same power-control request to CLR2 and CLR4. This supports the
**STRONG INFERENCE** that the native store is a second power-control request.
The selected MT6223 manual still omits `330/334/338`; the CLR4 bit layout,
readback, reset, physical timing, and relationship to CON2 remain **UNKNOWN**.
The store is not treated as proof of a canonical alias or an additional
peripheral result.

The implementation accepts only the ordered halfword prefix
`318=0000@080EBE94` → `328=023D@080EBE9A` → `338=023D@080EBEA0`, with
unchanged canonical CON2 after the CLR2 store. An intervening owned
power-control write invalidates the pending request. The prefix is consumed
once. The final operation records its bus payload and accepted-request count;
it supplies no readback, inferred CON4 fields, clock propagation, IRQ, ready
flag, or DSP/RF result. Other `338` callers, values, widths, and reads remain
diagnostic.

Validation: 169 focused checks pass with the external unlocked package
configured, including execution of the actual `080EBE88` helper for all four
table modes. They verify the exact stores, absence of device reads, canonical
CON2 updates, mode-3-only CLR4 request, strict prefix ordering, repeat rejection,
and preservation of the previous separate CON4 request record. No firmware
bytes are embedded in the tests.
