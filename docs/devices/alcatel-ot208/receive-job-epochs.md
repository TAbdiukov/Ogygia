# Native receive-job epochs

The persisted cold reboot reaches a genuinely new receive job while the
cancelled original job still has unread results. Its CPU command outputs and
any later virtual test inputs require separate owners. The original164 DSP
commands remain pending. At the first replacement command boundary, the
original continuation has supplied477 words through logical163. The subsequent
tested continuation supplies its final old logical164 triplet, reaching480
words, then stops before any replacement-job input. The accepted cold boot
reaches native no-SIM Home while both jobs still have pending DSP requests.
[Cold boot and ownership evidence](persistent-cold-boot-evidence.md#confirmed-native-cold-home)

## Automatic no-SIM launch with saved storage

The reported cold launch stopped at Thumb `081835CE`, reading U16
`500000B0`. The cancelled job at `444CC` had supplied all 480 of its
approved tail words. Four native commands for the replacement at `44590`
had already committed. That read is the replacement's first word, global
request 165. The automatic unlocked no-SIM launcher selects the existing
guarded `virtual-underflow-job2` policy for this handoff. Explicit profiles
and overrides determine their own policy. Earlier automatic profiles remain
eligible for an exact save-state identity match.

A read-only headless replay of the persisted storage also captured a cold
first-pass read at `081835CE` during native MMI task `29490`. The native IRQ
save at `40000984` retained the Thumb return at `081A3F16` and the callback
inherited its saved R5/R6/R11 as R8/R9/R11. The immediate receive owner checks
the registered stack, live frame, copied dispatcher and FIFO. The next
callback reads U16 at `0818365E` while native IDLE task `29798` is current.
It checks its own saved IRQ frame against the already published first-pass
receipt. Both callbacks use the existing deliberately virtual words within
their original budgets. Physical RF and DSP outcomes remain unknown.

The MMI/IDLE regression uses `OT208_PERSISTED_MMI_RECEIVE_STATE` and
`OT208_UNLOCKED_FIRMWARE`. It verifies that mismatched inherited registers
trap before the first word, then runs the original nine immediate reads and
three deferred reads before saving and restoring.

### Handoff with 168 original requests

**Native observations.** The cold replay previously stopped on the U16
store of `3` to `5000008A` at `080EE04E`, at CPU/device
`51484778/100590446`. The committed cancellation truncated job `444CC`
to 168. The MCU ring was `168/165` even though `44590` was already active.
The replacement descriptor still reported zero issued requests. At
`172/169`, the same instruction consumed the first command for `44590`,
which had then issued four. The native pending/result producer and consumer
cursors were `172/163` and `167/163`, with old and new pointers occupying
distinct parts of the same pending FIFO.

**Ownership.** Requests 165–168 remain with `444CC`. Requests 169–172
start the replacement at relative ordinals 1–4. The original result slot
for request 168 remains with its original reader while the replacement
stores and commits those four commands. Each later replacement batch is
checked against the live descriptor, pending/result cursors, and native
BPI stores, including the extra store at the 548-request credit boundary.
The first replacement command at this handoff has only its five parameter
stores.

**Virtual input.** The selected no-SIM compatibility policy supplies the
last original triplet from its original budget of 492 words. Replacement
words have their own budget and require their native command commit, result
slot, caller, width and timing. The first queued native playback callback
can coexist with this read and uses the existing initial-enqueue proof.
These inputs do not model physical RF, DSP, or audio completion.

The 168-request regression uses `OT208_PERSISTED_JOB2_168_STATE` and
`OT208_UNLOCKED_FIRMWARE`. Keep the capture's `pre-handoff.ppst` beside
its `pre-handoff/diagnostic.json` for the matching profile. It checks the
four old and four new command owners, the final original triplet, the
saved-state round trip, and the first replacement U16 input.

The read-only cold replay reached the native no-SIM Home checkpoint at
`0801C642` and CPU/device `85080882/146575985`. It recorded zero key
events and zero durable storage commits, with 168 original and 1,116
replacement command captures. The Home frame's RGB SHA-256 was
`4188858d22623173ca179fa881f74e332329f65b675a63db37d843bec8191c08`.

### No-SIM standby after the replacement scan

**Native observations.** The next no-SIM standby report stopped at the same
Thumb command store, `080EE04E`, at CPU/device `104075186/906669332`.
Descriptor `44590` had issued and consumed all 2,740 replacement requests.
Its final global request was 2908, and the pending and result consumers had
both reached 2908. Descriptor `44654` then issued four new requests, with
absolute output producer/consumer `2912/2909`. The native idle-mode byte
was 1, and the first command's five BPI parameter stores followed the same
extra BPI credit store seen at a normal rollover.

**Ownership and virtual input.** The completed replacement scan retains the
first batch receipts that the final cancelled triplet used. A new scan owns
global request 2909 onward and starts its descriptor-relative cursor at 1.
The same selected virtual underflow policy applies only after the new
commands and native result readers validate. Restoring the new scan also
checks its completed predecessor and the original cancellation receipts.

The headless boot from read-only NVRAM captured the instruction immediately
before the reported trap. Its low RAM was byte-identical to the windowed
crash dump. The regression uses `OT208_NO_SIM_RECEIVE_ROLLOVER_STATE` and
`OT208_UNLOCKED_FIRMWARE`. Keep its `pre-third.ppst` beside
`pre-third/diagnostic.json` for the matching profile. The check runs the new
command and input batches and saves and restores the active scan.

## Standby scan after normal completion

**CONFIRMED.** TEST SIM standby reaches `080EE04E` again after the original
scan has produced and consumed all 2,740 requests in software. The first new
command uses U16 `3` at `5000008A`, with absolute MCU producer/consumer
`2744/2741`. The job at `44590` starts with relative issued/consumed counters
`4/0` and the same 548-channel window and 2,740-request target. The previous
job at `444CC` still shows a normal terminal descriptor. The assumption that
this new job always follows early cancellation at request 164 is **DISPROVED**.

The normal handoff verifies the old terminal history, the actual new
descriptor, absolute FIFO counters, and native BSI/BPI and command stores.
Each accepted command owns its next-PC commit. The unlocked receive
compatibility policy supplies explicitly virtual underflow words only for
matching native receive callbacks, frames and ordered U16 reads within
each verified scan. The firmware converts the words and updates its own result
queue. The standby replay consumes all 8,220 virtual words for the
refresh, with 2,740 observed commands and commits and an MCU ring drained
at `5480/5480`. The key replay also sees the native WT stop, first Wood
request, and queued VoiceOn while the refresh continues. In that replay
`2E8CC` follows MED's remaining two-tick sleep. Its real reciprocal
timer links establish the same wait despite the different allocation.
The following periodic scan has the same callback layout at `44654`.
It consumes global command `5481` with relative index 1. Each rollover
requires the actual terminal descriptor and fully spent previous input
budget, and retains a summary of the completed command and input history
before admitting the next active descriptor. Physical RF measurements
and DSP completion remain **UNKNOWN**.

To replay the boundary, set `OT208_SIM_MENU_TRAPS_RUN` to the external replay
directory containing `receive-refresh/post-01-idle.ppst`, and set
`OT208_UNLOCKED_FIRMWARE` to the verified image. The regression runs beyond
the first refresh request, checks the original and new counters, and
restores a retained state with the new command and input histories.

### Second WT stop and the following keypad tone

On unlocked no-SIM standby, opening the menu with OK and then pressing Down
can reach the deferred H16 result read at `0818365E` from `50000110`
while AM producer/consumer `4/3` owns a second OFF callback
`080D97F5/0`. The first WT owner has already observed state 2. The
second owner has issued its seven virtual test notifications and observed
the native stop-flag clear and MCU control `3`. Its native `839` write
and state 2 follow the actual dequeue at `4/4`. The receive reader can
use its existing underflow request at either boundary, with the live queue
and registered player tied to the second owner's history.

The next overlap is AM `5/4`, which holds the native playback callback
`08184AF9/20040` and the third playback's sealed FIR/MED packet and ILM.
The pending register queue still contains its own zero. The reader checks
that packet and the preceding second-stop receive receipt. The two native
`838` notifications retain their full authored SHERIF map digests.
Between them, the replay updates 16 halfwords in the paired receive frame
tables while the playback map stays identical. Playback uses the
frame-table-excluded digest for this comparison. Older notification
receipts with only a full-map digest still require full-map equality.
Native receive writes can also advance the continuously observed
SHERIF cursor during MED's first Sleep2. The queued zero seals that
actual cursor for validation at the following FF and Sleep2 return.

The headless replay reproduces the old trap at the reported device tick
`1822508595`. With the fix, it reaches the native Down callback (key
`13`), redraws the menu, and continues scanning. Both sets of seven
WT notifications remain separately spent. The existing second-tone
idle/start policy supplies its original virtual inputs. The receive join and
the bookkeeping changes add no notification, input credit, or guest write.

For the shorter regression, set `OT208_SECOND_WT_RECEIVE_RUN` to the
external directory containing `near-pre-second-838.ppst` and
`near-second-off.json`, with the verified image in
`OT208_UNLOCKED_FIRMWARE`. The archive begins before the second
`838` store at CPU/device `216888098/945072288` with SHA-256
`9082c4aaedcdf3eff2192dba0628b15d92b814b39979d715e2b73bdd13afd46c`.
The regression runs both overlaps and round-trips the state after Down.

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

The CPU-only rollout declared future input fields as zero/None and supplied
no read value. Its first four output receipts remain independent of the
separately selected finite virtual-input policy described below. Intrinsic
input defaults remain strict. No input policy supplies physical RF samples,
recovered companion meanings, DSP status, IRQ or completion.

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

That CPU/final-old-triplet group has66 checks with zero skips, plus the243
original runtime/BPI checks above. The queued native job is not physical DSP
completion, RF measurement or cellular service.

## Explicit finite job2 test inputs

V35 adds `receive_job2_policy="virtual-underflow-job2"`, with intrinsic
`strict`. It requires the separately selected original finite receive-job
policy. Under the user's delegated Recommended decisions, the prepared policy
selects deliberately virtual raw0/0/0 triplets for only the observed job2,
bounded by its actual2740-request target and at most8220 words. Each word still
requires its own actual native MCU request and next-PC commit. The current
executable input prefix is the first nine immediate words; deferred/further
phases remain diagnostic while their own evidence is checked. No job3 input,
generic result, acknowledgment or successful RF operation follows from the
selection.

The first actual consumer is the coherent pre-new-input archive above. Its
native Arg6 prologue copies the new slot3 channel/gain at0818359A/359E before
the first new read. Thus saved parameters are3/360 at new global165, after
old1013/159 were used for the final old deferred result. The new guard verifies
actual job/header generation1, own-issued8/consumed0, the old-first unread
FIFO, native result publication, current channels0..3/gains360, the native
copied saved parameters, all caller/frame/code/table guards, the real43rd
DTIRQ request/withdrawal and the fresh pending marker with42 previous accepts.
Every word is labelled deliberate virtual data; physical sample and companion
meanings remain unknown.

`receive_job2_policy_upgrade.select_job2_policy()` performs a read-only first
consumer preflight, then changes only the explicit profile and excluded host
policy resources. CPU, memory, clocks, complete guest graph, all old budgets,
request records and their original timestamps compare equal. No word or input
context is published by selection. The selected complete archive is loaded
normally with the exact selected profile before any guest instruction runs.
Set/frozenset item order is normalized only for the fingerprint comparison;
membership, ordered containers, graph aliases and every value remain checked.
The earlier diagnostic-only run021104 preserved a selected zero-word archive
and its order-only fingerprint difference; it executed no new word.

The actual selected run is
`runs/persistent-job2-first9-20261104-021453`. Its zero-word `selected.ppst`
SHA-256 is `9734219fe328be1709b89c72b7526543a5dc4a362d7a6506e085a6a8a274066f`.
After nine native reads/conversions/filter updates and result publication,
`pre-request169.ppst` is before the next original H16 command store at080EE04E,
CPU51807277/device100910286, SHA-256
`77da0a7a19b79f7841fe1464beb5ac3f9467d742c5cc0632419a5061fefc81fc`.
Old480 words,164 pending old commands, initial9/deferred3 and the immutable
first four pending new commands remain unchanged. New-job words total9; no
later new-job word is supplied. The next CPU context has own-issued8/consumed0,
global pending producer172/consumer163/result167, MCU ring172/169, BPI849 and
mode byte1. The immutable source-copy manifest reports no changed copied file.

The new input/selection tests pass38 checks with zero skips, including native
nine-read execution, missing/stale/history/width/caller/frame/timing/marker
negatives, no-state-change prospective selection and normal complete selected
archive roundtrips. Configure `OT208_JOB2_FIRST_INPUT_STATE` to the genuine
pre-new-input archive and `OT208_UNLOCKED_FIRMWARE` to the external package.
This capture ends at the actual 169 store. The later phases below retain the
same source history.

## Next native output batch and cancelled-job software end

The next four native MCU command stores169..172 are now independently captured,
with their real next-PC commits. `receive_job_epoch_outputs.py` requires the
actual first nine job2 inputs, the unchanged first-four-output receipt, old480
words, the original164 pending-command history and cancellation receipt. It
checks new-issued8/consumed0, global pending172/163/result167, the mixed old/new
unread FIFO, header generation1 and the exact next BPI prefixes849/854/859/864.
There is no command173 credit and no new input in this slice.

`runs/persistent-job2-second-outputs-20261104-022700/next-boundary.ppst`
is the genuine pre-callback boundary at080F8288, CPU51809946/device100912955,
SHA-256 `9b38b0ed4f3f2467610a9d0c8734fc6acc8a5509e645aaee79ac130ef8d2d290`.
The original code has consumed old164 and reached its end callback through
BLX at0819A8BA: R0/R4=444CC, R1=164, R2=080F8289, LR=0819A8BD. The original
job's target/issued/consumed are164/164/164; new44590 remains8/0. The first
snapshot comparison also records a legitimate native mode-read counter advance
42 to43. Stored original requests, old input receipts and the immutable first
four new outputs are unchanged.

The matching-family C consumer `sub_19A9F0`, lines439229 onward, increments the
job's consumed counter and calls its end callback when consumed equals target.
The exact unlocked bytes are authoritative for addresses:0819A89E updates the
consume index,0819A8AE updates consumed, and0819A8BA invokes the callback. Its
080F8288 body calls the native release routine0819ACEC with allocation pointer
444BC, returns at080F829A, then returns to the dispatcher at0819A8BC. The
reference C at literal F8288 describes a different function and is not used as
that callback's address proof. The observed release call leaves the allocation
header bytes retained; header erasure or immediate heap reuse is not assumed.

`receive_job_epoch_end.py` records the actual entry, release call, release
return and dispatcher return in the epoch's existing forward-declared
`_native_end` field. Each stage binds the original histories, the eight fresh
output receipts, the first-nine input receipt, real frame/registers/code and
clock ordering. An incomplete stage remains incomplete through normal loading;
the observer supplies no callback or guest-memory edit. A retired observer does
not read or modify a later job's context.

The immutable V36-source continuation is
`runs/persistent-job2-native-end-20261104-023200/next-boundary.ppst`,
SHA-256 `7db9a8a53c392709b9f606c63ce5f438062064147a7db87b8214874db35d8334`.
It is before the new job's own first deferred input at0818365E,
CPU51965577/device101068586. The actual software end stages occurred at
device100912955/100912983/100913000/100913032. New-issued12/consumed3,
global pending176/167/result167 and MCU176/172 were produced natively. Saved
deferred parameters are3/360, while current channels are4..7 with gains360.
FIFO581/578, real DTIRQ44, marker43 and frame631 are captured. All prior input
receipts and original commands compare unchanged in this continuation; job2
still has only nine supplied words and eight pending captured commands. Both
source-copy manifests report no changed copied source.

The two new test modules add25 output and22 software-end checks with zero
skips, including native stores/commits/release/return, strict missing/stale/
transposed proofs, partial-entry and complete-state roundtrips, and256 native
no-input continuations. Set `OT208_JOB2_SECOND_BATCH_STATE` and
`OT208_JOB2_OLD_END_STATE` to the genuine archives above. This is software
cleanup after deliberately virtual underflow data. All164 original and eight
new DSP command records remain pending. Physical DSP/RF completion remains
unknown.

## First own deferred triplet

The separate `receive_job_epoch_deferred.py` phase now admits only request168 /
own4's three actual deferred H16 reads. It verifies that the saved3/360 belongs
to the earlier request168 and first batch, while each current channel4..7/gain
comes from its separate actual request169..172. The original native deferred
stack allocation, copied dispatcher/filter, converter/table, callback FIFO,
job and result counters, marker consumption/fresh token, actual DTIRQ pair and
device clock remain required. Other audio-flag branches remain diagnostic.

The immutable first-nine receipt was captured in the actual software-end source.
After the new words advance, the end validator reads that retained receipt and
checks it against request167, the original input context, gain table and actual
timestamp ordering. It never substitutes an earlier live counter value or
recreates a missing receipt. End/source/initial-context/first-four snapshots
compare byte-for-byte before and after this new phase.

`runs/persistent-job2-deferred-20261104-024200/next-boundary.ppst`, SHA-256
`e5e56ef9d5bdc42e984d30561823ce7fa114c6c42946b67a554d4c05d54f630f`,
is before the next own5/global169 read at081835CE,
CPU51965855/device101068864. The original conversion/filter/result publication
executed for own4, moving the global result producer167 to168. Job2 words now
total12, with eight captured commands still pending. All original164 request
records, old480 words, initial9/deferred3 and immutable new first-four/end/
initial-input receipts compare unchanged. The native Arg6 prologue has now
copied current slot3 parameters7/360 for the upcoming immediate batch. FIFO is
582/579; the actual DTIRQ44/marker43/frame631 continue. Copied source changes
are empty. The generic capture's whole-epoch comparison is false because the
latest input receipt intentionally advanced; `phase-proof.json` records the
separate unchanged predecessor comparisons.

The42 deferred checks pass with zero skips, including real three-read
conversion/publication, stale/history/channel/gain/FIFO/timing negatives,
retained-first9 negatives, complete Machine partial-word and completed-triplet
save/load parity. A following unsupported own5 read traps without consuming a
thirteenth word. Set `OT208_JOB2_DEFERRED_STATE` to the genuine pre-deferred
archive in the previous section. The preceding output/end plus V33/V35
regression group also passes151 checks with zero skips. The explicit job2 policy
still names a finite target2740/max8220; that phase's executable prefix is12
words. The following normal pipeline extends the same explicit job2 policy.

## Reusable normal pipeline through the first native credit

`receive_job_epoch_pipeline.py` handles subsequent normal immediate/deferred
callbacks by own-relative request cursors, with164 added only at shared global
FIFO joins. Every word still needs its own accepted native MCU command and
next-PC commit. Actual native issued/consumed/index/limit counters, pending
FIFO contents, result space, MCU ring, constructor/header generation and exact
producer/consumer/copy/table code must agree. Current and saved deferred
parameters each come from their own actual command batch. Every new callback
requires its actual request/withdrawal pair, fresh native marker token and
timing epoch; the parser does not manufacture a clock or request age.

The first following native own5 read captures the still-present completed
first-deferred receipt, including its original timestamp, request, tables,
frame, FIFO and timing proof. Missing older receipts remain rejected. That
first12 receipt, the actual first9 source, the software-end receipt and the
first-four-output view remain unchanged as progress advances. Subsequent MCU
records retain the actual earlier input-progress proof responsible for their
batch. All original and new DSP commands retain their pending state.

Historical table validation is independent of the current triplet's stage or
band. Both bands are checked against the existing native leaf, and a retained
first9 source validates unchanged while isolated later-band3 metadata is
active. The actual continuation also crossed the native band3 transition.
The exact source counter/queue invariants come from the same matching-family
`sub_19A95C`/`sub_19A9F0` producer/consumer algorithms and unchanged unlocked
code windows used above. CPU parsing/conversion/filter/queue work remains
original firmware execution; deliberately virtual raw0 words establish no
physical receiver sample, companion-field meaning, RF success, DSP status,
IRQ, acknowledgment or completion.

The actual run is
`runs/persistent-job2-pipeline-20261104-025400/next-boundary.ppst`, SHA-256
`f8a3e6d5e14a35e70b603fe069755834795e3ce1ced7a7a2662de11f69734a3d`.
It uses one immutable V36 source copy, with empty copy/execution source-change
lists. No new contact or ordinary guest-memory patch was supplied. It executes
own1..547's1641 total test words and captures548 native new commands, then
stops before own548's first deferred read at0818365E,
CPU73614442/device122828555. The original164 pending commands, old480 words,
initial9/deferred3, initial new four outputs, actual software end and initial
input context compare unchanged. The measured220.37seconds include eight
complete checkpoint saves and host work; they are not physical clock evidence
or a renderer/performance benchmark.

At this genuine boundary, new-issued548/consumed547/limit548/issue-index0,
global pending712/711/result711 and MCU712/712 agree. Current channels are
882..885, gains164 and saved885/164. Flags are now0/0, TDMA3006 with its request
disabled;179 request withdrawals remain, the marker count is179 and the
current frame is767. FIFO1123/1122 identifies the actual empty deferred branch.
BPI data writes are3564 with control9/events21/opaque7 unchanged. This branch
has not received a test word. Its native credit release and later548-request
epochs remain diagnostic while their own evidence is checked.

Checkpoints own65/129/193/257/321/385/449/513 retain complete guest state.
The actual own129 checkpoint (384 words/132 pending commands) normal-loads and
passes full CPU/memory/clocks/guest-graph save/load fingerprint equality. The
new pipeline tests pass63 checks with zero skips, including real native nine
reads, conversion/publication, following four stores/commits, word13 partial
and complete-state roundtrips,256 no-input continuations and missing/stale/
queue/timing/table/receipt negatives and normal first548 full-archive
save/load/graph-fingerprint equality. The related output/end/deferred/pipeline
group passes152 distinct checks with zero skips (151 grouped, then the new
actual548 case). Use `OT208_JOB2_PIPELINE_STATE` for the
pre-own5 archive and `OT208_JOB2_CREDIT_STATE` for the actual first-credit
archive.

## First empty-credit triplet and genuine native credit-call boundary

`receive_job_epoch_credit.py` admits just the observed own548 empty deferred
triplet. It checks the real disabled DTIRQ, retained179th request/withdrawal
pair from frame766, later frame767 and actual marker consumption/fresh token.
There is no manufactured new timing request. The copied empty-dispatcher code,
saved885/164 parameters, actual request712/commit, exhausted548 limit, empty
result FIFO, shadow3006 and exact caller/frame remain required. All three
words are separately labelled deliberate virtual zeros; the native conversion
and publication move the result producer711 to712. This supplies no DSP status
or completion and performs no host edit to the native issue limit.

The35 checks pass with zero skips (34 component/native cases, then one full
Machine case). They include stale/width/frame/source/timing negatives,
original three-read conversion/publication, partial-word and completed native
publication save/load parity. The native limit is still548 after publication.
The candidate runs with a coherent frozen V36 core plus six explicit receive
module overlays while unrelated V37 integration proceeds. The manifest lists
those overlays; copied/executed source-change lists remain empty.

The actual continuation is
`runs/persistent-job2-credit-probe-20261104-030700/next-boundary.ppst`, SHA-256
`0bccbcee730a50c051770aaa9243487df8fc897f2a08cb378267beff7582191e`.
It is genuinely before native0819A740 at CPU73936914/device123151027,
with R0=4, observed R1=548, LR=0819BA4F and SP40005C3C. Job2's issued/consumed
are548/548, its limit is still548, both wrap indices are0 and global pending/
result/MCU counters are712/712. The earlier native BPI gap has actually executed:
data3565/control12/events27/opaque9, with its complete15-row last-command-plus-
gap suffix preserved. The original164 pending commands, old input histories,
548 new pending commands, first-four/end/initial-context and saved batch all
compare unchanged. New words total1644.

The raw caller0819BA3C loads the increment from the current job's wrap field,
selects registry4 and calls0819A740. That leaf loads the registry job, adds the
actual R1 argument to its limit and stores at0819A74E;0819A750 then loads the
target and the original code can clamp at0819A756. This capture has not yet
executed that store. No new limit is claimed from the observed argument or
raw addition alone. The next step is an actual pre/store/commit/return receipt
for that native CPU path, followed by independently checked later BPI/output
and input epochs. No job3 or generic hardware success is authorized by it.

The separate CPU-only `receive_job_epoch_credit_observer.py` now records the
actual pre/store/next-PC/exit/return sequence. It binds the exact caller's job
pointer/wrap argument, original and548 new request histories, completed empty
input, real frame/registers, recorded BPI gap and native job/queue counters.
The original CPU writes ordinary RAM. No host counter update or hardware reply
is performed. A missing stage is never repaired from a later limit. The BPI
proof is the captured historical gap, so subsequent native BPI writes do not
rewrite or invalidate that receipt. The completed observer retires without
inspecting a later job context.

The observer passes28 distinct checks with zero skips (27 component/native
cases and one full Machine case), including original native arithmetic/store/
BX return, strict missing/source/order/clock negatives, partial-entry and
completed-return save/load equality. Code observers stamp the current device
clock before the instruction meter; accepted memory reads stamp after that
instruction's meter step. No clock adjustment was made to align those two
different observation points.

The actual result is
`runs/persistent-job2-credit-store-20261104-032000/actual-credit-return.ppst`,
SHA-256 `7d79c20e70e90f4a6bb8aa2a3d3f9674c84cd3ec6189eae1cc8d053a27c8a6f6`.
CPU73936926/device123151039 has the observed native limit1096. Pre/store/
commit/exit/return ticks are123151027/123151034/123151035/123151038/123151039;
no clamp path executed. This value is established by the original actual
store/return, not presumed from the pre-entry argument.

The continuation's `next-boundary.ppst`, SHA-256
`bb77ce610aa7b728cd3eebf0be58c7d86427ba7c21626a9552f53612d4e8e906`,
is genuinely before own549/global713's command store at080EE04E,
CPU74095176/device123309289. The native job has issued552/consumed548/limit1096
and indices4/0, shared pending716/712/result712, MCU716/713 and BPI3570 with
control12/events27/opaque9. The single extra native gap data write and fresh
five-store prefix are visible. All earlier request/input/source histories
compare unchanged and new inputs remain1644. No command549 has yet been
accepted by the new owner. Fresh returned-credit-bound CPU output capture and
the subsequent input epoch are the next unimplemented boundaries.

## Fresh CPU batch and first resumed receive epoch

`receive_job_epoch_after_credit.py` now captures the first four native
commands549..552 after the recorded credit return. It independently validates
the stored old548 input/BPI/credit stages rather than inferring permission from
current RAM1096. The first packet accounts for the actual single extra BPI data
write and its new five-store prefix; subsequent packets retain the absolute
cursor. Native BPI totals3570/3575/3580/3585, each actual store and each next-PC
commit are retained. Partial command549 and complete552 histories normal-load
and pass whole-state equality, including256 native no-input continuations.
The26 after-credit checks pass with zero skips.

The resulting actual archive is
`runs/persistent-job2-after-credit-20261104-034500/next-boundary.ppst`, SHA-256
`0ed9ab65f7c8045da651172e815be4b3cdb7f8590626fda3855be5a0ed507ee6`,
before own549's first H16 read at081835CE,
CPU74254496/device123468609. Issued556/consumed548/limit1096, global pending
720/712/result712 and MCU720/716 agree. Flags are back to0/2, current channels
0..3/gains360 and saved3/360. The actual frame is771/validation772, DTIRQ180
and FIFO1130/1127. Marker consumption remains179; its actual unconsumed
pending request advanced584 to588, superseded404 to408, and producer ordinal
16480 to16588, with accepted barrier16459 retained. Protected earlier request,
input, source and credit histories compare unchanged; new words are still1644.

`receive_job_epoch_resume.py` joins this genuinely renewed epoch. It requires a
fresh actual current-frame request/withdrawal pair after the empty callback,
plus the tracked unconsumed-marker replacements and retained consumption
barrier. It does not assume an immediate next frame or reconstruct a request
from elapsed time. Each resumed sample also needs its own accepted command and
next-PC commit carrying the actual native credit receipt SHA. The normal parser
preserves the original end, first9, first12, empty548 and credit receipts as its
current job/batch advances. Full historical validation runs at accepted CPU
outputs and state load; each sample uses a bounded one-request query and the
recorded credit-chain join.

The26 resumed checks pass with zero skips, including native next-nine reads /
conversion/publication, stale/source/timing/token/credit negatives, and normal
Machine partial-word through following556-command save/load equality with256
native no-input continuations. `OT208_JOB2_AFTER_CREDIT_STATE` points to the
pre-command549 archive; `OT208_JOB2_RESUME_STATE` points to the pre-input549
archive above. The currently supported normal interval extends to own1095,
with its next empty/credit boundary1096 still diagnostic pending actual capture.
No later job or physical DSP/RF completion is established.

## Native audio transition during the second receive interval

`receive_job_epoch_audio.py` records CPU-authored audio activity that actually
coexists with job2. It does not supply an audio reply, sample, DSP result or
interrupt. The pending branch requires the exact six-word native packet at
45BAC, `[0,0,1,0,08184AF9,00020040]`, BB4C0 zero, the copied flag/enqueue code
and the original receive caller/queue guards. The active branch requires the
actual first AFE start, its configuration900 read/reassert and captured VBI838.
Those existing owners remain pending. Their bound callbacks are reused; there
is no reconstructed audio history or additional serialized owner field.

The actual pending boundary is
`runs/persistent-job2-resume-20261104-040500/next-boundary.ppst`, SHA-256
`a6db87064ff2cfb33bd3182128a20965431a8e8da675c2ac3ea894b10c5e26b0`.
It is before own600's deferred read, CPU76334473/device125548586, with1797
words,604 new pending commands and flags2/2. The following actual capture,
`runs/persistent-job2-pending-audio-20261104-041500/next-boundary.ppst`, SHA-256
`ca8ea5d605ff8b5a5a4f0b71ff087d0ff686d7484a5fb37a2d7391a9dad7ac67`,
is before own604, CPU76494473/device125708586. It retains1809 words and608
commands; flags are0/1002. AFE/VBI outputs and the fresh initial playback MCU1
request have executed natively. The already selected initial reply2 is still
unused at this boundary.

This first active epoch has the observed two-entry result schedule rather than
the usual three-entry schedule. Its retained marker193 covers own604..607.
The helper binds that single omitted-marker epoch to the immediately preceding
completed pending-audio input603. It cannot infer eligibility from state10,
repeat the omission in another epoch or edit marker counters. The next capture,
`runs/persistent-job2-active-audio-20261104-043000/next-boundary.ppst`, SHA-256
`590a5fa1b0b7f89352701d94149aaf091929abf42921b153197e1ed40ca9c221`,
is before own608, CPU76654473/device125868586. The three-entry schedule has
returned, words total1821 and612 commands remain pending. The normal join
requires actual completed607, the later native epoch, the same marker193,
matching request/superseded deltas, the retained accepted barrier and a later
MCU producer ordinal. Both transition receipts remain immutable as later
normal batches advance. No elapsed-time estimate creates marker credit.

The actual continuation reaches the second exhausted interval at
`runs/persistent-job2-marker-resume-20261104-044500/next-boundary.ppst`, SHA-256
`5694d9a6942eba354f0037d046d62dda0f6e68e34ec86447c79506008b1ac2d2`.
It stops before own1096's first deferred read at0818365E,
CPU84068045/device145388586. New-issued1096/consumed1095/limit1096, global
pending1260/1259/result1259 and MCU1260/1260 agree. All1096 new DSP commands
remain pending in their output owner;3285 virtual words cover own1..1095.
The original164 requests/480 words, first9/12, original software end, first548
and actual first native-credit receipt compare unchanged. The native initial
playback consumer used its separately approved single reply2 at
device125875451/kernel604 after its actual request/wait; that supplies no
physical audio or DSP execution claim. AFE/VBI requests remain pending.

All four captures use declared immutable V36 source copies with explicit
receive-module overlays and empty copy/execution source-change lists. No new
contact, ordinary guest-memory patch or reconstructed history was supplied.
The239.24-second progress interval includes eight complete checkpoint saves;
it is not a physical timing or emulator-speed claim. Pending, active and
normal-after-omission tests pass12,18 and17 checks respectively with zero
skips. Together with the26 after-credit and26 resumed cases, they exercise99
checks (99 passed together in288.40seconds), including native conversion/publication, unchanged earlier receipts,
strict stale/missing/transposed source negatives, partial-input complete-state
roundtrips and256 native no-input continuations. Two additional genuine1096
boundary cases pass with zero skips in62.93seconds: full normal-archive
save/load graph equality and strict rejection of the next unvisited triplet
without changing prior request/input receipts. Set
`OT208_JOB2_SECOND_CREDIT_STATE` to the final archive above for these cases.
This archive ends before the empty 1096 triplet. The following sections record
the actual publication and credit-call boundary.

## Second exhausted interval: native publication and credit-call entry

The next narrowly checked slice is `receive_job_epoch_empty_credit.py`.
It supplies only own1096's three deliberate zero halfwords, with an intrinsic
disabled default and the already selected finite job2 input policy. The native
empty flag is0/1000, the pending/result/MCU queues are exhausted at their
actual absolute cursors, and each saved gain comes from its own accepted
command. The1093..1096 channels are882..885, with actual gains356. The prior
907/908/316 timing tuple becomes908/909/316 with DTIRQ disabled; no fresh
request or timing credit is invented. Marker315 must follow the real prior
consumption and a fresh eligible MCU producer. The one-entry callback FIFO
must contain the actual deferred/delimiter sequence.

The original deferred three reads, conversion, filter and result publication
execute unchanged. The new receipt retains the complete preceding normal
interval, its actual pending-to-active/omitted-marker evidence, first deferred
receipt and unchanged first native-credit receipt. The immutable first9/end
ancestor validator uses the finite job's total bound; live input eligibility
continues to come from the strict phase owner. Missing intermediate receipts
cannot be derived from current RAM, flag1000 or a later limit. These changes
add primitive receipt data inside existing fields; no archive class field or
native guest-memory patch was added.

The actual continuation is
`runs/persistent-job2-second-empty-20261104-050000/next-boundary.ppst`, SHA-256
`d0c08a1a35d6e2d9ca4aaa7eb6a7d8c9f76308454f618cd7c584e6cb14b630ee`.
It is genuinely before the next native0819A740 call at
CPU84390523/device145711064. Its observed R0/R1 are4/548, SP40005C3C and
LR0819BA4F. The native job has issued/consumed1096/1096 and still has limit1096;
all shared pending/result/MCU cursors are1260. BPI data6306/control15/events33/
opaque11 include the actual next gap. New test words total3288. All1096 new
DSP commands remain pending, and original request/input/end/first-credit
histories compare unchanged. The declared immutable source copy has empty
copy/execution change lists, no new contacts and no reconstructed history.

The final combined41-case suite passes with zero skips in382.53seconds,
including the original native three reads, source/order/timing/code negatives,
partial-word and completed native-publication graph roundtrips. A separate
three-case full Machine/boundary run also passed in226.21seconds. The next CPU add/clamp store and
return have not executed in this capture. Its argument does not establish a
new limit: a fresh append-only native pre/store/commit/return receipt is still
required before any following command/input credit. Physical RF samples,
companion meanings, DSP status/completion and full cold Home remain UNKNOWN.

## Actual second native credit store and following command boundary

`receive_job_epoch_credit_chain.py` appends the actual next CPU credit receipt
in `native_credit_releases`, inside existing job metadata. The original
`native_credit_release` remains unchanged. Entry, pre-store, next-PC commit,
native exit and actual return are separate observations of the original
add/clamp leaf. Each binds the real caller/frame, completed empty input,
1096 accepted commands/commits, captured second BPI gap and first-credit source.
The stored tail also has to match the live immutable first receipt; a valid
historical copy cannot conceal a changed ancestor. Missing stages or a later
RAM limit cannot reconstruct a descriptor. No host ordinary-memory write,
clock rebase, new virtual word, DSP status or completion is performed.

The actual result is
`runs/persistent-job2-second-credit-store-20261104-053000/actual-credit-return.ppst`,
SHA-256 `cb2e22bdd196a10c6db93a2579e48aaee93a881dc188a5053bc52b4525649509`.
At CPU84390535/device145711076, the original CPU has written and returned
limit1644. Entry/store/commit/exit/return ticks are
145711064/145711071/145711072/145711075/145711076; no clamp executes. The
limit is established by those actual stages, rather than by the earlier548
argument or host arithmetic. The trace contains the latest actually returned
tail; a pending tail falls back to the prior completed return. It never derives
a return value from an unexecuted add.

The same run's `next-boundary.ppst`, SHA-256
`3bcc3f851566f62f94591a1ca30977932fa7eb41e027ac1cd825d96631a5f7b3`,
is genuinely before own1097/global1261's MCU command at080EE04E,
CPU84548779/device145869320. Native job issued1100/consumed1096/limit1644,
pending1264/1260/result1260 and MCU1264/1261 agree. The fresh five-store prefix
has executed, giving BPI6311/control15/events33/opaque11. This command has not
yet been accepted by the epoch owner: it still retains1096 pending outputs
and3288 test words. Original request/input/end/first-credit and completed empty
receipts compare unchanged; copy/execution source-change lists are empty.

The credit-chain work passes36 distinct checks with zero skips:32 component/
native/source cases in320.91seconds and the full Machine partial-entry/native-
return graph roundtrip in157.86seconds. These include altered-first-receipt,
missing-stage, stale code/frame/queue/BPI, unobserved-third and retired-observer
negatives. Two additional cases reject a rewound current input budget or last
input tick against the actual sealed empty predecessor (five focused cases,
including three repeated positive/ancestor checks, pass in57.49seconds). The
genuine post-return/pre-command archive normal-loads and passes complete graph
roundtrip equality under these final guards, then rejects the unimplemented
next store without altering spent inputs or accepted request histories; that
case passes in62.89seconds. Use `OT208_JOB2_SECOND_CREDIT_CALL_STATE` for the
pre-entry archive and `OT208_JOB2_SECOND_CREDIT_OUTPUT_STATE` for the actual
post-return next-command archive. The root-owned bounded trace helper passes10 checks with zero skips,
including detached latest-tail, pending-tail and missing-return behavior. The
following CPU-output/input protocol remains strict at this captured boundary;
observing the native1644 store alone has not enabled more virtual inputs.
The matched-credit receive interval below has separate input ownership.

## Fresh request packet and matched second-credit receive interval

`receive_job_epoch_credit_cycle.py` joins the next actual native packet to
the recorded return, completed empty result and second BPI gap. The initial
four commands remain CPU work: their accepted stores, native frames and
next-PC commits are separate records. Their absolute BPI totals are
6311/6316/6321/6326. The original first gap is retained; the second gap is
counted from its actual recorded native-credit source, without resetting a
cursor or treating a RAM limit as permission. Before a new receive input,
only these four outputs are admitted by this slice.

The actual packet reaches
`runs/persistent-job2-credit-cycle-20261104-054919/next-boundary.ppst`, SHA-256
`8ac19f14e566d2ec901e26a4e239a38ac22a36d50d865b9ca571989a42b48b0d`,
before own1097's first H16 read at081835CE,
CPU84708099/device146028640. There are1100 real new pending commands and3288
spent virtual words. Native issued1104/consumed1096/limit1644, pending1268/
1260/result1260 and MCU1268/1264 agree. Flags are0/1002, channels0..3/gains360,
saved3/360 and callback FIFO1681/1678. The actual current request/withdrawal
pair is317, frame912/validation913. Marker315 remains consumed; request725
to729 and superseded409 to413 record four real unconsumed replacements,
with barrier22329 retained and producer ordinal22350 to22458. Earlier histories
compare unchanged and source-change lists are empty.

The resumed parser matches each logical serial to its own actual returned
credit. Historical549..1096 inputs/outputs retain the first1096 limit;1097+
use the separate recorded1644 return. The first new read still needs its own
accepted command and commit, native code/caller/rings, fresh actual timing pair
and tracked unconsumed-marker replacement proof. A later clock, RAM1644 or
retained word creates no credit. Native conversion, filter updates and result
publication remain original CPU execution. The first native-credit dictionary
and the appended tuple remain unchanged as the current input job advances.

Per-output progress retains the matched receipt SHA while excluding the full
receipt roots. The authoritative owner and archives retain every complete
receipt and request. This preserves bounded latest-event projections without
pruning history or claiming a new performance gain. Gain evaluation also uses
the historical request's channel/band: the old own548 gain164 remains valid
while the current native batch has gain360.

The first CPU-packet suite passes27 checks with zero skips, including four real
stores/commits, partial/completed whole-state roundtrips and256 native no-input
continuations. The new resumed-input suite passes31 checks with zero skips in
198.19seconds, including original nine-read conversion/publication, following
four native outputs, both immutable receipt roots and complete-state equality.
The earlier first-resumption/pipeline suites pass89 checks with zero skips in
98.71seconds under the same new source. The CPU-packet suite also passes27
checks under the final matched-credit source in214.03seconds:147 distinct checks
in total, with zero skips.

The actual continuation reaches
`runs/persistent-job2-next-interval-20261104-062005/next-boundary.ppst`, SHA-256
`a3b674c495551680e1a55b303fa8b33dcc1b9eb78c16640e65fe5b78dc6eb03d`,
before own1644 at0818365E, CPU86598768/device167948594. It retains4929 virtual
words and1644 pending commands with all protected earlier histories unchanged.
Nine complete intermediate checkpoints are retained. The elapsed1030.55seconds
include checkpoint saves and concurrent host work; no performance or physical
timing claim is made. The empty1644 callback and next credit remain strict.

A read-only replay from genuine checkpoint1101 captures the exact original
native no-SIM Home setup before this background interval finishes; see
[persisted cold Home acceptance](persistent-cold-boot-evidence.md#confirmed-native-cold-home).
This disproves the earlier implicit assumption that job2 must complete before
Home. Both jobs' DSP requests remain pending at that boundary. No later credit,
job3 input, physical RF result or DSP completion is established.
