# Repository workflow

On 2026-11-04 the user explicitly lifted the commit hold and requested committing
and pushing the previous24hours of work. Group several important, related fixes
into meaningful, checked commits; do not commit every small fix separately.
Commit and push those coherent batches as needed. This supersedes historical commit-pause notes below;
the prohibition on cursor/focus/OS-key automation remains in force.

The user designated https://github.com/TAbdiukov/w5200emu.git as the repository
for all emulator changes. Its default branch is `main` and its remote is `origin`.
Commit and push meaningful groups of related, checked fixes as they finish.
Avoid a separate commit for each minor fix; use checks appropriate to the batch.
Use checks appropriate to the change and honor any user-directed test deferral.
Preserve existing history; do not force-push or discard unrelated user changes.
When a separate work branch is needed, use the `codex/` prefix.

Read README.md for build/run instructions and docs/README.md for structured
device evidence. LG runtime findings are in docs/devices/lg-w5200/runtime-discoveries.md;
OT findings are in docs/devices/alcatel-ot715/. Validate emulator behavior with an
external firmware path; never embed the supplied BIF or compile the reference C.
Keep firmware, handoff/reference inputs, NVRAM, runtime captures, build output,
virtual environments and credentials outside commits. Keep the ignore rules
covering those inputs when adding new development scripts or fixtures.

Record new compatibility behavior and its evidence in docs. Run checks relevant
to each change and include the validation result with the commit. Firmware tests
use W5200_FIRMWARE; without it those checks skip. Do not claim skipped checks pass.

# Bring-up persistence

This project has already worked through multiple firmware bring-ups, including
LG W5200, Alcatel OT-715 and Alcatel OT-756. In that context, an unsupported
write in the Alcatel OT-208 bring-up is a comparatively small, routine blocker,
not a reason to stop at a diagnostic or skeleton. Capture the write, inspect
the supplied binary/C evidence, implement the narrow supported behavior, add
a regression test, and continue toward the firmware-generated GUI and input
milestones. Keep unknown behavior diagnostic until supported; this experience
does not justify blanket success returns or invented hardware behavior.

# Current OT-208 scope

Under the user's delegated Recommended choices, the optional
`voice_audio_off_policy=virtual-preview-end-idle` supplies one full-zero
read following the real MED 1574 preview stop, native queued H16 zero,
and matching MMI or IDLE task and frame. The firmware performs the
original AFE clear. The upper 11 analog bits remain UNKNOWN. Keep the
intrinsic policy strict and retain the preview's own input and stop
receipts through saves. This budget does not authorize another preview
cleanup, another read, successful tuner behavior or physical DSP results.

Under the user's delegated instruction to choose Recommended bring-up inputs,
the unlocked profile selects one virtual full-zero read for the verified
post-voice-zero/queued-VAPDN25 cleanup request. Its physical upper11 bits remain
UNKNOWN; real counterfactual execution disproved full-word convergence. Keep
the input finite, guarded by actual receipts/frame/task/code, labelled virtual,
and separate from the authoritative1F/FFE0 analog mask. Intrinsic profiles stay
strict. This grants no additional read, IRQ, completion, calibration or RF value.

OT-208 HLE uses a global default-allow caller policy, as explicitly requested
by the user. Implemented HLE services are available to every caller unless an
explicit blacklist entry records demonstrated misuse and its evidence. Do not
add caller whitelists or treat an unseen return address as misuse. Keep service
arguments, memory bounds, data ownership and native transport validation;
availability does not implement unknown operations or supply unknown hardware
values. Historical exact-caller restrictions below are superseded for HLE access.
MMIO width, finite virtual-input provenance and discarded-read proofs remain
device behavior requirements, not HLE caller authorization.

The user has shelved further locked/original-image bring-up. Normal launches
of that exact image should render its native startup logo, stop there and
clearly show that the logo is its current support limit. Preserve its existing
evidence and regressions; do not pursue its cipher as the active milestone.
Continue executable bring-up and GUI/input milestones with the explicitly
selected external ALNL1 unlocked package. Keep compatibility policies visible
and narrow; the existing restrictions on invented hardware outputs still apply.
The user explicitly approved supplying the unlocked package's exact clear SECRO
through a guarded compatibility policy, and separately approved reversible
virtual encoding of firmware-created NVRAM records. Keep these policies labelled;
they are not the chip cipher. Unknown/imported ciphertext remains unsupported.
The user also approved explicit virtual analog-board revision0 for unlocked
bring-up. Keep it restricted to verified native identity readers and labelled
as virtual input; the physical revision remains UNKNOWN. Strict profiles must
retain an unknown default. This approval does not permit calibration or RF
results to be fabricated.
The user separately approved an explicit virtual calibration-failure input for
the initial unlocked DSP command7 consumer. Keep it opt-in and labelled as a
deliberate out-of-range test input selecting native failure/cleanup. It is not
a physical measurement, recovered error response or successful calibration.
Other DSP/RF outputs remain diagnostic. The user has lifted the earlier
major-milestone commit hold; commit and push finished, checked coherent work.
The user also explicitly approved the prepared virtual frame-control input.
Keep it guarded by actual native request/caller/state evidence, labelled as a
virtual accepted test value, and separate from physical DSP completion or
algorithm execution. Strict profiles retain their ordinary diagnostic behavior.
The user separately approved virtual battery/temperature ADC inputs for channels
6 and0. The active profile explicitly selects raw684/294, interpreted through
native default conversion routines as about3.802V/25.025C. Publish them only
after an actual native timing request, with fresh epochs and strict unknown
channels. This is a labelled virtual-board policy, not physical measurements,
SAR accuracy or RF calibration. Keep the default ADC policy strict.
The user separately approved the prepared one-byte virtual provisioning-marker
input FF at logical OTP offset0A for the exact unlocked native consumer. Keep
it labelled and guarded; the physical marker and its meaning remain UNKNOWN.
This approval supplies no other unknown security-sector byte, authentic factory
data or assertion bypass. Default profiles retain strict OTP-marker behavior.
The user separately approved the prepared virtual SIM test policy: one guarded
cold-start command readback and one timed no-response failure through the native
SIM interrupt/handler. Keep its command convention and delay labelled as virtual
policy. Physical card presence and chip timing remain UNKNOWN. Other SIM
behavior, including deactivation, stays diagnostic until supported; this is not
permission for generic successful calls or invented card data. Intrinsic defaults
remain strict, while the active unlocked profile explicitly selects this input.
The user separately approved the prepared first virtual SIM shutdown extension:
two exact native command readbacks and one timed shutdown-complete event through
the native SIM handler. Keep it opt-in, labelled as virtual policy, and guarded
by the completed initial failure, actual command stores and exclusive ownership
handoff. Physical timing remains UNKNOWN. This approval does not supply card
data, repeated activation/shutdown cycles or generic successful SIM behavior.
The user subsequently approved the bounded virtual retry extension for exactly
the remaining three initial activation/failure/shutdown attempts. Each requires
fresh native commands, one timed no-response input, one timed shutdown-complete
input and verified native result/cleanup. Keep absolute counters and one shared
diagnostic uncertainty owner; do not reset previous evidence. This does not
permit a fourth additional attempt, ATR/card data or general SIM behavior.
Physical card presence, command readback and electrical timing remain UNKNOWN.
Intrinsic retry defaults remain strict; the active unlocked profile explicitly
selects this bounded test input. The earlier Home-milestone commit hold is lifted.
The user also approved a virtual unresponsive FM interface during unlocked
startup: supply a non-acknowledgment bit only at verified native FM address
probes. Keep each caller/request/waveform guard narrow; later probes remain
diagnostic until their evidence is checked. This supplies no tuner register
data, successful radio operation, physical pin level or calibration result.
Each verified legacy request admits at most seven native attempts and requires
actual GPIO output/direction history for every sample. The separate prepared
generic ID probe allows only its six native attempts after complete legacy
startup evidence. Intrinsic FM defaults remain strict; the active unlocked
profile selects this labelled input. Commit and push finished, checked work
while continuing toward Home and the physical-key transition.
The user separately approved the prepared receive-underflow test input: exactly
nine raw zero halfwords for the evidenced immediate slots0/1/2. Keep every word
labelled as deliberately virtual, including the two companion fields whose
physical meanings remain UNKNOWN. Preserve native conversion, queue/filter
effects and all four pending DSP requests; this is not a physical measurement,
no-signal value, recovered error, DSP completion or successful radio operation.
The active unlocked profile explicitly selects this finite pass. Deferred slot3,
later request epochs and other DSP/RF inputs remain diagnostic until supported
by their own evidence and applicable authorization. Intrinsic defaults stay strict.
The user also approved verified-request reuse of the existing frame-control
test input. The active unlocked profile explicitly selects it. Each repeated
value still requires a distinct accepted native CPU store, a fresh unconsumed
request token and every original caller/state/code/frame guard. No timer,
retained word or generic repeated read can create credit. This remains a
virtual accepted test value, not physical DSP completion or algorithm execution;
intrinsic reuse defaults retain the original one-input limit.
The user separately approved the first batch's deferred receive-underflow
triplet: three further raw zero halfwords at its verified native consumer.
Keep this provider separate from the initial nine words and bind it to the
older first-batch slot3 history, saved channel/gain, completed initial policy,
accepted marker and actual later timing epoch. Native conversion, one filter
update and queue write remain firmware work. Physical companion meanings and
radio measurements remain UNKNOWN. This finite provider does not authorize
later inputs; intrinsic deferred-input defaults are off and the active profile
selects it separately.
The user subsequently approved the bounded receive-job underflow continuation
for logical requests 5..2740 of the single identified native job at 444CC:
at most 2736 additional deliberately virtual raw 0/0/0 triplets, or 8208
halfwords. Keep this a separate explicit policy requiring both finite providers
to have completed. Every word still requires its actual historical MCU command,
native job/queue/caller/code state, historical channel/gain provenance and fresh
timing/marker evidence. Native conversion, filters and queues remain firmware
work, and every captured DSP command remains pending in its owner. No physical
sample, no-signal meaning, companion semantics, radio success, DSP result/status,
acknowledgement, IRQ or completion is established. Intrinsic defaults remain
strict; the active unlocked profile selects this separately approved test input.
The terminal callback shape remains unvisited and UNKNOWN: stop diagnostically
if it differs from the guarded context. This approval supplies no later job,
generic receiver behavior, assertion bypass or Home/key acceptance.
The user separately approved the prepared single virtual initial audio-start
reply2 after a fresh native request and first wait are verified. The active
unlocked profile explicitly selects playback_ack_policy=virtual-initial-ack;
intrinsic defaults stay strict. Preserve the exact MED iteration1/task/frame,
continuous MCU-store provenance and native sleep guards. This is a deliberately
virtual reply, not physical DSP execution, sound, samples or recovered timing.
No later status reply or other DSP operation is authorized. Missing request
history remains diagnostic; do not reconstruct a request or its age to make a
paused run eligible. The earlier paused object's missing history stays rejected.
The user has revoked desktop/cursor automation. Continue implementation,
tests and headless firmware execution without desktop input or focus control.
The user separately approved the bounded first WT stop-service test policy.
The active unlocked profile selects wt_stop_policy=virtual-first-stop; intrinsic
defaults remain strict. Supply at most seven guarded source31 notifications
and 42 exact H16 test reads for the first continuously observed native playing-
stop request only: virtual status/quiet lanes0, notification19, six control2
reads followed by one ending-token-guarded control0. These are deliberately
virtual conventions, not recovered DSP timing, playback, samples or physical
completion. Preserve the actual request/store/caller history, native producer,
ring progress, code and predecessor checks; never reconstruct missing history
or repair an invalidated paused request. The CPU must execute the original
IRQ/HISR/task, command3, queued audio-off and end-handler paths. This approval
does not supply an eighth event, another stop, restart, later DSP/AFE result,
ordinary-memory patch, callback shortcut or host-key/UI acceptance. Keep later
unknown essential behavior diagnostic and continue headlessly.
The user separately approved the bounded first Wood_mid keypad-tone start
policy: one guarded virtual idle0 at081880E6, followed by one virtual2 only
after a continuously observed fresh MCU1, its authored1 poll and the actual
native Sleep2 call/return. The active unlocked profile explicitly selects
keytone_start_policy=virtual-first-keytone-start; intrinsic defaults stay strict.
Preserve old spent inputs, control ownership, caller/task/frame, native wait
and continuous-write guards. This supplies no sound, physical DSP completion,
IRQ, later playback input or fabricated request age. Unknown intervening
operations remain diagnostic. This approval does not lift the commit hold.
After the current physical-key test, the user requests migrating OT-208 to the
existing unified host UI, then using resumable save states to accelerate
development. A state must restore CPU, memory, device clocks and complete native
request/ownership histories and spent input budgets together. Rebuild host
callbacks and native hooks; reject incomplete or incompatible archives. This
does not authorize additional virtual hardware replies or reconstructing missing
history from diagnostic RAM/JSON exports. Keep the commit pause and prohibition
on cursor, focus and OS-key automation in force.
The user separately approved the bounded second WT playing-stop policy: one
continuously observed second native request, at most seven guarded source31
notifications and42 ordered H16 virtual test inputs. Keep this a separate owner
with the original first-stop7 and keytone2 records/budgets untouched. Its six
control2 inputs followed by one control0 are labelled virtual conventions;
native ISR/HISR/task/ring/AM/end-handler code must execute unchanged. This
approval supplies no physical sound, DSP execution, third stop, next keytone
reply or generic hardware completion. Preserve exact fresh pre/store/commit,
active Wood_mid asset, null-channel and queue/caller/history guards; legacy
states already after the producer cannot reconstruct a missing token. Keep
later unknown cleanup/start behavior diagnostic. No commits or desktop input.
The user subsequently asked to keep working while they nap and to make the
Recommended decisions when a user prompt would otherwise be required. For this
continuing bring-up, proceed with concrete, tested, narrowly guarded virtual
compatibility policies under that delegated choice; record each selection and
its scope/evidence. This does not permit generic success returns, unlabelled
hardware results, lost request histories, guest assertion patches or claims of
physical accuracy. Keep investigating and testing each new blocker. The commit
hold and prohibition on cursor/focus/OS-key automation remain in force.
During ongoing development, implement measured performance improvements as well
as bring-up fixes. Consult the OT-756 implementation for applicable techniques.
Preserve native behavior, exact access widths, diagnostics, guest timing and
complete save-state histories; measure improvements with comparable runs.
Under the user's delegated Recommended-decision authority, unlocked bring-up
now selects the bounded second keypad-tone start policy: one exact idle0 and
one start2 after its fresh native pre/store/commit, authored1 poll and actual
Sleep2 call/return. Keep the initial reply1, first-stop7, first-keytone2 and
second-stop7 histories/budgets unchanged. The new two inputs are deliberate
virtual conventions, not sound or physical DSP execution. Unknown intervening
queue/output phases must be captured and supported separately; never rebuild
missing request age or bypass an assertion. Intrinsic defaults stay strict.
Under the same delegated Recommended-decision authority, unlocked bring-up now
selects one bounded third WT stop for the continuously observed native request
after a short released End from the native *1 editor. Supply at most seven
guarded source31 notifications and42 ordered H16 virtual test inputs, retaining
all old1/7/2/7/2 histories and budgets. The CPU must still execute native
ISR/HISR/task/ring/AM/cleanup/state2 paths. This is not physical sound, DSP
completion, a fourth stop, later playback input or a patched assertion. Preserve
fresh pre/store/commit provenance; intrinsic profiles remain strict. Keep the
commit hold and prohibition on cursor/focus/OS-key automation.
Under delegated Recommended decisions, the explicit unlocked profile also
selects the finite third Wood_mid keytone convention: one idle0 at the verified
native E6 consumer, then one start2 only after continuously observed fresh
pre/store/commit MCU1, its authored1 poll and actual native Sleep2 call/return.
Keep earlier1/7/2/7/2/7 histories and budgets spent. The fourth programming job
and fresh AM enqueue/dequeue must have executed unchanged; unknown intervening
queued power outputs require separate evidence and regressions. This supplies
no sound, physical DSP completion, fourth tone reply, generic repeated input,
missing-history reconstruction or assertion patch. Intrinsic defaults remain
strict. The commit hold and desktop-input prohibition remain in force.
The user now requests continued executable milestones: native *#06# display,
an explicitly virtual local SIM, audio, applicable host interfaces, durable
phone storage and native virtual shutdown. This authorizes labelled local test
SIM data and host audio/persistence/interface implementations, with each native
request/transport and resulting UI behavior verified. Do not claim cellular
service, physical DSP accuracy, recovered subscriber secrets or the chip cipher.
Prefer reusable per-request protocols over numbered one-off key continuations;
retain separate request histories and finite budgets for every epoch. Continue
evidence-backed investigation and appropriate tests, use save states, and apply
measured optimizations informed by OT-756 where applicable. The prohibition on
cursor/focus/OS-key automation still applies; the commit hold is lifted.
