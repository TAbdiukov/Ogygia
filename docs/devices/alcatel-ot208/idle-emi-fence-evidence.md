# IDLE nonexistent-address EMI fence

**CONFIRMED runtime:** after the documented idle DMA status and native
MCUCLK readback0303, the unlocked run stops on H16 `24000000` at copied
native PC `40000ED0`,69,920,790 instruction admissions. The external capture
is `runs/cold-unlocked-virtual-battery-20261102`. R0 is24000000,
R1=0303, R2=80000300, R3=34, R4=23, R6=1, R7=4000612C,
SP=40007B9C, LR=40000E93 and CPSR=F3. No general mapping or physical data
value follows from this access.

## Bus purpose, not a memory alias

**CONFIRMED primary scope:** the selected MT6223 Rev2.10 manual,
[section3.2/Table4, printed page37](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=37),
labels20000000–27FFFFFF reserved. It does not identify24000000 as RAM,
flash or a usable alias. Section3.6 describes external memory transactions and
the EMI cache/prefetch control, including cacheable-bank enable fields, but
does not define the returned content or address-specific latency of this read.

**STRONG INFERENCE about this native access:** the matching public family
[`l1/l1c/idle_task.c:329–370`](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1/l1c/idle_task.c#L329)
has an explicit MT6223 branch with the same DMA mask, power-down conditions
and MCUCLK0303. It then reads volatile H16 at24000000 before setting
`dcm_state=1` and changing the clock. Its comments explain that the deliberately
nonexistent address ensures earlier EMI access has finished; setting A26 avoids
obtaining a cached datum. The recovery path repeats this rationale at
lines525–533. This is evidence for a direct EMI drain/fence operation, not for
any specific byte content or RAM/flash alias.

The primary reserved region and the family use of a nonexistent address are
consistent with the bus-purpose interpretation. The actual selected silicon's
decode path, physical read value, cache state and bus stall duration remain
**UNKNOWN**. The generic primary memory map cannot establish those details.
Other dummy-read sites, including clock recovery at another native PC, remain
outside the implemented guard.

Original-image C `sub_27D518`, lines599039–599070, corroborates the native
DMA/power/clock checks and state transition, but omits the discarded load.
The real binary and actual access are stronger evidence than that omission.
The reference C is not compiled or used as a CPU implementation.

## Native value discard and ordinary state write

**CONFIRMED raw:** copied IDLE `40000E74+E0` matches external ROM
`0827D404+E0`, including its required literal pool. The relevant tail is:

| Native PC | Operation |
| --- | --- |
| `40000ECC/40000ECE` | Build R0=24000000; known flag result |
| `40000ED0` | Load the unknown bus halfword into R0 |
| `40000ED2` | Store the unrelated known R6=1 to `[R7+4]=40006130` |
| `40000ED4` | MOVS R0,0 discards the bus data and sets N=0/Z=1 |
| `40000ED6` | Final gate before the unchanged dynamic-clock call |

The unknown word is never stored or tested. The intervening full word store
uses R6, not the loaded R0. At ED6 all general registers and CPSR converge:
R0=0 and NZCV=40000000, preserving the other status/control bits. There is
no unknown RAM lane to release. The ARM veneer `40004758+0C`, copied from
`08280CE8+0C`, targets `080D6B31`; this is the subsequent native clock-switch
path, not an instruction skipped by the fence guard.

An exhaustive external-image regression executes every possible65,536 H16
read value through the actual ED0/ED2/ED4 instructions. All architectural
outputs are identical and the only guest store is W32 `40006130=1`.
Each case executes exactly three native instructions before ED6. This proves
architectural discard, not physical EMI latency or cycle-accurate timing.

## Disabled-by-default synchronous model boundary

`OpaqueIdleEMIFenceRead(..., enabled=False)` supplies no input by default.
When explicitly selected, it admits only H16 at24000000 and PC40000ED0.
The parent may map one device page for routing; this is never general RAM.
All other reads on that page, every page write and functional byte inspection
remain diagnostic. The guard's own reads use only bounded ordinary ROM/RAM.

Before admission it verifies the full live copied IDLE body/literals and clock
veneer against the exact external image, current source registers, masked
native context, bounded frame and saved return `SP+24=08101AE3`.
The ordinary DCM-disable word at40006138 must still be0. It then requires
read-only metadata from the actual current emulator owners:

- Ordinary memory is explicitly coherent and synchronously committed.
- `DMAIdleStatus` reports exact W32 status0 at80030000, no accepted DMA starts
  and a real native global-status read. Each repeat requires a newer read count.
- `NorFlash` is in ARRAY mode under its existing bounded immediate policy.
  Accepted program/erase counts equal committed counts.
- `FlashBus` has no pending mapped command/identity-view restoration.

**EMULATOR POLICY:** under those existing models there is no deferred memory
operation for the fence to complete. The fence can therefore be acknowledged
as a synchronous ordering operation without inventing a physical device
acknowledgement, waiting time, clock frequency or completion interrupt.
Any future asynchronous DMA/cache/NOR model must supply new evidence and an
updated fence contract; this guard cannot silently finish such work.

The returned0 is an opaque representative for the proved register-discard
window, not an observed zero bus value. The pending gate allows only
`ED2 -> ED4 -> ED6`. The global guest-write hook must observe exactly one
W32 state1 store at ED2; the guard validates it and never writes RAM itself.
At ED4 it checks the CPU's committed word, and at ED6 verifies full register/
flag convergence and unchanged bus proof. Unexpected instructions, interrupts,
stores, code changes, source changes or missing store hooks stop diagnostically.
Repeats start only after the previous discard and a fresh native DMA-status
read; prior proof counters and the first SP are preserved.

```python
guard = OpaqueIdleEMIFenceRead(
    external_firmware_data,
    memory_read=diagnostic_memory_read,
    registers=lambda n: cpu.reg(n),
    bus_snapshot=lambda: {
        'coherent_memory': True,  # The existing explicit memory-model policy.
        'dma': dma_idle.snapshot(),
        'flash': flash.snapshot(),
        'pending_flash_restores': len(flash_bus.pending),
    },
    enabled=False,
)
```

The common control API is `read_override`, `write_override`,
`observe_instruction`, `observe_guest_write`, `sequence_pending`, and
`snapshot`. The global observer is required even though the one permitted
store is ordinary SRAM and has no Board write callback. Mapping and machine
activation belong to the parent integration, separately from this component.

## Identity and validation

External composed unlocked image SHA256:
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
IDLE span `0827D404+E0` SHA256:
`de167b79811c503c4f2f57b1c64123e7224c65eb228415ab0cdb74f4dfb4a7b5`.
Veneer `08280CE8+0C` SHA256:
`06ce1896f1050fb0c2b6b763540948bb9e4b3c357d0e5cc13bd7ed103f8d8f8a`.

All65 checks in `tests/test_ot208_opaque_idle_emi_fence.py` pass with the
external image, including the exhaustive native proof and a real native guard
execution using the actual DMA/NOR metadata owners. Other checks cover default
off, page/width strictness, copied code/literals/veneer, source/frame changes,
bus quiescence, rejected active/pending work, exact store ordering, actual RAM
commit, register/flag divergence, and fresh-context repeats. The tests supply
no physical bus data, DMA result or clock response. No full-machine acceptance
or GUI/input milestone is inferred from these component checks. No files are
committed during the user's visible-milestone hold.

**CONFIRMED controlled continuation:** parent wiring passes the actual ED0
read through ED6 with the known native state1 store and unchanged unknown-data
boundary. It next reaches real SLEEP_CON value3 at `40000F10`,69,920,868
admissions. Seventeen independent parent integration cases also pass, including
actual DMA-status load, native store/flag convergence, blocked functional page
reads, changed sources and pending-NOR rejection. This is a hot continuation
checkpoint; fresh reset-to-sleep acceptance is separate. The later recovery
read at `40000F7E` is not admitted by this ED0 guard.

**DISPROVED constant-register assumption:** after the separate IRQ recovery
guard completes, the next actual ED0 arrival has R3=3 at69,921,256 admissions,
not the first-entry34. Raw E7A initializes R3 only in the task prologue; the
loop returns to E8E, and the elapsed-qbit calculation at EEE/EF0 updates R3.
R3 is unrelated to the opaque load and remains unchanged through its tail.
The guard captures any actual unsigned32-bit R3 and verifies its preservation
at every subsequent step; it does not supply or alter that value. Fresh native
DMA observation and all source/frame/bus checks remain required. Regression
coverage includes native repeated arrival with R3=3 and rejection if the
captured R3 changes during the unknown-value tail. The related focused group
passes84 checks, with its existing exhaustive case excluded from that rerun.
