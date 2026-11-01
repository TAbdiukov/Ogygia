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
`334/338` accesses remain unowned pending native evidence.

Extension validation: 138 checks pass with the external unlocked package
configured. The native-tail regression executes the exact two unchanged
halfword stores and returns normally; no register read or peripheral response
is supplied for CON4. Unit checks also cover missing/wrong PCs, mismatched
payloads, consumed/interrupted pairs and strict reads/widths/values.
