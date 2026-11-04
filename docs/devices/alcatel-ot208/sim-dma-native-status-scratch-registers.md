# Native IDLE status scratch registers

## Actual second-loop boundary, 2026-11-04

After the native [retired-DMA IRQ discard](sim-dma-retired-irq-fence.md),
the next IDLE loop reaches its genuine E9A W32 status read with incoming
R1=`80000100` and R2=`44C94325`. The first observed loop had R1=`44` and
R2=`80000300`. Both are normal native register contexts; no meaning for the
second loop's incoming residues is inferred.

The old receipt guard rejected the changed incoming pair. The existing
inactive-SIMDMA route still accepted status0, but no eligible receipt was
created. ED0 therefore stopped strictly. The clean external captures are
under`runs/native-sim-retired-status2-pre-20261104-134000`:

| Artifact | Boundary | SHA256 |
| --- | --- | --- |
| `pre-status.ppst` | CPU206886156/device335128558, E9A | `34dd1be92aca501143773e9ab9ec1c6057309db415d723425b2ea677b0976188` |
| `pre-fence.ppst` | CPU206886183/device335128585, ED0 | `55a2a245882158b53c4501e04a1d0fa766efd36a48878f29a2634caf434be5f0` |

These are complete normal archives with unchanged source, no guest patch and
no reconstructed history. The second archive retains the actual unavailable
receipt2; loading it with corrected code does not make that old read eligible.

## Exact native liveness proof

The full copied helper and literal pool remain pinned to the selected
unlocked image. The relevant copied bytes at`40000E9A` match ROM`0827D42A`:

| Native instruction | Incoming-register use |
| --- | --- |
| E9A: LDR R0,[R0] | status address/result only |
| E9C: LDR R1,[PC,#94] | overwrites incoming R1 with55555 |
| E9E: ANDS R0,R1 | reads the newly loaded mask |
| EA0: BNE F14 | tests the known status result |
| EA2: LDR R2,[PC,#94] | on the quiet path, overwrites incoming R2 with80000300 |

No instruction reads either incoming value before its overwrite. The
supported receipt already requires the existing status0 result, so EA0 takes
the quiet fallthrough path. Busy status still invalidates eligibility.
The supplied original C's DMA-status-mask expression corroborates this use
of a fresh mask; the selected raw code establishes register liveness.

The incoming pair remains recorded verbatim in the16-register entry receipt
and must contain actual unsigned32-bit integers. Only the unnecessary fixed
pre-values are removed. Live and saved ED0 proofs still require the original
known post-prefix R2=`80000300`, R1=`303`, preserved R3..R14, native code,
task/frame, complete139-transfer/card source and exact27-admission join.
The native ED2 state store, MOVS0 discard and final flags/register gate remain
unchanged. No snapshot label, field, cursor, age, budget or stored receipt is
rewritten. This liveness correction does not change service authorization.

## Checked native replay

The isolated source is external
`research/checked-v50-status-scratch-20261104/source`: the immutable V50 core
plus the declared corrected leaf and its two test files. Its source manifest
records those exact overlays. The separate HLE access-policy work is outside
this bounded native-MMIO prefix validation.

The component/raw-code group passes80 checks without skips. These include
all prior67 component cases,10 additional scratch/post-prefix cases and3
raw-context checks. The raw grid executes the original five instructions
for81 boundary/actual incoming pairs. R0, R1, R2, all other registers and
flags converge at EA4; no store occurs. The grid's mapped status0 is labelled
isolated arithmetic evidence for the already established model result.

The corrected component/raw tests and the existing66 IRQ-fence cases also
pass on the same immutable overlay source:146 passed, zero skipped,29.69s.
The two normal-Machine tests were deliberately deselected from that fast
combined run; they pass in the separate five-case group below.

The context test file's5 checks pass without skips in177.36s. Three are the
same raw-context checks; two execute normal Machine/native/archive paths.
The fresh actual E9A read seals ordinal2 at CPU206886157/device335128559,
retaining both actual incoming values. The unchanged native tail reaches ED6
at CPU206886186/device335128588. It stores only`40006130=1`; other RAM,
SIM/DMA139 and earlier input/request histories remain unchanged. Complete
normal save/load comparisons pass after both the read and the clobber.

Durable copies from that explicitly labelled native pytest fixture are in
`runs/native-sim-status-scratch-20261104-140000`:

| Artifact | SHA256 |
| --- | --- |
| `accepted-native-status2.ppst` | `ffa9252b7ab1f026703696ea76611e7091e763b2cd6c15741767b6d637036484` |
| `complete-native-status2.ppst` | `ac8b20ecf0cc248aadcdec65d3e66ddf8576401c3cf8e04cef308d1f16cb05d5` |

The proof records the fixture origin and unchanged declared overlays. There
is no new contact, hardware reply or policy selection. The older paused ED0
archive remains ineligible until execution encounters another genuine status
read. This result does not establish physical DMA/EMI timing, DSP completion,
network registration or a rendered Star editor.
