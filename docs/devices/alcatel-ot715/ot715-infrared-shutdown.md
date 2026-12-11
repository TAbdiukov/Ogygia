# OT715 power-off after Infrared and a completed C cue

## VERIFIED OBSERVATION — reported second-hold trap

On source revision `a636cb4`, native Infrared activation followed by held C
to Home and another held C reaches the reported observer trap at
PC03CD85E4, tick21898:

```
OT715 prestart setup lacks its original new-row action6 arm
```

The external original image is six MiB, SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The diagnostic run resumes a current-source checkpoint made by a fresh native
SIM boot and Tools109 Infrared activation. It waits for the original activation
notice timer to return to Tools, without shortening the Infrared expiry timer.
The first physical C hold is17975→19912; native Home is captured at20412.
The second hold starts20412 and reaches the trap at21898. Runtime source hashes
remain unchanged, and no guest registers, sound flags or protocol results are
injected to manufacture the failure.

The initial `native-two-holds-v1` attempt held C while popup1599 was visible.
That press dismissed the popup, and the long event left the phone on Tools.
It completed a cue but never reached the second hold; its40000-slice budget
exhaustion is a harness failure, excluded from the reproduced trap.

## VERIFIED OBSERVATION — valid later setup without its publication witness

The first C cue is generation1/request1. Its original START, CONTROL, DATA,
B7, acknowledgement, STOP, RELEASE and cleanup each complete once, with no
cancellation, pending work or output error. It produces2999 mono PCM frames
at unity capture gain, SHA256
`f9321fda77da6b4d5366d9b6d6bdcebc628f47f33f0e25dc338c78b695dd7ca6`.
Its immutable generated source is `0300027a3f043e00`, accepted audio owner is
`(1,1)`, and the existing seed is2654406892. This is emulator output from the
existing approximate C model, not a new hardware measurement or listening
result.

Original completion code at03C0469C advances request1→2 at19939. The second
C packs row generation2. At21889, original03C034EE publishes its2A09 node
0300BB64, with request2, timebase5000 and the same generated source; the send
returns zero at03C034F2. A separate native1905/2A08 cancellation at21890
changes global format0307EBE1 to01. The setup receiver at03CD8646 nevertheless
correctly stores format3/request2 in its driver cache before the arm boundary.

Infrared closes normally before that boundary: the native close request runs
at21861 and03C1F26E at21864. UART CR becomes78, enabled/Infrared become false,
and no UART access is blocked. This close is not the inactivity-expiry callback.
RF owners29/30/31 are also retired, with zero handle rows and one completed
native RF reset. Audio/radio clock flags03094FA4 and total0307EB6C are00/00.

At03CD85E4, task1B20, SP030715FC, original callers, state01/01, action6,
deadline0AB4 and balanced preceding cue ownership all pass their checks.
Action6/7 flags remain00. Original03CD8624 setup clears them; this boundary
is after the enqueue helper returns but before03CD85F4 arms action6. The
raw enqueue helper does not write those flags. No Infrared-specific action
flag or clock exception is justified.

## STRONG DEDUCTION — first-row-only publication loses the second owner

Before this repair, `key_sound_prestart.publication()` observes only packed
generation1, and its validator assumes the first row. Generation2 gets no retained
publication, although original firmware publishes its normal2A09 message.
The already retired RF path in `setup_armed()` requires precisely that native
publication owner. Its clock-or-retired-owner predicate fails; the other
original arm predicates pass.

The arm check dates to `751e4a28`; the witnessed retired-RF route was added
in `a620aadd` for the first observed C setup. This is a missing later-generation
ownership transition, not evidence that Infrared should alter sound flags or
that the observer should ignore this call.

## Repair — retain the completed cue and its actual new publication

Later C publications retain an optional typed predecessor witness. It requires
positive, balanced natural START/CONTROL/DATA/B7/ACK/STOP/RELEASE/cleanup counts,
a matching row generation, and the latest accepted C source, terminal unit,
allocation, cursor, virtual epoch and synthesis seed. Canceled, skipped,
superseded, partially consumed or updated predecessors do not grant this new
ownership. The witness does not reread freed ring memory or depend on host
render success. The earlier first-row publication keeps its seven-field schema.

The new row follows the proved natural row baseline. Its request ID comes
independently from the live shared counter: original03C034E6/E8 copies0307EBA7
into node+1B, and03CD8644/46 later copies the queued byte into03098733.
Publication observes that live byte; successful return, queued consumption and
archives retain the original node body even after the counter advances.
Other endpoints may consume request numbers between C cues. Prior C counts
therefore do not predict the next request ID.

Candidate and published phases retain the exact prior natural baseline.
A consumed setup may keep that baseline or prove the specific newly accepted
START, with its owned packet, staged source words, seed and transmit deadline.
Jointly increasing lifecycle counters cannot stand in for that transition.

The same witness survives original prestart setup, cancellation and the delayed
compound wake/RELEASE. Saved phase and cancellation/release counts must match
the actual reservation and completion. The later A307 file wake can retain
this completed preceding C history while still checking its original canceled
request, RF retirement, actual counter, driver cache, staging and sources.
Its retained origin schema is unchanged. This extends the existing
[file-counter repair](ot715-game-exit-shutdown.md), whose first-key capture
had no preceding generated-key playback.

Native action flags, clock ownership, original code checks, cancellation,
transmit delays and score deadlines remain intact. No forced acknowledgement,
guest register result, timer adjustment or playback shortcut is added.

The retained arm check is `src/ot715/key_sound_prestart.py:438`
(`setup_armed`). Its new predecessor proof is `completed_prior` at line79;
the live publication observer is `publication` at line299. Compound saved
RELEASE uses `src/ot715/key_sound_stream.py:838`, and the later file proof uses
`src/ot715/melody_wake.py:98` (`release_proof`).

## VERIFIED OBSERVATION — repaired native route

The fresh `native-two-holds-final` run boots with the local SIM, opens Tools
and Infrared through physical controls, waits for the original activation
notice, and makes both C holds. It reaches native power-off at tick28135,
PC03C0B294. Runtime source hashes remain unchanged throughout that run.

The first Tools cue completes generation1/request1 through all eight
START/CONTROL/DATA/B7/ACK/STOP/RELEASE/cleanup boundaries and produces the same
2999 PCM frames recorded in the failure reproduction. The second Home cue
retains generation2/request2. Original firmware cancels it before START;
its reservation and release counts are both1. It emits no second C DATA
or PCM. The separate A307 file starts as request3, accepts eight DATA units,
and completes its own B7/ACK/STOP/RELEASE/cleanup once. Its unity-gain capture
has67294 mono frames, SHA256
`1b82f755ce1bb26db84e7149499d289b447599c1f6aa9bbcabefc410e26b7d4a`.

The original0129 transmit is sent, reserved and completed once. Firmware's
counter wait advances3508→3512 and performs original power removal; no A0
receive reply is fabricated. Infrared closes once through its native route,
with no inactivity-expiry callback or expiry shortening. The final UART is
disabled, native handle is0 and flags are `0000000001000000`.

The actual powered-off archive restores CPU, RAM, NOR and virtual time,
preserves UART/expiry state and the current host sink, stays inert and emits
zero PCM. Ordinary host Reset retires the old hooks, preserves committed phone
storage, and boots again with67294 startup PCM frames, SHA256
`4de624d79a03cd93e9ccbd22c0be838f5b14cb38fc37373f6dfb15499955fc7a`.

This full fresh run precedes the final malformed optional-prior phase/count
hardening. It proves the native input route, but is not relabelled as a
capture of that later source. The final-source checkpoint continuation and
focused checks are recorded below.

The final `native-Home-tail-final` run loads the genuine Home+Infrared
checkpoint at tick20412 and performs the second physical C hold. It passes
on final source, with unchanged runtime hashes, and reaches the same native
off boundary,0129/counter completion and Infrared close. The first cue is
retained history; it is neither resubmitted nor replayed. The only output in
that tail WAV is the67294-frame A307 sound with the hash above. Both actual
off archives remain exact and inert, and ordinary Reset reproduces the
67294-frame startup sound while retaining storage. The private Reset check
uses the fresh run's `startup.wav` as an explicit comparison-only reference;
it does not insert that audio into the emulator or compare shutdown PCM to
startup PCM.

The ignored capture harness can repeat the routes with bounded execution:

```powershell
$irEvidence = 'artifacts/devices/alcatel-ot715/infrared-shutdown-20261007'
.venv/Scripts/python.exe "$irEvidence/reproduce-infrared-shutdown.py" --firmware 'C:\firmware\ot715.dat' --output "$irEvidence/my-fresh-run" --max-quanta 40000 --timeout 900 --validate-off-reset
.venv/Scripts/python.exe "$irEvidence/reproduce-infrared-shutdown.py" --firmware 'C:\firmware\ot715.dat' --checkpoint "$irEvidence/my-fresh-run/native-Home-Infrared-active.ppst" --start-from-home --startup-reference "$irEvidence/my-fresh-run/startup.wav" --output "$irEvidence/my-Home-tail" --max-quanta 12000 --timeout 600 --validate-off-reset
```

For manual reproduction, start with a SIM, open Tools → Infrared, wait until
the activation notice closes to Tools, hold C to Home, then hold C again to
power off. **Phone → Reboot phone** remains available after the phone powers off.

## VERIFIED OBSERVATION — focused protocol and archive checks

With the external image above, the final
`tests/test_ot715_key_sound_prior.py` module passes43 cases with zero skips.
It covers the exact completed-C predecessor, repeated natural rows, actual
counter ownership independent of the historical C ID, muted/failed host sinks,
host-tail resume, changed DATA/seed/terminal/cursor/epoch, an unfinished native
gate, skipped rows and pending cleanup/replies. It also rejects invented
prestart counts and coherent-looking advanced natural counts in candidate,
published and consumed phases. These checks leave CPU and RAM unchanged when
observing or rejecting ownership.

Staged, active and delivered compound RELEASE retain the preceding PCM owner
and native counts. Save/load survives original node/source reuse without
replaying the completed cue. Staged, active and delivered new START retain
their own source, counters and seed. The existing silent1708 functional fixture
still completes its immediate B7/ACK/STOP/RELEASE/cleanup and takes its existing
radio-held setup path without a new optional CUE witness. These are declared
protocol fixtures with original producers and explicit allocator/send/timer
boundaries; they are not physical-input or full-boot claims.

The existing prestart/publication/wake-release/update selection passes179
cases, zero skips. The related melody-wake/request, key-stream/state, shutdown,
retired-history and async/wired-serial selection passes315, zero skips. Those
two selections ran on the earlier frozen implementation; the subsequent
hardening only checks the newly optional prior phases and counts. All43 new
cases were rerun on final runtime source. Full regression was not run, at the
user's request. Earlier failed checks of invented counts, and the subsequent
silent-fixture ACK/exception-message corrections, remain separate local
diagnostics and are not included as passing runs.

Run the committed focused checks with your external image:

```powershell
$env:OT715_FIRMWARE = 'C:\firmware\ot715.dat'
.venv/Scripts/python.exe -m pytest -p no:faulthandler -q tests/test_ot715_key_sound_prior.py
.venv/Scripts/python.exe -m pytest -p no:faulthandler -q tests/test_ot715_key_sound_prestart.py tests/test_ot715_key_sound_publication.py tests/test_ot715_key_sound_wake_release.py tests/test_ot715_key_sound_update.py
.venv/Scripts/python.exe -m pytest -p no:faulthandler -q tests/test_ot715_melody_wake.py tests/test_ot715_melody_wake_request.py tests/test_ot715_key_sound_stream.py tests/test_ot715_key_sound_state.py tests/test_ot715_shutdown.py tests/test_ot715_retired_history.py tests/test_ot715_async_serial.py tests/test_ot715_serial.py
```

Without `OT715_FIRMWARE`, image-dependent checks skip; that is not a pass.

## VERIFIED OBSERVATION — final portable builds

Fresh Debug and Release builds of final runtime source pass CPU/VOX runtime
self-tests. Both packaged OT SIM boots reach native startup cleanup and a
nonblank display within12000 slices. Each retains67294 startup PCM frames
with the unchanged hash and native100%/validity1/voltage-status0. Both packaged
LG no-SIM400-slice physical-key checks pass the original milestones, two key
callbacks and a nonblank display. No full suite or broad game replay is run.

Final executable SHA256:
Debug `09b4d418b7124902f307801981131d01b0e6ece38780707a508b86517c0a58ea`;
Release `eed1e2bf3b9dff3fb8522b3f6e060f1d662bca00e9713b73e649f58d93e209bd`.
Pre-hardening builds and their logs are retained as preliminary evidence and
are excluded from these results.

## Evidence and scope

New protocol observations are `firmware_observation`: the original image,
passive native trace and raw instructions support the findings above. No
acoustic coefficients, instrument data or shared-device audio laws change
as a result of this investigation. Existing recording-informed coefficients
remain approximate `model_fit` values with their original provenance.

Ignored local evidence is under
`artifacts/devices/alcatel-ot715/infrared-shutdown-20261007/`:
`native-two-holds-v2/reproduction-summary.json`, `arm-ownership-evidence.json`,
`failed-predicate-review.json`, request events and raw failure RAM;
`native-two-holds-final/native-acceptance.json`;
`native-Home-tail-final/current-source-tail-acceptance.json` and
`validation-summary.json`;
`prior-setup-final.xml`, `prestart-legacy.xml` and `related-owner-state-serial.xml`;
`final-packages/final-package-ot-smokes.json` and `final-package-lg-smokes.json`.
Firmware,
states, WAVs and private harnesses remain outside commits.
