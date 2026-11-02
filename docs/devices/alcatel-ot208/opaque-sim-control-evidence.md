# Masked first SIM control read

**CONFIRMED actual arrival:** controlled unlocked continuation64491 reaches
H16 read `80140000` at `0817EE8A`, after84,397,419 CPU admissions. Native
SIM registers are R0=0, R1=`80140020`, R2=2, R3=`FFFFFFF8`, R4=`67CAC`,
R5=`67CBC`, R6=`80140000`, R7=4, SP=`246BC`, LR=`0817F1E7`,
CPSR=`60000033`. The owner has accepted the separate timeout request and
FIFO flush but no controller write. Card presence and active-engine results
remain unknown. Capture folder: `runs/cold-unlocked-runtime-audio-20261102`.

Addresses/offsets are hexadecimal; counts are decimal.

## Known reset fields and unknown read lanes

The selected manufacturer manual's section3.9.1,
[printed page95](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=95),
defines SIM_CONT bit0 SIMON and bit1 CSTOP as R/W, reset0. Bit2 WRST is
write-only. Its reset entry0 does not establish a readback value. Reserved
bits15..3 also lack established read data. Thus the bounded knowledge is
mask0003/value0; unknown read lanes areFFFC. The generic complete control
word remains diagnostic.

Visual review of `research/sim-control-page95.png` corroborates these access
types and field positions. The PDF SHA256 is
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`.
The manufacturer describes SIMON writes as activation/deactivation requests,
not completion status. This guard performs no such write.

## Exact shift and flag proof

| PC | Actual native operation |
| --- | --- |
| `0817EE8A` | LDRH R0,[R6], with R6=`80140000` |
| `0817EE8C` | LSLS R0,R0,31 |
| `0817EE8E` | Gate before BPL to `0817EF12` |

For every legal input whose low2 bits are0, the shift discards unknown bits2..15
and produces R0=0, N=0, Z=1, C=0. V and the rest of CPSR are unchanged.
The actual input CPSR60000033 therefore becomes40000033. At the gate, both
the opaque scalar and every flag it could have affected have converged.
The subsequent BPL follows its ordinary native path past the deactivation body.
This is a branch on the documented reset control bit, not proof that a
deactivation sequence ran or completed, or that a card is absent.

**Important dependency:** knowing only SIMON0 would be insufficient. LSLS31
places original bit1 CSTOP into carry. An unknown CSTOP could therefore escape
through CPSR even though BPL itself reads N. Both R/W reset bits are required.

Supporting original C `sub_22B8D4`, lines592130–592158, records the shift and
SIMON predicate. Its first12 raw bytes uniquely match unlocked `0817EE84`
at original image offset22B8D4. The decompiler expresses more than one read;
the actual path executes one H16 load. Reference C is not compiled.

## Default-off bounded component

`OpaqueSIMControlRead` supports the first observed read only and defaults off.
It requires the exact external image, live helper/caller/literal bytes, native
SIM TASK entry `0816C711`, stack `24060+800`, and the actual saved returns
at SP+24/+64/+94: `0817F1E7/080F6EE1/080F6B1D`. The entire98-byte frame
must remain unchanged. Exact native context and current PC are guarded.

Authoritative owner evidence must retain control_knowledge mask3/value0 and
accepted_writes0. It must also show IRQEN0, the sole pending unimplemented
timeout request, CONF80, the native BRR/WTIME parameters and the first actual
FIFO flush at `0817F1D2`. The timeout's accepted-command count1 is separate
from zero controller writes. A timeout request is not treated as activation,
controller state change or completion. All these records must stay unchanged
through the two-instruction, store-free window.

Representative0 is supplied only at this exact read. The instruction observer
validates the scalar before LSLS, then verifies known R0/N/Z/C with preserved
V and unrelated registers before releasing atEE8E. Both Board preflight and
the independent global write observer reject any intervening write. Wrong
width/type/site/context, changed owner/frame/code/flags, or a repeated read is
diagnostic. No unknown value enters RAM and no peripheral state changes.

The final physical-control knowledge remains mask3/unknownFFFC. Full generic
CONT reads and all CONT writes remain unsupported. The component supplies no
activation/deactivation, clock result, timeout completion, status, IRQ, card
presence or ATR. It shares bounded ordinary-memory/image validation helpers
with the separate status-discard guard, and does not invoke that guard's
status-read behavior.

API:

```python
guard = OpaqueSIMControlRead(external_firmware_data,
    memory_read=diagnostic_memory_read, sim_snapshot=board.sim_startup.snapshot,
    registers=cpu.reg, enabled=False)
```

The common read/instruction/write-observation interface remains unchanged.

## Validation and actual acceptance

All66 configured cases in `tests/test_ot208_opaque_sim_control.py` pass.
The external native differential covers all16,384 assignments to unknown
bits2..15 with low2 bits0. Full register/CPSR/PC output is identical and there
are no guest writes. Additional cases cover all16 initial NZCV classes at
four unknown-lane patterns, showing V preservation. Explicit counterexamples
show that SIMON1 changes the branch result and CSTOP1 changes carry.

A native-tail test uses the actual SIM owner, verifies the real LDRH/LSLS and
unchanged owner snapshot, and confirms future generic CONT/status reads still
trap. Other checks cover source/caller/TASK/register/type/frame/state/flag
guards and store preflight. A read-only preflight against the actual captured
ROM/RAM/SRAM/registers/SIM metadata also passes without changing the capture.
Compile and trailing-whitespace checks pass.

**CONFIRMED subsequent controlled continuation:** the actual read completes
through LSLS31 and the EE8E gate, preserving known mask3/unknownFFFC. Native
BPL skips the deactivation body. The next essential access is SIM_RETRY H16
read `80140020` at `0817EE14`, after84,397,575 CPU admissions. This acceptance
does not include that new register, a Home frame or a host-key transition;
the run still reports126,650 native flash halfwords and the startup logo.

Live identity windows:

| Span | SHA256 |
| --- | --- |
| `0817EE84+B4` | `da662085a21d0af0576e68587ff213844901d827b7fb40c35845bf68cb9606cc` |
| `0817F1C8+38` | `e69452e633c64a2efc8c7f19c2011fa2d801e334a0727eccdff3243093bbfac3` |
| `0817F398+8` | `a22aba678c9e630b056f9d4c50ade9ec77d9e88e8b9c03d9d62f79f7aadc1e46` |
| `080F6DE8+18C` | `daacebd2aec4095e369a1759a6897c17dffce9b0a4e76852fb62a58285bb66b1` |
| `080F6AF8+30` | `2ee671070a968c704833db049a7ce57e219a193c207d3eea6807f2d2aca6c741` |

The composed image SHA256 is
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Firmware, reference C, primary renderings and runtime captures remain external.
No SIM owner/machine behavior is edited by this component, and no staging or
commits occur under the user's visible-milestone hold.
