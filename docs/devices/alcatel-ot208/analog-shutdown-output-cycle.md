# Native analog shutdown output cycle

## Scope and runtime evidence — 2026-11-03

**CONFIRMED:** after the third separately selected WT stop's seven notifications,
the original native end-handler reaches software state2. The new
`AnalogShutdownOutputCycle` then verifies two existing native instruction
sequences: a known-nonzero analog-control test and the later same-word low2
clear. Both execute unchanged CPU code. This owner supplies no DSP result,
physical power state, sound, IRQ, acknowledgement, full-word zero or new virtual
input.

The class is organized around instruction proofs and an explicit cycle
descriptor rather than another pair of ordinal-specific algorithm classes.
Its current descriptor permits **only cycle3**, AM producer/consumer6/6 and
register producer/consumer4/4 with actual retained `[FF,FF,0,FF]` records.
Constructor and authoritative publication reject other serials. These concrete
counts were first prepared from the established loop and then verified by the
real image; they are not inferred universally as a formula of the cycle number.

Earlier first/second read, clear, input and output owners remain untouched. The
new owner requires the third stop's actual continuously observed request,
control3, VBI839, completed native state2 and separately completed audio-off
mask3 proof. The stop request's source-analog hash must still bind the exact
firstFF/restartFF/second1C/second-tone0/second-toneFF history. Both queued outputs
must bind the same original request and native Sleep2. Their recorded source
hashes are rechecked through the authority chain.

## Binary, C and uncertainty

At `080D8EE8`, documented retained low5 controls are `1F`, so every assignment of
the unknown upper11 bits is nonzero. The owner returns representative `001F`
only within the established nine-instruction path ending at `080D978A`. The
native register and flags are overwritten before the later branch. The read
does not promote those unknown lanes into known physical readback.

The native L1AUDIO task subsequently reads at `081842AC`. Instructions
`081842AE..081842B6` test low groups3/C; shifts then clear only low2 and the
original `STRH` at `081842BC` echoes the unknown upper11 to `80500208`. Native
register/flags clobber validation continues through `081842C4`. The same-word
output is representative `001C`, known mask`001F`, unknown mask`FFE0`.

The supplied original reference C `sub_1840C0`, lines416154–416172,
corroborates the tests, masked clear and later queued zero branch. Its offsets
differ from the actual unlocked image, so raw instructions and runtime win.
Matching family `afe2.c:2153–2166` explains the software order as buffer shutdown
before delayed DAC shutdown. Primary MT6223 Rev2.10 printed page311 describes
low5 R/W controls and leaves the upper11 reserved. Its FF write recommendation
does **not** establish reserved read-as-zero or physical completion. See the
[earlier task evidence](analog-shutdown-task-evidence.md).

Board and global accepted-store observations are both required before the
native clobber tail can complete. The original authoritative power owner
appends one `captured_shutdown_cycle_low2` record; every earlier captured
record remains byte-for-byte unchanged. Its new private ledger is initially
`None`, and no new public snapshot field appears before the actual store.
Current low5 becomes1C while upper11 remains unknown. A full-word essential
read, a zero-result branch, later shutdown cycle or new request stays diagnostic.

## Coherent captures and save states

All captures and firmware remain external under the OT208 runtime directory.
Each listed execution manifest records `source_changes=[]`:

| Run | Coherent archive boundary | Archive SHA-256 |
| --- | --- | --- |
| `third-audio-off-20261103-191054` | `080D8EE8`, CPU199045609/device365869261; aggregate unissued | Recorded in that run's capture-hash manifest |
| `third-analog-nonzero-20261103-191602` | `081842AC`, CPU199048189/device365871841; nonzero proof complete, low2 unissued | `3c58eb6b7b8a9a018d8b4f31f1f6740d8bb8cf2960db4e1b476df12768d0bc0f` |
| `fourth-fir-boundary-20261103-191633` | `080D97C4`, CPU199056400/device365880052; both proofs complete | `2f4577f81f451d4f49a5253970861bb83da32525a2fde13207a402d286560b27` |

These runners may continue another1000 steps after saving the boundary.
`boundary-diagnostic.json` and `next-boundary.ppst` describe the pre-boundary
state; standalone RAM/SRAM and `diagnostic.json` may describe that later
observation. Regression fixtures use the coherent archive's memory blobs with
its boundary metadata. They do not combine the earlier PC with later stack
bytes. The post-trap fourth-FIR diagnostic admits one more instruction than its
boundary archive.

The normal V15 loader preserves the new aggregate and authority ledger
together. Exact older identities may create only a fresh unissued owner/None
ledger; no diagnostic RAM import or missing-history reconstruction is used.
The genuine pre-low2 archive saves/loads with equal complete CPU, model graph,
ordinary memory, clocks and callback bindings. Both copies execute the same13
native instructions through the real Board and finish with equal complete
state. Malformed isolated archives that disagree about publication, observed
stores, mask or serial are rejected without altering the destination machine.

Initial-audio1, first/second/third-stop7/7/7 and first/second-tone2/2 input
budgets remain spent. The receive provider remains at8208 words, with all2740
DSP commands pending. No physical keyboard or new UI acceptance is claimed by
this shutdown slice. The subsequent fourth FIR output remains a separate
observed boundary requiring its own supported context.

Validation is in `tests/test_ot208_analog_shutdown_output_cycle.py`. It includes
actual archive/native execution, strict context/provenance negatives, atomic
append/replay checks and clearly labelled constructed native low2 fixtures.
Firmware and capture bytes are never embedded in the repository. The commit
hold and prohibition on desktop automation remain in force.
