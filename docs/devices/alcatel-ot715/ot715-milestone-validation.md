# Repeating native OT-715 milestones

The validator uses the current model profile when no override is supplied.
Recorded results later in this page belong to their stated source/date; earlier
VOX blockers and V1–V3 battery substitutions are superseded by
[VOX playback](ot715-vox-playback.md) and [virtual factory calibration](ot715-virtual-battery.md).
Those historical test totals are not a complete regression of current source.

`scripts/validate_ot715_milestones.py` drives the supported external KK188451
image through physical keypad contacts. It does not load historical boot
checkpoints or write guest registers, RAM, UI state or firmware instructions.
Use a new output directory; existing captures are never overwritten.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/validate_ot715_milestones.py C:\firmware\ot715.dat --output artifacts/devices/alcatel-ot715/milestones-new
```

`--case game` or `--case persistence` limits the run. `--config` accepts the
validated OT hardware profile, including supported CPU work policies;
`--host-config` and repeated `--host-set` use the ordinary host settings loader.
`--quantum` is an explicit diagnostic CPU-work override. The normal profile
is used when these options are omitted. `--timeout` and `--max-quanta` bound
each worker. Historical capture times are not success conditions.

`--sound-diagnostics` selects the default diagnostic sound HLE; it declines
unsupported requests from checked callers through native API failure blocks and records them before
queue/DSP ownership. `--no-sound-diagnostics` exercises the strict native sound
route. The setting is forwarded identically to every worker and recorded in
the origin/report; UI/NOR success with diagnostic sound is separate from proving
those missing tones or their native DSP lifecycle. The original startup score
and its guarded action7/STOP/RELEASE remain enabled in both policies. Current
guarded SEQ/IAL/VOX playback also remains enabled; unproved callers and structural
DSP errors stay strict.

The game worker begins at the real reset vector. It observes the original
qualified animation-end branch, the Home handler's caller-owned POP and committed
return, then requires new native LCD traffic and pixels after that return before input.
Initialized Home fields alone can exist behind the startup illustration.
Physical OK must then reach the original carousel.
Each contact waits for the matching native release producer's committed return.
UI contacts additionally wait for the queued release event1682 to reach the
original UI consumer at `03DF0E86` before issuing another contact. Reading the
matrix IRQ status, passing one frame and even completing the key driver's return
can precede UI release consumption: in the first diagnostic run,
Down was repressed at phase9624 before its earlier release reached the UI at9630.
That run exhausted its budget without earning another milestone.
Before pressing, the runner also observes the original native burst-admission
predicate: count `030800A2` must be at most four, or the current idle epoch
`03084DF0` must differ from saved epoch `030800A0`. It advances the original
phone while waiting; it does not reset either value, impose a fixed delay or
assume that holding a rejected contact will produce another regular press.
Reports retain the requested/actual press times and the observed admission fields.
The raw release function is `03C0A87C`: its four-register frame owns publication
at `03C0A884`, clears held-state bytes `0308009A/030800A4`, and POPs at
`03C0A8B2`. The observer verifies the restored caller stack/task and matching
logical key. Functions `03C0A968` and `03C0A8B4` offset the shared literal1682
to distinct long-press/repeat events1681/1683; they are not release witnesses.
Original Games → Killer Expo → New game → introduction must reach state 40
with native initialization, five update/render calls and new LCD output.
Games state `3C` alone can precede the foreground splash. Before the next OK,
the runner requires caller-owned committed returns from the original splash
initializer and renderer, a genuine action19 timer update and new LCD pixels.
The original row at `030E4DD4+32*3C` and counter `030DA5B4` must agree with
those callbacks. This observes native readiness without a fixed pause.
The original resource byte and configured action bytes must still match the
evidenced numeric controls. A complete checkpoint produced by that fresh run
then supplies identical CPU banks, low/initialized RAM, NOR, IRQ, timers and
keypad state to independent key/no-input comparisons. Each no-input branch
runs the exact quanta measured by its physical-input branch. Entry/return
observations establish the immediate effects of digits6/4/2/8/5 and the
disabled joystick fallback. Digit5 also requires the original projectile
producer. These checkpoint-origin comparisons supplement the uninterrupted
reset-to-game proof; they do not claim game-save persistence or audible game
sound.

The persistence writer also begins fresh at PC zero. It uses the original
Tools and Settings filtered entry IDs24 and83 to reach Languages, selects
English with OK and leaves with C. Success requires the original one-byte
setters for622B=1 and6205=4, matching native returns and completed NOR work.
The worker closes before another process starts. That reader receives only
the committed NOR delta file, boots again from the real reset vector and
must return1/4 from the original Language getters with English checked in
the native view. Complete save states are never loaded on this path.

Reports, frames, checkpoint-origin game comparisons and the preserved
`input-phone.nv` stay under the chosen device artifact directory. Reports
check the external firmware and source hashes, protected NOR, profile/host
configuration and ownership of native setter/input returns. A budget, trap,
changed source or missing return produces failure instead of an inferred
milestone. Captured host seconds include these diagnostic observers and are
not a production startup benchmark. The loaded native helper backend and binary
hash are recorded. Failed workers retain passive low-memory
and RAM dumps; they do not archive a failed instruction/device transaction.

The initial forty focused checks passed with the external image configured: byte-sized Home
depth, adjacent list fields, filtered IDs, foreign/unmapped views, bounded real
reset failure and preservation of an existing capture directory. CLI and syntax
checks also passed. The visibility check rejects initialized Home
fields without animation completion, a committed Home return and a new frame.
Observer-history checks retain nested transaction tokens at their observed
boundary, preventing later releases from rewriting earlier evidence.
Splash reader cases reject preload state, missing or uncommitted callbacks,
zero timer count, foreign row pointers and absent LCD changes. Four external
fixtures execute the original timer counter routine, including its ten-count
limit and ordinary key actions; firmware bytes remain unchanged.
The release checks reject matrix acknowledgement, publication and POP alone,
an earlier contact's return, another key's return and driver completion without
UI receipt. Game-only translator contacts retain the driver-return requirement
because they do not require the ordinary UI consumer. An external native fixture
executes the original release function and POP, isolating only subscriber
dispatch; it verifies the event, cleared bytes, restored stack and unchanged
original instructions.
Four additional original-instruction cases execute the burst guard and its
real epoch getter: the fifth contact is admitted, the sixth is rejected and
returns normally, and a changed or wrapped epoch clears the previous count.
Accepted fixtures stop only after the original guard's count store, before
unrelated subscribers. Six reader cases also verify readiness and absence of
guest writes. These final focused results are separate from the earlier full suite.
The 2026-10-05 fresh default run with the final release-consumption checks
reached visible native Home at phase9536 and the carousel at9562. Four Down
contacts completed; the fifth, pressed at9628, did not reach the regular UI
key-press consumer before the100000-phase diagnostic budget. The preceding
contact's driver return at9620 and UI release at9627 had already committed.
Release pacing alone therefore does not explain this remaining failure.
The final CPU was in the original low5438 frame-snapshot routine, called by
the native idle task through `03C0B2F2/03C0B15C`. Device snapshots continued;
the radio/action snapshot global `03093E50` remained1248, but it is not an
established continuous kernel clock and does not establish IRQ starvation.
Source, external firmware and protected NOR remained unchanged; the key-tone
lifecycle ended idle without a guard trap.
Captures are under
`artifacts/devices/alcatel-ot715/milestones-consumed-release-20261005`.
Neither game nor persistence earned fresh validation in that failed run.

A bounded fresh passive probe then established the actual missing input:
the native key producer `03C0A8CA` deliberately rejects a sixth contact in
one idle epoch. Original getter `03C25666` reads halfword `03084DF0`; the
decompiler incorrectly represents this getter as returning zero. The producer
compares that value with `030800A0`, resetting burst count `030800A2` and
rejection byte `030800A3` only after an epoch change. With the same epoch and
count greater than four, `03C0A8EC` sets the rejection byte and returns before
key decoding or event1680 publication. Accepted contacts increment the count.
At phase9631, current/saved epoch31819 and count5 caused this exact original
rejection after OK plus four Down contacts. Holding that rejected press does
not establish that another regular press event will eventually be published.
During9500..10400, the original main idle epoch increment ran3138 times and
the original frame IRQ handler entered/returned112 times. Gate reads released
normally1→0 with IRQ enabled; no gate leak or missing DSP completion was found.
The probe preserved source and image bytes, and ended at a diagnostic budget.
Its observations are in
`artifacts/devices/alcatel-ot715/idle-boundary-probe-20261005`.
The legacy exact-PC dispatcher control used the identical fresh inputs and
observers, rejected the same sixth contact at9631, and produced identical
event counts, gate observations, low-memory and2MiB RAM bytes at10400. The
bounded route therefore did not expose a sparse-dispatch semantic regression.
Its captures are under
`artifacts/devices/alcatel-ot715/idle-boundary-legacy-control-20261005`.
The runner now waits for the original burst-admission condition before pressing
another physical key; this is a tool correction, not a peripheral timing fix.
The subsequent fresh run admitted the fifth Down contact at phase10129,
after the native epoch changed from31819 to31829. It entered Games and the
Killer Expo launcher through physical keys, then stopped at phase10224 in
the guarded resource1700 update. The previous START request5 was already
terminal and idle; a distinct cancelled-before-START request6 still owned its
native delayed RELEASE, while the original1918 configuration update described
replacement request7. This is a separate sound-lifecycle boundary, not a key
admission timeout. Source and protected image bytes remained unchanged.
Captures are under
`artifacts/devices/alcatel-ot715/milestones-burst-admitted-final-20261005`.
That run does not establish fresh game or persistence validation; its all-case
orchestrator stopped after the game failure, before starting the NOR workers.
With the narrow configuration fix, a bounded fresh control crossed both
native1918 updates and reached six cancelled-setup configuration completions,
then exhausted its14000-phase budget without a hardware trap. State3C existed
at10195, but an immediate second OK at10196 prevented all splash update/render
callbacks. The LCD retained the Games carousel. Omitting only that premature
contact produced the original renderer at10215..10221 and the first action19
timer update at10768, with a visible coil splash at10769. This establishes a
tool input-readiness defect; it does not establish an emulated DSP delay.
The two controls are retained under
`milestones-config-refresh-bounded-20261005` and
`milestones-omit-early-game-ok-20261005` in the OT artifacts folder. The preceding
unbounded attempt was stopped explicitly after preserving its checkpoints;
its stopped worker exit and absent final RAM report are recorded separately.

The corrected fresh Games route reached state40 and original initializer
`03EEC6D8` at11016. At11772 it had completed five original update/render
pairs and changed native LCD output, establishing `MILESTONE_GAME_START`.
Controlled physical6/4/2/8 comparisons reached actions15/13/11/17 and their
original immediate coordinate changes; digit6 also differed causally from
its equal-work no-input branch. Physical5 reached action14 and projectile
producer `03EE5110` at11794, but its caller did not return: the sound task
stopped at11796 on unsupported factory field170C. This is not a passed
five-control sound lifecycle or a successful all-case run. Captures and
the four successful comparisons are under
`milestones-visible-splash-final-20261005`; source, configuration, external
image and protected NOR were unchanged. That run's helper hash `eb3652…`
precedes a closing-only correction that explicitly removes splash caller
hooks; the final helper hash is `561b7f…`, with40 focused checks passing.

The final source was rechecked from another uninterrupted fresh reset in
`milestones-source-final-game-20261005`, using helper `6d707ce3…` and the default
work allowance. It reached the same original state 40 initializer at 11016 and
five update/render pairs by 11772. Physical digits 6/4/2/8 reached native
actions 15/13/11/17; each independent no-key branch began with identical CPU,
RAM, NOR, timers and IRQ state and ran the same 22–24 quanta. The keyed coordinates
changed by (0,-2)/(0,2)/(-2,0)/(2,0), while the paired no-key coordinates stayed
(16,96). One physical 5 branch reached action 14 and the original projectile,
then stopped at the same explicit 170C sound boundary. The full game worker
therefore exited 1 and its summary remains unsuccessful; native game start and
four movement controls passed, while projectile audio was unsupported at that
checkpoint. Later [native VOX evidence](ot715-vox-playback.md) covers the
original shooting and explosion sound routes separately.

Four additional physical-arrow/no-key comparisons used only that run's healthy
`native-gameplay.ppst`, SHA-256
`36be6ff062e3e5e15af7a969bd90f77303c42695f79b0a5f654111c288d52521`.
All pairs began with identical guest state and executed 22 quanta. Original key
translation, game-input handling and caller return consumed up/left/down/right
as actions 4/3/5/2, with coordinates (16,96) unchanged in both branches. This
revalidates disabled joystick movement rather than merely reading its config
flag. Captures are separately retained at
`milestones-source-final-joystick-20261005`; its ignored selection-only wrapper
changes which controls the diagnostic runs, not firmware or live guest state.
Source and image guards passed. This separate success does not turn the failed
projectile-audio worker into an all-green game result.

The 170C evidence comes from original sound task19A0/event1905: caller
`03C04180` invokes descriptor getter `03C1846A` and, on success, stores the
source/cursor at `0307EBBC` and length at `0307EBC8`. Literal `03C04460`
is 170C. The call at `03C04196` returns to byte consumer `03C0419A`;
LSLS26/LSRS30 extracts only bits4/5 and `03C041A2` stores the resulting
0..3 policy at descriptor `0307EBA4+1`. The native stack includes `.VOX`
effect transport. The missing factory byte's electrical policy, enum values
and original reset/default are unrecovered. Supplying zero would choose a
new mode without evidence, so this boundary remains explicit.

The separate final-helper persistence attempt reached Tools→Settings but
stopped at10659 before English selection. Its exact native1918 configuration
consumer followed a cancelled setup's already completed delayed RELEASE,
whereas the preceding Games control had reached that consumer before RELEASE
completion. STARTs2 and their cleanup were already terminal; cancelled-setup
releases7 had completed but only six configuration updates had completed.
This exposed another retained-ownership ordering; it does not justify
superseding an old START. No setting write or cold-reader run was claimed.
The preserved attempt is `milestones-persistence-final-20261005`.
The guard now retains the exact completed cancelled-setup RELEASE witness
until its original1918 update/copy/caller-return and delayed E100 completion
consume it. Allocation ownership comes from the earlier untouched native
reservation, rather than rereading storage already freed by firmware. Both
pending and completed RELEASE orderings share the same one-use generation
token; no extra START, STOP or cleanup is created. Fifty-five targeted tests
passed, including request wrap, save/load and ownership rejection; a new
fresh persistence route is required before claiming native persistence.

The next fresh writer crossed that sound boundary without a hardware trap and
reached the original Language selector at 10767. It selected list index 1, but
the tool checked too early at 10912, before the semantic OK callback returned.
Its check also incorrectly required both retained bytes to become 1. Original
callback `03D83C8A` loads the list index from header `+2C`, stores only view
byte `+0C` at `03D83C96`, renders and returns through `03D83C9C`. Byte `+0D`
retains the initial selection 3; apply `03D83C1E` compares these bytes to decide
whether to write the setting. The writer now waits for that original
caller-owned return and bytes 1/3 before physical C. A cold reader correctly
expects 1/1 after initialization from persisted storage. No selection or guest
state is injected. Nine reader cases and three external original-instruction
fixtures cover committed selection, retained baseline and the resulting
`622B=01`/`6205=04` setter arguments, including no writes for an unchanged
selection. All 52 focused tool checks passed in 4.20 seconds with no skips and
unchanged source. Final helper SHA-256 is
`cb67c5ee0e1194963f1829b8091b10e36f254598f5556d5a6a9cf5a9af0af73d`.
The preceding capture is
`milestones-retained-release-persistence-20261005`; its source guard also
reported a shared window-only edit, so it is not final-source acceptance.
Its reader did not start.

The next frozen-source attempt crossed the sound guard and selected English
through the original callback at 10923, then obtained successful native
`622B=01`/`6205=04` setter returns at 10973. The tool stopped at 11098 after
four NOR transactions for the automatic-selection record. Its separate
PC/time/quantum-zero reader
loaded exactly the saved committed array, but the original Language getter
still returned `6205=90`. This disproves that writer's durability claim;
queue admission and completion of only the first setting record were insufficient.
The unchanged source/image captures are
`milestones-pacing-language-final-20261005`.

Original `03C1282A` calls `03C0B5F2`, which admits a RAM record to the native
filesystem queue through `03C131A6`. The return zero is queue admission.
The corrected observer matches each setter with the original metadata/data
copy at `03C1323A` and successful queue return at `03C0B736`. It follows the
same packet into native filesystem writer `03C12026`, requires its successful
return at `03C12224` with its own completed NOR work, then waits for the
original queue retirement to return at `03C122C0`. The writer now requires
those durable `622B=01`/`6205=04` records and the naturally produced localized
`541C` string `en`, with no pending transaction or failure. No fixed transaction
count, sleep, guessed flush success or cache-only getter is used. Nine durability
reader cases and an external original queue-copy fixture join the preceding
checks: all 62 passed in 4.44 seconds with no skips and unchanged source.
The queue fixture isolates allocator, lock and notification services; it
executes the original metadata/data memcpy, insertion and return, without
claiming whole-phone persistence. Current helper SHA-256 is
`a7f75bab77cac7f8607f34c0c54b07dc2f1ca3f9b9765bcd180f8e4a0e1795c2`.
The first durable writer/cold-reader pair then passed the original getter
and NOR checks, but visual inspection found its final image still showing the
preceding Settings menu. The getter observer at `03D83BEE` runs before the
remaining initializer and rendering. The helper now observes original
`03D83B34` entry, `03D83C1C` POP and committed caller return, then requires
new native LCD pixels and a frame different from the preceding menu. Nine
visibility cases reject preloaded fields, uncommitted returns and the old
Settings image. All 71 focused checks passed in 4.64 seconds with no skips
and unchanged source. Final helper SHA-256 is
`6d707ce362319f51832673b449133100bbcb54d0c384be0c2138a3364f7b9f4d`.

**Fresh `MILESTONE_PERSISTENCE` is revalidated on this final helper/source.**
The physical Tools→Settings→Languages writer committed selection 1/retained 3
at 10895, then physical C produced successful original `622B=01`/`6205=04`
setter returns at 10943 and `541C="en"` at 10949. Native filesystem task `1860`
retired their exact copied packets at 11075/11076/11077, with 4/4/7 completed
NOR operations respectively. At 11078 no NOR operation or targeted queue
commit remained pending, and no failure occurred. The saved committed array
SHA-256 is
`af8f66624a8fb79492ad19c6ca83a615b864e8058f4737ae1c1fe1754d858927`.
The separate reader began at PC/time/quantum zero, loading only that NOR
delta file. Its original getters returned 1/4 at 10589, original initializer
returned at 10599, and the captured Languages frame at 10688 visibly checked
English. Source, configuration, protected NOR and external image guards all
passed; both processes exited 0. Diagnostic wall durations were 79.47 seconds
for the writer and 73.35 seconds for the reader, not release throughput claims.
Captures are under `milestones-visible-durable-language-final-20261005`;
`input-phone.nv` preserves the 36,920-byte initial reader delta file. The earlier
durable-only pair is separately retained at
`milestones-durable-language-final-20261005`; it does not earn visible-frame
validation retroactively.
Earlier manually confirmed milestones remain documented in
[Games](ot715-games-ui-progress.md) and
[native persistence](ot715-native-settings-persistence.md).

## Historical default-policy native results, October 5

The final diagnostic-policy game run used fresh reset, physical keypad input,
`timer0_board_clock=true` and `sound_diagnostics=true`. It **passed the complete
game runner**: original state 40/initializer `03EEC6D8`, five update/render calls,
changing native LCD output, original numeric actions 15/13/11/17/14 and each
handler's committed return. Equal-origin key/no-input comparisons verified the
four movement deltas and digit 5's original `03EE5110` projectile producer;
four arrow comparisons retained disabled joystick movement. Its ignored report
is `artifacts/devices/alcatel-ot715/diagnostic-default-milestones-20261005/game/`.
See [game evidence](ot715-games-ui-progress.md) for exact control results.

The first default-policy persistence writer succeeded, but its reader exposed
a tool error: `choose_menu_entry` dereferenced a missing menu object during
native redraw. The correction waits by passive reobservation, without guest
state writes. **72 focused tool tests passed**; that result is separate from
whole-phone validation and the full suite. The fresh writer/reader rerun then
**passed `MILESTONE_PERSISTENCE`**, with original writes `622B=01`/`6205=04`, all
targeted native filesystem copies/results/retirements and delayed NOR completion.
The new process began at PC/time/quantum zero, loaded only saved NOR deltas and
obtained 1/4 from original getters before rendering English checked. Source,
configuration, protected NOR and external image guards remained intact.
The pair exited 0 in 39.3615s/42.2057s; these are instrumented process durations,
not finalist release performance. Reports are in
`artifacts/devices/alcatel-ot715/diagnostic-default-persistence-recheck-20261005/`;
the [persistence evidence](ot715-native-settings-persistence.md) records the
initial NOR hashes and native sequence.

These passes use deliberate diagnostic sound HLE. Unsupported originating
requests fail through checked original error blocks before sound message or DSP
ownership, while the original startup score remains enabled. They do not prove
audible key/projectile effects or resolve the strict sound path's post-DATA
action 6 ordering boundary. Earlier strict failures remain historical evidence;
they are not retroactively marked successful by these diagnostic runs.

## Earlier complete repository and package validation

The final complete run passed **5275 tests, 27 skipped, 0 failed** in1804.23s
(30m04s), with both external firmware inputs configured. No source, tests or
native helper changed during that single run. Its source tree SHA256 is
`5a84c5cb68d76bf745be71c7843ab42284d121d6cd89f67415fff76c6d06f7c9`.
The ignored harness performs full host GC after each completed test; this is
not production timing or an emulator change. The27 skips comprise23
unsupported optional-native backend variants and4 Windows symlink-privilege
cases; hardlink/filename safeguards passed. Earlier interrupted or failing
full attempts and focused reruns remain separate evidence.

Debug/release were built and installed through `scripts/build.ps1`. The source
runtime self-test and both staged/installed self-tests passed. Eight bounded
installed-package smokes passed: OT SIM/no-SIM startup in each build, plus
LG native display/key/audio and original AT routes in each build. All four OT
captures retain the canonical startup WAV, eight packets and one native
STOP/RELEASE/cleanup. This is bounded startup coverage, not a claim that all
sound or shutdown paths work. Source/archive comparison verifies129 modules
under optimization0/2 and203 support files in staged and installed packages.

Full-run and publication evidence is under the ignored shared folder
`artifacts/shared/held-c-publication-20261005/`; phone captures remain under
their respective `artifacts/devices/<machine-id>/` folders. Firmware, reference
audio, private dumps, saved NOR/states and packages are excluded from commits.

## Asynchronous-audit native validation

The initial asynchronous-audit source tree, before full-battery reporting,
`d2dfbff9b3b18dc106fe734c5db98fba7814d977a80c72cbaeee9b95c18e1f84`
passed a new sequential `--case all` run of this tool, with no configuration,
source or external-image changes. Timer0 board time/sound diagnostics are on;
experimental NOR deadline-only is off. All workers start freshly; game controls
use a genuine checkpoint from this run only for equal-origin input comparisons.

The game worker exited0 in99.945s and reaches original state40/03EEC6D8,
update/render and03EE519A. Physical6 is action15;6/4/2/8 movement and5's native
projectile are compared with identical-work no-key branches. Joystick fallback
remains disabled. The writer/read workers exited0 in61.701/56.494s. Physical
Tools → Settings → Languages, English/OK/C writes622B=01/6205=04 and commits
through native delayed NOR. A separate PC/time-zero reader loads only the saved
NOR deltas, checks original getters and displays checked English. Both protect
code/resources and the external image. These observer-enabled process times
are correctness evidence, not quiet release benchmarks.

Reports are ignored under
`artifacts/devices/alcatel-ot715/early-start-20261005/native-milestones/`.
Repeated quiet boot/audio stages and source/native hashes are in the
[asynchronous audit](ot715-early-start-audit.md#historical-v2-default-policy-fresh-reset-measurements).
Final complete-suite and package results are recorded there separately from
the historical validation above.

The subsequent full-battery source
`89724d4fddfe008c2bf2a9ba97ff330c2f913865f28981b1c97095194c0a4d77`
also passed uninterrupted fresh game/writer/reader workers, with no source,
configuration or image changes. Their exits are0 in135.083/114.708/65.409s.
The same native state40, physical controls, equal-work movement/projectile,
English writes, delayed NOR and separate PC/time-zero NOR-only restart checks
pass. Reports are retained separately under
`early-start-20261005/native-milestones-final-battery/`. These correctness
durations include diagnostic observers and host variability; they are not
quiet startup benchmarks.

The historical V2 connected/full battery policy, source tree
`66532a3a30188913782c85ec9c01940549de94a7f350d691c0a23786924d58b8`,
passed a separate fresh `--case all` run. Game/writer/reader exited0 in
123.800/91.386/84.464s. Original state40/03EEC6D8, update/render,
digit6→03EE519A/action15, 6/4/2/8/5 controls and equal-work comparisons pass.
English selection/OK/C, 622B=01/6205=04, delayed NOR and the separate
PC/time-zero NOR-only reader pass; protected resources and the external
image remain unchanged. Source/configuration did not change during the run.
Reports are under `early-start-20261005/native-milestones-final-connected/`.

The initial complete asynchronous-audit suite, before battery reporting,
finished with5464 passed,27 skipped and4 failed in2064.90s. The four failures
were bare-machine IRQ fixtures missing the newly constructed NOR wait object
and its inert lifecycle; fixing those fixtures yielded4 targeted passes.
That targeted rerun is not an all-green complete-suite result. The subsequent
final complete run and package checks are recorded separately below.

The single final V2 connected/full-source complete run passed **5535 tests,
27 skipped, 0 failed** in2049.30s (34m09s), with both external images configured.
Source fingerprint66532a3a... and test fingerprint6f73bcab... remain unchanged
before/after, as does the native helper120d6b81.... The ignored host harness
collects unreachable host cycles between tests; it does not change production
or test behavior. Skips comprise23 unsupported optional-native variants and4
Windows symlink-privilege cases. Full logs, resource records and per-test
outcomes are under `artifacts/shared/early-start-publication-20261005/` in
`full-suite-final.txt/json` and `full-suite-final/`. Earlier failed full runs
and focused reruns are separate from this complete result.

After the complete run, one trailing blank line was removed from the new causal
test file. Its compiled code is byte-identical before/after this formatting
change; the separate causal rerun passes 10 tests in0.65s. Production source,
test behavior and packaged executable code did not change.

## Historical V2 asynchronous-audit packages

Debug and Release were rebuilt from the final source66532a3a... and installed
through `scripts/build.ps1`, without changing production source or the native
helper after the complete suite. Source, staged and installed runtime self-tests
passed. Eight bounded installed-package checks passed: OT SIM/no-SIM startup
in both builds, plus LG display/key/audio and original AT commands in both builds.
LG uses its established400-quantum checks. OT uses fresh NOR and a12000-quantum
deterministic budget; all four finish with expected `budget_exhausted`/exit2,
native bootstrap/task/timer/display milestones and no trap. These bounded
checks do not establish Home; the uninterrupted Home and game/persistence
checks above are separate evidence.

All four OT package captures produce the canonical startup WAV SHA256
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`,
eight DATA packets and one each of ACK, STOP, RELEASE and cleanup. Debug EXE
SHA256 is792b0978bad92235db676fbd69f7d78ea24b7da2da8d76ce016d8ed4de454f06;
Release is37987e1259a7e2393a918f67215efbb661c7af118a0a4b65ee7e485256213d3c.
Build/self-test logs and package results are ignored under
`artifacts/shared/early-start-publication-20261005/`; OT captures are under
`artifacts/devices/alcatel-ot715/early-start-final-packages-20261005/`.

The final package audit compares all 132 source modules with their embedded
optimization0/2 code objects and all 204 support files in both clean staged and
installed packages. Bundled contracts, native helper/source and executable
hashes match. Clean stages contain no external firmware, reference input,
saved NOR/state or runtime capture. Generated-only installation preserved the
pre-build protected files:1 in Debug and41877 in Release, with no missing or
changed file. All 10 external firmware/handoff/audio-reference inputs retain
their pre-build hashes. These checks and manifests are under the same ignored
shared publication folder; personal data is not committed.

## Historical battery and display-timer corrections (October 6, 2026)

Current production/source/scripts/resources fingerprint
`2f3adb02f07894e095a2cedde496af5180a7115fb9cee8d359c55b3df21c33f2`
passes a selected **906 tests, 0 skipped, 0 failed** in356.39s. This is a
targeted suite, separate from the historical V2 complete-suite run above.
The fresh native [battery/key check](ot715-virtual-battery.md#native-home-and-physical-key-validation)
verifies original Home LCD samples through four modeled seconds, full steady
battery reporting, physical/held `#` events,108 original130C loads/timer
requests and save/load continuation. No CPU, peripheral deadline or Timer0
start changes are part of these corrections.

A separate uninterrupted fresh `--case all` native milestone run passes
Killer Expo initialization, original update/render execution, physical digit6
at03EE519A/action15 and controlled movement against no-key input, preserving
6/4/2/8/5 controls and disabled joystick fallback. Native English selection,
confirmation/C,622B=01 and6205=04 delayed NOR writes pass. A separate process
starts at PC/time zero with only saved NOR deltas and obtains the selected
language through original getters/menu code. Firmware, protected resources,
source and configuration remain unchanged throughout the run. Evidence is
ignored under `battery-hash-20261006/native-milestones-final/`; game/write/read
phases take94.55/64.74/54.24 host seconds and are correctness measurements.

Debug and Release are rebuilt and installed at the usual filesystem locations.
Source and staged/installed runtime self-tests pass. Four fresh OT SIM/no-SIM
package runs and four LG display/key/audio/AT package runs pass with expected
bounded budget exits. Each OT capture retains the canonical startup WAV,
eight DATA packets and one ACK/STOP/RELEASE/cleanup, plus one native virtual
presence/percentage/calibration report and no pending reporting ownership.
The original no-SIM warning screen has a different status-bar palette from Home.

Current EXE SHA256 values are
Debug `497ae54fbd0f6f6cf2406f9e270ccd642cf3e9608c38f9b6e2e64d732eb20958`
and Release `804b62c8ba109f610566c53790858d5b5a1ef32340863fe783970ad285ab0ea6`.
The native helper remains `120d6b81...`. A final source/package audit matches
all 133 embedded modules and205 support files in both staged and installed
packages. Generated-only installation preserves1 Debug and43758 Release
protected user files and all 10 external firmware/handoff/reference input
hashes. Current logs/manifests are ignored under
`artifacts/shared/battery-hash-publication-20261006/`.

Earlier OT archives are rejected because the factory pointer layout and battery
policy changed; persistent NOR data remains compatible. The130C byte is a
provisional positive virtual delay, not recovered factory data. These fixes
neither establish physical clock rates nor claim a host-throughput improvement.
