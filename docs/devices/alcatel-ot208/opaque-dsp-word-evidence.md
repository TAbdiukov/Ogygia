# Bounded nonessential DSP boot word

The physical producer, reset value and meaning of `60100000` remain **UNKNOWN**.
This component is disabled by default and adds no DSP algorithm or execution.
It has not yet been accepted by a clean native boot at the real read boundary.

**CONFIRMED raw dataflow:** unlocked `081976A6` performs one `LDRH` from
`60100000`. `081976A8` stores that halfword through live R4 into low RAM
`BB428..BB42A`. The function then returns via `ADD SP,14` and a register pop.
For the current L1 caller, the saved LR at current `SP+24` is `0819800F`.
Caller `0819800E` sets R1 to1 and `08198010` sets R0 to1 before the next call.
None of these instructions tests the returned value. Original C lines436101–
436102 express the source twice, but raw code has only one architectural read.

The read/store/return span `081976A4..081976AE` has SHA256
`935843d414bfc48e1d7910f4c0c1605a46fb340f6c9a56507329ca24de60221c`.
The call/clobber span `0819800A..08198012` has SHA256
`bec9eb1abc8a1dfcb6c8e79a378ce083123e3aff93612bae56523473336b6232`.
An optional external-image regression executes all65,536 possible halfwords
through these unchanged instructions. Every final architectural register and
CPSR is identical; the guest RAM slot preserves the chosen input. Firmware
instructions and reference C are never embedded in or compiled into the model.

**STRONG INFERENCE, not a transitive proof:** all35 exact `BB428` literal
words in the unlocked ROM are claimed by61 Thumb literal loads. Conservative
base-relative tracking found213 accesses and no load of the first two bytes.
Two apparent indexed accesses resolve to offset`4A`. The apparent pointer
escape into original `E9A40` is unused: raw code overwrites incoming R1 before
any use. Indirect calls and future paths still prevent claiming that the RAM
slot can never be consumed. The runtime guard therefore does not rely on that
inference.

**EMULATOR POLICY:** `OpaqueDSPBootWord` may supply opaque representative0
once, only for the verified unlocked image at this exact native read. It
requires unchanged live native code/literals, the exact R4/stack caller,
completed validated boot-peer exchange and all129 post-ready table records.
It marks both destination bytes unknown before returning the representative.
The next instruction sequence must be `081976A8,081976AA,081976AC,0819800E,
08198010,08198012`; any IRQ, branch or other divergence stops. The initial
store must be exactly H16 zero at `BB428` from `081976A8`, once. At the final
PC, R0 and R1 must both equal1. This verifies that the opaque register has been
discarded; it does not establish any physical DSP value.

The unknown-byte mask persists after that sequence. Any overlapping guest RAM
read, instruction fetch or functional host-model read stops before consuming
either byte. Known later stores clear only the byte lanes they overwrite.
Diagnostic inspection is explicitly separate and may inspect the representative.
There are currently no low-RAM aliases; future aliases must share this guard.

Integration must call `observe_instruction` through the final post-clobber PC,
`observe_guest_write` for the initial store and later overwrites, and all three
consumption checks on their respective paths. Memory-hook ranges must include
accesses beginning before the slot; the explicit overlap checks support large
LDM/bulk accesses, not only reads starting at `BB428`. Functional models must
use the guarded read API; only a named diagnostic bypass may skip it.

The component exposes `sequence_pending`, stable half-open `unknown_range`,
`unknown_byte_mask` and metadata-only `snapshot()`. All other reads from this
source, callers, widths, destination registers, peer states and unknown DSP
algorithm outputs remain diagnostic through the board's strict fallback.

Validation:51 component checks and26 boot-peer checks passed with the external
unlocked image, including the65,536-value raw tail proof. A subsequent rerun
of all50 pure component cases passed after making disabled/unissued guards
transparent and zero-length functional reads harmless. Integration and actual
native arrival remain separate validation requirements.
