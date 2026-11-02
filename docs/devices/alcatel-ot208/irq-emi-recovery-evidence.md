# IRQ-side discarded EMI recovery fence

**CONFIRMED fresh runtime:** the cold unlocked source run reaches copied
`40000F7E` after69,920,903 CPU admissions and70,008,231 device ticks. It has
slept for87,328 device ticks, woken from the actual TDMA CIRQ line1 request at
70,008,192, restored native CPSR and entered the firmware's ordinary IRQ path.
The new access is H16 `24000000`. It has no supplied physical value.

The earlier hot continuation reached the same PC/device tick with69,920,908
admissions and87,323 sleep ticks; five trap/retry admissions account for the
difference. These are pre-instruction admission counts, not retired CPU cycles.
The newer cold stop independently verifies the first IDLE fence, clock/EMI
readbacks and one native sleep/wake interval up to this new boundary. It still
shows only the logo and no native host-key transition.

## Native dataflow and provenance

**CONFIRMED raw:** ARM IRQ code at `40000DA8` calls Thumb recovery
`40000F48`. With native DCM state2, the recovery code verifies MCUCLK_CON=0,
stores state3 to `40006130`, and performs another EMI drain before restoring
fast-clock configuration:

| PC | Native effect |
| --- | --- |
| `40000F76/78` | Author state3 at `40006130`. |
| `40000F7A/7C` | Construct known address `24000000` in R0. |
| `40000F7E` | Read its unknown H16 into R0. No flags change. |
| `40000F80` | MOVS R0,#3, discarding the scalar and replacing N/Z. |
| `40000F82` | Guard boundary before BLX `40004758`, the existing clock veneer. |
| `40000F86/88` | After the clock helper, native code writes state0 and its DCM flag1. |

No unknown value reaches a memory store, address, branch, other register or
surviving flags. Prior instructions establish NZCV0, and MOVS3 preserves that
known flag state. All possible H16 inputs follow the same one-instruction
discard path; no branch or variable instruction-count approximation is needed.

The externally supplied unlocked image has composed SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Required copied/live source ranges are:

| SRAM range | External ROM source | Sizehex | SHA256 |
| --- | --- | --- | --- |
| `40000F48` | `0827D4D8` | `50` | `b00b46f0beed779046726f016039b16bb6bdcfc36874abcf618e33218d81dd95` |
| `40000D78` | `0827D308` | `50` | `5cb501cf00e88d5b0dbc0b4d6cc8e4611ade2d583a33c651d223cc72bbbecd15` |
| `40004758` | `08280CE8` | `C` | `06ce1896f1050fb0c2b6b763540948bb9e4b3c357d0e5cc13bd7ed103f8d8f8a` |

Actual IRQ SP is `400053E4`; saved fields at SP+`1C`/`20`/`24` are
`40000DAC`, `40000E44`, `080D6B31`. At the read, R0=`24000000`, R1=`13`,
R2=0, R3=`40000E40`, R4=R7=`4000612C`, R5=1, R6=0, R12=`080D6B31`,
LR=`40000DAC`, CPSR=`B2` (masked Thumb IRQ with NZCV0). DMA's known owner has
one real prior global-status read and no accepted start; NOR is ARRAY with
all accepted operations committed and no pending mapped-word restoration.

Supporting original C `sub_27D5EC`, lines599078–599092, describes the state2
clock recovery and call. Family `l1/l1c/idle_task.c` calls this
`DCM_Recovery`; its code explicitly performs the nonexistent-address
cache-bypass EMI access before returning to the selected fast clock. This is
the same bus-drain rationale as the separate first
[IDLE EMI fence](idle-emi-fence-evidence.md), not a memory alias or a known
physical halfword at`24000000`.

## Guarded compatibility behavior

**EMULATOR POLICY:** the separate, disabled-by-default
`OpaqueIdleEMIRecoveryRead` admits representative0 only at this exact H16/PC.
All other sites delegate to the original fence/page owner. It requires the
verified external identity, unchanged copied helper/ARM caller/clock veneer,
actual context registers, bounded IRQ frame and saved returns, and the already
authored DCM state3. It reuses the first fence's synchronous coherent-memory,
quiescent NOR and no-DMA-start metadata checks. It does not invent a new DMA
status read in the IRQ path.

The global instruction gate permits only `40000F80` then `40000F82`, validating
R0=0 then3, unchanged remaining registers/frame/state, and actual masked IRQ
mode/known flags. Any intervening write, interrupt, code/context change or
changed bus proof is diagnostic. No persistent RAM taint is required: the
unknown scalar is never saved. Repeated exact recoveries require each previous
discard to complete and repeat all guards.

This completes a fence only under the current immediate/coherent host memory
and NOR contracts. Physical read data, cache aliasing and bus latency remain
UNKNOWN; no physical drain acknowledgement, DMA completion, algorithm output,
extra clock result or writable reserved-page storage is supplied. Root machine
wiring is separate from the component checks. A controlled continuation from
that fresh-run stop subsequently accepts one complete guarded recovery,
executes the native clock restore and SLEEP_CON clear0, then reaches the next
ordinary IDLE iteration. Its next strict stop is the first fence at
`40000ED0` with a changed native loop R3; that separate guard's prologue-only
R3 assumption is being corrected. This is one actual recovery acceptance,
not Home, a new GUI frame or a key transition.

## Validation

`tests/test_ot208_opaque_idle_emi_recovery.py`:51 checks passed with the external
input. The differential executes all65,536 possible halfwords through the
unchanged native LDRH/MOVS3 and verifies one identical architectural result
(R0=3, CPSR`B2`) with no guest store. Another native test executes the real code
through the actual guard. Unit checks cover exact repetition without a fresh
DMA read, wrong-site delegation, code/frame/context and bus-provenance changes,
incorrect modes/flags, missed clobbers and forbidden Board/global writes.
The decompiler C is never compiled; firmware/reference bytes remain external.
