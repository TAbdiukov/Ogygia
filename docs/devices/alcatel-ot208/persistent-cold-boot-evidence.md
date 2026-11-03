# Cold reboot with native persistent storage

Cold execution of the genuine Home storage container reaches the original
native no-SIM Home setup and frame. Native protected-file readback and
same-byte updates are confirmed, together with complete-state restoration.
The intermediate request/receive boundaries below now have guarded support;
the final native Home acceptance is recorded at the end of this document.
No settings-change persistence or physical cipher is claimed.

## Input and source consistency

The external input is
`research/persistent-home-native-20261103/phone-storage.json`,50,152 bytes,
SHA-256 `eeeb4fceeab81f191cf809c2bf3e4ff47d2da48000a170468e5c4c41f4618409`.
It contains nine actual native NOR sector deltas and four protected blocks
for two native paths. [Persistent storage](persistent-storage.md) describes
the coupled container and the prior genuine Home export.

The cold run uses a new `OT208Machine`, actual clocks0/remap0 and
`OT208PersistentStorage.restore` before the first instruction. Its mapped
filesystem volume equals the restored ARRAY; the initial codec has four
registered blocks/two paths but zero encrypt/decrypt counters. Only semantic
storage ownership is restored. No CPU, RTOS, request age or spent peripheral
input history is imported from a warm archive.

The run selects the existing explicitly approved unlocked no-SIM startup
policies and `audio_cycle_policy=strict`. It adds no key contact, RF sample,
DSP result or hardware completion. The ordinary boot power contact remains
firmware-driven and is released after the native first frame.

To isolate this long run from concurrent repository development, source,
profile and the native observer helper were copied into an external source
directory. Before/after copy hashes agree. The process imports that immutable
copy, including the complete actor/state registry, before execution. Final
hashes show no frozen-source changes. This is not a claim that the live
repository stayed unchanged while other bring-up lanes continued.

## Actual native record consumption

`runs/persistent-cold-home-20261103-233148` contains the cold trace,
`fresh-restore.json`, `proof.json`, native RAM exports, frame and source
manifests. The exact external image SHA-256 remains
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.

The original native reader invokes the security transport for
`Z:\NVRAM\NVD_DATA\ST33A000` and `ST33B000`, both at caller081F5FBF.
Each read has record size1898/packed stride1900, seed3138633216,475 output
words and two source-only trailer writes. Each consumes the registered
update ciphertext hash
`405352ce8df4f393166b2a69795b9a342875fc78f51c5ea9192574b7fae85d6b`
and produces plaintext hash
`c07d6f7bc3ddac94a8ecc681b478b02a62bec82a4e8e7e4adc7ba60c9c24baa3`.

Both existing virtual codec read/transform/checksum operations complete.
Native code subsequently invokes two update/encrypt operations at081F6387,
with the same plaintext/ciphertext hashes. Final counters are decrypt2 and
encrypt2; no pending codec operation remains. The four original registry
rows/two path geometries are retained, the complete native ARRAY is unchanged,
and the original durable container hash is unchanged.

These are actual native file paths, transport calls and completed word
streams. The existing reader code fingerprint and ordinary caller/frame/
path/extent guards remain active; filesystem calls and checksum branches
are original firmware. The public reversible encoding remains a labelled
compatibility policy. Hardware cipher execution, cryptographic security and
subscriber authenticity remain unknown.

## New initial BPI prefix boundary

The first cold run stops at080EE04E, CPU47349347/device94189321, before its
first command3 can be accepted. `DSPRuntimeRequestCapture` still has zero
requests. Its previous formula expected ten aggregate BPI data writes; this
native startup has nine. A second fresh replay creates the coherent pre-store
archive
`runs/persistent-cold-bpi-boundary-20261103-233530/pre-command.ppst`, at
CPU47349346/device94189320, SHA-256
`df58af11fef2107931302e215338074eb76a356e3dbe726c0257e1eeb88d64f1`.
Its full trace includes every BPI store with the native PC.

The nine writes consist of four actual immediate-output stores of zero at
802300AC, followed by the new five-slot receive prefix. They are not nine
receive stores. The complete startup ledger has39 entries:9 control,
21 enable and9 data writes, with7 reserved-enable payload captures under
the existing opaque guard. No counter is reset or reduced.

**CONFIRMED raw:**0819278A writes CON F;081927B6 writes the immediate
zero.080E580C/12/14/18 authors CON E and enable FFFF/FFFF/3FFF.
081985FA/602/60A/612/620 authors the five current slots0/1/2/3/35 with
values0/48/48/0/0. All accesses are H16. The existing digital BPI model
supplies no RF result or automatic event.

**Supporting original decompiler C:** `sub_1929D0`, lines431559–431579,
selects CON F; `sub_192A1C`,431583–431592, authors the enable configuration;
`sub_192A50`,431596–431599, authors the separate immediate latch;
`sub_198B9C`,437222–437235, authors the five parameter slots. The supplied
C is read as evidence and is not compiled. Native Thumb instructions provide
the exact selected-image widths and addresses.

The new CPU-output proof checks the complete bounded startup ledger, current
five-row suffix, independent counters, fresh job/request0 context and native
code. It seals the actual absolute baseline in the first accepted request's
flat metadata. Each later request requires five fresh stores from its retained
cursor. An evidenced credit gap still requires its separate one immediate
write plus five fresh receive stores, with the original code/job/history
checks. Its independent control/enable totals derive from this sealed first
ledger. The previously supported first-total10 path retains its original
records and proof shapes.

This is request/output provenance, not a new hardware input. Existing pending
commands, finite underflow conventions, unknown RF meanings and result/IRQ/
completion diagnostics remain unchanged. Missing rows, altered masks/counts,
replaced anchors, other jobs and unproved gaps remain diagnostic.

## Save-state omission discovered by the replay

The original V25 pre-store archive loses `BPIRegisters.output`, because the
shared graph classified every attribute named `output` as a host resource.
The raw pre-store proof has actual immediate0 and its real store history;
normal restoration of that old archive has unknown `None` instead. The new
initial-prefix guard rejects this incomplete authoritative value.

V27 now explicitly preserves this guest scalar. Older exact formats retain
unknown `None`; they cannot import a reconstructed zero. A fresh V27 reset in
`runs/persistent-cold-home-v27-20261103-234730` saves a genuine pre-command
archive at the same CPU/device boundary, SHA-256
`6a49ac84a09b230b8e9fc2a0c47bfa967cece89fc9162d3a644fba3e9d0afced`.
Normal loading preserves its actual zero, then the original H16 command store
passes with nine BPI writes. The focused group passes35 checks with no skips,
including full Machine routing and complete-state roundtrip. The original
request/second-batch/job/credit-gap group passes243 configured cases without
skips. No live scalar or request history is inferred from diagnostic exports.

## Native callback FIFO and current timing context

The same live V27 run accepts four fresh commands, then encounters the first
deliberate receive-input boundary at081835CE. Its coherent replay archive is
`runs/persistent-cold-underflow-boundary-20261103-235019/pre-underflow.ppst`,
CPU47479476/device94348714, SHA-256
`4939738af5c3b0ed245a9a3302b712496a2261c23101125be534c7e8e4b61e11`.
All four commands remain pending and no receive word has been supplied.

This path disproves another absolute startup assumption. B9E3C/B9E40 are
native callback FIFO producer/consumer, not timing counters. They are414/411,
with three queued records, whereas the original empty-volume boot had291/288.
Original C `sub_EBB94`,254368–254379, enqueues at
`B9E44+8*(producer&15)`. The copied ARM dispatcher `sub_27DF0C`,
599603–599633, increments consumer before invoking the callback. Therefore
the actually consumed arg6 entry is slot10/B9E94, and the queued first-batch
deferred arg3 entry is slot13/B9EAC. Native caller/code and queue evidence,
not a new literal counter allowlist, establish these roles.

The unchanged receive/conversion helpers do not consume inherited high
registers R8/R9/R11 as arguments. The first new input instead verifies the
real interrupted IDLE control block29798 and its retained frame pointer,
then seals the actually observed inherited values across the finite pass.
All meaningful operands, slot/mode, saved returns, code, original four
request records, channel/gain, queue/filter progress and null result history
retain their original guards.

The real first-input frame is589/validation590, with the second native DTIRQ
request/withdrawal pair at positions2/3 in that frame. V28 seals this actual
frame and FIFO source only when the first approved zero is supplied. The
remaining eight words require that same sealed source/frame. The original
empty-volume branch retains its known fixed677/676 context. No clock or
request age is rebased. Exact older archives can add only an unissued `None`
descriptor; already issued new-context words without their receipt reject.

The new initial group passes27 cases with no skips, including all nine
original native reads, conversion/filter/queue code and complete state
roundtrip. Original initial-underflow79 and BPI-state7 cases also pass without
skips. The live integrated continuation reaches
`runs/persistent-cold-first-nine-20261104-000404/pre-deferred.ppst`,
CPU47487920/device94508586, SHA-256
`c06583590ae6b223955f9bb14bb1d400af194e39b463d817158ea668ba64f904`.
Its first nine test words, native three filter/result updates, second guarded
frame marker and eight real pending commands are complete. The first four
request dictionaries remain unchanged; the deferred input budget is unspent.

The deferred extension derives current FIFO417/414 and frame590/validation591
from that initial receipt. It verifies the actual DRVHISR control block1FB48,
HISR magic/name and retained stack/frame, with first R2 tied to the consumed
FIFO cursor. The original native reader, saved first-batch channel3/gain168,
fresh third timing pair and second marker must all agree. No new state field
or budget is needed. Its24 new checks and125 original deferred checks pass
without skips, including original native three reads and their own fourth
queue/filter result and complete-state restoration.

## Full fresh reboot: bounded native cancellation stop

The full fresh run in `runs/persistent-cold-to-home-20261104-001146` starts
again at clocks0 with the original container and one immutable source copy
containing these tested guards. It executes initial9, deferred3 and151 further
native triplets, with453 continuation test words. It then stops at0818365E,
CPU51485578/device100588587, before logical result156 receives any word.
All160 captured DSP commands remain pending. The latest complete checkpoint
is `checkpoint-050171854.ppst`, SHA-256
`c9cd835186d24d67e89455a299f258bd916a00bd72b2b8548bb220e40fb5d881`.

This is a material native job transition, not another absolute-counter
substitution. The original job444CC retains its callbacks/wrap548 but native
code changes its target2740 to its already issued count164. The active slot
and credit pointer subsequently identify a separate job44590, whose callbacks,
wrap548 and target2740 are initialized with zero own counters. Neither
post-cancellation inputs nor inputs for that new job are admitted by that
strict run. The separately tested continuation below observes the actual
cancellation before admitting only existing old-job tokens.

A read-only replay captures the cancellation entry at0819A91C,
CPU51370068/device100473077, with R0=4/R1=0 and original target2740:
`runs/persistent-receive-cancel-20261104-001639/pre-cancel-entry.ppst`, SHA-256
`95014aebb289d57cb21c4028f48da4fa220691af6d7f26453d174d84b2e9676c`.
A separate replay observes the actual STR at0819A936 author164 to444DC and
stops at its next instruction. Its `post-cancel.ppst` SHA-256 is
`822c2388dc55a6b4e4aefb1fb3f72b62d6329d307b78158381b73f878ea7f24c`.
Both preserve complete original histories; neither imports diagnostic RAM.

Raw0819A91C..942 clears the registry slot, optionally marks discard only when
argument1 is1, copies `issued` to `target`, and invokes the end callback only
if consumed already equals issued. Original C `sub_19AB14`,439286–439305,
corroborates this cancellation/drain behavior; `sub_F46E4`,264592–264603,
corroborates the observed caller's cancel4/0 operation. The observed R1=0
does not skip the remaining in-flight software drain or complete a DSP
request. No cancellation, counter, callback or target is patched by the host.

## Observed cancellation and bounded in-flight drain

`NativeReceiveJobCancellation` is a CPU-only observer. It starts at the genuine
entry above, then requires the actual word store clearing45860 at0819A92A,
the actual target164 store at0819A936, and next-PC0819A938. It seals the old
160-command prefix, initial9/deferred3 receipts,453-word continuation prefix,
native job/FIFO, caller/frame and real chronology. A held target164, a
post-store archive without the entry, or a missing store cannot create a
receipt. It supplies no sample, IRQ, DSP reply or callback. Completed receipts
retire and never rearm.

The first integrated capture from that genuine pre-entry is
`runs/persistent-cancel-pre-drain-20261104-003837/pre-drain.ppst`, SHA-256
`87cc63029f1fdb2c666753b5119960d9ecadcd357a3537f69bec8a4c62e223e1`.
It is before logical156 at0818365E, CPU51485577/device100588586. All earlier
input histories and160 pending commands are unchanged. The remaining approved
old-job words require that committed receipt, their own historical command
tokens and every existing conversion/filter/caller/timing guard. The cap becomes
the native already-issued164; it never creates another job's input credit.

Native outputs161..164 then execute, while original logical156..159 consume
their existing zero-triplet convention. The next boundary is
`runs/persistent-original-job-drain-20261104-004304/pre-mode1.ppst`, SHA-256
`5454cdad324e16a5f7798ccdde6479afad25468e5042fa65e760f7aa99c007b5`,
CPU51490178/device100593187 at080ED02E. The original job now has465 continuation
words and164 actual DSP commands, all still pending in their owner.

That H16 access is the existing same-word OR1 path at5800037A. The first
opaque owner had not issued. Raw080ED01C..03E reads the word, sets bit0 and
stores it back; native080EFBB2..B4 and08196AF8..AFC discard the scalar before
the protected register is released. The added entry guard binds the completed
cancellation, all164 output tokens, the precise old-result FIFO position,
current interrupted MMI task/frame and unchanged saved caller chain. Inherited
R2/R3/R7/R8/R9 are unused by that leaf/caller and are sealed, then checked at
every step. Both real store observers must execute. Only bit0 becomes known;
the other15 bits remain unknown and an ordinary full-word read still traps.
This changes no physical DSP result or prior echo history. The original native
all65536-source-word convergence test remains green.

The scheduler subsequently queues the replacement job's first four MCU work
items while the old tail is still unread. A coherent boundary records that
mixed FIFO in
`runs/persistent-cancel-mode1-drain-20261104-004703/pre-drain160.ppst`, SHA-256
`87aefa7a040b2af524444f31f1dc4d27daa07f748a0083dfc5fd21cf666919ad`,
CPU51645577/device100748586. Global producer168 contains old job entries
159..163 followed by four new job entries164..167. The old job remains
issued164/consumed159; the replacement has issued4/consumed0. Its commands
have not been accepted by the DSP-request capture. The drain guard verifies
that exact old-first unread prefix and one queued new batch; it gives no new
job any test word and keeps the old command owner capped at164.

The checked native continuation reads old logical160..163, producing477
continuation words in total, then stops before the replacement's first command:
`runs/persistent-cancel-newjob-boundary-20261104-005056/pre-newjob-command.ppst`,
SHA-256 `d61a76d76271115a6bb313b6c5485bb01b24ca60e6078a397f46f2eaa2737506`,
CPU51647337/device100750346 at080EE04E. All164 original commands remain
pending. No new-job command or input is accepted, and the original logical164
triplet has not been supplied. Removing the observation hook reaches the
ordinary diagnostic for replacement command165. No request age, prior receipt,
queue cursor or pending status is reconstructed.

The three new regression files cover43 cancellation/complete-state checks,
39 old-tail/mixed-FIFO checks and29 cancelled-context OR1 checks. Together with
the25 original OR1 checks,136 pass with zero skips. They include actual native
stores, reads, result publication, partial-word ownership, whole-state
roundtrips, deterministic continuation and missing/stale/changed proof
negatives. External fixtures are selected with `OT208_UNLOCKED_FIRMWARE`,
`OT208_RECEIVE_CANCEL_STATE`, `OT208_RECEIVE_DRAIN_STATE`,
`OT208_RECEIVE_MIXED_DRAIN_STATE` and `OT208_CANCELLED_BIT0_STATE`.
The original runtime-request, second-batch, finite-job and BPI credit-gap
groups also pass243 checks with zero skips under the frozen production slice.
The captures use immutable external source copies; each execution manifest
records no changed copied source and no guest patch, new contact or imported
diagnostic history. V31 archives retain the cancellation root; exact older
archives gain only an unissued observer, preserving V27 BPI output and V28
cold-receive receipts. Selected V30 shutdown states retain their complete
separate input/AFE histories when loaded through V31.

At that intermediate boundary the native no-SIM Home checkpoint was not yet reached.
The subsequent [separate replacement-job output owner](receive-job-epochs.md)
records four real native commands and their next-PC commits, then allows only
the last original triplet to consume its existing approval. The coherent
`runs/persistent-job2-first-input-20261104-012028/pre-new-input.ppst` archive
is at CPU51805875/device100908884 before global165's first input. Original
continuation words total480; all164 original and four replacement commands
remain pending, and the replacement input budget remains zero. Its SHA-256 is
`5314a31e49c83846ef1e46dc11e90a79040c9e6b1064a5458afe169b9f884a6d`.
No replacement-job word or terminal callback is established by this capture.

These intermediate captures establish durable native bytes/ownership, actual
protected-file reads/checksums and same-byte updates, the original-job prefix,
observed cancellation and bounded old in-flight drain through164. Subsequent
guarded replacement-job inputs and cold Home are recorded below. Changed-setting
persistence and the separate post-shutdown storage seed are distinct acceptance
work. Desktop automation remains disabled.

## Confirmed native cold Home

The genuine cold-reset lineage from this document reaches the stock read-only
`NoSIMReadyCheckpoint` at0801C642, CPU85606503/device146927044. The complete
archive is `runs/persistent-cold-home-ready-20261104-064428/cold-home-ready.ppst`,
SHA-256 `3fad602662a7ce7ba40888fa70efd5d97cce6dd531f342b80c8685c67a6a2e59`.
It replays the genuine complete pre-ready own1101 checkpoint; no diagnostic
RAM/JSON, request-age reconstruction, guest patch or new contact is imported.
The source copy is immutable V36 plus fourteen declared receive-module
overlays. Copy/execution source-change lists are empty.

All17 original checkpoint guards pass: exact native boundary and setup code,
36E5/36E5 screens, entry/exit and softkey handlers, keymap/Star conversion and
handler, native keypad registration/unmasking, empty key ring, released cache,
no pending contact IRQ and native128x128 frame. There are zero native key
callbacks and just the two released boot contact edges. Setup code SHA-256 is
`23cda3b2b7bfccbb55e7522f1af2926e9325dfb5467ce40ab1ff13e270d0e805`.
The observer writes no guest data, supplies no input, forces no IRQ and advances
no clock. The ordinary continuation before it still supplies separately
labelled virtual receive-underflow words under its already selected policy.

The actual native frame visibly reads **Plaats SIM / Opties / SOS**. Its source
is59CE0; raw RGB565 SHA-256 is
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`,
and decoded RGB SHA-256 is
`723ab9a92cf111cb722d0fcadbfd6325f212fef15d115a93cfb06e9ecd21b290`.
Native RAM, recorded raw/RGB and the PNG agree byte-for-byte. The saved security
codec has four registered blocks/15200bytes and completed two native decryptions
and two native encryptions for ST33A000/ST33B000. Its physical cipher remains
UNKNOWN; this is the explicitly labelled virtual encoding policy.

**DISPROVED:** completing the background RF job is required before Home.
At the exact native Home boundary, job2 has3357 spent virtual words and1124
actual commands/commits, all still pending in its DSP-output owner. The original
164 commands also remain pending. Neither job is stopped, skipped or marked
physically complete. Original histories and both real CPU credit receipts
compare unchanged. [Replacement-job evidence](receive-job-epochs.md) describes
the finite request/credit/input joins. The later independent continuation reaches
pre-own1644 with4929 words/1644pending commands; it was background work, not a
prerequisite for the Home proof.

`test_ot208_persistent_cold_home.py` passes six checks with zero skips in
122.32seconds using `OT208_PERSISTENT_COLD_HOME_RUN` and the external unlocked
image. It checks the exact checkpoint, native RAM/PNG, protected-record calls,
pending background jobs, full archive roundtrip and256 native no-contact steps,
plus exact native-pixel projection through the dummy-SDL shared adapter without
guest execution or contact publication. No physical keyboard, physical radio,
DSP execution/completion, changed-setting or post-power-off reboot claim follows
from this first Home-container cold reboot.
