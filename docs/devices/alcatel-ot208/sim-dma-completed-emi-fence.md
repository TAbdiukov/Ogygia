# Completed SIM DMA at the native IDLE fence

## Confirmed boundary, 2026-11-04

Unchanged firmware reaches the exact discarded halfword read`24000000` at
copied PC`40000ED0` after the registered-task receive continuation. The genuine
normal archive is external
`runs/test-sim-idle-fence-pre-read-20261104-051500/next-boundary.ppst`, SHA256
`0b4c5ad97e5043675b8f14cb1ae5398dd586a511f0732e10b7b32e87b4986b62`.
Its code-hook boundary is CPU102033962/device113559044. The attempted MMIO
load is one admission later, CPU102033963/device113559045. The runtime source
manifest is unchanged; no guard is detached and no guest state is patched.

This is not the earlier reset-only DMA state. Cumulative DMA starts and
completed payload transfers are both73. All earlier72 transfers retain their
real W32 STOP0 at`08187C48` and ACK8000 at`08187C4E`. Transfer73 is the native
SELECT7F43 send: two bytes, CON14, native START8000 at`080DC5E2`, device113445575,
then payload transfer completion at113540807. Its START word remains8000 and
its later native STOP/ACK has **not** executed. The reset-idle owner correctly
remains retired: accepted starts73, known-quiet false, reset global status
unknown. Those values must not be rewritten to fit an old guard.

The TEST SIM has completed72 APDUs. Its separate73rd response remains pending:
`pending_kind=t0`, future device deadline113588423, no asserted SIM interrupt,
no received bytes and no wire bytes. Backend transaction count72 alone is not
DMA-quiescence evidence. No SIM response or completion event is supplied by
the fence proof.

## Primary and native distinction

The supplied MT6223C primary manual's printed page51 defines RUNn=0 as stopped
**or already completed**; page57 explicitly says START.STR does not clear
automatically when a transfer finishes. Page58 describes the distinct
write-only interrupt acknowledgment. These statements support a completed
engine with retained STR, without claiming the last native cleanup occurred.
CON14 leaves the completion interrupt disabled; the existing bounded local-card
DMA model already derives RUN5 from its actual active-transfer state.

The existing SIMDMA route, not a new status provider, accepts the real W32
`80030000=0` read at`40000E9A`, CPU102033936/device113559018. Raw IDLE code then
masks status with55555 and takes the existing power/clock/DCM checks before
the discarded ED0 load. The selected path contains26 instruction admissions
from that accepted read to the pre-ED0 code hook, or27 from accepted read to
accepted-read timestamp. These clock conventions are kept distinct.

Original supplied C`sub_27D518`, lines599047–599059, independently shows the
DMA-mask/power/MCUCLK/DCM conditions and ordinary state1 write. The discarded
load is established by the real binary, not invented from the decompiler.
The existing[IDLE fence proof](idle-emi-fence-evidence.md) remains responsible
for the code/frame/flags/store/clobber checks and unknown bus-value discard.

## Separate read-only proof

`sim_dma_quiescence.py` supplies pure metadata checks only. It does not read
MMIO, transfer bytes, return a status value, consume an input budget, publish
idle, alter an owner or finish the pending card response.

`capture_status_read` may seal metadata **after** the existing SIMDMA owner
accepts the exact E9A W32 read. It validates complete native programming,
original first two requests, every later INS/byte/caller/timestamp digest,
prior STOP/ACK and setup/run pairs, current cumulative retirement ledger,
last retained START8000 and the still-pending card response. `fence_proof`
requires a fresh ordinal, unchanged whole-owner source digests and the exact
27-admission/tick read-to-read join. `completed_engine_source` can separately
recheck the same source at the later clobber gate without reusing that initial
27-step timestamp test.

There is no paused-state bootstrap. An ED0 archive captured without the
prospective read observer cannot reconstruct an eligible receipt from its
diagnostic trace or RAM. Integration must replay from an earlier coherent
state and observe the real accepted E9A read. The earlier boot-only fence and
all DMA/card histories remain separate. Active DMA, an incomplete predecessor,
lost cleanup, source mutation, a due card response or a changed native path
remains diagnostic.

## Persisted SIM startup

**Native observations.** The first SELECT under saved storage reaches the
same W32 status read at `40000E9A` and the H16 IDLE read at `40000ED0`.
Only the first two-byte DMA send has completed at that point. The pending
`9F16` publication subsequently wakes the same IDLE sleep on hardware line
3, with the H16 recovery read at `40000F7E` 39 device ticks later.

After GET RESPONSE, the two original transfers have both executed their
native STOP/ACK. The firmware runs the same IDLE and recovery instructions
while it powers the card down, requests a second reset, receives the second
ATR, and waits for the next SELECT. These paths need their own evidence for
the completed transfers, native power request, scheduled deadline and actual
wake. The DMA ledger can still contain native boot reads and the original
two starts when it records the first post-reset start.

**Compatibility.** The existing status and publication observers can seal
the first SELECT from its original request token. During the later power
transition, the retired DMA owner retains the two cleaned transfers and the
actual controller state from the accepted status read. It checks the
scheduled event, current controller state and native wake before admitting
the existing discard. Card results, ATR bytes and interrupts still come from
the existing local TEST SIM model.

## Validation and current limit

`tests/test_ot208_sim_dma_quiescence.py`:68 passed, zero skipped, with the
external genuine capture. Checks include the actual trace's W32 read,
detached metadata, unchanged counters/START/pending response, malformed or
missing transfer/INS/cleanup/programming history, stale ordinals, bool/int
aliases, read-width/PC mistakes and both timestamp conventions. Positive
function-call receipts are explicitly labelled constructed metadata; they are
not installed runtime acceptance.

`completed_sim_dma_fence.py` now supplies two separate, disabled-by-default
standalone actors. `NativeSIMDMAStatusReceipt` observes an already accepted
status read and seals one eligible receipt; a newer busy or unqualified read
makes the older receipt unavailable without changing that ordinary read's
return or trapping it. `OpaqueCompletedSIMDMAEMIFence` inherits the original
exact instruction/store/discard checks and keeps its own counters. Before any
SIM transfer it delegates to the unchanged boot-only fence. The tail freshly
checks the admitted source without incorrectly applying the initial27-step
join at the later clobber.

The standalone actor suite passes32 cases, zero skipped; together with the
pure helper suite100 pass. A constructed status receipt drives the original
ED0/ED2/ED4 instructions through Unicorn, reaching ED6 with converged registers
and flags and exactly the native known W32 state1 store. Source mutation during
the tail, missing/fabricated receipt fields, partial archives, replay, wrong
code/frame/width and unavailable source callbacks remain strict. The metadata
fixture is labelled constructed; it does not replace prospective observation
in normal full-Machine execution.

## Installed V42 continuation

The separate actors are now installed only for the selected local-card mode.
The accepted SIMDMA read is observed after its existing strict route returns;
the new fence runs before the unchanged boot-only fence. Exact older archives
gain only unissued actors. A paused ED0 archive without the actual preceding
receipt remains ineligible.

**CONFIRMED runtime:** a fresh replay from the genuine050500 native-triplet
archive reaches the accepted E9A read and executes the original discard tail.
The normal complete archive is external
`runs/test-sim-completed-dma-fence-20261104-053200/next-boundary.ppst`, SHA256
`99306eac214b1fac572e85d3b7e03bbce6f0260f540234053eaee6dc94720eaa`,
CPU102033965/device113559047 at ED6. The separate observer has13 actual global
read observations, and the new fence has one completed discard. The latest
eligible receipt is the real E9A read; no receipt is constructed or imported
from the earlier diagnostic trace. All73 DMA payload transfers, earlier72
cleanup pairs, retained START8000, pending73rd SIM response, original receive
budgets and boot-fence history remain intact. The manifest has no source
changes, no guard detach, guest patches, new input policy or archive refusal.
The run still has logo frame1 and no native key or SIM-present Home.

The earlier052800 attempt is explicitly a harness failure, not acceptance: its
immutable source package omitted the device-definition file, so normal loading
failed before guest execution. The accepted053200 run uses a separate complete
source package and records its own complete source manifest.

`tests/test_ot208_completed_sim_dma_fence_machine.py`:11 passed, zero skipped.
This separately checks normal full archives before and after the actual
native status read and after the completed original tail, fresh callback
bindings, unchanged CPU/device/memory histories, strict missing receipt,
current missing/corrupt passive fields and exact V41 migration preserving the
real final-zero authority. No-SIM archives keep both new roots absent.

The next unchanged continuation wakes at the real pending SIM response. Its
separate IRQ EMI recovery read at`40000F7E` still stops under the old reset-only
metadata contract. A normal pre-read archive is
`runs/test-sim-irq-fence-pre-read-20261104-054300/next-boundary.ppst`, SHA256
`fbfc02a609ed8cbdfbbb00f45526a525c8c89524e93baaf7421848111d4b0e20`,
CPU102034077/device113588461. Card responses now total73; all73 DMA records,
the same13 status observations and the completed IDLE receipt remain intact.
This is a new, still diagnostic consumer, not another admitted fence. No
physical measurement, DMA interrupt, generic bus acknowledgment or hardware
timing claim follows from this continuation.

Independent root validation used the corrected staged V41 source tree plus
the four V42 production files and three fence test files, copied before import.
The combined pure/actor/installed/final-zero group passes122 checks, zero skips,
in218.52s. A second configured group passes21 existing native Home, Hash, IMEI
and SDL-dummy shared-preview checks, zero skips, in158.70s. Both immutable
source manifests remain unchanged. These are validation durations under
concurrent development load, not performance measurements.
