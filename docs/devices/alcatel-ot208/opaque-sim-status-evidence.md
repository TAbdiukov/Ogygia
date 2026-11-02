# First discarded SIM status read

**CONFIRMED actual arrival:** controlled unlocked continuation64491, captured
at `runs/cold-unlocked-runtime-audio-20261102`, reaches H16 read `80140014`
at `0822C0A4`, after84,397,294 CPU admissions. R0=`09D4`, R1=`80140004`,
R2=80, R3=`80140000`, R4=FFFF, R5=`80140000`, R6=4, R7=`67CFC`,
SP=`2471C`, LR=`080F6EC9`, CPSR=`A0000033`. No active SIM command has been
accepted. This is a captured status-read boundary, not evidence of a card
reply or a status-reset value.

Addresses and offsets are hexadecimal; counts are decimal.

## Primary status table and clear semantics

Visual review of the selected manufacturer manual's section3.9.1, printed
[page98](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=98),
shows dashes for every named SIM_STS reset field. They are **not zeros**.
Extracted text renders these symbols poorly, so it cannot establish a zero
reset. Bits10..2 are R/C; FIFO tide bits1/0 are read-only. The status fields
include timeout, ATR start timeout, deactivation completion and protocol/FIFO
conditions. A whole-word zero would therefore be a hardware-response claim
that the supplied evidence does not establish.

**REJECTED hypothesis:** IRQEN0 or pre-activation state proves SIM_STS0.
Disabling an interrupt masks its request rather than defining its status.
The FIFO tide fields also cannot be inferred solely from the interrupt mask.
Physical status, card presence and R/C effects remain **UNKNOWN**.

The reviewed rendering is external `research/sim-status-page98.png`.
The manufacturer PDF SHA256 is
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`.

## Exact scalar discard and authoritative clobber

The raw native helper `0822C07C` first clears TOUT enable80 from the known
CONF0 word, writes WTIME09D4, then executes:

| PC | Operation |
| --- | --- |
| `0822C0A4` | LDRH R3,[R3,+14], with R3=`80140000` |
| `0822C0A6` | Unconditional LDRH R3,[R1], with R1=`80140004` |
| `0822C0A8` | Gate before the following ORRS R2,R3 |

The status value is not used as an address, condition, branch, store or flag
input. The next instruction replaces R3 with the separately established CONF0
word. Both loads preserve CPSR. Original supporting C `sub_22C060`,
lines592731–592753, omits this status read; the raw instructions determine
the actual access and dependency.

The guard does not accept equality of a cached representative as evidence of
the clobber. At the gate, the authoritative SIM owner's CONF-read counter must
have increased by exactly1 from the actual native load, with the entire rest
of its snapshot unchanged. The guard never calls the owner's read method or
performs a host MMIO read to create this evidence.

## Bounded default-off model

`OpaqueSIMStatusRead` is disabled by default and supports this first read only.
It requires the exact composed image, live helper/caller/literal bytes, native
SIM TASK identity, stack bounds, saved callers and captured register context.
The native TASK has magicTASK, nameSIM, entry `0816C711`, stack base `24060`
and size800. The current frame's saved returns at+4/+34 are
`080F6EC9/080F6B1D`. The complete38-byte frame must remain unchanged during
the store-free tail.

The authoritative SIM owner must report IRQEN0 after its real zero write at
`080F6EB4`, actual BRR05D1 at `0817F6C0`, CONF0 at `0822C08C`, WTIME09D4
at `0822C09A`, accepted_active_commands0, and status/protocol support still
UNKNOWN/unsupported. Changing that owner to admit active commands or model
status invalidates the guard's quiet-context contract. These conditions are
current state and provenance, not merely a historical IRQ-disable write.

Representative0 is supplied only inside the exact discard window. Its
read-clear strobe is recorded in guard metadata, with physical_status_known_mask0.
There are no pending/event latches in the supported SIM owner to fabricate or
clear; no interrupt is produced. This does **not** prove that a physical R/C
read has no effect. Physical R/C behavior remains unknown, and future generic
status reads remain diagnostic. The scalar proof does not authorize silently
discarding such effects in a later active SIM engine.

At `0822C0A6`, the guard requires the representative R3=0 and unchanged native
registers/flags. At `0822C0A8`, it verifies the genuine known CONF reload,
R3=0, unchanged flags/registers and authoritative counter transition. Any
Board write is rejected before another device owner can mutate; an independent
global write observer also rejects a write in this store-free window. A wrong
site/width/frame, stale/missing reload, state change or repeated read remains
diagnostic. No opaque value enters RAM.

API:

```python
guard = OpaqueSIMStatusRead(external_firmware_data,
    memory_read=diagnostic_memory_read, sim_snapshot=board.sim_startup.snapshot,
    registers=cpu.reg, enabled=False)
```

It uses the common `read_override`, `observe_instruction`, `write_override`,
`observe_guest_write`, `sequence_pending` and `snapshot` interface. It creates
no generic status owner or memory map. The later CONF80 timeout request is
outside this guard and remains a separate essential boundary.

## Clock and activation limits

Primary page97 defines BRR05D1 as ETU372 and SIMCLK selector1, nominal13MHz/4.
Page99–100 defines WTIME in4-ETU units. Thus09D4 corresponds algebraically
to1,247,936 nominal TDMA quarter-bit periods, or39,933,952 device ticks under
the separately selected32-tick/qbit policy. This ratio does not establish when
the waiting counter starts, clock gating while SIMON0, reload/off-by-one rules
or a timeout/completion event. No such deadline is created by this guard.

The manual places presence/removal on EINT/GPIO. Activation/deactivation are
hardware operations requested through CONT bit0; bit1 controls clock stop and
bit2 requests warm reset. Future raw code first flushes FIFO through COUNT,
then reaches additional control/configuration and activation paths. None is
authorized by this discarded read, and no card, ATR, absent-card result or
clock completion has been supplied.

## Identity and validation

Composed external image SHA256:
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.

| Live span | SHA256 |
| --- | --- |
| `0822C07C+4C` | `ce9e70e37028a59e85818da397e35d2310e899a17afeb6e1dd8ac4c08a5c25fd` |
| `080F6DE8+18C` | `daacebd2aec4095e369a1759a6897c17dffce9b0a4e76852fb62a58285bb66b1` |
| `080F6AF8+30` | `2ee671070a968c704833db049a7ce57e219a193c207d3eea6807f2d2aca6c741` |

All63 configured cases in `tests/test_ot208_opaque_sim_status.py` pass. The
external-image differential runs all65,536 halfword values through the actual
two loads and observes identical full register/CPSR/PC output and no native
writes. This proves the scalar discard alone, not physical R/C behavior.
An independent external report `research/sim-discarded-status-proof.json`
records the same65,536-case result, SHA256
`df17f85e97f2518be8a7c5b21cf06d7d214335c10bdfb96da37badfae3689967`.

A further native-tail test uses the actual SIM owner, observes one status read
and one genuine CONF read, checks that only the owner's read counter changes,
and confirms that a generic later status read still traps. Negative cases
cover code/frame/TASK/state/counter/flags/register divergence and write
preflight. These tests do not claim another GUI frame or key event.

## Controlled runtime acceptance and next request boundary

**CONFIRMED subsequent controlled continuation:** the actual status read passes
through the genuine CONF reload and gate at `0822C0A8`, with R3 known0 and
CPSR still `A0000033`. No physical status lane is learned. Execution next
stops at the separate H16 CONF80 write at `0822C0AA`, after84,397,298 CPU
admissions. This accepts the narrow scalar discard only; it does not accept
the timeout engine or a card session.

A later optional owner may record that actual MCU-authored CONF80 request and
read its R/W control latch. Such request capture must remain separate from
counter execution, clock gating, completion and physical status. In particular,
it cannot create a timeout deadline/status8, interrupt, ATR or presence input
from this guard's representative0. The quiet owner invariant must be invalidated
cumulatively once any active/timeout request is accepted; clearing a control
later cannot restore the earlier no-command history. Generic essential status
and controller accesses stay diagnostic until their own evidence supports them.
No new physical input is supplied by this continuation.

Firmware, cached reference inputs, renderings and reports remain external.
No source outside this new guard/test/evidence component is changed, and no
staging or commits occur under the user's visible-milestone hold.
