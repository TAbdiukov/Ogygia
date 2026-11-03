# Native receive-job epochs

The persisted cold reboot reaches a genuinely new receive job while the
cancelled original job still has unread results. Its CPU command outputs and
any later virtual test inputs require separate owners. The original164 DSP
commands remain pending. At the first replacement command boundary, the
original continuation has supplied477 words through logical163. The subsequent
tested continuation supplies its final old logical164 triplet, reaching480
words, then stops before any replacement-job input.
See [the cold-boot evidence](persistent-cold-boot-evidence.md) for the complete
original cancellation and in-flight FIFO receipts.

## Confirmed native boundary

`runs/persistent-cancel-newjob-boundary-20261104-005056/pre-newjob-command.ppst`
is a complete V31 archive before the first replacement command3 store at
080EE04E, CPU51647337/device100750346. SHA-256:
`d61a76d76271115a6bb313b6c5485bb01b24ca60e6078a397f46f2eaa2737506`.
The immutable external source copy reports no changed copied source, guest
patch, imported diagnostic history or new contact.

The original job444CC has target164/issued164/consumed159. The replacement
job44590 has the same native callbacks, wrap548 and target2740, but its own
issued4/consumed0/issue-limit548 and cursors4/0. The global pending producer is
168 and its consumer159. Its unread FIFO contains old entries159..163 followed
by four replacement entries164..167. The MCU output ring is168/165: its next
command is global165, relative request1 of the replacement job. Native BPI
has authored829 data stores, comprising its retained original824 and the next
five actual output stores. Those counters are not reset or rebased.

Raw0819A760..7DE selects an active native job, increments its own issued/index
counters, calls that job's channel producer and appends its pointer to the
global FIFO. Raw080E3844..858 derives the channel from its relative cursor and
the actual native channel table. Global request165 must therefore not be used
as a replacement-relative channel cursor. Raw0819A7F4..8D6 consumes queued
results through the job pointer already held in that FIFO. A new active job
does not transfer ownership of old in-flight entries.

The supplied original-image C corroborates the algorithms in `sub_19A95C`
(lines439192 onward), `sub_19A9F0` (439229 onward), `sub_EF374` (258220 onward)
and `sub_F42F8` (264383 onward). The original C is read as reference; exact
unlocked instruction bytes, addresses, widths and live structures provide the
executable guards. The C is neither compiled nor used to invent hardware data.

## CPU-output owner

`DSPRuntimeRequestEpoch` currently supports only the observed descriptor
job_serial2/job_address44590/global_output_base164 and its first four actual
command outputs. Its intrinsic enable is false. It maintains a new record list;
it does not copy the old164 records into that list or reset an old owner.
Each new record has both its actual global serial165..168 and replacement
relative serial1..4. All remain pending.

Admission requires the original immutable164-command history, committed native
cancellation and actual477-word old-input prefix; exact native request code,
registers, frame, row and queue record; original unread FIFO followed by the
fresh replacement batch; completed boot/BSI configuration; the next five real
BSI/BPI output stores; and the still-unconsumed native replacement job.
Every accepted store requires a separate next-PC080EE050 commit observation
with unchanged frame/registers. Missing commits, changed records or replayed
stores remain diagnostic. A fourth captured record without its actual commit
does not constitute a completed batch. The immutable `initial_output_snapshot()`
view retains only those four actual store/commit receipts, with the same
original hash. Later batches or a separately selected future input policy must
not invalidate or rebase the spent original164 proof.

Earlier output requests and the original job retain their existing owner
without copying the old history at every unrelated access. Per-request queries
return one detached record and its pre-store/commit receipts plus bounded
metadata. Full snapshots remain available for boundary and archive audits.
No runtime performance improvement is claimed without a comparable benchmark.

The constructor declares future input fields as zero/None, but the current
owner supplies no read value, status, sample, companion word, IRQ or completion.
Its output limit is four; later commands and every replacement-job input remain
strict. The actual job target2740 is an observed software field, not permission
for2740 new test inputs. A later finite input policy requires its own actual
consumer evidence, guards, selection and tests.

## Validation and current limit

`tests/test_ot208_dsp_runtime_request_epoch.py` passes35 checks with zero skips
using `OT208_UNLOCKED_FIRMWARE` and `OT208_RECEIVE_JOB2_COMMAND_STATE` set to the
genuine pre-command archive above. The native test uses the normal installed
Board request owner, executes the original four command stores and their
next-PC commits, and verifies absolute BPI
829/834/839/844. All original records, cancellation receipts, initial9,
deferred3 and477 continuation words remain unchanged. The test supplies no new
job word. Missing/stale source, caller/frame, code, queue, BSI/BPI, commit and
unsupported-input histories are rejected. The existing runtime-request,
second-batch, finite-job and BPI credit-gap groups pass243 further checks with
zero skips after the shared native-context helper gained an explicit global
cursor offset.

`tests/test_ot208_dsp_runtime_request_epoch_machine.py` adds eight complete-state
checks: normal old-archive load, whole new-root roundtrip,256 identical native
continuations, preservation of an accepted-but-not-yet-committed store, and
rejection of missing native stages or unsupported input histories. The complete
V33 capture is
`runs/persistent-job2-native-outputs-20261104-010843/pre-old164.ppst`, SHA-256
`46b48c6dfe7523c5f75323522a80551572b7fdbd361a5931ecf97ea00c3e5507`,
CPU51805577/device100908586 at0818365E. It contains four new native commands,
four next-PC commits and zero new-job input words. Every old input/output
history remains unchanged. Exact V32 archives gain only a fresh unissued
request-epoch observer; selected shutdown/programming histories remain present.

At this actual boundary, the replacement has queued its next four work items:
own issued8/consumed0, global pending producer172, MCU consumer168, original
consumed163. The final old input remains associated with its historical
request164 and saved channel1013/gain159. The current channel/gain arrays belong
to new requests165..168: channels0..3/gains360. The guard validates both sets
against their separate actual request histories and unchanged native tables.
Queued counters alone cannot create the following-output receipt.

`tests/test_ot208_receive_final_cancelled_triplet.py` adds23 checks for that
last old triplet, missing/stale/transposed proofs, native publication and whole
state restoration. Its fixture uses `OT208_FINAL_OLD_RECEIVE_STATE` set to the
pre-old164 archive. The native final three zero words execute the original
conversion and queue publication. The subsequent complete capture is
`runs/persistent-job2-first-input-20261104-012028/pre-new-input.ppst`, SHA-256
`5314a31e49c83846ef1e46dc11e90a79040c9e6b1064a5458afe169b9f884a6d`,
CPU51805875/device100908884 at081835CE. The original continuation has now
supplied480 words; all164 original commands and four replacement commands
remain pending. The new job has received zero test words. The next actual
consumer is global165/relative1, and the existing original-job provider rejects
it. Both source-copy manifests report no changed copied source.

The current checked group is66 checks, with zero skips, plus the243 original
runtime/BPI checks above. New-job input selection, later output batches,
terminal callbacks, cold Home and changed-setting persistence remain separate
acceptance work. The queued native job is not physical DSP completion, RF
measurement or cellular service.
