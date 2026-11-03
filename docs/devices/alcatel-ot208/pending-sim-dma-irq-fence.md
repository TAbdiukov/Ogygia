# Pending-card DMA quiescence at CTIRQ recovery

## Genuine next context

After the separate73-response recovery, unchanged firmware reaches another
H16`24000000` read at`40000F7E`. The normal pre-read archive is external
`runs/test-sim-second-irq-fence-pre-read-20261104-060800/next-boundary.ppst`,
SHA256`5620783423de162e1f9c32ec58907025068a48ccdfbecfe87b27f18f6665152e`.
Its code-hook boundary is CPU102351254/device114028230; the read admission is
one step later. The immutable source manifest is unchanged. The preceding
060500 failed trap-state save is not an accepted archive.

This is not another published SIM response. DMA76 has completed the native
SELECT7F10 payload at113985391 and retains START8000. The card has completed75
APDUs and still awaits its scheduled76th response at114033007. Its IRQ is
false. Current DMAIdle, SIMDMA and card snapshots exactly match the fresh22nd
accepted status source and completed IDLE2 receipt; no historical projection
or response-publication receipt is necessary.

Native sleep190 begins at114010831. Existing CTIRQ1 wakes it at114028192,
before the card deadline. Trace and TDMA metadata establish logical source1
mapped to hardware0, assertion at counter3381, withdrawal one qbit later at
counter3382/device114028224. At the read, CIRQ still has pending/request bit1
but its asserted level is0 because native timing has already withdrawn the
pulse. The sleep observation correctly retains the earlier asserted level1.
This pulse is existing TDMA behavior, not supplied by the fence.

## Reusable finite category

`pending_sim_dma_irq_fence.py` defines disabled-by-default
`OpaquePendingSIMDMAIRQFence`. It inherits the original checked IRQ helper,
copied caller/veneer, saved frame, register/flag and no-store LDRH/MOVS3 proof.
No existing73-response actor or boot-only recovery history is changed.

Each admission requires all of the following current evidence:

- A completed native DMA send with its unchanged full request/programming/
  byte/cleanup history and the card response still pending in the future.
- The actual accepted status receipt and completed IDLE discard with exactly
  those DMA/card sources; no new status read or idle state is fabricated.
- A new native sleep and hardware0 wake before that card deadline, explained
  by the actual CTIRQ1 assertion and one-qbit withdrawal receipts.
- The original exact IRQ caller and discard code, with the read39 device
  ticks after the observed wake and fresh sources through the clobber.

Repeat admission requires strictly newer status, IDLE and sleep counters,
later actual read clocks, a later wake and CTIRQ1 count, and nondecreasing
native command serials. A finite maximum512 receipts is independent of the
card/DMA counter. Complete state keeps every small receipt, source digest,
native entry and saved frame; traces copy only the latest receipt. A larger
counter alone cannot create credit. Other IRQ sources, published/changed
card responses, active DMA, unsupported payloads and altered native paths
remain diagnostic.
Private archived frames remain complete immutable bytes; detached diagnostic
and bounded trace views expose their exact hexadecimal representation.

Dispatch delegates without mutation for the actual known non-T0 card phases
(completed response, reset, refill or off) and for the original zero-start
boot category. Thus it does not intercept the separately checked73/9404
response reader. Missing or malformed phase/source metadata does not create
credit, and `pending_source` itself remains strict about a pending T0 response.

This category supplies no card byte, status, response, IRQ, transfer, native
cleanup, memory patch or clock change. Its representative bus value remains
architecturally discarded, with physical reserved-memory data and EMI timing
unknown. The existing primary RUN/retained-STR distinction is documented in
[the completed-DMA IDLE evidence](sim-dma-completed-emi-fence.md); the unchanged
native C/raw recovery path is documented in
[the original IRQ fence evidence](irq-emi-recovery-evidence.md).

## Validation and remaining gate

`tests/test_ot208_pending_sim_dma_irq_fence.py`:60 passed, zero skipped,
using the external image and genuine capture. The isolated native fixture
executes the original LDRH/MOVS3, verifies R0=3/CPSR B2, no stores, unchanged
owner histories and one detached appended receipt. Negative cases cover
wrong status/IDLE source, card evolution, DMA activity, sleep/IRQ/TDMA pulse
history, frame/code/width/time, replay, partial state, dropped or corrupt
history, bool aliases and the finite cap. Synthetic negative metadata is
explicitly labelled; no additional native request is claimed.
An additional genuine73-response component fixture verifies that the new
category delegates and the unchanged earlier reader still admits its own
complete proof; it supplies no additional live response or request.

At this evidence point the category is not integrated. Normal Machine/native
execution, complete-archive migration and further SIM initialization remain
separate gates. The actual run still shows its original logo and no native
key; SIM-present Home is not claimed.

## Installed V46 continuation

The historical preparation limit above is superseded by the installed checks.
The new category precedes the published-response and boot readers and has its
own required root. Exact V45 and older migrations add only its unissued state;
existing virtual power-off, final-zero, FF/low2, BPI, cold and shutdown history
remains mandatory at each original schema boundary. Runtime tracing uses the
bounded view at both admission and completion.

`tests/test_ot208_pending_sim_dma_irq_fence_machine.py`:12 passed, zero skipped.
Together with the60 leaf cases,72 checks pass on an immutable20c02f5 tree plus
the declared V46 and root Trace overlays; parallel RF changes are excluded.
The checks cover actual native discard, unchanged memory/parent histories,
full private-frame and model graph restoration, partial-state refusal,
missing/corrupt histories, unchanged n73 dispatch, and genuine V45 power-off
receipt retention. The first prototype installed read failed strictly because
the diagnostic JSON fixture had stringified the TDMA snapshot's integer keys.
The corrected interface uses native integer keys, including CTIRQ1 address
80200014, and adds string/bool alias negatives. That rejected attempt produced
no input credit and is not acceptance evidence.

**CONFIRMED runtime:** normal complete archive
`runs/test-sim-pending-irq-fence-20261104-071000/next-boundary.ppst`, SHA256
`4ca289d7be1e1f4525f918cfa9a9c1af8b7778fbef7ccb68a177a97483d559ff`,
is at F82, CPU102351256/device114028232. The original two instructions produce
R0=3/CPSR B2 with no stores. The new category has one receipt; card75/pending76,
DMA76, status22, IDLE2 and the earlier published-response recovery remain
unchanged. The complete source manifest has no changes, guard detach, patches,
new input scope or archive refusal.

The subsequent unchanged run advances to77 completed TEST SIM APDUs and105
words from the existing finite receive provider. A later card-response IRQ
then stops in the older one-shot published-response reader. The pending-card
category correctly delegates that different phase. That new response evolution
is not admitted by this contract; SIM-present Home and a new GUI frame remain
unobserved.
Its genuine normal pre-read archive is
`runs/test-sim-response77-irq-pre-read-20261104-071600/next-boundary.ppst`, SHA256
`712fde0564464009a279a5a445ad5a12c539fcf471902352816dc0ea127b2b0d`,
CPU102363449/device114182103. Its source manifest is unchanged. Current card77
publication has no continuously observed publication receipt in the older
owner; a future generalized response join must observe that event prospectively
from an earlier state rather than reconstructing this already-published one.
