# Observed CTIRQ1/2 recovery with retired TEST SIM DMA

## Actual second wake, 2026-11-04

With default-allow HLE access, unchanged native execution after status2's
completed IDLE fence reaches IRQ recovery F7E again. Its real wake is CTIRQ1
on hardware0; the previously checked wake was CTIRQ2 on hardware1. The
reserved-address load/MOVS3 discard is identical, and all139 SIM/DMA payload,
native STOP/ACK and card-consumption histories remain unchanged.

The clean normal pre-read archive is
`runs/native-sim-retired-ctirq1-pre-20261104-143800/pre-read.ppst`, SHA256
`aa8a4bdcf6c681d5498a4a9aeef3bed11d10bc2d91bf80a3e88a6fb1684acbf5`.
CPU206886298/device335148230 is the pre-instruction boundary; the actual
read timestamp is one admission later. The source manifest is unchanged,
HLE access is default allow with an empty blacklist, and no contact, guest
patch, response, IRQ or publication is supplied by this continuation.

The earlier143500 capture attempt treated a legitimate deadline budget return
at F5A as if it had reached F7E. It saved no archive and is not acceptance
evidence. The corrected bounded loop captured143800 without changing the
machine or devices.

| Evidence | Actual value |
| --- | --- |
| Accepted status/IDLE discard | ordinal2/count2 |
| Native sleep request | sequence1744, store/commit335128662 |
| Native wake |335148192, eligible mask1, hardware0 |
| CTIRQ1 assertion | counter3381 at335148192 |
| Actual withdrawal | counter3382 at335148224 |
| Recovery read | wake+39 admissions, device335148231 |
| IRQ source/frame | CPSRB2, SP400053E4, original saved-return chain |

## Cause-aware proof without new outputs

The original raw helper still performs H16 F7E→MOVS3→F82 with no store.
Its code, registers, stack, flags and nonessential-value discard remain
guarded by the original recovery owner. The family clock-recovery comment
and primary reserved-address distinction remain documented in the
[IRQ-fence evidence](sim-dma-retired-irq-fence.md).

`retired_sim_dma_irq_fence.py` now recognizes the two actually observed
single CTIRQ wake shapes. Each selects its own real logical line, enable bit,
active native position, waveform and event counter. The accepted status,
completed IDLE fence, actual native sleep, controller wake and unchanged
139-transfer/card source must still join. No current source is projected to
another line, and no card data, status, interrupt or completion is generated.

Existing CTIRQ2 dictionaries keep their exact v1 tag and fields, including
`tdma_ctirq2_count`. CTIRQ1 uses a closed v2 source with explicit logical1
and `tdma_selected_event_count`. Existing v1 records remain byte-for-byte
unchanged. No owner attribute, callback API or archive schema field is added.
Snapshot descriptions remain unchanged for legacy-only histories and describe
both causes once an actual v2 source is admitted.

Status/IDLE/sleep/wake and native read clocks remain globally increasing.
Selected event counters are checked against retained predecessors on the
same line, derived freshly from the existing records. The actual first
CTIRQ1 count1702 therefore does not compare against the older CTIRQ2
count1702. Reusing a count on the same line remains invalid. The shared
512-receipt limit and fresh clobber-gate source validation remain intact.

## Validation

The new component/native-fragment file passes29 checks, zero skipped,
27.84s. It normally loads the genuine pre-read state, then uses detached
component metadata for negative fixtures. The original native fragment
appends the v2 receipt without any store or change to RAM, card/DMA history
or the retained v1 record. Cause, bool aliases, count, waveform, sleep/wake,
source and replay negatives remain diagnostic. A card-pending fixture
correctly delegates to its separate existing category. The unchanged
CTIRQ2 component suite passes66 checks, zero skipped,10.74s.

The five normal-Machine cases pass, zero skipped,187.14s, on immutable
`research/sim-retired-irq-causes-20261104/source`: Git2807342 plus the declared
leaf and two test overlays. The actual read reaches F82 at CPU206886300/
device335148232, with R0=3, CPSRB2, unchanged RAM and all prior histories.
A complete normal save/load compares CPU, clocks, memory, devices and aliases;
missing or bool v2 cause/count fields are rejected.

Both recurring native wakes and the subsequent SIM-present key transition
are the next runtime gates. Internal contact testing remains separate from
physical host-key acceptance. No network registration, physical EMI timing,
DSP execution or hardware measurement is established by this proof.
