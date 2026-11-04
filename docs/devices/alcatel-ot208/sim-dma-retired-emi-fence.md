# Fully cleaned TEST SIM DMA at the native IDLE fence

## Actual boundary, 2026-11-04

The first native Star7 stop from SIM-present standby executes its existing
seven notifications and42 reads, native audio-off callback and state2 store.
It then reaches the copied IDLE halfword read at`40000ED0`, with all139 local
TEST SIM payload transfers already completed and natively cleaned. This is
a separate source shape from the earlier completed-but-not-cleaned last send
and its pending card response. Those earlier owners remain unchanged.

The genuine external run is
`runs/native-sim-retired-dma-pre-20261104-120000`. Its source manifest is
unchanged; neither checkpoint reconstructs an eligible new receipt:

| Artifact | Native boundary | SHA256 |
| --- | --- | --- |
| `pre-status.ppst` | CPU206885686/device334992118, before`40000E9A` | `2bb52c1ce39c814c84182e4e94c7857c8507062d40447c6835ccbf574a773131` |
| `pre-fence.ppst` | CPU206885713/device334992145, before`40000ED0` | `d684d8a9cb14729ae0d92460050bb3446120a4f76ae337cc6ae6decd7c4ec442` |

The existing SIMDMA owner accepted the real W32 status0 read at E9A on
CPU206885687/device334992119. Board read admission at ED0 is CPU206885714/
device334992146:27 admissions/ticks later. The intervening code-hook boundary
is26 later. These are distinct timestamp conventions, not adjusted clocks.
The actual IDLE stack is`40007B9C`, current TCB`29798`, native entry`40000E75`
and saved return`08101AE3`. The task header bytes are`KSATIDLE`, including
the little-endian task signature.

The replay begins at the genuine first-stop pre-store archive
`native-sim-first-stop-pre-20261104-114500/pre-stop.ppst`, SHA256
`9ecfd825ecce689e4766ca53a65a4a9cf54d6957a49e2dd634486fc1055308cf`.
It adds no contact, card bytes or selected policy. Its already selected
first-stop7/42 policy does execute; the separate scope amendment clarifies
the harness's original `new_inputs=false` field. No detached guard or guest
patch is used.

## Why this source is different

Every139 transfer retains its native W32 START8000, actual payload,
completion tick, STOP0 at`08187C48`, ACK8000 at`08187C4E`, three programming
stores and original native INS/request digest. The final command is RECEIVE
`A0 B2 05 04 B0`:176 bytes, CON`40018`, destination`17E56`. Its retained START
word is0 because the CPU really stopped it. The card and backend have139
consumed transactions, no pending response/deadline, no FIFO/wire bytes and
no asserted interrupt. The backend remains the labelled synthetic local
TEST SIM; no subscriber or network result is established.

The retired reset-only DMA owner still has accepted starts139,
known-quiet false and global status unknown. Its original188 status reads,
four quiet STOP/ACK pairs and retained32 external-start rows stay intact.
Neither transfer count alone nor an idle card alone establishes this proof.

The supplied MT6223C primary manual's printed page51 defines RUNn=0 for a
stopped or completed channel. Printed page57 says START does not automatically
clear on completion; page58 distinguishes interrupt acknowledgment. Here the
cleanup stores are actually observed, rather than inferred from those rules.
The status0 comes from the existing SIMDMA inactive-engine read route,
not from either new component.

The supplied original C`sub_27D518`, lines599047–599059, corroborates the
DMA/power/clock/DCM checks. Family`l1/l1c/idle_task.c:364–370` explains the
nonexistent-address EMI-drain read. The actual binary supplies the discarded
load that the decompiler omits. The primary reserved address range does not
establish physical read data or timing.

## Separate prospective receipt and opaque discard

`retired_sim_dma_quiescence.py` validates this exact139-command source without
mutating it. Detached local views compare recorded pre-transfer hashes; they
do not replace stored tokens, cursor ages, payloads or cleanup history.

`NativeRetiredSIMDMAStatusReceipt` can seal a receipt only after the ordinary
owner accepts the actual E9A W32 read. It captures the actual clocks, native
registers/frame, copied-code hashes and complete owner hashes. Unavailable
proof clears eligibility and records a diagnostic without changing the
accepted status, card timing, IRQ or backend. It has no paused-state bootstrap.
Replaying from before E9A is required; the older pre-ED0 archive remains
ineligible for this new receipt.

`OpaqueRetiredSIMDMAEMIFence` has separate counters and inherits the original
exact IDLE discard protocol. It requires a fresh matching receipt and the real
27-admission join. At the later gate it freshly checks the same engine/card
source without reusing the initial timing test. The native sequence remains:

| PC | Native effect |
| --- | --- |
| `40000ED0` | H16 unknown bus value into R0 |
| `40000ED2` | unrelated known R6=1 store to`40006130` |
| `40000ED4` | MOVS R0,0 discards the value and clobbers its possible flags |
| `40000ED6` | original register/flag convergence gate |

The existing exhaustive65,536-value binary proof applies to this unchanged
three-instruction tail. The representative0 is not physical bus data, a memory
alias, a supplied DMA status or an acknowledgment. No unknown word enters RAM.
Active or changed DMA/card work, missing receipts, stale timing, other callers,
unknown stores, interrupts or incomplete tails remain diagnostic. The old
boot, response-published and response-pending fences keep their own histories.

## Validation and runtime limit

`tests/test_ot208_retired_sim_dma_fence.py`:67 passed, zero skipped, with the
genuine external captures and unlocked image. It checks every original
cleanup/token/programming join, retained uncertainty and counters, exact
native context/timing, unavailable-receipt handling, detached views and
malformed or partial saved component state. Its isolated original native
tail writes only`40006130=1`; all139 transfer/card histories and other RAM
remain unchanged. The isolated accepted-read callback fixtures are explicitly
constructed metadata, not installed runtime acceptance.

The new67 cases plus the configured earlier100 completed-DMA proof/fence
cases pass together:167 passed, zero skipped,27.74s. An earlier combined
invocation lacked the old fixture environment and reported32 skips; those
were configured and rerun, not counted as passes.

## Installed native replay

The final immutable source is external
`research/checked-v49-retired-sim-core-final-20261104/source`. Its normal
Machine/state integration creates two separate fresh owners on older states;
current archives require their full fields. Older identities reject inserted
future-owner roots, even if their value is null. Existing V48 cold-FIR receipt
requirements and older authority histories remain required.

`tests/test_ot208_retired_sim_dma_fence_machine.py`:8 passed, zero skipped,
226.68s. The genuine pre-status archive executes its native E9A read, seals
the receipt and saves a complete archive. Its original ED0/ED2/ED4 tail then
reaches ED6. Both complete normal save/load comparisons preserve all CPU,
memory, devices, clocks, aliases and prior request/input histories. Missing
current roots/fields and a corrupt counter are rejected. The older pre-fence
archive cannot obtain the absent receipt on load.

An independent actual continuation records `source_changes=[]`, no archive
refusals and no new contact, policy selection, card publication or guest patch:

| Artifact under`runs/native-sim-retired-fence-v49-20261104-124000` | Boundary | SHA256 |
| --- | --- | --- |
| `accepted-status.ppst` | CPU206885687/device334992119 | `888391960406c24497a4383e81dd5a776834c8c788b997499ecc811a915b2e6f` |
| `native-clobber.ppst` | CPU206885716/device334992148, ED6 | `c445618a945b2c68fbe6b12d7443ffb35aacfb24dc8d3755c97fb41bf4c11a41` |
| `checkpoint-206885822.ppst` | CPU206885822/device335128224 | `7736dd7d9e1a04b6c76512eb1b631f7d17f4261894071aacd9e776a05d2be6a6` |

An initial test harness failed before replay because it looked for the keypad
on the Board instead of Machine. A corrected attempt was interrupted before
any completed test while the final immutable tree was rebuilt. Neither is
accepted evidence. The final run explicitly verifies the imported Machine
path belongs to the immutable tree; changing only the working directory is
insufficient with the development editable install.

The forward continuation stops strictly at the separate IRQ-side discarded
read`40000F7E`, CPU206885829/device335128231. The existing published-response
owner lacks an eligible old-category receipt. SIM/DMA139 and frame51 remain
unchanged. The new actual sleep/wake and completed-engine source require
their own IRQ-side proof; no existing fence is widened by this work.
The SIM-present Star editor transition, physical-key acceptance, network
registration and physical EMI latency are not established by this result.
