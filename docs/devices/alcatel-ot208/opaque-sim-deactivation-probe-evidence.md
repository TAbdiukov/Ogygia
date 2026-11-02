# Post-failure masked SIM control probe

This is a **default-off standalone component**, selected only under the
explicit approved SIM profile. Its controlled native acceptance is separate
from the latest clean-reset run, which stops immediately before this probe.
It covers only the native SIMON predicate at0817EE8A after the approved single
virtual no-ATR input. It supplies no full control-word readback, deactivation
command, SIMOFF status, card reply, timer or IRQ. A fresh diagnostic run arrives
at the read; controlled continuation then completes its mask and stops at the
next essential CONT RMW read0817EE90. The older fresh run stopped earlier at
0817F272; see
[SIM test acceptance](virtual-sim-no-atr-candidate.md#fresh-enabled-native-acceptance).

## Written control fields and remaining unknowns

**CONFIRMED primary definitions:** the selected MT6223 register table identifies
SIMON bit0 and CSTOP bit1 as R/W, reset0; WRST bit2 is write-only. SIMON selects
activation/deactivation requests, while CSTOP configures clock stopping. The
activation sequence is performed by hardware after a software request; the
separate STS.SIMOFF bit6 reports completed deactivation.
[Manufacturer sections3.9.1/3.9.3, printed pages95–96/101](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=95)
do not document automatic clearing of SIMON/CSTOP in the bounded SIM section.
That bounded negative finding is not an exhaustive proof about physical silicon.

**STRONG INFERENCE:** the documented R/W control fields retain their actual
native cold1 write, mask3/value1, until another accepted controller write or
reset. This is register-latch semantics, not measured card presence, SIMVCC,
clock output or successful activation. Related-family `simd.c:535–539` reads
SIMON before clearing it; `sim_sw.h:438` writes1 for activation and its reject
macro clears SIMON. These corroborate software's latch expectation without
identifying physical card behavior for this handset.

The sole observed cold1 store and consumed virtual20 input are established by
the approved policy's separate guards. The ordinary SIM owner's CONT knowledge
remains unknown after that external controller write. This probe does not
promote the owner's full word or status knowledge. WRST/reserved bits2..15
remain unknown, maskFFFC.

The raw sequence is:

| PC | Native operation | Result relevant to the guard |
| --- | --- | --- |
| `0817EE8A` | H16 CONT load through R6 | only written low2 bits are inferred |
| `0817EE8C` | LSLS R0,R0,31 | unknown bits2..15 disappear; R0 becomes80000000 |
| `0817EE8E` | pre-branch gate | N1/Z0/C0, V preserved; all other registers unchanged |

The next native BPL therefore falls through. Both inferred low bits are needed:
SIMON changes N/branch direction, and CSTOP changes carry. All16,384 assignments
to unknown bits converge when low2 bits equal1. No unknown value is stored to
RAM by this two-instruction window.

## Distinct native caller and proof boundaries

An isolated execution starts at the real worker's post-logger result branch
0817F29C using the immutable fresh-run RAM/register capture. Native resultFD
selects F31C→F336 and calls helper0817EE84 atF33E. The helper's own prologue
establishes SP246BC, LR0817F343 and saved returns at SP+24/+64/+94:
0817F343/080F6EE1/080F6B1D. The initial pre-activation probe instead had
LR0817F1E7; its earlier one-use proof must not be reset or reused.

The isolated derivation stops before the CONT read and performs no device
access. It does not execute or replace the intervening diagnostic logger,
establish completed diagnostic history, mutate the live guest, or prove actual
arrival at this new probe. Its external report is
`research/sim-deactivation-probe-context.json`, SHA256
`76f3aa8f0e92e2c56171a3553849ee0e392d8a1a238c21a4125782d84c81b7f4`.

`OpaqueSIMDeactivationProbe` requires the exact external image, live helper/
worker/caller/literal bytes, actual SIM TASK entry/stack, complete98-byte caller
frame, resultFD/status20 in native RAM, the cold-branch flags, and exact current
register context. It also requires the separate approved input snapshot to show
both actual cold-store observations, one fresh consumed20 input and withdrawn
virtual IRQ. A second accepted controller write, RX producer, altered strobe
history or unrelated frame fails diagnostically.

The separate diagnostic guard must already report its completed worker window
at SP+28, two opaque reads, one known CONF read and32 validated stack writes.
The SIM owner itself remains unchanged: CONT mask0, FIFO occupancy unknown,
configuration reads2, and physical status unknown. This probe uses a named
diagnostic ordinary-memory reader only to compare opaque caller-frame bytes.
All prior unknown stack bytes remain under their existing functional,
CPU-read and instruction-fetch guards; comparison neither learns nor releases
them.

API:

```python
guard = OpaqueSIMDeactivationProbe(external_image,
    memory_read=diagnostic_memory_read,
    registers=cpu.reg,
    sim_snapshot=board.sim_startup.snapshot,
    failure_snapshot=virtual_sim_no_atr.snapshot,
    diagnostic_snapshot=opaque_sim_diagnostics.snapshot,
    enabled=False)
```

At the exact read it returns opaque representative1, followed by strict
instruction-by-instruction validation through EE8E. All proof snapshots and
caller bytes must remain identical. Any intervening Board/global write or
unexpected device read traps before another owner can mutate state. Default-off
construction consults no runtime callbacks; unrelated/full later accesses
delegate to their existing diagnostic owner. Machine wiring now selects this
guard under the approved explicit SIM profile; strict/default profiles retain
their earlier diagnostic behavior.

The later EE90/EEB4 full-word RMWs preserve unknown WRST/reserved lanes and can
produce distinct commands. They are not justified by this masking proof or by
the earlier approved EE62 read convention. SIMOFF completion likewise remains
a separate unsupported contract.

## Validation

**CONFIRMED fresh native arrival, not yet probe completion:**
`runs/cold-unlocked-sim-diagnostics-20261102/masked-probe-checkpoint`
stops at0817EE8A after86,266,229 CPU admissions/device97,791,311. Actual
SP246BC/LR0817F343, R0/R1/R3=0, R2=1 and CPSR60000033 match the derived
caller. The separate diagnostic owner reports32 observed stack writes,
completed=True and12 remaining unknown stack bytes, none released. A read-only
offline preflight against that exact ROM/RAM/SRAM/metadata passes the new
guard and returns hypothetical representative1 only to the private test object.
It supplies nothing to the live CPU and does not execute the probe or branch.
The immutable diagnostic SHA256 is
`43a8291382fb7fb36333b3a68b221121bc3a9434433cc17122870367ac1e70f2`.

**CONFIRMED subsequent controlled acceptance:** attaching the new pure guard
and refreshing host Board metadata at that paused read admits no guest-state
patch. Four actual CPU admissions complete the LDRH/LSLS, validate the EE8E
gate and take native BPL fallthrough. R0 becomes80000000, CPSR80000033 and
SP remains246BC. The probe reports completed=True, one read/discard, inferred
RW mask3/value1 and unknownFFFC. All12 prior diagnostic unknown bytes remain
tainted; none are released. SIM owner state and physical full-control/status
known masks remain unchanged at0.

The new strict stop is essential CONT read0817EE90 at86,266,233 CPU
admissions/device97,791,315. The immutable
`runs/cold-unlocked-sim-diagnostics-20261102/essential-deactivation-checkpoint`
diagnostic SHA256 is
`3112e195c6c5706437dcce2c9bf4501c915d06c44cee2ceea3a7d6725e766502`.
This is controlled continuation of the source-cold EE8A checkpoint, not a
fresh source-cold completion of this probe. No full RMW read convention,
deactivation output or SIMOFF result has been approved or supplied. The screen
remains one startup logo with zero native UI key callbacks.

`tests/test_ot208_sim_deactivation_probe.py` has82 configured passing cases.
Its external-code differential executes all16,384 unknown-lane assignments,
with separate checks for all16 initial NZCV classes, low-bit counterexamples
and no guest writes. An independent native-branch fixture executes unchanged
F29C→F33E→EE8A and the actual LDRH/LSLS through the gate, validating the derived
frame rather than compiling the reference C.

A real SIM owner regression proves that the model's unknown control/status/
FIFO state remains unchanged and generic CONT/status/full-RMW accesses still
trap. Other cases exercise wrong code, caller/TASK/registers, stale/extra
requests, proof types, opaque stack taint, flags and write preflight. No firmware
or capture bytes are embedded or committed; no Home/key claim or commit is made.

| Guarded live span | SHA256 |
| --- | --- |
| `0817EE84+C0` | `ecdb6caf9b282a3b5c7fbe93adbbc23db0d49e627c091d7808e5dacf0659907c` |
| `0817F1C8+1F4` | `521bb954c042632111b0ca96ce4a76c5b1016a9fc621f68a24d3af02d869febe` |
| `080F6DE8+18C` | `daacebd2aec4095e369a1759a6897c17dffce9b0a4e76852fb62a58285bb66b1` |
| `080F6AF8+30` | `2ee671070a968c704833db049a7ce57e219a193c207d3eea6807f2d2aca6c741` |
