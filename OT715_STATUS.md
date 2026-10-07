# OT-715 status

Updated 2026-10-07: the missing radio records now have an explicit virtual-board
profile with original field lengths, count encoding and sentinel values. Native
tag20/21 opens and copies, the existing tag22 data/index join, RF callbacks and
all three reference-counted closes execute. A fresh held-C capture closes the
actual owners with status zero, fixing the cached-zero-handle fatal loop without
skipping cleanup. These values are offline approximations, not recovered factory
calibration or a working radio. See
[virtual RF data and validation](docs/devices/alcatel-ot715/ot715-virtual-radio-profile.md).

The immediate held-C sound has a parameter-driven approximate model informed by
the acoustic recording. It generates finite PCM through isolated native DSP
transport tests without runtime recording assets. Fresh menu input produces
2,999 non-silent PCM frames through real generated-key START/CONTROL/DATA,
B7, acknowledgement, STOP, RELEASE and 1919 cleanup. Home's later file request
genuinely cancels the cue before START, then completes its separate file sound
through native cleanup. Repeated menu cues, host Reset, no-SIM teardown and the
Killer gate-shot route pass focused checks. The final0129 shutdown command now
completes its owned transmit without fabricating a receive reply; firmware runs
its bounded counter wait and original power removal. The host window keeps
Reset available after power-off. See [shutdown evidence](docs/devices/alcatel-ot715/ot715-shutdown.md) and
[C-key evidence and remaining limits](docs/devices/alcatel-ot715/ot715-c-key-sound.md).
The later file wake now follows the original byte request counter after completed
Games audio, preserving its native cancellation, source and cleanup ownership.
See [Killer Expo exit and shutdown evidence](docs/devices/alcatel-ot715/ot715-game-exit-shutdown.md).
After Infrared activation, the first C hold completes its cue and returns to
Home. The next C setup now retains that naturally completed predecessor and
its actual native publication; the second hold reaches power-off and Reset.
See [Infrared exit and shutdown evidence](docs/devices/alcatel-ot715/ot715-infrared-shutdown.md).
The changed factory container and shutdown identities require fresh OT save states after reset; native
persistent NOR/settings remain usable. Full regression is excluded at the
user's request.

Updated 2026-10-07: original Games and recorded VOX sounds now use a guarded
stream1 endpoint and an independent GSM-HR decoder. All thirty recovered sounds,
3,007 frames, match the original PC Suite preview sample for sample. Fresh native
Killer Expo, Run Run Run and Cow preview runs produce PCM through original
STOP/RELEASE/cleanup; native replacement, Back cancellation and active/cancelled
save-state continuation are verified. Startup PCM remains unchanged. See
[VOX playback and validation](docs/devices/alcatel-ot715/ot715-vox-playback.md).
The [earlier Games audit](docs/devices/alcatel-ot715/ot715-game-audio-investigation.md)
records the investigation before this implementation. Physical DSP timing,
amplifier calibration and handset sample identity remain unverified.

The VOX clock/transport policies require fresh OT save states after reset;
persistent NOR/settings remain usable. Source users must build the independent
decoder with an existing compiler; Debug and Release packages include it.

The no-SIM Right → SOS → OK → OK → Hands-free trap is also fixed. Original
speaker mode2 reads1705's second byte and skips1704; scoped virtual calibration
now admits that exact1921 continuation. Native activation/deactivation returns
to the call screen with the same offline behavior. The typed1705 extent/pointer
change requires `native-voice-mode0-handsfree2-v3` save states after reset.
See [Hands-free evidence](docs/devices/alcatel-ot715/ot715-emergency-audio.md).

Updated 2026-10-07: both no-SIM emergency actions (Right → SOS → OK and
physical112 → 📞) now pass the original mode0 sound configuration. Guarded
provisional factory calibration lets the native request reach a delayed DSP
voice-unavailable response; original failure handling and C return remain
native. Cellular calls remain unsupported. See
[emergency sound evidence](docs/devices/alcatel-ot715/ot715-emergency-audio.md).
The host call key now shows an antialiased gray handset without changing its
physical contact or F10 binding. The changed synthetic sound layout requires
new OT save states after reset; native persisted NOR/settings remain usable.

Direct typing now recognizes WAP's separate EnterAddress toolkit instead of
requiring the ordinary phone editor. Original UTF-8 validation, insertion,
cursor/layout routines and a bounded native worker wake render the URL;
the host does not write the field or framebuffer. See
[typing evidence](docs/devices/alcatel-ot715/ot715-direct-typing.md).

Film/Mozart's short notes followed by long silences were caused by host CPU
throughput and finite host clips ending before the original tone register was
disabled. Native divider values and countdowns were correct. Live IAL output
now follows original register ownership; notes are not preplayed or sped up.
The OT compatibility instruction allowance is now half the former value,
retaining the sixfold selector relation and bounded elapsed input policy.
Physical ARM MHz remains unknown, and host execution can still run below real
time. Create new OT save states after reset under these defaults, or explicitly
select scale1 for matching older states. Persistent NOR is unchanged.
See [pacing diagnosis and validation](docs/devices/alcatel-ot715/ot715-ringtone-pacing.md).
Pre-LCD quiet Home measurements improve from64.9 host seconds at the former allowance
to29.0–41.2 with the selected half allowance and guarded repeated-store filter.
Selected-half guest Home is6.306 seconds; live Film/Mozart preview spans roughly halve,
and enabled tones remain audible past predicted finite-clip EOF. Native game,
physical100-key/held-C, cold-process English persistence and startup STOP/RELEASE
pass. Pre-LCD Debug/Release packages and both-device boot smokes pass. Host throughput
and startup audio/display wall synchronization remain incomplete.

OT display observation now avoids dirty captures for identical LCD pixels and
reuses normalization of unchanged, still-owned native GUI buffers. Firmware
stores, LCD masks/cursor/history and guest timing remain intact; host caches
are rebuilt after save/load. See [display evidence](docs/devices/alcatel-ot715/ot715-display-input.md).
Four actual Windows/WASAPI boot trials preserve guest and pixel state: median
Home23.780 seconds before versus23.935 after, so no whole-boot improvement is
established. Optimized trials span21.614–26.255 host seconds. The isolated
duplicate-observation workload is4.24 times faster; the phone as a whole is not.
Final-source native game/input/persistence, Debug/Release runtime tests and
both-device package smokes pass. The final partitioned full suite reports
6,965 passed,29 skipped and two LG host-deadline failures under load; both
unchanged LG cases pass separately when rerun quietly. Detailed scopes and
remaining host timing limitations are recorded in the pacing evidence above.

Run Run Run's continuing animation with dead digits/C was reproduced in elapsed
mode: frame catch-up starved the native main loop, leaving its five-contact
input quota stuck. Normal elapsed advancement now uses the existing CPU-phase
opportunity bound by default; native waits/sleep keep independent devices alive.
No firmware input checks, game logic, physical clock claims or LG code change.
See [input starvation evidence](docs/devices/alcatel-ot715/ot715-game-responsiveness.md).
New default OT save states require a reset; persistent NOR/settings are unchanged.

Intermittent silent startup was traced to an unread action-timer expiry surviving
the original queue replacement. It dispatched the new action0 two frames early,
before its native callback was registered, leaving the sound driver at state2.
The OT-only action countdown now clears the old unread cause on a valid high-write
commit. Firmware queues, callback registration, DSP guards and audio timing remain
native; see [initialization evidence](docs/devices/alcatel-ot715/ot715-startup-sound-initialization.md).
Ten quiet cold starts with/without SIM and fresh/copied NOR now produce unchanged
startup PCM through WASAPI. Targeted timer/audio/save-state checks pass; Debug
and Release are rebuilt. Validation scopes and remaining uncertainty are recorded
in that evidence note.

Updated 2026-10-06 with Ding/Fanfar preview, wired-cable and launch fixes. Original
ARM/Thumb firmware executes reset, RTOS, menus, graphics, Killer Expo and
native persistent settings. Firmware is external and unchanged; cellular calls
and live radio remain outside scope.

The launch pause after firmware detection was host filesystem work before guest
reset: repeated path resolution across 27,746 accumulated capture entries.
OT preflight now resolves protected paths once while retaining hard-link,
symlink and generated-output safeguards. Release detection-to-bootstrap drops
from34.192 seconds to2.164–2.489 in the same isolated capture fixture. No CPU or peripheral timing changes;
see [launch measurements](docs/devices/alcatel-ot715/ot715-launch-preflight.md).

Ding and Fanfar request missing factory field170C through their original SEQ
headers. A guarded **PROVISIONAL zero option nibble** now admits only that
proved parser path; native resource reads, streaming and STOP/RELEASE produce
nonzero PCM. Original SEQ DSP timbres and physical calibration remain unknown;
the later guarded VOX caller is documented separately above. OT archive version3 requires new save states
because synthetic factory pointers move; persistent NOR/settings are unchanged.
See [SEQ factory flags](docs/devices/alcatel-ot715/ot715-seq-factory-flags.md).

The virtual-cable baud guard now checks the divisor as the original halfword
consumer does. R2's unused upper padding may vary, but its complete copied
configuration must still match native stack and port buffers. Native AT queries
and reconnection after complete-state restoration pass; see
[cable access-width evidence](docs/devices/alcatel-ot715/ot715-serial-accessory.md).
Focused runs pass55 launch checks (6 Windows symlink cases skipped),101 sound
checks,32 separate archive/identity checks and91 serial checks. Native previews
and AT/save-load reproductions pass. Debug/Release are rebuilt and installed;
staged/installed runtime self-tests and native OS-bootstrap package smokes pass.
No new full-suite or LG firmware run is claimed; LG and shared code are unchanged.

The native190F volume refresh in Sounds now has its own exact resource1700
caller/packet/ownership guard. It was incorrectly treated as1918 key-tone
cancellation; original column7 and the flags-selected column8/10 reads now
execute with unchanged provisional data and delayed DSP enqueue semantics.
Complete-state restoration validates retained sound authorization before mixer
replacement. The reproduced copied-NOR elapsed run passes the trap, while its
separate queued-but-unconsumed preview boundary remains unresolved; see
[volume refresh evidence](docs/devices/alcatel-ot715/ot715-sound-volume-update.md).
The preceding revision2f182c7 passed its full suite:6248 passed,27 skipped,0 failed.
Native game, cold-process settings persistence and both Debug/Release package
checks pass; installed executables preserve existing firmware and user data.

## Default policies and implemented corrections

Native Sounds previews now reach original resource reads, DSP transport and
polyphonic host PCM for checked SEQ files. The preceding diagnostic policy
rejected all later streams; strict mode then rejected later04F5/tagged setup.
A separate OT-only descriptor/ring/generation endpoint fixes those boundaries
and preserves native dwell, volume property, cancellation, B7, STOP, RELEASE
and queue cleanup. Circus natural completion and Latinos→Zouk→C cancellation
pass; partial-transfer and pending-playback archives preserve guest state.
All24 original SEQ resources have bounded approximate synthesis plans. Original
DSP timbres/default instruments and launch/prebuffer semantics remain unknown;
output is explicitly approximate with the existing provisional EOF epoch.
Ten IAL melodies use the original ARM note interpreter and tone-register path,
with guarded provisional1707 tuning/mode25 gain and an explicitly approximate
filtered-triangle waveform. The firmware's13MHz tone-divider literal does not
identify its ARM clock. Active-note save/load retains oscillator phase. Twelve VOX payloads now
have a verified GSM-HR/8kHz preview decoder and guarded native transport. Startup PCM remains unchanged; reference
recordings are never replayed. See [preview evidence and validation](docs/devices/alcatel-ot715/ot715-ringtone-previews.md)
and [resource coverage](docs/devices/alcatel-ot715/ot715-ringtone-assets.md).

Optional generic native oscillator arithmetic reduces long-score host rendering
cost while retaining the Python fallback and original guest deadlines. Natural
SEQ completion drains queued host PCM; explicit cancellation, replacement and
reset still stop it. A fresh Windows live-output control verifies draining audio
and physical C retirement after native completion. This addresses host clipping during elapsed-time catch-up,
not the broader guest/UI clock mismatch. See [IAL evidence](docs/devices/alcatel-ot715/ot715-ial-tone.md)
and [host output measurements](docs/devices/alcatel-ot715/ot715-melody-host-output.md).
The expanded synthetic factory layout requires newly created OT save states;
older complete archives are explicitly rejected. Persistent NOR is unchanged.

All ten IAL assets have native preview/cancellation evidence; two also have
complete two-pass playback and active-note save/load coverage. The focused
tone/factory selection passes128 tests, and the corrected generic renderer
passes34 checks. Final corrected-source fresh native game, save/load and cold
NOR persistence pass, followed by Debug/Release runtime self-tests and eight
bounded OT/LG package smokes. Both executable builds are installed in their
usual folders; the startup recording hash is unchanged. Historical SEQ-only
suite results and exact current validation scopes are retained in the
[preview evidence](docs/devices/alcatel-ot715/ot715-ringtone-previews.md).
The complete corrected-source suite records6,155 passes,27 skips and one LG
Composer wall-budget failure. That exact case passes unchanged on isolated
rerun; the full-run failure and rerun remain separate results.

Both OT UART byte banks now have independent FIFOs/shifters, board-time
deadlines, receive timeout, modem inputs and original split IRQ routing.
Tools → Infrared executes the original SIREN/ILPR setup and reaches its native
activation notice. Optical IrDA/IrCOMM host communication remains unsupported.
Three native activation/already-active/deactivation cycles and active-state
restoration exercise the phone's own timeout, close and visible notices. A
test-only helper shortens the armed RTOS timer while preserving other deadlines;
normal timeout settings are unchanged and their absolute time remains uncertain.
An opt-in `--serial-tcp PORT` instead connects to the original wired UART0 AT
route. Native AT, manufacturer/model/version/IMEI queries and another AT after
complete save/load pass with and without SIM. The host supplies bytes only.
Virtual cable inputs, missing factory bounds and fixed baud are guarded
provisional board policy, disabled by default. Original firmware requires DSR
and flushes early input before registering its callback; commands must follow
that initialization. Old idle-only UART and preceding experimental cable
archives are incompatible; native NOR storage is unaffected. See
[connection and evidence](docs/devices/alcatel-ot715/ot715-infrared-at.md).
Final serial checks passed 86 UART/host/state tests and 197 shared regressions,
fresh SIM/no-SIM native AT, three Infrared expiry/reactivation cycles plus
restored expiry, and native game/settings-persistence milestones. Rebuilt
Debug/Release pass runtime self-tests and native OT/LG package smokes; all 135
bundled source modules match the checkout. The initial broad OT run exposed
stale mock interfaces, corrected and verified in 191 targeted tests. The final
broad run was stopped at the user's request and remains incomplete; its
partial progress is not a full-suite pass. Windows symlink cases remain skipped.

The original `*#06#` getter reads eight packed identity bytes through native
NOR query transactions. Its preceding ASCII virtual OTP began with terminator
nibble F: native conversion returned zero, but the caller copied stale stack
bytes into the display. The OT-only query response now supplies the synthetic
numeric identity `990715000000013` in its original packed format; the native
checksum, conversion and UI formatting remain unchanged. SIM data does not
participate. The actual phone displays `99071500000001-3` and its original version
footer. Physical OTP is absent from the array dump and remains unknown.
Save states bind the corrected board policy and validate restored query data;
preceding ASCII-board archives are incompatible. NOR deltas are not rewritten
with a fabricated identifier. See [IMEI source and validation](docs/devices/alcatel-ot715/ot715-imei.md).
All sixteen controlled native IMEI requests and OT game/persistence milestones
pass. The preceding IMEI publication rebuilt Debug/Release. That historical full suite recorded
5,658 passes, 27 skips and three LG wall-budget failures; two pass unchanged
on sequential rerun, while Composer remains unresolved. LG and generic source
are unchanged; the evidence page records this limitation separately.

Timer0 board time and diagnostic sound HLE remain **on**. The original Timer0
initializer already enables its counter early; the preceding correction changed
its time domain, not its start. Timer1 calibration and Timer2 retain separate
work-domain policies. The selected CPU allowance is500/3,000 requested instructions
per phase with the provisional sixfold selector relation; this is not MHz.

The new source-zero acknowledgment policy preserves causes arriving after the
native handler's initial snapshot for its next dispatch. Previously, its final
drain could discard a sole software-timer expiry and leave startup stalled.
Exact original Thumb/SVC code guards and in-flight save-state tests cover the
boundary. Physical chip acknowledgment circuitry remains unknown.

Radio activation also accepts the proved native radio-first ordering, without
requiring unrelated audio configuration. It retains exact packet, code, clock,
factory-generation, ownership and one-use guards; partial sound histories still
stop. The original publication and delayed transport remain unchanged.

The default virtual battery supplies ADC800, the existing4200mV/full gauge
endpoint. A protected ARRAY view now supplies the erased8KiB factory tail with
a coherent native header, checksum and linked records. Original firmware sets
factory validity, filters ADC input, computes percentage100 and voltage status0,
and performs its own reporting and notifications. The preceding V3 report/event
substitutions are removed: they left native analog error state behind, causing
the later "Impossible to charge the battery" warning.
The original one-byte111E filter coefficient is supplied as approximate25;
virtual1151 upper voltage4350mV places full4200mV strictly below the native
fault comparison. Both are explicit virtual-board assumptions, not measured
hardware coefficients. Raw NOR, persistent deltas and the external image stay
unchanged; strict mode retains the erased tail. See
[battery policy](docs/devices/alcatel-ot715/ot715-virtual-battery.md).

Physical `#` also reaches a previously missing display-timer resource130C.
Compatibility supplies a guarded provisional byte1; original LDRB, unit3
conversion, timer allocation/countdown and event delivery still execute.
The fresh native carousel/dial/held-key route completes108 original requests
without a trap or active lookup, and a saved checkpoint continues20 quanta.
The key mapping and timer lifecycle are not bypassed. See
[display timer evidence](docs/devices/alcatel-ot715/ot715-display-timer-resource.md).

A boot with existing saved NOR also exposed a valid internal-RAM source in the
copied programmer's odd Thumb halfword-load path. The guarded consumed-byte
observer now admits the established1000..60000 bank as well as main RAM,
requiring a live read/write mapping and the same original code/mode/stack/CPU
reader checks; the vector page remains excluded. The targeted356-case selection
passes with zero skips. The saved-NOR native run now reaches full-battery Home
and consumes physical OK/Down; an archive at the original internal-source
save point also resumes the helper in its clone. The user's stored NOR and
protected firmware remain unchanged. Refreshed builds/package validation for
this correction are rebuilt and installed. Runtime self-tests and eight
bounded package checks pass: OT with saved NOR/SIM and fresh no-SIM in each
build, plus LG display/key/audio/AT checks. Source and package audits match;
the user's original NOR and external inputs remain unchanged. See
[packed NOR bytes](docs/devices/alcatel-ot715/ot715-packed-flash-bytes.md).

`nor_deadline_clock=true` is a **non-default experiment**. It completes NOR only
on board time and provides guarded waits after 19 original busy loads commit.
Its provisional latency is not calibrated; elapsed native boots reached Home
without a tune, so it is not promoted. Default NOR retains bounded status-read
or device-deadline completion. Save states bind the selected NOR and new IRQ
snapshot policies; incompatible older OT archives are rejected. Native NOR
delta files and LG state policy remain unchanged.

## Measured startup and remaining performance limitation

Before adding the full battery policy, quiet fresh windowed repeats reached
Home at **19.758/20.384 host seconds** and **7.957/7.600 modeled seconds**,
with the original audio/STOP/RELEASE intact.
Before this change, an elapsed trial stalled in startup through 120.463 host
seconds; the separate trace demonstrates a lost timer cause.

Historical V2-source windowed repeats reach Home at **36.211/36.741 host seconds**
and **8.160/8.178 modeled seconds**. Headless deterministic repeats reach Home
at **5.501538 modeled seconds** but take **73.433/71.535 host seconds**
(72.156/70.406 CPU seconds). A separate causal/meter run commits 54,508,690
original instructions. Large host variation remains even with identical source
and deterministic guest stages. Host execution/callback overhead is substantial;
these runs establish neither a new throughput speedup nor a battery speed benefit.

Startup PCM remains 67,294 frames/**3.051888 seconds**, with 124.992 ms note spacing.
It is synthesized from original data and was not accelerated. The real handset's
roughly 5–6 host-second target and wall audio/display synchronization remain
unmet. A separate V2 actual-window capture reached Home with no loading-clock art
in its sampled startup frames; full battery reporting persisted for two modeled
seconds after Home, with the percentage100 but the icon still flashing.
This bounded observation is not proof for every timing/input
path. Physical ARM identity/frequency and
many electrical clocks/reset values remain unknown. The previous coarse work
sweep did not establish a reliable complete-boot bisection bracket.

The [expanded audit](docs/devices/alcatel-ot715/ot715-early-start-audit.md) records
each domain's native producer, prerequisites, later consumer and unresolved
contract, with full before/after stage tables. It replaces the earlier blanket
claim that every asynchronous lifecycle was already correct. No additional
early hardware trigger was justified; the implemented fixes preserve concurrent
progress and completion delivery.

## Native milestones, hardware and HLE

Fresh-reset native Killer Expo passes state 40, initializer 03EEC6D8, update/render,
physical 6/4/2/8/5 controls and equal-work no-key movement comparisons. Digit 6
reaches 03EE519A as action 15; digit 5 executes the native projectile. Joystick
fallback remains disabled. The diagnostic profile logs/declines unsupported
requests; the later VOX validation establishes shoot effects and Runner's native
explosion replacement. Complete game-event coverage and saved scores remain unproven.

Native English persistence passes physical Tools → Settings → Languages,
selection/OK/C, original 622B=01/6205=04 writes and delayed NOR completion. A
separate process starts at PC/time zero with only saved NOR deltas, uses native
getters and renders checked English. Protected resources and the external image
remain unchanged. Final game/writer/reader checks exited 0 in 123.800/91.386/84.464 s;
these instrumented process durations are not quiet performance benchmarks.

Implemented hardware includes image aliases/remap, generic ARMv4T execution,
OT IRQ/compare/frame timers, keypad matrix, RAM/LCD rendering, bounded NOR and
delta persistence, ADC/serial paths. Guarded HLE covers missing factory data,
virtual power-on, board/battery, offline DSP/radio and local SIM. Startup synthesis
uses original SEQ/tuning data; percussion character remains empirical. Reference
recordings are neither bundled nor directly played back.

Diagnostic sound defaults on: unsupported non-startup requests take checked
original error paths before allocation/DSP ownership and are recorded in
rotating `sound-errors.jsonl`. `--no-sound-diagnostics` selects the strict route,
which still exposes unsupported tone modes and scalar170F boundaries. The observed
VOX170C consumers now have scoped admission; structural
and unproved requests remain strict. The supported final0129 route now uses the
original bounded wait and power removal; Home's immediate cue still cancels
before DSP DATA, whereas the menu route generates the cue.

The shared menu supports firmware opening, per-device language guidance,
separate SIM insertion/ejection, reset, numpad arrangement, optional host rotation
and five save-state slots (F2 save/F3 next/F4 load). OT C/Phone sit beside Down.
Direct typing defaults off; OT uses guarded original text-widget insertion,
cursor commit and rendering. See [native typing](docs/devices/alcatel-ot715/ot715-direct-typing.md).

## Earlier validation

The preceding SEQ-only version passes339 affected cases with zero
skips, including the correction for native cancellation while its own DATA
transfer is still pending. The original transfer completes before queued STOP;
no transaction is discarded. Separate Circus/Zouk mid-transfer cancellation
passes and ends idle, alongside natural EOF and restored native continuation.
The broad repository run passes6015 cases,27 skipped,zero failed in1813.06s;
it predates that final narrow guard correction, and is not a final-source
full-suite claim. Optional native exports account for23 skips and Windows
symlink privilege for4. Shared PCM/LG/core source was unchanged by the final
correction. Final native/package outcomes are in the preview evidence.
Its scalar long-score synthesis paused the host UI (Circus7.10s/Schubert16.58s,
plus sink cost). The optional native arithmetic above replaces that bottleneck;
those earlier durations are not measurements of the current renderer.


Historical audit/V2 checks passed 274 cases (one full boot deferred) for profiles/NOR/waits/
pacing/archive policy and 143 cases for causal observation, source-zero state,
radio-first activation, clock and stage measurements. The connected/full battery
suite passed 67 cases with zero skips. Fresh native game and
cross-process persistence passed separately. One V2 complete run passed
**5535 tests,27 skipped,0 failed** in2049.30s with both external firmware inputs.
Source/tests/native helper were unchanged. Skips are23 unavailable optional
native variants and4 Windows symlink-privilege cases. Debug and Release were
built and installed through the established workflow. Source and staged/installed
runtime self-tests passed. Eight bounded package checks passed: OT SIM/no-SIM
startup in both builds, and LG display/key/audio and original AT routes in both
builds. All OT captures retain the canonical tune and native STOP/RELEASE/cleanup.
The bounded package runs finish at their expected budgets; complete native
Home/game/persistence coverage is provided by the separate fresh-reset checks.

Those complete-suite/package results belong to the earlier V2 source.
The preceding `b38016e` battery/130C version passed a targeted **906 tests,0 skipped,0 failed**
selection in356.39s with unchanged source, plus the fresh native Home/LCD,
physical/held-key and archive-continuation checks above. This is not a new
complete repository suite or throughput result. Final-source native Killer
Expo controls/archive and cross-process English/NOR persistence also pass with
unchanged source, firmware and configuration. Its Debug/Release builds
are installed at the usual `dist/w5200emu-debug` and `dist/w5200emu-release`
locations. Source, staged and installed runtime self-tests pass. Four fresh
OT package checks (SIM/no-SIM in both builds) retain the canonical startup
tune, full virtual-battery reports and native STOP/RELEASE/cleanup. Four LG
package checks cover display/key/audio and original AT routes. These bounded
package checks end at their expected budgets; the separate native runs above
establish Home/game/persistence and physical-key behavior.

Next: recover physical DSP output calibration, original SEQ instruments and
melody launch/prebuffer/underflow contracts; refine live
audio/guest pacing without changing hardware deadlines. Startup sound timer
1922/selector/event-set1005 is now observed in both elapsed and deterministic
routes. Native NOR metadata/physical latency, SIM combined-cause behaviour and
host MMIO/context/NOR restoration cost remain separate open work.
Detailed evidence: [audit](docs/devices/alcatel-ot715/ot715-early-start-audit.md),
[host performance](docs/devices/alcatel-ot715/ot715-host-performance.md),
[sound collection](docs/devices/alcatel-ot715/ot715-sound-diagnostics.md),
[native milestones](docs/devices/alcatel-ot715/ot715-milestone-validation.md).
