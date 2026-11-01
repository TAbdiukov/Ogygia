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

Validation:115 focused checks pass, covering reset-field positions, canonical
alias behavior, the bootstrap/L1 sequence, shared state, exact widths and
diagnostic reserved/unknown accesses. Integration and resumed-image findings
are recorded separately by the machine's runtime evidence.
