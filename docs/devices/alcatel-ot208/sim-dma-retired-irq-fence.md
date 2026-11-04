# Fully cleaned TEST SIM DMA at IRQ-side clock recovery

## Actual source, 2026-11-04

After the [separate cleaned-DMA IDLE fence](sim-dma-retired-emi-fence.md),
unchanged firmware reaches H16`24000000` at copied IRQ recovery PC`40000F7E`.
The earlier published-response owner correctly rejects this different source:
all139 local TEST SIM transfers have actual completion, STOP and ACK receipts;
the card is idle and has not published another response.

The clean pre-read archive is external
`runs/native-sim-retired-irq-pre-20261104-124500/pre-read.ppst`, SHA256
`d64ec7b6c25c6440c35a90cc3b327e472f9c4a652881ca1bd0eba111f69eb65b`.
It stops at CPU206885828/device335128230 before the read. The attempted read
is one admission later, CPU206885829/device335128231. It is a complete normal
archive with unchanged source, no guest patch and no reconstructed receipt.

Its previously observed source is:

| Evidence | Actual value |
| --- | --- |
| Native W32 status read | E9A, CPU206885687/device334992119, new49 ordinal1 |
| Completed native IDLE discard | ED6, CPU206885716/device334992148, count1 |
| Native sleep request | sequence1743, value3, store/commit334992222 |
| Native sleeping task/frame | IDLE TCB29798, frame40007B9C |
| Wake | sequence1743, device335128192, eligible mask2, hardware line1 |
| Existing timed pulse | CTIRQ logical2, counter2756, assert335128192 |
| Actual withdrawal | counter2757, device335128224, one qbit later |
| IRQ-side read | wake+39 admissions at the actual bus-read timestamp |

The controller now retains pending/request mask2, asserted0 and no claimed
active interrupt. Its existing timed pulse explains those values; the new
fence does not request, acknowledge, delay or mask an IRQ. The actual IRQ
frame is`400053E4` and CPSR is`B2`. The saved return chain is`40000DAC`,
`40000E44`, `080D6B31`; the native DCM word is already3.

## Binary, C and primary distinction

Copied helper`40000F48+50` matches original ROM`0827D4D8+50`.
The actual binary executes:

| PC | Native effect |
| --- | --- |
| F76/F78 | author known DCM state3 |
| F7A/F7C | construct24000000 |
| F7E | load unknown halfword into R0 |
| F80 | MOVS R0,3 discards the value and sets known flags |
| F82 | gate before the original clock-switch veneer |

The unknown value is neither stored nor tested. All remaining registers,
the saved IRQ frame and DCM3 stay unchanged in the discard window. The
unchanged original recovery owner supplies the exact copied-code, native
register, frame, flags and store-free-tail guards.

The supplied family`l1/l1c/idle_task.c:517–540` sets DCM3, explains the
nonexistent-address EMI-drain read and then changes the clock. The original
reference C corroborates the clock/DCM control flow; the raw selected binary
establishes the discarded load. The primary manual still labels the address
range reserved. No specific physical read value, cache alias or latency is
established. The earlier primary DMA RUN/START/ACK distinction remains as
documented in the IDLE-fence evidence.

## Separate finite read-only proof

`retired_sim_dma_irq_fence.py` defines default-off
`OpaqueRetiredSIMDMAIRQFence`. It never supplies a status, card byte,
publication, interrupt or completion. Its pure source proof requires the
actual new49 status receipt and completed new49 IDLE fence, unchanged whole
139-transfer/card/retired-DMA source hashes, and the actual sleep/wake and
CTIRQ2 assertion/withdrawal pair. No publication projection is involved.
Missing explicit unknown/idle fields stay unsupported, rather than being
inferred from an absent key.

Each new recovery requires strictly newer status, IDLE, sleep, wake, pulse
count and native read clocks. The exact139-command source and CTIRQ2/hardware1
shape are bounded to512 retained receipts. Other command counts and known
pending/reset/refill/off card categories delegate to their existing owners;
other unproved source shapes remain diagnostic. All earlier boot, completed,
pending and published-response owners retain their histories and guards.

Only the original F7E→MOVS3→F82 window can consume the opaque representative.
The source is freshly checked again at the clobber gate. Rejected admissions
leave the new owner unissued; incomplete transitions cannot be archived.
Full snapshots preserve every receipt, while trace snapshots expose only
current counters and the detached latest row. No successful-state cache,
old-owner counter reset or generic DMA-quiet promotion is used.

## Validation and remaining boundary

`tests/test_ot208_retired_sim_dma_irq_fence.py`:66 passed, zero skipped,12.30s,
with the actual external pre-read capture and unlocked image. The native
fragment executes the original load/MOVS3 and stops before F82; it produces
no store and leaves all RAM and139-transfer/card histories unchanged.

The tests cover the exact actual status1/IDLE1/sleep1743 joins, waveform and
clocks; missing/corrupt source and typed fields; default-off and other-category
delegation; replay, finite limits and lost/duplicated saved receipts; and a
fresh source change at the final clobber gate. Constructed negative metadata
and isolated native execution are labelled as such. An initial missing-key
negative exposed a diagnostic exception, fixed within the new source's explicit
field checks before the final66-case run; no older owner was changed.

## Installed replay and next strict boundary

The final immutable source is
`research/checked-v50-retired-irq-core-20261104/source`. Imports are explicitly
checked against its resolved path, with an absolute source search path.
`tests/test_ot208_retired_sim_dma_irq_fence_machine.py`:8 passed, zero skipped,
180.52s. The normal49-to50 load retains the real earlier receipts and adds an
unissued IRQ owner. Native execution reaches F82 with no guest store or change
to any older owner; normal complete save/load compares the full CPU, memory,
clock, device and alias graph. Missing current fields/roots, a bool counter
and a corrupt source observer are rejected.

The new66 component checks plus the earlier167 proof/fence checks also pass
together:233 passed, zero skipped,43.75s. No older fence is widened by this
component.

Actual continuation under the same immutable source records unchanged source,
no archive refusal, SIM/DMA139, keys0 and frame51. The complete checkpoint is
`runs/native-sim-retired-irq-v50-20261104-133000/native-clobber.ppst`, SHA256
`5857b0fe04f41a8774019d681485b94c2050623641bc343c16c7c507719cccd8`,
CPU206885830/device335128232 at F82.

The next native IDLE loop stops at its separate ED0 fence on CPU206886184/
device335128586. A genuine fresh E9A read was observed at CPU206886157/
device335128559, but the earlier49 receipt guard rejects the changed incoming
R1/R2 context. Those pre-read values require their own raw-code liveness check;
the missing eligibility is not reconstructed at ED0.

The clean follow-up archives, with unchanged source and no guest patch, are
under`runs/native-sim-retired-status2-pre-20261104-134000`:

| Artifact | Native boundary | SHA256 |
| --- | --- | --- |
| `pre-status.ppst` | CPU206886156/device335128558, E9A | `34dd1be92aca501143773e9ab9ec1c6057309db415d723425b2ea677b0976188` |
| `pre-fence.ppst` | CPU206886183/device335128585, ED0 | `55a2a245882158b53c4501e04a1d0fa766efd36a48878f29a2634caf434be5f0` |

This result does not establish a rendered Star editor, physical-key acceptance,
network registration, sound, DSP execution or physical EMI timing.

The exported source uses LF line endings, while the original component copy
uses CRLF. Their normalized bytes are identical. A repeat of the full233
component/prior cases on the exact immutable LF source passes with zero skips
in49.09s; that same source passed the eight installed/native cases and produced
the F82 checkpoint above. The five V49 archive migration cases pass with zero
skips in33.39s. They use the actual unissued V49 producer at clocks0, require
its cold field even when None and its existing status/IDLE roots, reject an
injected future IRQ root, and verify complete V50 save/load without executing
the guest. The original single-image hardware uncertainties remain unchanged.
