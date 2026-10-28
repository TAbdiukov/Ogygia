# OT-756 bring-up and validation history

This archive preserves the implementation-status log and the guide's historical
progress section from repository revision
`49105818d426417061a65098f6507931eb66b599`. Statements such as "current",
"latest", "pending" and "unverified" below refer to their recorded checkpoints.
Run IDs, failures, test counts, source/profile identities and artifact paths retain
their original scopes. They are not instructions for an ordinary launch or a
validation result for later source revisions.

Use the [operating guide](README.md) for commands and controls, the
[compatibility status](OT756_STATUS.md) for supported behavior and open limits,
and the [evidence index](README.md#evidence-index) for topic-specific records.
Superseded blockers remain here so the reasoning behind later contracts is
traceable. Generated artifacts referenced here are local evidence, not bundled
fixtures.

## Archived implementation-status log

### Original status-page introduction

**Current usability:** primarily development and investigation, with multiple
seconds per frame. The scoped native results below do not establish generally
responsive playability. [Sound](sound.md) is best effort: no live MP3/AMR
decoding or confirmed MP4 playback. Compressed tracks in the
[offline anthology](ringtone-anthology.md) use ffmpeg, rather than an emulator
codec.

Current launch defaults detect the exact supported image and use the validated
HLE profile without a configuration file. SIM remains opt-in through `--sim`;
windowed work is unlimited unless explicitly bounded. See
[launch defaults](launch-defaults.md) for overrides and headless limits.
The runtime clock defaults are `counter32768`, `instruction-budget`,
`quantum=2000` and four raw ticks per epoch. `--legacy-clock` selects all four legacy
defaults: `legacy1024`, `legacy-yields`, `quantum=1000` and 32 ticks; an explicit
`--quantum` wins. Diagnostic profile loading and old archive identities retain
their captured settings. The [current lifecycle record](clock-lifecycle-2026-10-27.md)
separates cold reset to visible Home, saved Home to Menu, and Menu to normal shutdown
through actual physical End contact handling. Fresh009 has 4,473 safe Home
observer samples, below its full stability criterion. This is staged evidence,
not an uninterrupted final-tree cold cycle. The [28 October closure](validation-2026-10-28.md)
records the scoped camera follow-up. Current virtual policy v2 feeds native
[Photo](camera.md) with RGB565 zero previews and black JPEGs, and native
[Video](video-camera.md) with neutral YUV420 input. Photo captures, renders and
cleans up its native JPEG objects. Video's original encoder produces six frames
with positive duration and reaches retained-clip review after physical Stop.
Physical discard/Back routes return to Photo/Video and reopen; fresh blank
previews settle for 2,000 epochs with exact archive replacement. These tests
discard temporary captures; album durability and general playback remain
separate. Historical v1 LCD composition limits retain their recorded scope.
The [shared image-widget guard](shared-image-widget-layout.md)
prevents the preserved null-descriptor vector corruption for any qualifying
widget caller. The exact failing source completes settled Home/Menu/Back with
unchanged vectors and exact archive replacement. Native image absence still
draws its magenta placeholder; the original release timeout remains unresolved.
The old missing-JPEG import stop is repaired. The final fresh-Home check and
configured full regression remain deferred. Native MIDI investigation remains
cancelled.
The [synthetic equipment identity](equipment-identity.md) now has corrected
packed digits, verified through the original formatter and checksum. This
default change has controlled native-consumer coverage; historical Home runs
and loaded old profiles retain their recorded identity inputs.

[Runtime traps](runtime-errors-and-power.md) now flush their complete text to
console stderr while retaining the persistent UI notice and stopped window.
The [deadline counter](deadline-timer.md) permits ordinary halfword reads from
any caller, rejecting unsafe transactions rather than unlisted PCs. The exact
reported saved-slot failure is reproduced before the repair; its healthy source
then runs2,000 further opportunities without a trap, with native countdown
reads and a validated replacement archive. No saved clock or timer program is
retimed.

**[M4 native Home acceptance passes](home-acceptance.md)** on recorded tree
`2d19f3d8...`: uninterrupted fresh144 executes original reset, Home's normal
initializer/caller return, new LCD writes and 10,000 further opportunities with
visible Home. Physical menu navigation and a return to standby are separately
observed. Native199 reaches Gulo's Tale's original first-level exit branch
using the authorized position and animation-counter shortcuts. This is accepted
as practical first-level playability. Physical Fire
executes the native collision/exit path, followed by the original completion
stores. [The scoped proof](games-evidence.md#native199-practical-first-level-playability-with-shortcuts)
does not establish unassisted playability or clean application exit. M6 remains partial.

[Language persistence](settings-evidence.md) also passes its separate M7
criterion: native225 completes the original writes, and independent cold187R5
uses only those committed NOR deltas with a pristine test SIM. Original getters
read the saved values before matching setters, then English Home remains coherent for
10,000 further opportunities. No save-state RAM or card state is adopted.

[Direct typing](direct-typing.md) accepts basic-number insertion through
original editor APIs in saved-state continuation168. Input `200` produces
`1200`, the control remains `1`, and all calls restore the full interrupted
CPU context after genuine native returns with real IRQs. The shorter166
failure is preserved. Native177 closes the idle availability gap: a normal
replacement load plus original timer-assisted GUI wake types `3`, producing
`12003` versus control `1200`. Native178 types `A` and Cyrillic U+0416 in the
real SMS field while its control remains blank. Both pairs preserve native
CPU/frame/output ownership and show actual native wake delivery. Native211
physically reaches the browser's real Enter address dialog; native205 types
`example.invalid` after `http://` through the original editor APIs. Its equal
5,000-opportunity control retains `http://`. The separate HTML-field queue has
controlled coverage only. Other custom editors and message sending remain
unaccepted; the numeric-contact fallback is shelved.

The [no-SIM112 route](calls.md) reaches the native outgoing SOS screen and
changes its Hands-Free control to Quiet through physical OK, with original
external-processor initialization/reconfiguration and no crash. This scoped
virtual call attempt/switch does not provide cellular connection or speech audio.

The native [Infrared control](infrared.md) enables the driver and books its
original inactivity timer in214. Native232 expires the authorized shortened
request and closes the driver. Physical re-enable236 completes with the
normal55,251-tick interval and500 stable further opportunities; optical
communication and physical timing remain unsupported or unknown.

The [performance audit](performance.md) records reduced archive scanning and
NOR owner-validation overhead, with full state-equivalence checks separate
from method-only timing. Shared-RAM/live-code checks pass197 focused cases and
preserve exact endpoint CPU, save manifests and all blobs. Passive RAM reads
and code checks are faster, but adjacent whole-workload trials establish no
consistent overall gain for that RAM change. The separate
[native timer-history validator](performance.md#native-timer-history-validator-2026-10-25)
passes204 distinct selected cases across111/112. With the same
[Home-to-menu tool](../../../scripts/measure_ot756_menu.py), one ordered255-r2/256
pair reaches the identical native menu after2384 opportunities with equal full
CPU/save state and all39 blobs, using20.92% less wall time and20.45% less process
CPU time. That result covers this restored route; full regression remains deferred.
The [PyPy and timing measurements](pypy-and-performance.md)
retain CPython as the supported default: the tested PyPy Home workload was
slower, and its GUI dependencies were not accepted. The current corrected
clock and [performance repairs](performance.md) preserve native IRQ/timer and
save-state semantics. The earlier public IRQ logger, queued-disable and
reset-like stops are retained as dated evidence; they are superseded as current
blockers by the guarded native ABI, factory/writer, queued-IRQ and separate
Source0 cleanup repairs. Native countdown/watchdog decisions, timestamp stores
and IRQ returns remain firmware work. [Virtual time allowances](virtual-time.md)
keep requested work, actual completed instructions, board ticks and host time
separate. Physical frequency remains unknown.

[Raw UARTs and native AT](uart.md) are available through Interfacing.
Native249 sends `AT\r` over TCP and receives the original firmware's
`AT\r\r\nOK\r\n` through the native wired producer, task, UART0 receive,
parser and transmit paths. The borrowed CPU/banks/CP15 restore after the real
producer return. Native253 exercises the Force UART0 host action: initial
`AT` returns `OK`, NUL/FF junk is echoed safely, unknown `AT+ZZZ` returns
`ERROR`, and a fresh `AT` returns `OK`. This accepts that bounded native-parser recovery
sequence from saved R5 Home. Other commands, end-to-end AT/Force GUI interaction and
cellular service remain separate unaccepted scopes.
[Best-effort sound](sound.md) now has original command/upload/IRQ/completion,
recognized-payload host PCM, volume/mute and guarded state support. Direct
auditions and four MIDI/WAVE interruption directions pass through the original
transport, with real SDL playback/ownership checks. The
[logical-file recovery](sound-resource-boundaries.md) fixes noisy raw WAV exports;
the original native file reader confirms all three recovered files byte for byte.
Physical chip timbres, sound-menu and Java-player start routing remain unaccepted.
Optical IrDA remains unsupported.
[Native off and visible-error contracts](runtime-errors-and-power.md) preserve
the host window. The captured Home→held-End route reaches the original normal
request, drains native storage and completes cleanup before guest power-off.
Its off-state archive passes SDL-window wait/load/Reset/close checks; queued
serial bytes remain undelivered. The current corrected-clock Menu-to-off stage
has its own physical gesture and archive audits; other starting states retain
their documented limits.

The historical [completed full gate](validation-2026-10-24.md) remains
**15,797 PASS / 58 FAIL / 34 SKIP / 0 ERROR**. All58 failing cases are closed
by [focused repairs](regression-repairs-2026-10-25.md), with earlier failures
preserved. Those overlapping selections are not a new full-suite result.
The final regression with available external firmware is prepared but deferred
at the user's 28 October end-of-day stop; focused passes are not a full-suite pass.
The [2026-10-26 validation](validation-2026-10-26.md) records the isolated320-case
combined pass and71-case final audio-guard pass, their overlapping scopes and
exact code/build fingerprints. It also preserves the corrected-clock reset
boundary and the exact captured physical-shutdown scope.

## Historical progress

Earlier observations below retain their original run scopes and stopping
points; current acceptance is summarized above.

Native175/176, for example, complete a bounded media-loader loop and reach
another finite image-table phase while the display remains in loading. Those
checkpoints precede native199's later scoped first-level acceptance.

Work began on repository revision `d47f8bcabc907cbc7979b4246a08b8c7fc79578a`.
The OT-715 `c37d8b3` reference is historical and was not used to replace the
current code. No supplied binary, C, bulk excerpts, private resources, runtime
captures or saved phone data belong in commits.

The [native battery report100/status0](battery.md) was reached in097. Work has
resumed toward No-SIM and insertion. The [latest continuation](boot-progress-2026-10-23.md)
draws the camera-themed start of the native boot animation, clears the missing
allocation helper, F804 input and later address-field stops, then reaches a
separate native timer-frame boundary. The [nested IRQ extension](nested-irq.md)
passes that body/header path; the [command10 extension](power-command-pulse.md)
then retires the nested mailbox ACK. The [deadline latch correction](deadline-timer.md)
advances108 to78285Q before a separate NOR byte-lane ancestor-frame restriction.97 focused
timer/archive checks pass on unchanged source/test hashes. The [general NOR
writer ABI](nor-byte-tail.md) passes that ancestor-frame restriction;110 reaches
93911Q/11288 completed NOR operations, then stops at a Source0 event-kind check.
538 selected NOR/archive checks pass with unchanged source/test hashes within
each recorded selection. Focused checks and
completed incremental commits are authorized; full regression remains deferred.
The [same-quantum pending-peer repair](source0-mailbox-availability.md#pending-peer-admission-within-one-cpu-quantum)
passes105 selected checks and reaches the native No-SIM display in114, satisfying
the authorized partial milestone. The whole run later FAILS at the separate
timer-body check1762E; insertion and Home remain unverified.
The [application-activity correction](source0-mailbox-availability.md#application-activity-does-not-authorize-timer-inputs)
passes83 selected cases and then3000Q of116 without a trap, retaining the
No-SIM screen; whole result BUDGET_EXHAUSTED2 at106699Q.
The [local test SIM](sim-card.md) then receives two ATR bytes through natural
IRQ8 in original-reset117 and reaches ATR completion. First exception return
is architecturally verified; the second stops at timer read0600900C/PC03B41F04.
Whole117 FAIL1 at32094Q with no finalization errors.237 selected final checks
pass across the documented batches, with earlier failures preserved and repaired.
Full card initialization and Home remain unverified.
The [bank0 timer](card-timer-bank.md) passes173 selected cases, then118 executes
129 native source21 handlers,94 SIM commands and reads13 files. All tracked
card IRQs return architecturally; the bank observer proves handler/common
return entry but not outer exception completion. Whole118 FAIL1 at106738Q on
the separate source1 FIRST16E3A/SP3C27C context guard. Camera animation remains;
Home, native key admission and a fresh-storage full boot remain unverified.
The [Source1 frame extension](source1-nesting.md) passes the actual depth2
status/acknowledgment boundary.120 runs all20000 continuation opportunities
without a trap, reaching125992Q/32266276 instruction entries/5059 IRQ entries,
113 card commands,14 read file IDs and3246 completed NOR operations. Its whole
result is BUDGET_EXHAUSTED2; the camera animation frame is unchanged.277 selected
current checks pass across initial results and affected-only repairs; five
existing negative archive cases also pass after the classifier fix. Native
Home remains unverified, and full regression remains deferred.
The [inherited-register correction](irq-registers.md) removes twelve unused
R10-to-stack comparisons after passive122 proves the original IRQ preserves
the GUI application's zero R10. All60 selected checks pass.123 advances beyond
that stop and draws wallpaper, date/time and soft-key labels, then FAILS at a
separate original ARM LCD redraw at10E6C. Completed Home and input remain
unverified; the native GUI output is preserved without guest repair.
The [complete ARM transparency paths](lcd-transparency.md) then pass the redraw.
Native124 runs6000Q without a Trap, ending141992Q/42392845 instruction entries
with wallpaper/date/time/soft-key output and221184 native pixel writes.
Whole result BUDGET_EXHAUSTED2; native Home application identity, input and a
fresh-storage full boot remain unverified.35 selected LCD cases pass across
the original run and seven-case fixture-clock repair; no runtime repair is needed.
The [native keypad endpoint](native-keypad.md) then routes physical SELECT
press/release through IRQ2, the native scanner and client router, UI translation
and the active family28 callback, including its actual return.201 selected
checks pass across the initial runs and a three-case fixture LR correction.
Native125's input leg later FAILS at03E10508 reading033D0D38 through a normal
FFFF child sentinel; its no-input control runs3000Q without a Trap. These legs
have unequal completed work and do not establish menu completion or timing.
The earlier requested [regression closure](keypad-regression.md)
records 12,678 passes, 5 stale-fixture failures and 34 skips, followed by all
5 affected cases passing after fixture-only repairs. G1 still has no clean
full-suite pass; earlier failures/stopped runs retain their original results.

The 2026-10-19 [keypad/window addition](host-window.md) initially shipped
**NOT_RUN** at the user's request; its later host-only check passes 18 checks.
It includes all 24 native
contacts, the supplied physical layout and the shared Phone/Original numpad
arrangement. Native routing identifies a configurable Personal/Camera family
and an alternate Call/End contact; the latter is now placed below the keypad
with an empty center cell between Accept/Deny, at the user's request.
Physical wiring remains inferred. The full attempt and five-case repair pass
are recorded separately; neither establishes native key admission or a new
boot milestone. Windowed reset/save/load and a new package build remain
unverified. The 56 logger checks and native050 below precede the window;
they are not keypad acceptance. Scheduling statements in the historical
continuations below describe those earlier batches.

## Milestones

| Gate | Status | Evidence and limit |
| --- | --- | --- |
| M0 | PASS | Repository/input audit, exact-image explicit registration, independent parser/profile/state identity and repeatable diagnostics. |
| M1 | PASS with virtual policy | Original reset from PC zero through all four copies/five clears; native stack setup and kernel entry. Physical reset remap remains virtual. |
| M2 | PASS, scoped virtual contracts | Run015 completes native resource-driven window configuration and both enclosing platform returns. Essential startup/resource/board acceptance is satisfied under the documented policies; native length-API coverage remains fixture-only and malformed/unsupported resources stay rejected. This is not a complete handset boot. |
| M3 | PASS, scoped virtual contracts | Fresh-NOR043 production scenario passes all eight native criteria: original reset/creation, source0→source19 waiter admission, native restore/resume/next, callback/free/poll and architectural IRQ return. Composite acceptance adds20 unchanged supporting IRQ/timer contracts;99 host/tool checks pass on that recorded tree. Host diagnostic stop with exit0 is not guest/Home completion. Current launch clock defaults are documented separately. |
| G1 | NOT_PASSED; new full run DEFERRED | Latest completed [2026-10-24 full gate](validation-2026-10-24.md): 15797PASS/58FAIL/34SKIP/0ERROR. All58 affected cases close across [focused repairs](regression-repairs-2026-10-25.md); no clean full rerun is claimed. The earlier keypad12678PASS/5FAIL and full001–004 records retain their historical scopes. |
| M4 | PASS under documented virtual policies | No-SIM114/116 remains its own partial criterion. Uninterrupted fresh144 starts from original NOR/pristine test SIM, observes original Home initializer normal path and actual caller return atQ129177, coherent active Home,53248 later native pixel writes and final visible Home after10000 further opportunities. Q139178/36493302 instruction entries/5482 IRQs; specific hostSTOPPED0/no errors, stable2d19f3d8. Earlier resumed140/142 scopes remain explicit. |
| M5 | PARTIAL | Physical main/submenu routes reach SMS172, browser211 and Languages198, with native press/release admission. Earlier126/127 establish the icon grid and Right/Down/C routing. Long-hold repeat and general application-return/lifecycle acceptance remain unverified; the old146/150 stopping points are historical. |
| M6 / G2 | PRACTICAL FIRST LEVEL ACCEPTED; M6 PARTIAL / G2 DEFERRED | Native199 reaches the original GulosTale first-level exit branch with physical Fire after position/countdown shortcuts. Original R and I execute the collision/result stores. The operator accepts this as practical first-level playability. The final capture still shows the level scene; unassisted/later-level completion, a rendered next-state screen and clean application return remain unverified. Full G2 is deferred. |
| M7 | PASS under documented virtual policies | Native198 physically marks English and leaves Languages;201 proves accepted original602F=1/6073=5 queue publications. Native225 observes both actual storage0/retirement0 returns, five new NOR completions and an idle ARRAY; the durable file equals all ten saved sector deltas. Independent187R5 starts from only the original image, completed225 NOR and pristine test SIM; native6073=5/602F=1 getter returns precede any matching setter. Normal Home returns, English softkeys/newLCD and10000 further coherent opportunities complete cold persistence. The proposed Zoom choice was absent from the actual Display list. See [settings evidence](settings-evidence.md). |
| M8 | PARTIAL | Version-2 state covers pending devices, contacts, tagged LCD GRAM and sound. Reset retains committed NOR. Native300 completes the normal request, storage flush and cleanup to POWER_OFF; the actual off archive retains its window and queued serial bytes across wait/load/Reset controls. Errors stay visible and audio is cleaned up. Physical key admission retains its separate scope; active GIF snapshots reject safely and exhaustive windowed lifecycle is unverified. |
| M9 | PARTIAL | Local test SIM, native number/SMS/URL typing, controlled HTML character queuing and raw UART endpoints. URL205 renders an unsubmitted address. Native no-SIM112 reaches outgoing SOS and switches Hands-Free to Quiet. Infrared232 expires the shortened request; re-enable236 retains the normal55251 interval for500 further opportunities. Native249 accepts TCP `AT` through the original UART0/parser/TX route with full CPU restoration;253 exercises Force UART0 activation and parser recovery. Native MIDI/WAVE upload, direct auditions, four real mid-track format switches and state checks pass. Logical WAV recovery matches original native file reads. Other commands, GUI end-to-end interfacing, native HTML-worker input, cellular connection, hot insertion, sound-menu/Java-player routing, optical IrDA and physical timing remain unverified or unsupported. |
| M10 / G3 | PARTIAL / G3 DEFERRED | Recorded2026-10-25 wheel/debug/release builds pass, with ordinary frozen CPU/VOX self-tests, companion/provenance/source inclusion and a controlled packaged-loader check. Built source fingerprint `c45940aa...`; [that validation](validation-2026-10-25.md) records exact scope and hashes. The later IRQ/sound/window batch has focused source checks rather than replacement package builds. Complete handset acceptance and a new full G3 remain unpassed; full regression is deferred. |

## General service availability

The [availability change](hle-availability.md) replaces caller catalogs for
known memory imports, passive counter fields, stored board/PWM fields and the
understood CP14 output instruction. The exact previous-core save-state identity
loads without guest changes. Selected validation and historical failures are
recorded separately; full regression remains deferred. Native080 passes the
two task2000 header stops and BASE command20, then reaches native013A mailbox
TX at03B5D1FE/LR03CD22E5/SP3C270,38183Q/12689899 entries/598 IRQs. Result FAIL1; the logo is unchanged. No-SIM/Home and
SIM insertion remain unobserved. The later [general mailbox batch](mailbox-availability.md)
passes that transfer, replaces final-node rereads with actual collector
retirement receipts, and permits opaque native callback LR at counter reads.
085 is BUDGET_EXHAUSTED2 with no finalization errors, stable fingerprint
`7b45b4da803a900b60782c3cb38b675c71616cc360f9e2a4fcd24d7486ffe34f`.
Its current-policy checkpoint is085p4; selected checks and earlier intermediate
failures retain their separate manifests. Full regression remains deferred.
Older continuation results below are history.

The next [queued ACK repair](source0-mailbox-availability.md#a-queued-acknowledgment-survives-journal-aging)
uses Source0v7/queued-counterv3 and an explicit completed-generation scalar.
Old states migrate only closed Source0/queued owners with matching completed
generations; earlier complete identity catalogs retain their order, with14
unavailable and3 available historical variants.038 has79 passes plus one
stale synthetic-grammar fixture failure; its isolated corrected rerun passes.
039 passes101 state checks, including20 new cases, with scoped source/test
hashes unchanged. Full regression remains deferred.

Native087 normally loads086p15 and passes the previously blocked generation35.
Its raw result is BUDGET_EXHAUSTED2; outer status1 records concurrent test-tree
changes. It has no native Trap.088 normally loads087p8 and reaches62312Q/
15853712 entries/1354 IRQs, then FAIL1 on ARM fetch0400193C, LR00016785,
SP00036958, CPSR00000013. The decoder call is the next investigation boundary;
its error/result and pixels had not been supplied. The two observed text
requests are category database initialization, not a rendered No-SIM notice.

The [GIF library service](gif-library.md) now supplies bounded format operations,
with native allocation/free, InputFunc, original row conversion and drawing.
090 normally loads089p3 and reaches53 library calls/11187 callback bytes;
091 loads090p5 and reaches243 calls/24248 bytes, including decoded row
consumption and Close with no remaining session. Both are BUDGET_EXHAUSTED2,
not completed boot.091 ends64792Q/17371111 entries/1431 IRQs. Its safe091p8
archive normally loads in092, which reaches65216Q/17536016 entries/1444 IRQs
then FAIL1 at a separate Source0 admission boundary: queued39 and deadline396
become due together on frame1428/ticks2086912. PC E2BE/LR1874D/SP36B20, Thumb
SVC. The hardware LCD still has20480 original startup pixels. No-SIM/Home and
insertion remain unobserved. Pure format39, state24+86 and bridge19 focused
checks pass in separate runs (168 distinct checks); original changed-tree
flags and controlled/native coverage remain separate in the guide. No full regression
has been run for this batch.

The [Source0v8 arbitration](source0-mailbox-availability.md#simultaneous-pending-events)
passes092's two-timer collision. Native093 retires queued39 and deadline396
separately, then reaches deadline408 and a new NOR-property caller restriction
at66199Q/18119820 entries/1475 IRQs (B4D664/LRD47E23/SP03154A80,
R4=030063FB). **The display now contains a real native GUI:** a Russian red
battery-discharged/charge warning, with40960 cumulative LCD pixel writes.
It is the first display beyond the logo and a partial M4 result; No-SIM/Home
and insertion remain unobserved.093 is FAIL1 at the subsequent service guard,
with concurrent test-tree changes preserved in finalization metadata. The
latest useful ordinary checkpoint is093p2. Full regression remains deferred.

Arbitration044-r5 passes29 selected cases and state045-r2 passes123 (152
distinct final checks across separate runs). Earlier fixture failures and
concurrent global changed-tree flags remain preserved; scoped files are fixed.
The battery warning is now being addressed through the modeled battery input,
using the current OT-715 calibration evidence as a comparison, per the user's
request for100 percent. No displayed percentage has yet been substituted.

The [general NOR-property input](nor-property.md) now accepts ordinary stack
and unaligned heap destinations while retaining the known eight-byte consumer,
image/code, bounded outputs and idle NOR transaction safety.094 passes093's
query and original prefix/copy/return; history reaches three calls. Its whole
result is FAIL1 at66330Q/18174275 instruction entries/1479 IRQs on another
memory import: halfword copy from0600F804 at10EA6, LR03B5FC81, SP0314F9D8.
That stable configured property input already exists, but its endpoint and
memory-import read path still have older restrictions. Focused046 passes78
and state047 passes134 (212 distinct checks across separate runs), with scoped
source/test pins fixed and global concurrent changes preserved. Full regression
remains deferred. The latest useful ordinary continuation is094p1; the battery
calibration investigation has separately identified earlier pre-calibration051p20.

## Latest saved continuation

The opt-in [indexed external link](external-link.md) has original-reset
initialization evidence in053. Later055 exposed a distinct task1007 C017
header frame; the [bounded loader-header contract](startup-task-config.md)
now admits that original allocation. The second upload executes all91729
halfwords. Historical057/060 exposed a missing mode-completion event: command62's
status reply alone does not release the native wait. The service now queues
event63 behind consumption of that reply and a later device epoch. Old post62
archives lacking this causal transaction are rejected, rather than repaired on load.

Fresh062 normally resumes055p1 with that policy. Its6000Q budget ends at28992Q/
10027310 instruction entries/299 IRQ entries. Original B253C0 consumes the mode
event, the native wait returns, and command66 follows; there is no timeout or
pending link transaction. Result **BUDGET_EXHAUSTED2**, not completed boot.
Latest safe state is `native-external-link-causal-mode-resume-062/progress-0012.ppst`
under the ignored model artifacts, SHA256
`c52ae0d035951e573ac28a1f835ea14d5bd37c781c78d928a8fc06fc26d4c2e4`;
sidecar SHA256 `2a45f9c2372b7ea55d6bccdf088607fac008e2b13b32896d08099954c4a96994`.
The LCD remains the original logo. No-SIM/Home remain unobserved.

Retained-storage063 independently resumes058p3 through the repaired bootstrap
child scanner. It completes two further native programs (three total in that
reset lineage), then reaches original external-link initialization/IRQ10/ready
callback at25492Q/6017426 entries. Result **BUDGET_EXHAUSTED2**. This is bootstrap
metadata, not a native settings change or M7. The original unavailable048p4 and
all failed intermediate runs remain preserved. Neither a late availability
flip nor a synthetic guest vector/flag/message was used.

Focused005 passes127 selected header/NOR checks. Focused006 preserves152PASS/
5FAIL: all five failures were archive fixtures omitting other device-clock
consumers. Their helper now follows Machine.run's clock order; production
coherence validation is unchanged. Affected007 passes44/0FAIL/0ERROR/0SKIP at
executable/test fingerprint `6f5e828fa329a03abc666a6acf1df60fe686aa892146e60f7af29934c2edd0c8`.
The13 state and100 NOR passes in006 retain their earlier fingerprint. These
overlapping selections are not summed as a full-suite result. Exact commands,
reports and limitations are in the linked guides. Full regression remains deferred.

Historical forward064 normally resumes062p12 and reaches32264Q/11353360 entries, then
**FAIL1** at a later stored4008 selector RMW guard: PC03B725EE/LR03B725E1,
SP0314C128, Thumb SVC/CPSR40000033. The native caller's frame/gate context
requires separate validation. Latest safe064p3 is31992Q/11195078 entries,
archive SHA256 `e32241dbd8d6b61814d9b36d4b3137d1362de7907119a12c62328d40638ace01`,
sidecar `4790bb9a4a791b442ca21d100f19fb35bfddc0d01efe9c92ddec01dc69bfcf66`.
No finalization errors or new LCD pixels occur. This later stop does not undo
the observed mode callback/wait return; it also does not establish No-SIM.

The [bounded native D140 enqueue](dsp-mailbox.md#available-startup-second-enqueue-abi)
now admits the same second027C/FF06 packet from this available-startup caller.
Whole selected008 preserves92PASS/1 stale state-fixture FAIL; the new15 cases
all pass. The exact-five/omitted-False identity assertions are repaired in
three old fixtures. Selected009 passes57 checks, including the affected
catalog/card archives and external-link protocol/real-Trace reset case, with
zero failures/errors/skips. These are focused selections; full regression is
still deferred. Native066 completes ready3/RX2 and card-channel configuration,
then stops on a host Trace keyword collision at the original external reset.
The trace-only field projection is repaired without altering its saved journal.

Latest067 reexecutes that native reset from066p4, receives63/mode1, returns
from both waits and consumes67 `[2,2]`/status0. Whole **FAIL1** at37760Q/
12636944 entries/580 IRQs is the new halfword read060068CC, PC03B2BD44/
LR03B27E1D/SP0314C118/CPSR33. Latest safe067p1 at36992Q is identified in
the [external-link guide](external-link.md#native-reset-trace-and-later-register-boundary).
The original card reset timeout runs; that does not itself prove GUI No-SIM.
A CPU-only popup observation requests resource2502. The LCD remains the logo,
with no new samples or No-SIM/Home/insertion acceptance.

The later [CC/C8 stored parameter contract](channel-config.md#later-native-ccc8-parameter-pair)
now executes that original helper's four bus accesses. Native069 normally
restores067p1 and reaches37763Q/12622018 entries, then **FAIL1** at the subsequent
packet enqueue, PC03B725EE/LR03B725E1/SP0314C0E0/CPSR40000033. All144 native
NOR operations are complete, none pending. Latest safe ordinary input remains
067p1 (069p0 is its normally restored resave); no new LCD pixels appear.

The [polling optimization](performance.md) yields only whole fixed-point
LDRH/LSLS/BPL cycles in the owned final source1 wait. Equal500Q native trials
preserve full CPU, all memory and functional device state while reducing
busy reads3480→32; only actual instruction count and dedicated bus diagnostics
differ. No guest count or time is invented. Main focused010 passes88 checks:
42 strict optimization,19 parameter and27 existing IRQ/clock/channel cases,
zero failures/errors/skips, fingerprint
`f6a0c87447695d1065b572c7bf0373cac2d6e7de7f3d5d627488e7ff1bc6a7b6`.
This is focused validation, not a full regression or measured UI FPS result.

The parameterized [035E transport](dsp-mailbox.md#parameterized-native035e-transmission)
now retains bounded native transmissions4..31 without adding RX replies. Native071
normally restores069p0, executes the fourth TX/ACK (publication5/wire7/ready4),
then whole **FAIL1** at37958Q/12653043 entries is a new C0 read at03B2BC78.
Its immutable initializer is retired; passive072 captures the original late
leaf context. The [separate late C0/C4/D0 backing](channel-config.md#later-native-c0c4d0-helper-readback)
now lets the original masks and stores run, without reopening that initializer.

Native073 normally restores071p1 and executes C0 plus the direct factory-gain
035E/0300/00D0 enqueue. Whole **FAIL1** at37959Q/12653252 entries/588 IRQs
is the host's premature exact-queue check during a later native append:
PC00010EA6/LR03B7EB09/SP0314C140/CPSR33. The first gain trigger is pending,
ready4/publication5/wire7 are unchanged, and RX remains retired2. No new LCD
pixels or finalization errors occur. The next native two-word0243 producer
is binary-identified, but its batching/transfer has not passed. Latest safe
ordinary state is `native-channel-gain-resume-073/progress-0004.ppst`,37892Q,
SHA256 `231a2073ce7c882942f0dd2db4ba935c335d064a1400f58e8b73c1435ff637ba`;
sidecar `9026f01ebcbcdc1e5a61883681281f4b33dd88349c3ed889888c0d2afdf673af`.
No guest PC/queue/flag was patched, and the No-SIM partial criterion is still unmet.

Focused011 preserves122PASS/1FAIL: the long controlled fixture filled a native
deferred queue because it omitted its consumer. The fixture now executes the
original constructor and source19 consumer; production guards are unchanged.
Only the failed node reruns in012 and passes. Focused013 separately passes
54 late/retained channel checks;014 passes42 mailbox checks (13 new gain,
15 parameter and14 retained third-TX), with zero failures/errors/skips.
Their exact commands and source hashes are in the three numbered reports under
`artifacts/shared/ot756-port/`. 011's combined source tree changed during
unrelated LG work; its recorded204 OT756 source/test hashes are independently
unchanged. 012/013/014 each have stable executable/test fingerprints. These
are overlapping focused checks, not a new full-suite gate. Full regression
remains user-deferred and no old-device regression pass is claimed.

The [committed-prefix contract](dsp-mailbox.md#committed-tx-prefix-and-native0243)
resolves that reservation stop. Passive074 preserves the original failure and
confirms a completed six-byte prefix, plus a separate four-byte allocation
whose copy has not yet applied. The allocator's actual strict end is META at
RING+2F8; R6=RING+2C0 is metadata addressing, not capacity. Readiness now follows
the accepted store and positive epoch without inspecting mutable software data.
Native consumption still proves the exact committed bytes/count/cursors while
permitting an aligned reserved allocation beyond them. Unknown pending-count,
coalesced or wrapping work remains rejected.

Normal075 restoration executes the missing memory-import copy, native IRQ
preemption and continuation. It independently publishes/ACKs035E/0300/00D0
then0243/E100, reaching ready6/publication7/wire9 with RX still retired2.
No extra DSP reply is supplied; the original0243 parser stores countdown0.
Whole **FAIL1** at38156Q/12682830 entries/597 IRQs is a new task-header clock
read, PC0001565C/LR0001BF83/SP0314F9B8/CPSR20000033, r10=0314F5C8.
The context/profile/allocation remain to be captured; its task identity is not
yet asserted. No new LCD pixels or finalization errors occur. Latest ordinary
state is `native-mailbox-prefix-resume-075/progress-0002.ppst`,38092Q,
SHA256 `d5df14d201c2399a640161fd5422fb6b42ed7f44cbfbce112b393aac71fdb4bf`;
sidecar `c28262c729c132b57b93cadc9d904b2c44bbd7710494f8b5c8b99445a201c739`.

Focused015 passes **59/0FAIL/0ERROR/0SKIP** in83.38console/84.6557481host
seconds:14 new prefix/bool-packet checks,13 retained gain,31 legacy TXready
and the one long retained-bound check. The unchanged executable/test fingerprint
is `2862443e4879e6c4467158c4c7f3cd14e8207eeef4ebb3aa1f10ddcc618b5891`,
also stable across075. The exact command and hashes are in
`artifacts/shared/ot756-port/mailbox-committed-prefix-focused-20261021-015.json`.
Fixtures declare separate IRQ entries;075 separately establishes natural
continuation. Neither result passes No-SIM/Home/insertion or a full regression.

On the pre-keypad tree, the [public logger counter](error-log-timestamp.md) follows the bounded
native no-payload ABI across declared tasks, with unchanged old receipts and
four-entry history. Final selection004 passes56 focused checks (30 new ABI,
22 legacy,4 registry), zero failures/errors/skips,54.72 console/55.6112889 host
seconds, unchanged executable/test fingerprint
`6a42563f7e5e9ed7dc69792b3c7ed39247d1b19028826d70ec24411d99e0a5ca`.
Earlier00228 and00387 checks have their separate pre-final fingerprint; the
overlapping results are recorded in the guide, not added as one current run.

Final-tree050 normally restores048p4 and confirms the native timeout callback,
kernel wait return0/timeout byte1, one native log publication's primary/ring
HIGH/LOW samples and
the subsequent error policy. WholeFAIL1 is error cleanup's task-origin write0
to0600601C, PC1BD1E/LRB7E175/SP314C0A4/CPSR60000033. It ends103012Q/
53082993 entries/3296384 virtual ticks, with16404 completed NOR operations,
none pending, no finalization/observer errors and unchanged logo. The latest
safe state remains [048p4](saved-boot-progress.md#task1007-timeout-and-public-logger).

The [bounded look-ahead](startup-lookahead.md) now isolates one observed
external-device completion/policy gap plus an unresolved native1003/deferred
GUI reply join; they may share a cause. IRQ10 remains masked/default because
the early unavailable probe deliberately skipped its native installer. A late
IRQ/reply alone cannot fix that lineage. Full regression remains deferred;
old-device native regressions and current packaging were not run.

### Retained NOR and serial foundation

[A800's disconnected endpoint](a800-serial.md) passes30 focused checks; the
later [NOR cache batch](performance.md#reusing-compressed-committed-nor-sectors)
passes36, including two repeated A800 archive checks. These are separate
overlapping selections. The matched200-opportunity cache comparison preserves
CPU/memory/NOR/work and component values while reducing NOR compression calls
930 -> 190; every durable sync remains. Total elapsed speedup is not established.
043 normally restores040p3 and completes native A800 initialization/configuration/
close with no new guard; whole result remains BUDGET_EXHAUSTED2. GUI6000's
saved service wait is unchanged while higher-priority NOR work remains active.
No-SIM/Home and insertion are unobserved, and full regression remains deferred.

Cache-batch046 normally restores043p20 with the host cache rebuilt, then advances
5000Q to94536Q/45998950 instruction entries/3025152 ticks. NOR6155 -> 9939
operations complete, pending none. Its BUDGET_EXHAUSTED2 result has no new
unsupported access or finalization error; the logo and zero notice-observer
hits remain unchanged. Latest046p10 is in [saved progress](saved-boot-progress.md#a800-continuation-and-host-only-compression-cache).

Earlier [record-C and descriptor checks](nor-byte-tail.md#record-c-native-parent-and-first-consumed-byte)
pass68 cases, with a separate26 retained NOR passes, on unchanged fingerprint
27d71a59f1af22fa977fcb654ada62854c2b7c1ee20526862ac423db9c77ce72.
The earlier fixture/dispatcher failures remain documented. Native037/038 are
budget closures;039 is wholeFAIL1 at A818, with no finalization errors and
the logo unchanged. Its latest safe039p3 state is recorded in
[saved progress](saved-boot-progress.md#record-c-and-descriptor-continuation).
That historical A800 stop is resolved by the scoped contract above. These
focused checks establish no full-suite or existing-device native regression
pass; full regression remains deferred.

[Saved progress](saved-boot-progress.md) now carries the native startup investigation;
a fresh guest reset is deferred until boot works. Restricted old idle-mailbox
compatibility has13 selected passes. The ready-route correction has41 (31 route
+10 compatibility); [common DCC output](debug-channel.md) has67 and the
[card-channel prefix](card-channel.md) has68 (15 new+52 old power+registry1).
These are separate overlapping selections with their own fingerprints, not one
whole-suite count or a complete-port claim. That historical pulse selection fingerprint
is5f9fa515beb2c8c0e2c82f448807475567fbdc96ed7a49fe111e7db810f0f179.

C300 configuration/reset, activation and native no-byte cleanup pass their
owned boundaries. PIN, terminal CLOCK8 and command pulses also continue normally.
The native GUI6000 and task9000 header callers retain original allocation,
clock reads, stores and returns. Three pairs of byte-identical original memory
bridges now share the existing bounded copy/fill/move contracts.

`memory-bridges-header-scalar-focused-001` passes273 checks with zero failures,
errors or skips (memory bridges38, prior imports197, task9000ten, GUI14 and
scalar/descriptor14). Its unchanged executable fingerprint is
894ed1aef54de7917dc745750cfe8ce476ed41a38024887217449686aa365c9a.
The earlier339/76 selections are separate overlapping historical runs; the
uncommitted fixed-global fill restriction was superseded after the shared-ABI
proof, with original fragment/archive positives retained.

Restored022's task5001 property guard is resolved by its own initialized caller
proof, retaining task1002's separate contract. The50-case focused check passes
with zero failures, errors or skips at executable fingerprint
789a6cecf62e23d332a32ab780be131048c8896c808170f0cf53c6b39f8d8c94.
Restored023 normally loads read-only042's latest archive and advances20000Q
to81586Q/81594000requested/35048862entries and2610752 raw counter ticks.
Its result is **BUDGET_EXHAUSTED2**, with no unsupported access or finalization
error. Three service-send observations do not establish screen acceptance.
Latest ordinary save is `first-boot-mailbox-v2-resume-023/progress-0010.ppst`,
SHA-256 `f69270779e9c77d243c360d27fd6e351972dd4fe8c45ac0e7f05a8eb8eb3beda`.
No saved state, guest register or output is repaired.

Original copied NOR code at0003C5AE waits on RAM005038 before programming.
The new bounded A8 reply now passes the native RX/IRQ/registered-parser route:
024 records5038=1 at B4D260,0 after the original B47C44 STRB and availability1
before its saved callback. Native task1007 immediately enqueues the second
027C/FF06 request, so whole024 is FAIL1 at B725EE/LRB725E1/SP0314C180/
R100314BC28/CPSR40000033. No completed NOR program or GUI result is inferred.
025's ten ordinary budget saves retain that progress; latest progress0010 is
81596Q/35055044 entries/2611072 ticks, archiveSHA
ea353b83ee57148425eac43740e4d01fa3f28f584d1679e080bc928e4c65a03b.
026 normally restores it and preserves the separate second-request guard.
The first A8 reply/status0 and its one-positive-epoch delay remain virtual
policy; physical DSP behavior is UNKNOWN. No flags or callbacks are supplied
by the host. See [mailbox evidence](dsp-mailbox.md#controlled-checks-and-native-continuation).

`mailbox-a8-rx-retained-focused-004` passes161/0/0/0 in161.02 console /
161.8259330 host seconds at fingerprint
cb415657ff42ee3e69d069d62b2c527c6e01d84542b454c57c8bc23b21127a11.
It covers14 RX,10 new state,31 TXready,37 Source0,26 prior mailbox,9 tail,
2 mixed ACK and32 historical mailbox/card state checks. Native024/025 and the
earlier state10 selection use cb43202b…; only the new RX fixture differs,
adding its missing original slot1 initializer. Production sources are identical.

The later bounded two-transaction extension passes12 new original fragment/
archive checks. Native027 normally restores025's latest state, publishes the
second027C/FF06 with header0203/strobe0101, retires ready2/RX2 and executes
the registered parser's second native5038 clear. It reaches81615Q/35067254
entries/2611680ticks before wholeFAIL1 at external CONTROL0600E800 halfword
read, B27D2E/LRB27E25/SP0314C178/R100314BC28/CPSR60000033. No new pixels,
complete callback, NOR program or GUI acceptance follows that boundary.
Ordinary028 ends81614Q in BUDGET_EXHAUSTED2, latest progress0009 SHA
8d4cb9d73709376180f709339dd36d0e97afa773bd05924a1d5c1f8f0d2295ac.
Read-only029 normally restores it and preserves that port guard. Wire sequence
and publication counts are independently modeled; fields/profile/policies
remain compatible with the single-transaction archives. See
[the second transaction](dsp-mailbox.md#second-queued-selector-transaction).

Selected retained `mailbox-selector-second-retained-003.json` passes
**143/0/0/0** (PASS/FAIL/ERROR/SKIP),170.79 console/171.6120422 host seconds,
on unchanged `d2a784a191038721ee84cc8ba843a7ce3cef841a91c0e335e80c65a28735c074`.
It includes the earlier12 and retained scopes; totals are not additive.
See [validation scope and native limits](dsp-mailbox.md#second-queued-selector-transaction)
and the [evidence ledger](evidence-ledger.json). Full regression remains deferred.

Native030 passes the exact post-A8 E800 bit13 RMW (`0080→2080`) on227 focusedPASS checks and the same frozen executable/test tree. It retains unavailable/probe1 and prior two TX/RX journals. Completed NOR operations144→154/pendingNone are observed; settings verification, whole callback, NoSIM/Home/M4 remain unproved. WholeFAIL1 is preserved at the next selector caller `B725EE/SP0314C168`; full regression remains deferred.

Read-only031 captures the next three-word035E queue without changing the guest. Its latest ordinary save is `native-third-selector-probe-031/progress-0005.ppst` at81664Q/35106625 entries/2613248ticks, archiveSHA `dc6f05658dc61449cb9d058b672c78b4ac4e21407b989b6c335d8a0f71f7ee29`, sidecarSHA `9d3abf23ebb299808877eeb22227ed644a82b371efb0c6c59135328ac78b6fdf`. Whole031 remains FAIL1 at the next strict guard. See [stored configuration](external-port.md#native-post-a8-stored-configuration).

Native032 transmits035E with wire6/header0305 and retires ready3 without RX3. The63 focused checks pass (14 new+12 second+37 Source0,54.88 console/55.6092320 host seconds), fingerprint`b959780067d32aee3428bedb255846e876ac87cb4d778e9f632ee85963a5eced`. NOR operations154→178 complete before wholeFAIL1 at3C57A/outerB6E32D. The [look-ahead](startup-lookahead.md) separates this current family from two conditional device families and unresolved GUI service work. Latest ordinary state is `native-record-c-full-probe-034/progress-0002.ppst`,81816Q/35222305entries; no archive/guest repair. Full regression remains deferred.

The timer validation optimization preserves exact full saved CPU/graph/blob
state in a matched200-opportunity comparison; its bounded profiled run cost is
5.0568→4.2226 seconds, not an LCD FPS or physical timing claim. See
[performance evidence](performance.md). LCD remains the logo; No-SIM/Home and
insertion remain unobserved. G1's failures remain retained; G2/G3 NOT_RUN and
full regression user-deferred. Existing-device native regression and current
packaging are NOT_RUN in this batch.

## Historical bounded continuation and timer V2 checkpoint

The fourth [finite task5001 header caller](startup-task-config.md#finite-task5001-header-field-caller)
has38 selected checks PASS at9dc60595… (new6+retained5000/1008/1007=32).
Probe026 preserves all9 ancestry/14 original-code matches with unchangedCPU/
sparse stack/initialized fields; last0x18-byte4018 packet033C13D8 follows
cursorF0/free550. Same-tested resume011 passes that header query, then wholeFAIL1
is a separate20-byte CP14 sender atFC967C/LRFC9543/SP03154B58/R10031524A8,
CPSR20000013 (ARM/SVC). The existing16-byte stream guard remains strict.
Work32655Q/32664000requested/11777626entries,1044960ticks/32655epoch; no
finalization errors. No new LCD/No-SIM/Home, complete boot or M4/G1 result.

The [finite CP14 sender](debug-channel.md#finite-task5001-sender) has31 selected
checks PASS at16ea749a… (stream15+initializer16). Initial33 preserves31PASS/
2FAIL: twenty MCR opportunities left no fixture budget for the native epilogue;
only the bounded fixture budget changed to24, with production unchanged.
Probe025's wrong+Ah consumed-field annotation is preserved and separately
corrected to the original filter+8/length+6. Same-tested resume010 emits24
guarded words (initializer4+stream20) before wholeFAIL1 at a separate task5001
header query1565C/LR1BF83/SP03154B00/R10031524A8/CPSR20000033, packet033C13D8/
output+9. Work32655Q/32663000requested/11777446entries, final1044960ticks/
32655epoch; no finalization errors. Original stream framing, signed-byte loads,
escaping, polling and return remain native; no future payload bytes are read
by the host assist. Historical009/21-check evidence remains unchanged. No
timestamp permission was widened; No-SIM/Home/new LCD pixels remain unobserved.

The third [finite task5000 header caller](startup-task-config.md#finite-task5000-header-field-caller)
has32 selected checks PASS at5845c693… (5000new10+1008old14+1007old8).
Probe023 retains three of nine expected-ancestry mismatches: actual S+8/S+14h
use S+48h and S+44h is1C1E1. Original1C1C4 and the native profile independently
establish this distinct4018/last24-byte allocation route; future output and
both optional flags stay unread. Same-tree resume008 passes that header and
then wholeFAIL1 isB72062/LRB5CF41/SP315F510/CPSRBB (Thumb/UND). The cause of
the mode change was not diagnosed at008 closure. A later same-tree exception
diagnostic identifies vector4 at originalARM MCRp14 FC967C, following valid
Thumb interworking. At that stage no CP14 assist was implemented; timestamp
permission remains unchanged. See the [diagnostic addendum](startup-task-config.md#later-exception-diagnostic-unimplemented-cp14-debug-transfer).
No native No-SIM/Home/new LCD or M4/G1 result is inferred.

The [finite task1008 header route](startup-task-config.md#finite-task1008-header-field-caller)
has24 selected checks PASS at496d80a0… (1008new14+1007old8+mixedACK2).
Probe022 and the corrected static allocator evidence bind the last native
24-byte direct allocation and initialized4016 prefix; no future output or
optional-ring flag is an admission input. The raw031658D9 sample is distinct
from the separate native000058D9 branch, and the actual direct route uses
neither. Same-tree resume007 passes the1008 path and then wholeFAIL1 is1565C/
LR1BF83/SP031523D0/R1003150D38/CPSR20000033, packet033C1378/output+9.
That different task/frame is not admitted or identified here. No No-SIM/Home
or complete callback/boot follows; the24-case result is selected validation.

The finite [selector gate alias](mailbox-control.md#finite-task2001-selector-gate-alias)
has17 selected checks PASS at c035ab71… (new11+retained012B4+mixedACK2).
It exposes only already-stored4008=0 to the native mask/zero store and leaves
the retired012B record unchanged. Probe021 independently captures selector06,
the original sparse frame and unchanged CPU/stack/payload. Same-tree resume006
advances past that former control stop and completes the second original E0
RX/cleanup at1041568/32549: querycalls2/idle/pendingNone, both virtual replies0.
WholeFAIL1 then occurs at task1008 header1565C/LR1BF83/SP314C81C/CPSR20000033,
packet033C1330/output+9, gate1/causes0. Detailed selector per-instruction flags
remain fixture evidence; no complete callback or No-SIM/Home surface is claimed.

The [task2001 callback-drain getter](task-frame-fields.md#finite-callback-drain-caller)
has final27 selected checks PASS at60adb612… (active3+drain14+producer7+tail3).
Probe019's expectedB5 versus actualB9 failure, initial22PASS/2FAIL expired-frame
fixture assertions and repaired24 at e4248017… remain distinct. Resume004
preserves wholeFAIL before the first read: its finite frame is valid, but a
queued25 program is active and not due. Only the callback route now permits
that independently validated program with no due/pending/IRQ lease. Resume005
uses the same production guard before the three extra tests were added, with
separate435a93a3… full fingerprint. It advances439 instruction entries beyond
the rejected clock-query boundary into native callback selector enqueue, then
wholeFAIL1 is06004008/2 atB725EE/LRB725E1/SP314FDB8/CPSR40000033. The callback
and second task1008 query remain incomplete; no No-SIM/Home/new pixels follow.

The new opt-in [mailbox TX owner](dsp-mailbox.md) has final38 selected checks
PASS (tail9, mailbox26, retained3) at unchanged e9098a0d… . Earlier37 and30
PASS plus separate registry5 keep their own scopes. The30-case report
retains `tree_unchanged=false`: the descriptive device-row update changes
fingerprint f78b1ce2… to1f12a25a…, with all141 captured production/test hashes
unchanged. Registry5 uses the stable final fingerprint. A fresh-policy
original-reset checkpoint is STOPPED/exit0 and SAVED. Historical resume001
publishes TX then stops at16DE2/LRB76B43. A narrow compatible guard repair and
actual pre-LDRH archive check preserve all native code/context/queue/cause
proofs while removing a passive-history suffix condition. Final resume003
matches the38-tested tree, repeats publication and retires generation2 ACK
at1041472/32546: source0idle/counter_serviced1, deadline due/counter_eventNone.
Native source19 service clears its cause. That resume003 wholeFAIL1 is15538/LR1D303/
SP314FDF8/CPSR20000033 in task2001 before callback drain. Second query RX2
remains pending. No DSP execution/reply or No-SIM/Home acceptance is supplied.

The optional [task1008 query-status endpoint](task-query-status.md) admits only
the two original E0 transactions with an explicit `0/0x40/0x80/0xC0` input;
default `null` retains negative/error behavior. Initial new validation is
19PASS/1FAIL, preserving the opaque-scratch fixture failure. Four revised
archive cases PASS at `a91e6878…`; the other16 passing cases and separate
retained51 report keep their own provenance. Production is unchanged by the
fixture repair; registry5 passes separately. The new-policy cold checkpoint
is STOPPED/exit0 and SAVED (archive `beaddbe8…`, configuration `ebe3f5d3…`).
Its resume001 guard failure remains historical. Probe017 identifies an unused
fixture-derived predicate; removing it leaves actual handle/descriptor proofs
and state policy unchanged. Final21 new plus8 negative cases PASS29 at889efb2e… .
Resume002 reuses the untouched archive and completes the first native E0
reply0/cleanup at1041280/32540, negative prefix still16. The second transaction
has two RX tokens after transport completion but is preempted before RX or
cleanup. Native18 STATUS/collector/disable execute; wholeFAIL1 is mailbox
06003804/2=045D atB5D1FE/LRCD22E5/SP3C270/CPSR33. Final ACK is unobserved,
source0 remains ack-ready with counter_serviced0, and no No-SIM/Home/new pixels
appear. Physical meaning is UNKNOWN; M4 stays PARTIAL and G1 NOT_PASSED.

The new [task1008 error-log timestamp owner](error-log-timestamp.md) supplies
only four ordered coherent HIGH/LOW pairs for the two finite mode80 error
callers. It preserves native primary/ring stores and adds an explicit state
policy requiring a fresh reset/checkpoint. Focused fixture validation is
**22PASS/0FAIL/0ERROR/0SKIP** at `e3cba859…`; a separate retained batch has
**59PASS/0FAIL/0ERROR/0SKIP** at `d4a59b3b…`, with matching production and only
the added test file different. The new-policy cold checkpoint is
**STOPPED/exit0, SAVED**, with original reset/admission/logo observed and the
new owner still calls0/pendingNone. Its ordinary mode80 continuation is
**FAIL1**, with the first error log's two input pairs now observed at frame406
under A25B/TCB1EFC, primary503C then ring50A4. The next strict boundary is a
task1008 queued25 halfword write0 at1BD1E/LRB7E175/SP314C870/CPSR60000033;
its source1-handler-only guard does not admit this task-origin call. The second
error caller remains controlled/static only. Returned epoch32541 reaches
frame407 and latches deadline18 due2; no native18 STATUS/collector/ACK or
No-SIM/Home success follows. This is neither an81-case final-tree invocation
nor G1; see the component for exact hashes and scope.

The reusable [SDK memory guard](fixed-global-fill.md#reusable-native-sdk-ownership-and-restored006)
has41 selected checks PASS/0skip. Restored006 executes task5001's original
slot/name path, then whole-run FAIL1 is the separately owned task2001 getter
at15538. The [task2001 frame-field contract](task-frame-fields.md) has12 selected
checks PASS/0skip; restored007 proceeds past that getter and FAILS at the
source1 deadline18 CONFIG604C halfword read17698, frame405. Neither failure is
converted into a whole-run pass.

[Deadline18 V2](deadline-timer.md#active-v2-and-source0-selection) retains native
absolute-target arithmetic and adds separate source0 status4 selection while
queued25 keeps status8. Its core selection has38 PASS/0skip. All10 new active
fixtures pass; the same11-case selection preserves one aged-history fixture
failure, followed by one corrected affected PASS with production unchanged.
These are separate reports, not11 freshly rerun passes. A fresh V2 run saves
`first-boot-deadline18-checkpoint-001` before native B72364 in generation396.
This is an exit0 diagnostic STOPPED checkpoint, not guest completion. It has
only the previously native disabled18 backing; active18 programming, expiry
and acknowledgement remain unobserved at that saved point. Its later resumed
lineage programs active18 target407 at frame405. [Task configuration](startup-task-config.md)
then continues through task1007 fields and task1005/task1008 stores; latest
resume004 FAILS at a new task1008 serial-query context at frame406. The18-bit
deadline is not yet due. Native No-SIM, Home and SIM insertion remain unobserved.
The initial requested full suite failed11 checks; all215 checks in the four
affected modules pass after three test-only repairs. Production remains
unchanged. Full002 preserves one separate LG Composer failure; its unchanged-code
isolated recheck passes. Full003 was stopped for the requested deterministic
Composer validator repair. Final80 host checks pass; full004 was stopped by the
explicit user instruction to skip testing and commit, as recorded in the
[day-wrap record](day-wrap.md#one-requested-full-suite-gate).

The later [ReceiveError v7 tail extension](serial-evidence.md#task1008-finite-e0-tail-extension)
has12 selected checks PASS, followed by the same8 new cases PASS. Both reports
pin identical test/production hashes and explicit synthetic handle/descriptor
seeds; no intervening fixture change or failed run is established. It admits
only two ordered task1008 E0 error contexts,
not a successful reply or a generic later-query allowance. Its fresh
`first-boot-serial-v7-checkpoint-001` now STOPPED/SAVED/exit0 before the source1
request, with archive SHAe2f66e86… . Its resume001 cleans the first new E0 tail
only (17), then FAILS at [task1008 mode80 timestamp](log-timestamp.md#latest-task1008-mode80-boundary)
B72062/HIGH/LR03B5CF41/SP0314C864. The second tail is NOT_REACHED.
At returned terminal epoch/frame407, due2 is latched and source0 is due with
handlerNone; no native18 STATUS/collector/ACK is observed. No-SIM/SIM remain
unobserved; the previous004 wholeFAIL and earlier limits are preserved.

## M4 property continuation002: first input returns, serial route blocked

The [optional property-word input](property-word.md), policy
`ot756-task1002-owned-f804-input-v1`, defaults to disabled. An explicit exact
16-bit profile value is virtual data, not status/ready or recovered identity.
Only the original guarded task1002 LDRH atCDA1D4 is admitted; native correction,
allocation, hashing and later decisions are preserved. The component is
stateless, with profile/policy archive compatibility and no expired-frame lease.

Thirty new component plus7 selected integration cases PASS/0skip in23.206
JUnit seconds/24.0845639 host seconds, unchanged fingerprint
`5368bb0c9be9509f7f5e8c3a3c68f50a08445783315320fa56c38b14d283d741`.
Fresh writable NOR/original reset/no seed002 uses P1024/ticks32/Q1000/max40000
and one explicit encoder-compatible candidate. Twelve identity-matching stages
confirm native LDRH/STRH, allocation/factory loading/correction, cleanup and
property return in TCB1FFC. This does not establish physical value recovery,
later material inputs, a digest/comparison or native integrity success.

Whole002 **FAILS exit1** when the older E0/F0/EA serial owner rejects an
unsupported count-wrapper return at halfword06009800=0,
PC0001632A/LR00016327/SP0314F468/CPSR40000033. No reply or ready value is
supplied. Work32,179returnedQ/32,187,000requested/11,506,687entries;
23,418imports/984,623bytes; NOR144completed/noPending. Closed-run audit
PASS_INTEGRITY preserves native FAIL; Home NOT_PROVED/No-SIM NOT_OBSERVED.
The startup logo remains unchanged. M3 stays the committed043 result. At this
historical002 closure, G1 was deferred and no M4 endpoint-only milestone commit
followed; the closed G1 results are tracked in the [day-wrap record](day-wrap.md).

The subsequent [performance investigation](performance.md) implements and
checks native-hook filtering, a quiet IRQ precheck, unchanged-pixel assignment
and RGB projection caching. The73 selected checks and equal-state early-boot
comparison are attributed to their own tested fingerprint; no whole-boot FPS or
timer-rate conclusion follows.001/002 each write every logo cell once, so a
duplicate-pixel skip would not fire there.002's concurrent GPU work precludes a
clean wall-time comparison. A later sparse observer-filter experiment was
slower on the measured early path and is not enabled for continuation004.
Save-state continuation may be used for later development, but is distinct
from original-reset evidence; a native No-SIM partial criterion is permitted
and remains unobserved here. Historical001 and all prior hashes/statuses below
remain preserved.

## M4 continuation observation001: log calls complete, hash property blocked

Fresh writable NOR/original CPU reset/no seed uses opt-in P1024/ticks32/
Q1000/max40000 and unchanged fingerprint
`c2f0a846719facf6099d66be3cc4df95f32709e832b651473417501c9b398568`.
Two guarded [log timestamp](log-timestamp.md) calls complete at frame395 in
task1002, with18 matching native stages/no omissions. Native instructions store
the timestamp, advance ring index/count0→1→2, release the gate and POP.

Whole001 **FAILS exit1** at halfword read0600F804,
PC03CDA1D4/LR03CD7ED1/SP0314F4C8/CPSR40000033/currentTCB1FFC. The material
wrapper callCD7064 is observed, but the first property has not returned and
the new [hash zero-tail](task1002-hash-tail.md) is NOT_REACHED. Its two
controlled native SHA/oracle/wipe fixtures use explicitly synthetic property
results; they do not replace natural property or initialization evidence.
GUI continuation is not observed and the captured128×160 startup logo is
unchanged. All2,898 detailed records fit below4096 with zero observer errors.
Work32,176returnedQ/32,184,000requested/11,506,068instruction entries;
23,415imports/981,575bytes; NOR144completed/noPending is boot metadata.

Initial54-case validation preserves52PASS/2FAIL; an intermediate fixture run
preserves1PASS/1FAIL. Final20 selected checks pass: two repaired native hash
fixtures plus18 retained integration checks. Only the hash test's import and
native fixture function change; recorded production sources and other tests
match. The52 prior passes and20 current passes are separate fingerprints,
not a72-case final-tree run or full regression. Prior M3 acceptance remains
the committed043 result; G1 was deferred at this historical001 closure and no
M4 milestone commit followed. The current G1 status is in the table above.

## M3 acceptance: production native043 plus supporting contracts

Fresh writable NOR/original CPU reset043 passes the production`native-m3`
scenario and all eight native criteria on unchanged fingerprint
`f75f6da54961f7c943d97230f3c98ec306eb21d9f722f4eef2961f54d37f6112`.
It uses the explicit P1024/ticks32/Q1000/max40000 profile, without a NOR seed
or CPU/RAM state. Original source0 generation2 expiry reaches source19's exact
1003 waiter, pending direct selection, saved-frame restore/resume/next,
relative work/head-delta0/callback/free and1002 poll exit. Actual architectural
IRQ return and its next instruction are separately verified.

The diagnostic stop is pre-instruction03CD673C/LR03B5D635/SP0314F580/
CPSR20000033. The scenario passes with exit0/result`native_m3_observed`;
the ordinary manifest records STOPPED/exit0 at the host diagnostic boundary,
and guest completion/result/status remain unset. The stop changes
no CPU/RAM/milestone or timer state; the existing run opportunity advances
once from ticks1029152 to1029184. Work32,162returnedQ/32,170,000requested/
11,494,236entries;1,396 detailed records/zero errors/124 background omissions.
All43 created tasks enter plus next;53 scalar resumes/46 retained details,
96 switches; NOR144completed/noPending remains boot-metadata scope.

M3 acceptance combines the live native PASS with20 supporting cases at31e56b38…
whose hardware/test closure is unchanged except the collector and its host
test. The99 current host/tool cases pass separately on f75f6da5… . No119-case
current-tree execution or historical412/127 rerun is claimed. See
[the native-M3 guide](native-m3.md) for profile, joins, statuses and limits.
G1 regression was deferred at this historical043 closure; full002's current
failure, isolated PASS, stopped003 and later harness validation are separate.
Home/M4 completion and settings remain unproved. Later
runtime changes have no new package-build proof. Historical040/041/042 outcomes
remain intact.

## Historical production native-M3 attempt042

The [production scenario](native-m3.md) has93 host/tool PASS16.24s plus20
disjoint supporting IRQ/timer contracts PASS99.11s, on unchanged fingerprint
`31e56b38aced8051920c22f192475d6f8bffa8b9b96df05c166b82baf43683fe`.
Fresh writable NOR/original CPU reset uses the explicit P1024/ticks32/Q1000
profile, without CPU/RAM restoration or the earlier seed.

Whole042 and scenario **FAIL exit1**. Ten getter returns at16EE6/previous1BD30
are wrongly labelled program returns/expected1BD18. The strict classifier
rejects record1335; the journal is preserved with `stop=None`. The actual
first program return is valid, and all28 timer/worker route stages plus native
architectural IRQ-return candidate/entered/next records are present. They are
observations, not a retroactive PASS. A dedicated head-delta-zero witness is
also missing because of a collector register mismatch. A fresh043 run must
validate both repairs.
All1,405 records fit below4096;124 background omissions/zero observer_errors.
The ordinary guest later stops at06006004, PC03B72062/LR03B5CFB5/SP0314F538/
CPSR40000033. Work32,162returnedQ/32,170,000requested/11,494,542entries;
NOR144complete/noPending. At this historical checkpoint, completeM3/Home/settings remained unpassed, full
regressions deferred and the milestone-only commit rule remains in force.

## Source1 command and native timer-worker chain:041

The [command80 endpoint](frame-power.md) has42 focused PASS29.09s plus85
disjoint selected risk PASS69.27s, unchanged executable/test fingerprint
`cbb5e0c236359fa2f6e4626cd558dcafe24960f3530264d50d381d3a284159ae`.
Historical039's412 checks are not added to these127 current checks.
Observation040 remains STOPPED/INSTRUMENTATION_FAILURE with unknown guest CPU
and exit status; its passive emitter collision is not a firmware failure.

Separate041 resets the original CPU using only completed038 NOR deltas, the
same P1024/ticks32/quantum1000/max40000 profile, and no CPU/RAM state. Eleven
command-route points independently observe flag14→4, gate1, STRH80, native
delay(0x40,0), gate0 and POP16EEA. Queued generation2 then expires at frame397.
Source0 status8/coherent header/notification/final8000/POP214 and source19's
type2 event1 record lead to the exact1003 waiter/TCB1DBC being admitted, restored
and resumed plus next instruction. Native relative work invokes CD66CB,
publishes flag1, frees head58E8/handle0100, and1002 leaves its poll.

This is **scoped native timer-worker-chain evidence**, with two preserved
observer return-site predecessor mistakes; it is not full architectural IRQ
return capture or complete M3 acceptance. All43 created TCBs enter plus next;
53 noninitial resumes across35 contexts/96 switches/69 direct publications+
one pending publication/84 queue links/42 creator returns. All2,928 detailed
events fit below4096 with zero observer_errors. Work32,233returnedQ/
32,241,000requested/11,546,902entries; imports23,424/978,550bytes.
Source1 serviced397/generation397; source0 serviced1/generation2; NOR154
completed/noPending/delta,11 request retirements and unchanged logo.

Whole041 **FAILS exit1** at a later06006004 halfword snapshot read,
PC03B72062/LR03B5CFB5/SP0314F538/CPSR40000033. The caller falls outside the
current source1-origin snapshot contract. Production scenario checking and
current supporting IRQ contracts remain pending. No Home/settings/physical
clock claim or endpoint-only commit follows. See [native041](native-contexts.md#original-reset-observation-041).

## Historical active queued25 programming and seeded original-reset039

The [active queued25](queued-timer.md) and [source0](source0-timer.md) increment
has70 focused PASS103.64s and320 disjoint retained PASS513.02s. Another22 shared/
existing-device synthetic IRQ checks pass1.41s. These **412 selected passes**
(390 OT756 plus22 shared) use unchanged executable/test fingerprint
`a75c1b9dda90a7a049f99afa750dcde1d2b66c7d3556fcb29a60148c34d9e107`;
they are not a full regression, existing-device boot or packaging result.

039 starts at original CPU reset with only completed038 NOR deltas, SHA-256
`5daee8c0c9b5a98af3820eba32d1b114100bcb72093dc197614ebf4453be9a28`,
without CPU/RAM state. P1024/ticks32/quantum1000/max40000 remains explicit.
Five boundaries confirm low9/high0 stores and updater POP1BD18→16EE6,
SP3C2D0→3C2E0; identities and both applicable store predecessors match.
Owned head58E8/handle0100 retains prior10/loaded9/duration10 at frame387/
ticks1021088, due frame397/ticks1031296. Finalticks1021120 precede due;
source0 stays idle/generation0 with no source19 timer-join route.

Whole039 **FAILS exit1** at unsupported halfword06000800=0080,
PC03B429EE/LR16EEB/SP3C2D8/CPSR33. No source0 handler, callback, causal waiter
resume or M3 pass follows. Source1 has387 IRQ entries/386 serviced statuses;
generation387 is ack-ready without its final native poll/POP. All43 created
contexts enter plus next;51 noninitial resumes across33 contexts,94 switches/
69 publications/84 queue links/42 creator returns/42 selectors. All2,829
detailed events fit below4096 with zero errors. Work31,910returnedQ/
31,918,000requested/11,234,145entries; imports23,423/978,538bytes. NOR154
completed/noPending/delta and11 request retirements remain boot-metadata work,
not native settings durability. Logo and startup-barrier counters are unchanged.
Archived observer SHA-256
`16077be2de000dd99633866289c9c49a7f227f19d7873d7acdc0cc628a6d3f54`.
See [native039](native-contexts.md#original-reset-observation-039).
The next four commits remain milestone-only; this endpoint result is not a
milestone commit. Historical038/FP9642/201 and its audit remain separate.

## Historical disabled timer pairs and original-reset038

The independent [deadline18](deadline-timer.md) and [queued25](queued-timer.md)
contracts have66 focused PASS49.96s plus135 disjoint retained PASS113.80s,
unchanged fingerprint`9642de663ff6f8f45d2459ba18920b9bf5948bdc3b3a26cbb54b7f8b67c9c127`.
Fresh opt-in038 accepts one0/8000 pair per component;25 then records383 known
readbacks. First-generation native stores/gate/POP and second-generation getter/
cache0/POP joins match. Two detailed source1 POP16E60→214 returns are observed;
the clock records384 final-status transactions/385 generations, not384 detailed
return captures. Its detail cap64 and repeating trace100/journals32 limit coverage.
Four later shortcut predecessor mismatches are preserved, with zero observer errors.

WholeFAILexit1 is the rejected first active25 write601C=9 at1BD0E/LR16EE7/
SP3C2D0/CPSR33. Raw head58E8/handle0100/callbackCD66CB identifies bounded
bytes, not a completed expiry or callback. Work31,839returnedQ/31,847,000requested/
11,181,763entries;385 IRQentries/144 NORcompleted/noPending/delta, logo unchanged.
All2,772 detailed events fit below4096. Full M3/causal wake/startup/Home/settings
and current packaging remain unproved; full regressions stay deferred. Per user
instruction, endpoint evidence alone is not a milestone commit.

## Historical source1 frame snapshot and original-reset037

The [coherent two-read snapshot](frame-snapshot.md) has34 focused PASS23.48s
plus101 disjoint retained PASS90.78s at unchanged fingerprint
`e70efc3539c3f3e6cda15ab83be6d88efabf1db9954514be0a504a2e5cbe68d3`.
Initial31PASS/3FAIL21.30s is preserved: controlled helper fixtures omitted
native in-service mask bit1. Three fixture-only lines repair that prerequisite;
production bytes and expected native assertions do not change.

Fresh opt-in037 records all13 source1 points/12 applicable predecessors true,
including seven timestamp candidate/load/return/cache/flag stages. Original
HIGH0/LOW1 combines FN1, publishes native cache1, clears flag2→0 and POPs to
16ED2. WholeFAILexit1 is a new strict halfword6006014=0 write at176BE/
LR1765F/SP3C2C8/CPSR33. Bounded18-byte header values headFF/count0/pending1/0
do not establish timer-list ownership or an accepted write. No25-bit updater,
native final ACK poll, handler return or causal wake is observed. Final virtual
ack-ready/cause0 follows the post-trap epoch, not a native poll.336events0errors/
IRQentries1/NOR0completed/noPending/noDelta/logo unchanged. Work19,551returnedQ/
19,559,000requested/6,505,523entries. M3 remains partial; no Home/settings or
full-regression/current-packaging acceptance follows.

## Historical opt-in source1 clock and original-reset036

The [fixed1024-tick virtual clock](frame-clock.md) is disabled by default.
Initial81 checks preserve76PASS/5FAIL from an omitted saved guest`frames` count;
the model-adapter-only inclusion repair yields81PASS52.58s. A disjoint retained
190PASS179.64s gives271 current selected checks on unchanged fingerprint
`5de61fa1cceb7d05b9c012414e2ff96c9adc161e7ebff30b0fdf1fa12b1257e4`.
No full regression or current packaging follows.

Fresh original-reset036 explicitly opts in. Six passive native boundaries
confirm vector entry, handler entry, first status1 load/shadow publication and
periodic-helper call; five applicable predecessor checks match, zero errors.
Cause due625568 precedes native entry/read625600; the interrupted ordinary task
is TCB1ABC. WholeFAILexit1 at halfword6006004/PC03B72062/LR03B7887B/
SP3C2D8/CPSR60000033. Final ack-ready/cause0 follows the post-trap positive
epoch625632; serviced0/poll samples0 means no native final ACK/handler return.
Work19,551returnedQ/19,559,000requested/6,505,464entries,329events/IRQentries1,
NOR completed0/pendingNone/noDelta/logo unchanged. Native timer consumption,
causal wakeup, startup release, physical frequency and Home remain unproved.

## Historical mailbox control v2 and seeded original-reset035

The [stored command012B contract](mailbox-control.md) has54 new PASS/0SKIP/
29.82s and73 retained PASS/0SKIP/111.71s, disjoint at unchanged fingerprint
`df7d861d9ca161b17b7b63cc22a5c73fe51e5152bd7b35d0053efae9e11424ce`.
These127 selected checks are not a full regression. Observation034 remains
STOPPED before mailbox evidence, with unknown final guest exit/CPU context.

Independent035 starts at original CPU reset with completed033 NOR deltas only,
SHA-256 `5daee8c0c9b5a98af3820eba32d1b114100bcb72093dc197614ebf4453be9a28`;
no CPU/RAM snapshot is restored. Nine passive native stages confirm actual
ring012B/metadata/counts, LDRH1, original AND/STRH0, software OR4, gate release0,
POP return and followup timer10/unit1 before the native flag wait. All eight
applicable predecessors match; the wait has no fixed predecessor assertion.
The component is a scoped native PASS under virtual stored-readback policy.

Whole035 is **BUDGET_EXHAUSTED exit2**, terminalPC03CD6736/LR03B5D635/
SP0314F580/CPSR60000033/TCB1FFC, with the last native flag reads stillzero.
Its154 completed NOR operations/noPending/delta and11 native request retirements
do not identify a settings commit. All43 created contexts enter plus next;
51 resumes across33 contexts,94 switches/69 publications/42 selectors. IRQ/
causes0 and unchanged startup barriers/logo do not establish native wake or Home.
All2,760 detailed events<4,096/zeroerrors; work31,992returnedQ/
32,000,000requested/11,695,400entries, imports23,423/978,538bytes.
See [native035](native-contexts.md#original-reset-observation-035).
Source1 periodic clock remains unimplemented in this checkpoint; no timer
callback, mailbox consumption, global startup release or full boot is claimed.

## Historical v6 checkpoint and native033

The [historical checkpoint](nor-byte-tail.md#v6-separate-ec40-record8-frame-and-source-contracts)
has58 focused PASS/0SKIP/27.43s plus273 retained PASS/0SKIP/160.50s on
unchanged fingerprint
`ba1006d1f6deba33313f6a52508ce81a42a701c93aaaeec6ab8d6ff1b97f850a`.
These331 selected cases span two disjoint batches; full regressions remain deferred.

Original-reset033 executes seven of nine EC40 callers(EE5D/EEF3 unobserved).
Its128 CPU effects(30 discarded-tail/20 prefix/14 low/64 upper) accompany144
native NOR operations and11 native request retirements(outstanding11→...→0).
All74 request-boundary matches are true, with41 outer returns. No pending NOR
operation remains and a delta is written. The endpoint journal retains32 records;
tail cap64 omits30 detailed candidates, while all128 scalar policy events remain
in the bounded trace. Observer2,514events/zeroerrors is not an uncapped CPU trace.

Both captured GUI/1007 wait frames match their native return chains. Terminal
group0 counters11/12, group1 counters12/13 and event614/624flags0 do not prove
startup release. All43 recorded created contexts enter plus next;51 resumes
across33 contexts,94 switches/69 publications/42 selectors, IRQ/causes0.
The logo is unchanged; no Home, natural IRQ/wakeup or settings proof follows.

Whole033 is **FAILexit1** at halfword read06004008,
PC03B726C6/opcode0A89/LR03B726B9/SP0314F558/CPSR40000033.
Readback/status was outside that run's write-only interrupt-setup contract.
Work31,051Q/31,059,000requested/10,770,012entries;imports23,411/978,497bytes,
far alarm armed/finalcounter993632. See
[native033](native-contexts.md#original-reset-observation-033). M3/Home/game/
settings/current packaging/full regression remain unpassed/deferred.

## Historical v5 direct relocation callers and native032

The [historical contract](nor-byte-tail.md#v5-finite-direct-relocation-writer-source-contracts)
has50 focused PASS/0SKIP/24.81s plus223 retained PASS/0SKIP/133.56s on
unchanged fingerprint
`74e315d758987d50a601de8ece0b34a04b8aa51f81a75ec41a8bf48c070e864e`.
These273 selected cases span two disjoint batches; full regressions remain deferred.

Original-reset032 executes nine of ten new caller families(E277 unobserved),
58 effects(20 discarded-tail/20 prefix/14 low-byte/four consumed-upper) and
62 native NOR operations. Nine requests retire through native count/free/return,
outstanding11→...→2, with35 outer returns and all62 request-boundary matches
true. The bounded journal retains32 records; detailed events cover all58 effects.
Software unlock has nine call/entry/lock-clear/return traces, but no waiter pop,
ready admission or event8 route. No native wake/settings/cold-restart claim follows.

Whole032 is **FAILexit1** at3C57A/8800/CPSR33/LR03B70347,
SP0314DD38: the task/profile/full-frame guard rejects this different frame.
Source0314DDC6=7F, odd operand0314DDC7, remaining1, target02E202BE,
savedreturnED0B; requiredS+0x224(548 bytes) ends0x0314DF5C past profile end0x0314DF20.
All2,199events<4,096/zeroerrors; work30,849Q/30,858,000requested/
10,632,499entries, imports23,409/978,487bytes. IRQ/causes0, far alarm
armed/finalcounter987168, logo unchanged;41 first entries and49 resumes across32
contexts remain unchanged. See [native032](native-contexts.md#original-reset-observation-032).
M3/Home/game/settings/current packaging/full regression remain unpassed/deferred.

## Historical v4 structured FT17 lanes and native031

The [historical contract](nor-byte-tail.md#v4-structured-ft17-source-ownership-and-byte-lanes)
has203 focused checks PASS/0SKIP/98.45s and20 disjoint lifecycle checks
PASS/0SKIP/34.51s on unchanged fingerprint
`571c74f68fd614cb892e3e042de760441efd5acfeca3a3be8b840dd4ec9dee22`.
These223 selected cases span two batches; full regressions remain deferred.

Original-reset031 reaches all four queued source families plus the exact
legacy proof, with both original target parities in aggregate. Initial-marker
full-Q admission is odd-target; its even-target route uses legacy ownership.
Nineteen effects(six tail,
six prefix, seven actual low-byte) are followed by19 native NOR programs.
The consumed-upper-byte lane remains controlled-fixture-only. Three requests
with payload counts0A/01/04 retire through12 matching outer returns and three
native free/count/return sequences, outstanding11→10→9→8. No pending NOR work
remains and a delta is present; optional reply/settings/cold restart are unproved.

Whole031 is **FAILexit1** at3C57A/opcode8800/CPSR33,
LR03B70347/SP0314DCD8: saved returnE031 is an excluded relocation source
family. Local source0314DDBA contains7F, odd operand0314DDBB, remaining1,
current NOR target02E202B6; backing Q030058CC has count8. No fallback executes.
All1,856events<4,096/zeroerrors; work30,640Q/30,649,000requested/
10,478,963entries, imports23,381/978,437bytes.41 firstentries plus next and49
resumes plus next across32 contexts remain unchanged, with IRQ/causes0,
far alarm armed/finalcounter980480 and unchanged logo. See
[native031](native-contexts.md#original-reset-observation-031). M3/Home/game/
settings/current packaging/full regression remain unpassed/deferred.

## Historical v3 coherence guard and native030

The [marker/coherence contract](nor-byte-tail.md#v3-later-even-target-markers-and-request-coherence)
has99 affected checks PASS/0SKIP/48.01s on its historical repaired fingerprint
`95daf1944830e1fa070c8ab02f9131d93053426a50bfac031924993fc96327ba`.
It adds four Q-to-native-argument bindings and coherent synthetic fixtures.
That v3 guard's original-reset path is **NOT_RUN**. Prior35+135 checks
and native030 belong to historical7fb08a8d…; there is no current170-pass claim.

Historical030 completesF7/F1/0F tail effects, one prefix/five payload effects,
nine native NOR programs and four matching outer returns. First-request native
queue-free entry, outstanding11→10 and return0 pass; optional reply and wakeup
are not observed. All captured Q fields agree with the added checks, but that
comparison does not execute current code. All1,773events<4,096/zeroerrors;
NOR completed9/pendingNone/deltaTRUE, IRQ/causes0, logo unchanged.

Whole030 is **FAILexit1** at3C54A/CPSR20000033/LR03B70347/SP0314DCD8:
the next Q03005884/id2D has count1, initial payload03005894 and DEC3-localF7
with odd original target02AA989D. This lies outside the admitted even-target
marker/even-count bulk guards; no next prefix effect completes. Work30,563Q/
30,572,000requested/10,415,617entries;imports23,373/978,415bytes.
41 firstentries+next/49 resumes+next across32 contexts remain unchanged.
See [native030](native-contexts.md#original-reset-observation-030).
M3/Home/game/settings/current packaging/full regression remain unpassed/deferred.

## Historical native029 owned byte-lanes checkpoint

The [v2 byte-lane contract](nor-byte-tail.md#v2-discarded-prefix-versus-consumed-payload-byte)
has53 affected checks PASS/0SKIP/19.32s on unchanged final fingerprint
`ec42463c36d7a6017df190d922fcafc0c387018cde749d33e8f1bd8b44cec02c`.
Initial171 retains167PASS/4FAIL/0SKIP/111.56s atd42f172c…; the four new
prefix-merge CPSR expectations were corrected from20000033 to native33.
Production is unchanged;118 byte-identical other risk checks pass on that prior
tree. No single final171-pass/full-suite run is claimed.

Original-reset029 captures the full live frame/queue/pool relationships and
completes one prefix/five payload virtual effects, six original40/data sequences
and original writer POP0. Seven total NOR operations complete, none remains
pending and a delta is written. This is boot metadata, not settings; native
reply/queue retirement and native cold restart remain unproved.

Whole029 is **FAILexit1** at3C57A/CPSR33/LR03B70347/SP0314DCD8.
Its count1/mode1 source0314DD9C/target02E30DBC now has maskF1 and saved
ancestor03B6DF55, beyond the retained7F/F7/B6DEC3 frame contract. It rejects
before the LDRH or another assist. Counts remain43 initializedTCBs/68 runnable
publications/84queue/42creatorreturns/40selectors/90switches/41firstentry+next,
with49 noninitialresumes+next across32 contexts. IRQ/causes0; far alarm remains
armed/final977408 and logo unchanged. All1,752events<4,096/zeroerrors.
Work30,544returnedQ/30,553,000requested/10,400,485entries;imports23,370/
978,409bytes. See [native029](native-contexts.md#original-reset-observation-029).
M3/Home/game/settings/full regressions/current packaging remain unpassed/deferred.

## Historical native028 one-byte NOR-tail checkpoint

The [NOR one-byte-tail contract](nor-byte-tail.md) has **196 selected checks
PASS /0 FAIL /0 SKIP**,106.57pytest seconds, on unchanged fingerprint
`1a519c409ea36cb1bdea6e9bdcd1f41509be49fab82497b53fd69ba9f4d68f81`.
Original-reset028 records all seven candidate/virtual-effect/native-merge/
count-source/program-command/data/POP-return boundaries with zero errors.
The actualF7 byte and complete live54C code/allocation identity validate;
one temporary0 assist leaves subsequent NOR instructions native. Original
40/data1417 at02E30DBC completes one pending operation, native status80/
ARRAY and return0. A delta is written for boot filesystem metadata, not settings.
A separate no-CPU/read-only host process reopens only the unchanged delta and
confirms1F14→1714; native reply/queue retirement and native cold loading remain
unproved.

Whole028 is **FAILexit1** at unscoped ThumbLDRH0003C54A/opcode8BC9,
address0300608F/width2, LR03B70347/SP0314DCD8/CPSR20000033.
Counts remain43 initializedTCBs/68 runnable publications/84 queue entries/
42 creator returns/40 selectors/90 switch-restore paths/41 actualfirstentry+next.
There are49 noninitialresume+next events across32 contexts. No natural IRQ/causes or transformed
overlay execution is observed. All1,713 events fit below4,096 without errors.
Work30,532returnedQ/30,541,000requested/10,393,873entries;imports23,370/
978,409bytes. NOR has one completed operation/no pending/deltaTRUE;logo
unchanged and far alarm still armed. See [native028](native-contexts.md#original-reset-observation-028).
M3/Home/game/settings/full regression/current packaging acceptance remain
unpassed/deferred. This does not reinterpret the original odd LDRH as executed.

## Historical native027 free-counter programming checkpoint

The [free-counter alarm contract](free-counter-alarm.md) has **225 selected
checks PASS /0 FAIL /0 SKIP**,168.68pytest seconds, on unchanged fingerprint
`ab2b76c9df512f767acf751e5c99cb67753a215bab96b49983405067afaa9f42`.
Original-reset027 on that tree records all seven programmer retirement events,
including the original6026=1 store and POP return. The virtual alarm is armed
generation1/target0116E3C8/parts[0,29156,139], programmedcounter976416,
deadline598911221760. Finalcounter976960 is still far before that deadline;
no native expiry, ACK, IRQ or causal task wakeup is established. Worker8002's
initializer returns and enters its group barrier.

Whole027 is **FAILexit1** at ThumbLDRH0003C57A/opcode8800,
address0314DD9D/width2, LR03B70347/SP0314DCD8/CPSR33. The existing ARM7
boundary rejects odd-halfword behavior without a scoped policy; no later load
or startup completion is claimed. The copied native NOR-program role
is STRONG INFERENCE from static/trace correspondence; full runtime copy
identity was not captured here, and no NOR operation completes.43 initializedTCBs/68 runnable publications,
84 queue entries/42 creator returns/40 selectors/90 switch-restore paths yield
41 first entries plus next and49 noninitial resumes plus next across32 contexts. IRQ entries/
causes remain0. All1,706 events fit below4,096 with zero observer errors.
Work30,530returnedQ/30,539,000requested/10,392,648entries;imports23,370/
978,409bytes. NOR has no completed/pending operation or delta;logo unchanged.
See [native027](native-contexts.md#original-reset-observation-027).
The225 checks include a synthetic no-work original-vector IRQ fixture, not
boot-created deferred work or wakeup proof. Full regressions remain deferred,
current packaging NOT_RUN, and M3/Home/game/settings stay unpassed.

## Historical native026 unchanged-code continuation

The [protected-tail contract](flash-execute.md#original-reset026-corrected-wait-and-bounded-filesystem-progress)
records a separate run from original reset on unchangedad4fa54b4f1185156ed6667e25ecfee0f39dee6eddaa992af4e591b669fa0cfa.
The351 focused checks were not rerun. Corrected8001 barrier-wait SP-38 passes;
nine stages are accepted with no barrier return. Previous025/error is unchanged.

Worker8002 selectors0..5 each return1;5,898 record-copy candidates/helper
returns,120 resolver entries,42 sampled known returns and77 preceding returns
not sampled show bounded native progress. `active_resolver` is not a live lease:
its final call may already have returned at an unsampled caller. Bound77,
maxindex76/maxrewrites0 are observed; this does not prove120 complete calls.

Whole026 is **FAILexit1** at halfword0600D018=1, PC03B5E38E/LR03B5E389/
SP03157F78/CPSR33/TCB23FC8002. Counter976416 at store candidate,976448
final, gate1/IRQ0 do not establish timer semantics, arming or expiry.40 first
entries and47 resumes continue; all1,665 events fit below4,096 with zero errors.
Work30,514returnedQ/30,522,000requested/10,377,903entries;imports23,366/
978,336bytes. NOR has no completed/pending operation or delta;logo unchanged.
See [native026](native-contexts.md#original-reset-observation-026).
M3 remains partial at the unresolved transaction; no test/full-regression/
packaging/Home/settings acceptance is added.

## V5 protected-tail execution checkpoint

The [current virtual execute policy](flash-execute.md) supplies one contiguous
original protected-tail view[02EC0000,03000000), with independent image/ARRAY/
command/rollback/HLE guards. Its351 selected checks pass/0skip/136.15s on
unchanged fingerprintad4fa54b4f1185156ed6667e25ecfee0f39dee6eddaa992af4e591b669fa0cfa.
The86 OT-715 checks are synthetic bus fixtures, not firmware boot coverage.

Original-reset025 individually accepts eight8001 entry/PUSH/frame/list/heap/
barrier stages. One following wait observer has the wrong expected stack:
actual entry-38(worker20+barrierPUSH18) differs from predicted entry-40.
The archived error is retained; the whole8001 wait route does not pass.
Guest/run-manifest/observer-document status is **BUDGET_EXHAUSTED exit2**;
observer CLI also exits2. Outer tool exit1 reflects independently reproduced
PowerShell status propagation, not that passive error. This is not
a strict hardware blocker. TerminalPC16122/LR16123/SP03157D78/CPSR33 is after
a memory import, not a proven wait. Work is29,992 returned quanta/30M requested/
10,303,240 entries; imports22,878/934,598 bytes.

Overall43 initializedTCBs/67runnablepub/84queue/42creatorreturns/39selectors/
87switches yield40 distinct first-entry-plus-next paths and47 noninitial resumes
plus next across31 contexts. All1,648 events fit below4,096; one observer error,
zero naturalIRQ/causes/generated-RAM entries. NOR has no completion/pending/delta;
logo unchanged. M3 is PARTIAL/BUDGET_EXHAUSTED. See
[native025](native-contexts.md#original-reset-observation-025) and the contract
for preserved statuses/observer identity. No full regression or current packaging
pass is claimed; these remain deferred/NOT_RUN.

## Native1007 auxiliary configuration checkpoint

The [auxiliary configuration contract](aux-serial-config.md) retains the exact
native1007 configuration path with explicit tentative virtual cold zeros,
separate consumed BASE snapshot0 and one discarded C314 input0. It supplies
no TX/RX/status-ready/SIM/IRQ service or power transition.

Initial `aux-config-v1-focused-001` retains314PASS/19FAIL/0SKIP,127.63s,
on fingerprint5c958dd0794bb0355c6cf22541a453481b689b86ec71d44ec15344908cc3ca2d.
All278 existing selected risk cases pass there;19 new progress cases expose
the component rejecting CoreMachine's legitimate live Board STRH marker.
The narrow repair permits only that exact typed current write marker and adds
negative lease cases. The **62 affected checks pass**, zero skips,19.64s, on
final fingerprint7065aba2c26af0766058b997406dc11d6e6b212c1773de7fc43aee3f111da6a5.
Only the new module/test change. The eight existing risk files were not rerun
on that final tree; there is no claimed final333-case/full-suite pass.

Independent original-reset024 on the final tree passes29 accepted transactions
and14 passive native boundaries, including original cache stores, helper POP,
four callback registrations and outer POP return03B3D768. Native cache values
are A150/0300/A000/0100/8000/snapshot0; step29/done/ownerNone does not itself
prove returns. Physical purpose and cold values remain virtual/unknown.

Whole024 is **FAIL**, exit1, before protected fetch02EFA6FC/raw6FA6FC,
width2, LR03B80EF3/SP03158A90/CPSR20000033, TCB23BC. Its33rd loaded
entry does not execute. Overall43 initialized TCBs/60 runnable publications,
84 queue entries/42 creator returns/32 selectors/66 switches yield32 actual
first-entry-plus-next paths and33 noninitial resumes plus next across22 contexts.
Natural IRQ/causes remain0. All1,414 events fit below2,048 with zero errors.
Work is24,010 returned quanta/24,011,000 requested/9,492,685 entries;
imports17,236/418,866 bytes. NOR has no completion/pending/delta and logo is
unchanged. See [native024](native-contexts.md#original-reset-observation-024).
M3 remains partial; full regressions stay deferred and current packaging is NOT_RUN.

## Native4002 entry and group-barrier wait checkpoint

The [v4 protected execution contract](worker4002.md) adds ten exact Thumb
bodies and eight split ARMv4T bridges across three additional protected pages.
It supplies original bytes, not a task/handle/ready/message endpoint. Parent4000
registers4002 dynamically; its selector and software status bytes do not identify
an application or physical hardware role.

The [exact focused commands](worker4002.md#focused-validation-and-preserved-repair)
record **271 PASS /1 FAIL /0 SKIP**,139.26pytest seconds, on fingerprint
`ca5c66a1a69a19b32d51211edfae63649968fdb1e1775fbd5b5fe062d1cbd4c9`.
The sole stale assertion denied an executable backend page at02EC0034, now
inside the intentionally backed02EC0000 page. A test-only repair checks the
actual strict Thumb instruction guard with unchanged protected state;
**1 PASS /0 SKIP**,0.79s, on final fingerprint
`e4ad64b398933d1aa150f492995b4aa3ea6195aecf9d8f7a5e52748b0b89b61d`.
Production source447ad607… is unchanged. The current272 selected cases pass
across both batches, not one272-pass run or a full regression; the initial
FAIL remains preserved.

Independent original-reset023 on the final fingerprint records eight guarded
4002 stages: entry, retired PUSH0x14, separate full0x28 frame, original status11
store, initializer entry/PUSH, group barrier4002/argument0 and native indefinite
wait. The wait is inside that barrier. There is no barrier/initializer return,
status12, receive1B838 or lower-fill candidate; no completed4002 initialization
or IRQ wakeup is claimed. All eight named stages pass, while M3 stays partial.

There are43 initialized new TCBs,55 runnable publications including readmissions,
84 queue entries(one head/83 tail),42 creator returns,27 selectors and51
switch/save/restore paths. All28 loaded targets execute a first entry plus next
instruction. Twenty-three noninitial resumes plus next instructions occur across
17 started contexts; none establishes natural IRQ causality. IRQ entries/causes
are0, with no generated-RAM entry or C000 readiness/wait. All1,242 detailed
events fit below2,048 with zero errors;12,697 NOR candidates are counter-only.

Whole023 is **FAIL**, exit1, at halfword `0x06000800=0x0200`,
`PC=0x03BB93A0`, `LR=0x03B45FE9`, `SP=0x0314C1E0`, Thumb SVC
`CPSR=0x33`. This different call context is rejected by the current bounded
cold-power endpoint, without a native OFF claim. Work is23,474 returned quanta /
23,474,000 requested instructions /8,957,085 entries; imports17,233 calls /
418,809 bytes. Fresh writable NOR has no completed/pending operation or delta;
view repair/retry is empty and the native128×160 logo is unchanged.

The first terminal timer snapshot captures stored model registers/counter,
including counter751168/requested clock mask800; it proves no arming, expiry
or IRQ. The terminal128-byte frame is not a complete ABI. See
[native023 evidence](native-contexts.md#original-reset-observation-023) for the
precise stage PCs, guards and preserved manifest limits. Full regressions remain
deferred; current packaging is NOT_RUN.

## Native3001 sequential initializer checkpoint

The [v3 protected execution contract](lower-initializers.md) adds ten exact
Thumb bodies and four ARMv4T bridges for sequential3018/3019/301A/301B/301C
initialization. The original caller also executes unchanged upper301E between
3019 and301A. The corrected C823BC literal selects02ED4B1C, while neighboring
02ED6D56 and other message handlers stay strict. No HLE/handle/status endpoint
is added; previous NOR repair/protection and memory-import contracts remain.

The [exact focused command](lower-initializers.md#focused-validation) passes
**239 cases, zero failed, zero skipped**,125.38 pytest seconds/126.13 host,
on unchanged fingerprint
`b749899d0f6b47f5bab3aa7d2807122226f02698d8ea284cebe0c8fe2a345358`,
base604e8b31354da499598bad72de4213a32e38a4eb. Counts are26 new initializer,
34 worker,51 execute-view,20 NOR,36 machine,20 lifecycle,10 selection and42
prefix cases. Its controlled bridges stop before callee bodies and do not
stand in for reset-to-initializer execution.

Independent original-reset022 on the same fingerprint passes the full six-call
sequence:6 entry+6 PUSH retirements+5 pointer-store retirements+6 original
returns+7 separate first3018 bridge/leaf/handle events. The native return values
are3018=032E6428,3019=032E6418,301E=032F29C0,301A=032E6FD8,301B=0,301C=2.
They are not normalized to a fabricated success result. Native selector3018 and
actual handle59 are observed through the original store/slot-claim path; the
host supplies neither. All30 initializer observations pass with zero errors.

There are43 initialized new TCBs,52 runnable publications (including readmissions),
84 queue entries (one head/83 tail),42 creator returns,24 selectors and42
switch/save/restore paths. Twenty-five trampolines load saved targets, but only
**24 distinct first entries and their following instructions execute**.
Seventeen noninitial saved-frame continuations plus next instructions occur
across13 previously started contexts, at original scheduler returnB80F26.
No natural IRQ or wakeup causality follows; IRQ entries/causes are0. C000
readiness/wait and generated-RAM entry remain unobserved. M3 stays partial.

Whole022 is **FAIL**, exit1, before the25th task's first instruction:
`PC=0x02EC09D0`, raw `0x6C09D0`, width2, Thumb SVC
`CPSR=0x20000033`, `LR=0x03B80EF3`, `SP=0x03157578`, TCB22FC,
loaded odd target02EC09D1. Terminal NOR mode/complete ABI are uncaptured.
All1136 detailed events fit below2048 without truncation or observer errors;
12,697 NOR-source candidates are a separate counter-only census. Work is23,419
returned quanta /23,420,000 requested instructions /8,911,010 entries; imports
17,224 calls/416,577 bytes. NOR has no completed/pending operation or delta,
view repair/retry is empty and the native128×160 logo is unchanged. See
[the detailed native022 record](native-contexts.md#original-reset-observation-022).
Full regressions stay deferred; current packaging remains NOT_RUN.

## Owned empty directory-prefix checkpoint

The [directory-prefix contract](directory-prefix.md) adds only the zero-count
copy8 caller15D26 with exact original code/fullframe/native buffer ownership.
Its status0 return is virtual and unused here; no payload, empty memory call,
cache operation, native free, list construction or pointer/count is supplied.
All other import, state and NOR guards remain separate.

The [exact focused command](directory-prefix.md#focused-validation) passes
**272 cases, zero failed, zero skipped**,111.64 pytest seconds/112.54 host,
on unchanged fingerprint
`ee0fc0643c1611c0f59031b7e4ca7792787d06507b03d338a232688205035e84`,
base `c43a32969cc4c167a2c3ffef46370f3ef7e63479`. The selection comprises42 new
prefix,197 imports,20 lifecycle, six selected hash-tail and seven selected
copied-data cases. Its controlled original BL/return fragment uses synthetic
ownership and stops before native free; it is not an allocator or boot fixture.

Independent original-reset021 confirms two complete0x90-byte caller frames,
including previously inferred S88 outer/S8C savedLR03B2D8BD, dynamic outputs,
actual global/profile/count and live pool bounds/class pointers/header/trailer/
descriptor ownership. Both no-ops complete without payload work; each original
free clears the allocated bit and decreases used count1→0. Native list/count
publication then returns atB2D8BC with S+90 and count3. The second operation
uses different source/destination/outer records. Each of the five separate
boundaries has two observations, with no observer error. This does not
retroactively expand020's128-byte strict-stop capture.

There are43 initialized new TCBs,48 runnable publications,84 ready-queue entries
(one head/83 tail),42 creator returns and20 selectors. Thirty native switches
include21 distinct initial trampoline/entry-plus-next paths and nine noninitial
saved-frame resumes plus next instructions across eight started contexts.
Those resume at original scheduler returnB80F26; no IRQ causality is inferred.
Natural IRQ entries/causes are0, C000 readiness/wait is unobserved and generated
RAM has no entry event. M3 remains partial. All980 detailed events fit below1024
without truncation; the12,697 NOR-source candidates are a separate counter-only
census. Future IRQ evidence needs an idempotent pre-hook observer phase protocol;
current021 has no IRQ or observer error and remains valid for its no-IRQ route.

Whole021 is **FAIL**, exit1, at protected fetch `PC=0x02ED6D28`, raw `0x6D6D28`,
width2, Thumb SVC `CPSR=0x33`, `LR=0x03C4E8FD`, `SP=0x03150548`.
That lower instruction has not executed; terminal NOR mode/complete ABI are
uncaptured. Work is23,352 returned quanta /23,353,000 requested instructions /
8,849,541 pre-instruction entries; imports17,215 calls/416,141 bytes. NOR has
zero completed/pending operation or saved delta; view repair/retry is empty.
The native128×160 logo is unchanged. See
[the detailed native021 record](native-contexts.md#original-reset-observation-021).
Full regressions stay deferred by the user; current packaging is NOT_RUN.

## Protected C000 worker and ARMv4T interworking checkpoint

The [lower-worker contract](lower-worker.md) extends the protected NOR view to
57 Thumb/21 ARM intervals in six exact pages. Original ARM bridge instructions,
upper native service bodies, vtable leaves and initializer code execute without
host return/task/queue replacement. Literal words, padding, nonempty payload
handlers, status2 recursion and unrelated workers stay nonexecutable. NOR
commands retain their original protection and repair/retry ownership.

The exact commands are in [focused validation](lower-worker.md#focused-validation-and-fixture-only-repair).
The first risk-selected batch is **250 passed, one failed, zero skipped**,
209.85s, on unchanged fingerprint
`32716936ec14792bc7473407397d986bf48c554d63d49f4a18a07108ba1e871c`.
The synthetic interval guard helper sets Thumb CPSR before writing an even PC;
the latter changes the engine context back to ARM. Production permissions,
actual original interworking/retry/state and all existing selected cases pass.
A test-only correction restores final CPSR after PC; all15 affected cases pass,
zero skips,4.00s, on unchanged final fingerprint
`709e756a471d4d129d5e7b6fbe12b2df26e93c6dc3d65ba941a6a9276d2723ad`.
Only the new test helper changes; all recorded production/legacy hashes match.
The **current251 selected cases pass across both batches**, not a single251-pass
invocation or full regression. Original failure/log/XML remain preserved.

Independent original-reset020 on the final fingerprint records C000's
pre-PUSH candidate, retired PUSH, initializer entry, Thumb bridge, ARM entry,
retired ARM literal load, original upper Thumb stub, retired MOVS0, native
stub return and initializer POP return. Every boundary occurs once. C000
readiness return, group/context returns, queue-loop entry and native wait are
not observed; initializer completion does not establish them.

There are37 initialized/runnable new contexts,71 ready-queue entries (one
head/70 tail links),36 public creator returns and seven selectors. All nine
switch/save/restore/trampoline/loaded-entry paths have distinct executed saved
entries and following instructions. No repeat entry visit is counted as another
first task start; no noninitial resume is recorded. The first creator remains
unfinished. All672 events fit below1024 with zero observer errors. Natural
IRQ entries/causes remain0; pending-list publication and generated-RAM execution
are absent. M3 stays partial.

Whole020 is **FAIL**, exit1, at a guarded count0 copy8 import:
`PC=0x10E8E`, `LR=0x15D2B`, `SP=0x03158CE8`, `CPSR=0x33` (Thumb SVC),
destination `0x0300E4B4`, source `0x0304F4A0`, `r2=0`, `r3=0x0400E769`.
The current caller's zero-copy contract is unproved and stays rejected.
The128-byte terminal frame is incomplete ABI evidence. Work is22,079 returned
quanta /22,080,000 requested instructions /8,475,057 pre-instruction entries;
imports16,228 calls/324,460 bytes, NOR-source candidates12,680. Fresh writable
NOR has no completed/pending operation or delta, and protected-view repair/retry
is empty. The native128×160 logo is unchanged. See
[the native020 observations](native-contexts.md#original-reset-observation-020).
Full regressions remain deferred by the user; current packaging is NOT_RUN.

## Two copied initialized-data fields checkpoint

The [owned data-field contract](copied-data.md) permits exactly two native
resource31 field copies into initialized scatter data. It preserves the
original pointer/open/close routines and descriptor references; the existing
memory-import path supplies only the unavailable two-byte copy primitive.
All other copied destinations and neighboring bytes stay protected.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_copied_data.py tests/test_ot756_rom_library.py tests/test_ot756_hash_tail.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_machine.py tests/test_ot756_machine_selection.py --junitxml=artifacts/shared/ot756-port/copied-data-v7-focused-001.xml -q
```

Result: **392 passed, zero failed, zero skipped**,204.83 seconds, unchanged
fingerprint `dff3431502ba4c9dae1f9cb0304d16b860ab4af8d2ef37bee7e4e1c362e14b6c`.
Totals are59 new copied-data,197 existing import,70 hash-tail,20 lifecycle,
36 machine and10 model-selection cases. All three external firmware variables
were configured; this selection does not run old-device firmware boots. The
native fixture enters three explicit original fragments after a real reset/heap
seed: actual resource31 open, both pointer/copy calls and actual close. Its
real handle/refcount and retired-history restoration are controlled-routine
evidence, not another boot. Previous checkpoint totals are not added to392.

Independent original-reset019 on that same fingerprint records two candidate
and HLE completion pairs, two original checked-wrapper POP returns and two
helper POP/initializer continuations. Both use native handle11/descriptor
0316367C, tag31, refcount1 and original narrow index/data pointers. The descriptor
does not change across either copy. The table already contains the same bytes;
unchanged table contents alone are not proof of copying. The guarded imports
account four bytes, and the independent mutated-data fixtures verify the write
semantics. No handle, getter, reference, factory value or flag is manufactured.

Native task progress reaches34 initialized/runnable contexts,65 ready-queue
entry observations (one head/64 tail links),33 public creator returns and five
ready-queue selector entries. Seven native switch/save/restore/trampoline and
saved-entry-loaded paths occur, but only **six** saved entries and their next
instructions execute. The seventh loaded pointer02EEF535 belongs to TCB1BFC;
fetch at02EEF534 is rejected before executing that entry. All606 detailed events
fit below the1024-event cap with zero observer errors. This is additional native
queue/dispatch coverage, not IRQ wake/resumption or complete M3.

Whole019 is **FAIL**, exit1, at a protected lower-NOR fetch outside the eight
admitted instruction intervals: `PC=0x02EEF534`, raw `0x6EF534`, width2,
Thumb SVC `CPSR=0x20000033`, `LR=0x03B80EF3`, `SP=0x03156350`.
There is no seventh task-entry execution, generated-RAM entry, natural IRQ,
Home or settings pass. Work is21,808 returned quanta /21,808,000 requested
instructions /8,419,433 pre-instruction entries; imports total15,992 calls /
302,748 bytes, with12,680 NOR-source candidates. Fresh writable NOR has no
completed/pending operation or delta; the native logo remains unchanged.
See [the detailed native context](native-contexts.md#original-reset-observation-019).
Full regressions remain deferred by the user; current packaging is NOT_RUN.

## Native copied-code RAM and hash-tail investigation

The [independent runtime RAM](runtime-overlay.md) has exactly the original
metadata's range `[0x033FE000,0x033FF608)`. The original loader copies the full
block, then hashes and transforms four smaller ranges. Neither the code region
nor its transformed bytes alias the lower-NOR source.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_runtime_overlay.py tests/test_ot756_flash_execute.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_rom_library.py::test_state_roundtrip_retains_helper_ownership_and_rejects_foreign_policy tests/test_ot756_rom_library.py::test_nor_source_history_and_exact_owner_roundtrip_without_persistence tests/test_ot756_rom_library.py::test_backing_cache_is_omitted_and_recreated_for_the_fresh_restored_owner --junitxml=artifacts/shared/ot756-port/runtime-overlay-v1-focused-001.xml -q
```

Result on unchanged fingerprint
`8d2c5a068a667ef7bb8d2c0ede93f8647c9dbe66cd6112f6e89b811980db8ad2`:
**141 passed, two failed, zero skipped**,133.78 seconds. Both failures are new
tests. One incorrectly expects an unaligned ARMv4 word load atEND-2 to read
beyond END; its aligned containing word is valid, then rotates by16 bits.
The corrected test verifies that exact architectural result and unchanged
memory. The other controlled loader case reaches a genuine unsupported
zero-length hash-finalization copy after the full native block copy.

A targeted passive diagnostic invokes
`artifacts/shared/ot756-port/capture_hash_zero_fixture.py` and selects only the
corrected alignment case and the unchanged controlled loader case. Result:
**one passed, one known loader-contract failure**,32.89 seconds, no skips,
on unchanged fingerprint
`1c5c84a45f1bd1c05e9e51f6cdd3b5a9d8c3a09f18170e961fbe9bb596eae69b`.
Only the alignment test changed. A bounded full frame and live metadata records
are captured after the strict fixture stop; no guest value is injected. The
diagnostic manifest's `command` field combines the Python path with embedded
pytest arguments; its separate invocation-correction file records the actual
outer script invocation. The original manifest is preserved.

Independent original-reset017 on the latter fingerprint confirms the complete
5640-byte native copy and matching source/destination hashes. The same zero
tail then stops naturally, with the predicted frame/register relationships and
two preceding retired imports. No transform record retires in017; the whole
run is **FAIL**, not a completed loader or boot. See
[context evidence](native-contexts.md) and the
[strict finalizer-tail contract](rom-library.md#native-hash-finalizers-zero-byte-tail).
The full transform fixture retains its original success assertions for v6
validation; the failure has not been replaced by an expected-success stub.

The first v6 focused batch selected the new hash-tail checks, the complete
changed memory-import unit, runtime RAM, protected execution, machine and
startup lifecycle:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_hash_tail.py tests/test_ot756_rom_library.py tests/test_ot756_runtime_overlay.py tests/test_ot756_flash_execute.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/hash-tail-v6-focused-001.xml -q
```

Result: **405 passed, one failed, zero skipped**,210.67 seconds, unchanged
fingerprint `40c1b4c68dd0c75e8ccc6b292b23a3869bf09cc445e84de42052ffd8a7d55ae2`.
All69 new synthetic hash-tail checks and197 existing memory-import cases pass.
The full native fixture reaches the second transform, where a guard incorrectly
requires saved caller `r5` atS+F0 to remain033BAC94. A passive rerun of only
that failing fixture captures its actual second-record value033BACA1, matching
the original loader's digest cursor. The saved word is not read as ownership
by the hash routine; it is restored by its ordinary POP. The independent global
owner pointer and all live allocation/record checks remain required.

That diagnostic used
`artifacts/shared/ot756-port/capture_hash_zero_fixture_002.py`, one failing case,
39.06 host seconds, on the same unchanged fingerprint. Its copied observer and
bounded frame are model-owned; the failure and invocation are preserved.
The repair removes only that unconsumed saved-register comparison, adds a
positive arbitrary-scratch case and a negative for the actual global owner,
and leaves the full original transform fixture unchanged.

The repair selection was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_hash_tail.py tests/test_ot756_runtime_overlay.py --junitxml=artifacts/shared/ot756-port/hash-tail-v6-repair-001.xml -q
```

Result: **102 passed, one failed, zero skipped**,78.38 seconds, unchanged
fingerprint `1a2dc04c671a025140eaafaea18e48a78f2b956896a9cfa0b8e98260f3549457`.
All70 current hash-tail cases and32 other overlay cases pass. The unchanged
whole-loader fixture exhausts its2000-quantum execution budget; it neither
passes nor reports another guard failure. Only that fixture's work budget was
increased to5000 quanta, retaining its native copy, transform, allocation/free
and return assertions:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_runtime_overlay.py::test_original_metadata_alloc_copy_transform_and_free_remain_native --junitxml=artifacts/shared/ot756-port/hash-tail-v6-budget-repair-001.xml -q
```

Result: **one passed, zero skipped**,47.77 seconds, unchanged final fingerprint
`ec730b7ee0136886f419ecc96d7c7461c47d52beb8527ce5074d8e7e4e242aa7`.
Production is identical to the preceding repair selection; only the test budget
differs. Together the batches cover **407 current selected cases with passing
results**:70 hash-tail,197 memory-import,33 overlay,51 execute-view,36 machine
and20 lifecycle cases. This is not one all-green407-case invocation or a full
repository regression. The original failures, bounded diagnostics and malformed
diagnostic-command field with its invocation-correction sidecar remain archived.

Original-reset018 on the final fingerprint independently completes the native
full copy, four guarded zero tails, four finalizers with20 original digest STRBs
each, four transform loops and the loader's original POP return. The final
RAM-block SHA-256 is
`4d4f876a5436d870d1e15767359eeee8fc1cd16d99e4e86f90f1b50de20a7cf5`.
The host installs no digest or transformed bytes. No generated-code veneer or
RAM entry executes before the next stop, so generated-code execution is
**NOT_RUN**. See [the detailed context](native-contexts.md#original-reset-observation-018).

The observer retains544 events below its1024-event limit, with zero errors:
32 initialized contexts,32 runnable-state publications,61 ready-queue entries,
one head/60 tail link stores,31 public creator returns and four complete
switch/restore/trampoline/saved-entry paths. Queue counts include repeated
admissions and are not61 distinct tasks. There are two native ready-queue
selector entries, but no natural IRQ or task wake/resumption proof; M3 remains
partial. Native Home, games and durable settings remain unverified.

The whole run is **FAIL**, exit1, at the existing copied-scatter exclusion for
an original copy8 call: PC10E8E/LR23BE5, destination033CB780,
source02FFDC50, count2, SP03150CE0, CPSR33. This records the guard's scope,
not proof that the destination bytes are instructions. Work totals are21,702
returned quanta /21,703,000 requested instructions /8,360,073 pre-instruction
entries; imports total15,935 calls/302,607 bytes. Fresh writable NOR has no
completed/pending operation or saved delta, and the native logo is unchanged.
Full regressions remain deferred by the user for this and the next milestone;
packaging for this tree is **NOT_RUN**.

## Protected lower-NOR execution checks

The [bounded execute view](flash-execute.md) exposes original lower-bank
constructors while NOR command/status ownership remains with the flash device.
Its 51 new cases execute the original table suffix and constructors, verify
immediate data/fetch successors after uncancellable command stores, cover both
MMIO/page crossing directions and retain foreign transactions. State checks
cover command/pending NOR, fresh hooks, reset and rejected modified page blobs.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_flash_execute.py tests/test_ot756_flash.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_machine_selection.py tests/test_ot756_rom_library.py::test_state_roundtrip_retains_helper_ownership_and_rejects_foreign_policy tests/test_ot756_rom_library.py::test_nor_source_must_fit_the_exact_array_extent tests/test_ot756_rom_library.py::test_nor_exclusive_end_is_the_separate_ordinary_main_ram_source tests/test_ot756_rom_library.py::test_nor_source_never_bypasses_status_busy_suspended_or_foreign_ownership tests/test_ot756_rom_library.py::test_nor_source_history_and_exact_owner_roundtrip_without_persistence tests/test_ot756_rom_library.py::test_backing_cache_is_omitted_and_recreated_for_the_fresh_restored_owner --junitxml=artifacts/shared/ot756-port/protected-execute-v1-focused-001.xml -q
```

Result: **156 passed, zero skipped**, 89.53 seconds. The unchanged executable/test
fingerprint is `44a336ad8c3babca09f40332a50d27fb9fbb1222acd5702a13dbc12e6a376812`.
The file totals are51 execute-view,20 flash,36 machine,20 lifecycle,10 model
selection and19 selected memory-import cases. All three external firmware
variables were configured, but this selection does not run old-device firmware
boots. This is a focused component/integration check, not G1 or a full regression.
The controlled constructor fixture is not a reset-to-constructor boot proof.
Original-reset continuation evidence is recorded separately below.

Original-reset run016 on the same fingerprint independently passes five
constructor entries, five original returns, native table retirement and its
public return. All execute-view pages remain canonical, with no pending repair
or retry. It observes22 initialized task frames,41 ready-queue entries,
one head/40 tail links,21 public creator returns and two native context
switch/restore/trampoline/saved-entry paths, with zero observer errors. The
256-event detail cap is reached; later counts and the22-context registry are
retained, but their per-event snapshots are not all archived. No natural IRQ
or task wake/resumption occurs, so M3 remains partial.

The next strict stop is the original byte copy at `0x03FCBC62`, writing
`0x7A` to unmapped `0x033FE000`. Its live arguments are destination033FE000,
source02FF8000 and length1608, LR03CD75CD, SP0314E290, CPSR80000033.
That destination is outside the existing observed scatter RAM extent; its
physical role and complete lifetime remain unresolved. The source is actual
lower-image data, not a missing ROM function. Overall016 is **FAIL**, exit1,
after19,560 returned quanta /19,561,000 requested instructions /6,516,253
pre-instruction entries. NOR has no completed/pending operation or saved delta;
the native logo is unchanged. See [context evidence](native-contexts.md).

Reproduce the ordinary diagnostic route with the startup JSON profile in the
[guide](README.md), a fresh output directory and:

```powershell
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --config C:\external-config\ot756-startup.json --fresh-nvram --output artifacts/devices/alcatel-ot756/startup-continuation --max-quanta 30000 --lcd-capture
```

The ignored passive observer used for016 additionally records guarded context
and constructor boundaries from original reset. No PC, return, task, queue or
RAM result is supplied by that observer. Full regressions remain deferred for
the current and next milestone; no old-device boot regression claim follows.

## Native window configuration and first dispatch

The [window component](window-config.md) supplies only resource-derived
configuration and one explicit virtual stored-bit baseline. Original resource
open/get/close, provider allocation, callback registration, RAM updates and
returns execute as instructions. With all three external firmware variables
configured, the focused command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_window_config.py tests/test_ot756_interrupt_setup.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_board_identity.py --junitxml=artifacts/shared/ot756-port/window-config-v1-focused-001.xml -q
```

Result: **199 passed, one failed, zero skipped**, 175.79 seconds, unchanged
fingerprint `895e4576e3f9b6bb3ac53e3012062510cb13fc6ec07e626570fe6a5ad3069ea7`.
The sole failure was the new native fixture counting two shared branch PCs as
unique store-retirement markers. Both controlled fragments had actually
returned successfully. The corrected observer distinguishes flags1/2 and also
asserts the appropriate untouched/completed backing at the shared points.
No substantive resource/store/return assertion or production code changed.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_window_config.py::test_original_platform_calls_allocate_register_and_store_window_fields_from_reset_lcd --junitxml=artifacts/shared/ot756-port/window-config-v1-repair-001.xml -q
```

Result: **one passed**, 24.15 seconds, unchanged final fingerprint
`6adb553e3dd23ad10927ac65f29ca95c677ca99c13aaf64010b46864e10106d7`.
Only that test file differs. Together the runs cover200 distinct passing
cases:72 window,53 setup,36 machine,20 lifecycle and19 board; this is not one
all-green200-case invocation. The native fixture executes two explicit original
platform-call fragments from a real reset/LCD seed; it remains controlled
routine evidence rather than a boot.

Independent original-reset run015 on895e4576 passes all11 window boundaries
and both enclosing platform returns. Original native task creation then directly
admits and dispatches a new initialized frame through ARM restore, trampoline,
saved entry and its next instruction. This is direct admission; there is no
ready-queue enqueue or returned public creator handle. Two passive observer
checks incorrectly expected two-byte widths at Thumb BLsB80F22/B80EEE; original
code/state identities match, but those two intermediate events are unrecorded.
Their errors remain archived; the future observer now accepts their actual
four-byte widths. [The run context](native-contexts.md#original-reset-observation-015)
separates these observations from complete M3 acceptance.

The next stop is an original constructor-table target backed by protected lower
NOR, currently not executable. It is not the missing0400 library. Overall status
remains **FAIL**, exit1, after19,535 returned quanta /19,536,000 requested
instructions /6,491,573 pre-instruction entries. No natural IRQ or saved NOR
delta occurs; the logo is unchanged. M2 passes only its essential-startup scope
with existing resource/physical/HLE limitations. M3/Home/settings remain
incomplete. Full regressions stay deferred for this and the next milestone;
current packaging is NOT_RUN. No native rerun followed the fixture-only repair.

## Native interrupt-setup checkpoint

The [write-only initialization pair](irq-setup.md) retains native stores,
handler installation and RAM/return instructions without creating IRQ/status
effects. This batch also fixes JSON reporting during active channel RMWs.
With all three external firmware variables configured, the focused command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_interrupt_setup.py tests/test_ot756_channel_config.py tests/test_ot756_platform_services.py tests/test_ot756_interrupts.py tests/test_ot756_irq_dispatch.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_board_identity.py --junitxml=artifacts/shared/ot756-port/irq-setup-v1-focused-001.xml -q
```

Result: **275 passed, 53 setup errors, zero skipped**, 244.76 seconds, unchanged
fingerprint `d5537495ec9445aacf0503ca8f1ee93924b0b431f96d5481859d3e0bc688f753`.
All53 errors came from the new test file importing a module as `setup_module`,
which pytest reserves for a setup function. The other cases pass:112 channel,
72 platform,14 interrupt,2 controlled native IRQ,36 machine,20 lifecycle and19
board. The channel cases include whole-machine JSON at all nine pending phases.

The alias alone was renamed in the new test. An inherited LCD source-comment
range typo was also corrected, `FCC624..FE7DA0` to `FCC624..FE77A0`; exact text
comparison and identical AST including positions prove no executable change.
Matching reset/timer evidence tables were corrected. No runtime range changed.
The repair command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_interrupt_setup.py --junitxml=artifacts/shared/ot756-port/irq-setup-v1-repair-001.xml -q
```

Result: **53 passed, zero skipped**, 40.37 seconds, unchanged final fingerprint
`a22bf414db72a76070796ee88c1ec40affa19781e277abb25030ed4b1e68fda6`.
Together these cover328 distinct passing cases on equivalent production code;
there was no single all-green328-case invocation. All source/test differences
between the snapshots are exactly the test alias and that source comment.

Independent original-reset run014 on d5537495 passes all five setup boundaries,
the three E2 boundaries and eight command/sample boundaries with no observer
errors. Native resource decode, clears and returns execute; no host task,
handle, result or return is supplied. The run remains overall **FAIL**, exit1,
at the next transaction shown above:19,521 returned quanta /19,521,000 requested
instructions /6,477,115 pre-instruction entries. No full platform return,
regular task or natural IRQ is observed. NOR has no delta and the logo remains
unchanged. See [the native run context](native-contexts.md#original-reset-observation-014).
No redundant native rerun follows the test-alias/comment repair. Full regressions
remain postponed for this and the next milestone; current packaging is NOT_RUN.

## Sparse channel configuration checkpoint

The [new channel component](channel-config.md) preserves the original nine
ordered halfword RMWs, native resource/RAM/return/registration instructions and
the external port's single E800 backing. Its physical purpose remains UNKNOWN.
The initial central batch, with all three external firmware variables set, was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_channel_config.py tests/test_ot756_external_port.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_board_identity.py tests/test_ot756_signal_config.py --junitxml=artifacts/shared/ot756-port/channel-config-v1-focused-002.xml -q
```

Result: **306 passed, 65 failed, zero skipped**, 137.91 seconds, unchanged
fingerprint `077a64b57a19f6317f2a647af2c162f767c021e2b3136636c5b7279da9d74362`.
All failures occurred in the new test helper's nonexistent `Timers.snapshot()`
call, before the tested action. The other five files pass all259 cases
(103 external-port, 36 machine, 20 lifecycle, 19 board, 81 signal).
The native initializer fixture also passes in this batch. An earlier command
with a nonexistent state-test path collected zero cases and is retained as a
configuration FAIL in `channel-config-v1-focused-001.json`.

Only the new test helper changed: it now copies actual timer-owned fields,
excluding the host trace callback. Production code did not change. The repair
command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_channel_config.py --junitxml=artifacts/shared/ot756-port/channel-config-v1-repair-001.xml -q
```

Result: **112 passed, zero skipped**, 62.12 seconds, unchanged final fingerprint
`7dc60ffb991faefda76d7e717b49023ca385131342b81f13d31eda41b6e1de73`.
The combined affected coverage is371 distinct passing cases across the two
trees; it is not one all-green371-case invocation. No production source or
other test file changed between them. The fixture proves original initializer
and restored post-LDR continuation after manual entry, not a boot.

Independent original-reset run013 on the pre-repair077a64 tree passes all eight
separate channel boundaries with no observer errors, including actual resource
byteFF and native handle2. The next strict write is shown in the milestone table.
It remains overall **FAIL**, exit1: 19,517 returned quanta / 19,517,000 requested
instructions / 6,472,464 pre-instruction entries. E2/sample, regular tasks and
natural IRQ remain unexecuted; fresh NOR has no delta and the logo is unchanged.
See [the precise native context](native-contexts.md#original-reset-observation-013).
No second native run was made for the test-only helper fix. Full regressions
remain postponed for this and the next milestone. Current packaging is NOT_RUN.

## Owned query API and native IRQ checkpoint

The shared bounded query contract covers the two observed direct callers, with
the original fourteen-query prefix retained separately from later queued
transport leases. Its focused batch passes **369 cases, three deselected,
zero skipped**, 340.40 seconds, on unchanged executable/test fingerprint
`393d2494297d7f269191b838fa08c239061485877765e485695750f0b98777e7`.
The exact command, selected per-file counts and redundant-fixture exclusions
are in [serial evidence](serial-evidence.md). The combined original-routine
fixture reaches both jobs and all sixteen error cleanups through original
instructions; manual entry remains controlled-routine evidence.

The two new [source-19 fixtures](irq-evidence.md) prove original producer,
vector/handler, callback and IRQ return with FIQ masked or unmasked. Full banked
state comparisons and a restored original POP pass. These are neither natural
reset-to-IRQ nor task/wakeup acceptance. No shared CPU implementation changed.

Independent original-reset run 012 then naturally completes both jobs' native
tail, result, flag, busy and API-return boundaries, plus the original outer
query routine's return. All sixteen error leases have retired, with no payload
or host output/queue store. There are no observer errors. The next strict read
is the `0x060068C0` boundary in the milestone table.

The overall run remains **FAIL**, diagnostic exit 1, after 19,515 returned
quanta / 19,515,000 requested instructions / 6,470,958 pre-instruction entries.
Memory imports complete 15,361 calls / 282,684 bytes; eleven ordinary TXs total
24 bytes. No regular task or IRQ is observed naturally. E2/sample remain in
reset state, NOR has no completed/pending operation or saved delta, and the
native logo is unchanged. Full regressions remain postponed for this and the
next milestone by the user. Earlier checkpoints below retain their own trees.

## Startup services and finite EA verification

The subsequent queued-query checkpoint passes **213 focused cases, zero skipped**,
152.15 seconds, on unchanged executable/test fingerprint
`3e896ada3691a2e7674196eca52ecdae7045cde7ce9a1c1348eb078e05f186ca`.
Its exact command and 83/79/38/13 per-file breakdown are in
[serial evidence](serial-evidence.md). The original-routine fixture exercises
all fifteen errors and separate native cleanup/save-state intervals; manual
entry after a reset-to-LCD seed remains controlled-routine evidence.

Independent original-reset run 011 then passes the first queued job naturally.
Separate observations record controller reset, transport/wrapper/consumer
returns, tail advancement, result/flag stores, busy clearing and both outer
returns. All fifteen error transactions have retired, with no payload or host
result/flag/queue store. There are no observer errors. The next queued job has
the same poll return `0x03B4AD7F` but a different live frame and control byte
zero; it remains strict at the boundary in the milestone table.

The overall run is **FAIL**, diagnostic exit 1, after 19,476 returned quanta /
19,476,000 requested instructions / 6,450,409 pre-instruction entries. Regular
task creation/enqueue/dispatch, IRQ, E2/sample startup and NOR completions remain
unobserved. The native logo is unchanged and no storage delta is saved. Full
regressions remain postponed for this and the next milestone by user instruction.
The following sections retain earlier checkpoints and their distinct tested trees.

The new model-owned services add init-only E2 configuration and a separately
named virtual command/sample input; see [their contracts](platform-services.md).
The serial extension is limited to the original E0/F0/ten-EA/two-later-EA chain.
Original instructions still own resource access, queues, cleanup, outputs,
fallback flags and returns. These are bring-up dependencies, not Home or M3.

With all three external firmware variables configured, the first focused batch was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_serial_ea_error.py tests/test_ot756_serial_f0_error.py tests/test_ot756_serial_rx_error.py tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py tests/test_ot756_platform_services.py tests/test_ot756_power.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_board_identity.py tests/test_ot756_signal_config.py tests/test_ot756_machine.py tests/test_ot756_machine_selection.py tests/test_machine_selection.py tests/test_device_definitions.py --junitxml=artifacts/shared/ot756-port/startup-services-v4-focused-001.xml -q
```

Result: **623 passed, one failed, zero skipped**, 369.62 seconds, on unchanged
executable/test fingerprint
`e9cc448443ca7a4d96b8b29e6f65fe07b8a95e37f28f41bd4e1891fcaffdc4d9`.
All 72 platform cases pass, including original E2/command/sample instructions
on explicitly host-installed original copy bytes and synthetic frames. That
fixture executes neither reset nor a reset-to-LCD prefix. Serial routine
fixtures use a real reset-to-LCD seed followed by manual original routine
entry; they likewise do not establish reset-to-EA or Home.

The sole failure was the multi-query EA fixture at the later transmit proof.
**CONFIRMED — BINARY:** Thumb `LDR` at `0x03B4AAFE` uses aligned PC
`0x03B4AB00` plus `0x14C`, giving literal `0x03B4AC4C` and source
`0x0315F57B`. It does not use neighboring literal `0x03B4AC50`.
Native initialization gives bytes `CE A0`; original `0x03B4AAF8(0xC0)`
retains the low six bits and produces `CE E0`. Earlier `CC FF`/`DE D5`
guesses belonged to neighboring records. The repair preserves exact width,
stack, packet, ownership and chronology checks while correcting that address
and packet. It also adds relevant wrapper/literal identities and a bounded
retired-proof lifetime fix; active admissions and the 14-query cap stay strict.

The affected serial repair batch is recorded separately; the 624-case batch
was not rerun. Canonical source/report hashes and configured image paths remain
in ignored `artifacts/shared/ot756-port/startup-services-*.json`. Full repository
regressions remain deferred for this and the next milestone by user instruction.

The repair command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_serial_ea_error.py tests/test_ot756_serial_f0_error.py tests/test_ot756_serial_rx_error.py tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py --junitxml=artifacts/shared/ot756-port/startup-services-v5-serial-repair-002.xml -q
```

Result: **245 passed, zero skipped**, 241.63 seconds, on unchanged fingerprint
`8bf6648b56a0fc82b81869e685fbd65137d25027ca271e46a65f559c6ea4f483`.
There are 79 EA, 43 F0, 72 E0, 38 TX and 13 serial-state cases. The combined
original-routine fixture now completes all 14 query errors and native returns,
preserves output bytes `0x60`/`0x12`, observes both original consumer branches,
and retains all non-time NOR fields. Evicted historical proofs, pending ordinary
TX restoration and strict active admissions are also checked. Only the two
serial production modules and the new EA test file differ from the first
batch; platform/board/profile/state source and all other test files are unchanged.

Original-reset run 009 then naturally passes those same 14 query errors and
cleanup boundaries, stopping at the new EA caller in the milestone table.
Its two observer diagnostics occur only at that new context: the old generic
frame-capture bound was `0x100` bytes but this frame requires `0x110`, and the
finite EA observer mistakenly tried to classify an out-of-scope thirteenth EA.
Both original diagnostics are preserved. Earlier twelve-candidate/transport/
wrapper/consumer events and the native bit-three-clear branch pass independently.
The observer is corrected separately for the next bounded run; no production
guard is relaxed and no whole-run success is claimed.

The corrected observer's independent run 010 uses the same original-reset
command as run 009, changing only the fresh output directory:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/observe_m3.py $env:OT756_FIRMWARE --output artifacts/devices/alcatel-ot756/m3-context-observation-010 --counter-ticks 32 --max-quanta 30000 --lcd-capture --writable
```

It retains fingerprint `8bf664…` before/after, records all twelve EA candidate,
controller-reset, transport-return, wrapper-return and consumer-return events,
and both native consumer branches. E0/F0 plus EA attempts/errors/cleanups total
14/14/14, idle with no pending error/token. There are no observer errors.
The complete observable summary agrees with run 009 after excluding only the
isolated storage path; this is not full-RAM or complete banked-state equivalence.

The overall result remains **FAIL**, diagnostic exit 1, at the new caller.
Its full `0x110`-byte terminal frame is captured: saved EA consumer return
`0x03B4AD7F`, native query word `0x03B4AC85`, result initialized to `0x03FF`,
and the shared original platform caller. A ninth ordinary TX is `CE F2`,
distinct from the earlier `CE E0`. There are 19,474 returned quanta /
19,474,000 requested instructions / 6,448,397 pre-instruction entries. No
regular task frame/enqueue/dispatch, IRQ or NOR completion/pending operation
is observed; no delta is saved. The native logo is unchanged. E2/sample
remain **NOT_RUN** in the reset route, despite passing their controlled
instruction fixtures. M2/M3, Home and settings remain incomplete.

## Earlier serial F0 checkpoint and native continuation 008

The parent policy is now `ot756-tx-token-fifo-platform-e0-f0-error-v3`;
its child is `ot756-platform-e0-f0-serial-virtual-error-v2`. Only the initial
F0 query following the completed native E0 error/cleanup is added. Its distinct
live frame and a typed, chronological proof of the retired E0 transaction are
required. The virtual endpoint supplies an error and a discard-only token;
original instructions retain ownership of cleanup, return values, the zero
output word and the fallback flag. EA and other F0 contexts remain strict.

With `OT756_FIRMWARE` configured, focused verification was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_serial_f0_error.py tests/test_ot756_serial_rx_error.py tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py -k 'not test_original_e0_routine_uses_delayed_error_and_native_cleanup' --junitxml=artifacts/shared/ot756-port/serial-f0-v3-focused-001.xml -q
```

Result: **165 passed, one deselected, zero skipped**, 103.42 seconds, on
unchanged fingerprint
`4084089a0e133a527dc9516b7f900d611f429114be930ec0ebc84b8195d2d38a`.
The 43 new F0 cases include one controlled original E0→F0 sequence, with native
cleanup, failure returns and fallback store. It uses a real reset-to-LCD prefix
then manual routine entry, so it is not reset-to-F0 boot evidence. The single
deselected older E0 fixture is covered by that combined native sequence.
The other 122 cases cover existing E0, TX and serial-state behavior. Exact
source/report identities are in ignored shared `serial-f0-v3-validation-001.json`.
Full regressions remain deferred for this and the next milestone.

The independent original-reset command was:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/observe_m3.py $env:OT756_FIRMWARE --output artifacts/devices/alcatel-ot756/m3-context-observation-008 --counter-ticks 32 --max-quanta 30000 --lcd-capture --writable
```

Run 008 retains that fingerprint before/after. Separate passive observations
record the original F0 controller reset, transport and both wrapper returns,
fallback-store retirement and consumer return. All returns are zero; the
four-byte output stays zero and reply scratch remains unchanged. The original
store writes fallback flag 1. E0/F0 attempts/errors/cleanups total 2/2/2,
with no pending error or token. These are scoped **PASS** observations; the
entire run is **FAIL**, exit 1, at the next EA query in the milestone table.

There are 19,439 returned quanta / 19,439,000 requested instructions /
6,413,367 pre-instruction entries, with 15,336 memory imports / 282,525 bytes.
Seven ordinary TX transfers total 15 bytes. No IRQ, regular task creation,
enqueue, dispatch or observer error is observed. Fresh writable NOR has no
completed/pending operation or saved delta; the native logo remains visible.
The captured EA frame contains its native-preserved output word `0x0315F460`
and loop count 10. EA remains unsupported at this checkpoint. M2/M3 and Home
remain incomplete; current-tree packaging is NOT_RUN.

## Earlier serial E0 checkpoint and native continuation 007

The parent policy is `ot756-tx-token-fifo-platform-e0-error-v2`; its independent
child policy is `ot756-platform-e0-serial-virtual-error-v1`. The exact platform
E0 transaction gets a delayed virtual error and one discard-only TX token,
with no RX payload or guest result injected. Original instructions poll,
discard, deselect the pin, clear descriptor/controller/clock ownership and
return failure. All F0/EA queries and other E0 callers remain strict. Both
policies participate in state identity. See [serial evidence](serial-evidence.md).

With `OT756_FIRMWARE` configured, focused verification was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_serial_rx_error.py tests/test_ot756_serial_fifo.py tests/test_ot756_serial_state.py --junitxml=artifacts/shared/ot756-port/serial-e0-v2-focused-001.xml -q
```

Result: **122 passed, 1 failed, zero skipped**, 92.30 seconds, on frozen
fingerprint `3822c0b38fe479ed9c087f2fefb4fa67cffe551d9231d43d7e03321c3779ef04`.
The sole failure compared full NOR snapshots despite legitimate clock
advancement, after the native return/output/pin/descriptor/clock assertions
had passed. Only that fixture assertion was corrected to compare every
non-time storage field and separately require advancing time. The repair check:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_serial_rx_error.py::test_original_e0_routine_uses_delayed_error_and_native_cleanup --junitxml=artifacts/shared/ot756-port/serial-e0-v2-repair-002.xml -q
```

Result: **1 passed**, 42.00 seconds, on frozen fingerprint
`14a9c5f9d87ccf8e2db5edd8b06db242ac18026258b0e69a141521485f3b1e04`.
Production hashes are identical across both processes. There are 123 distinct
focused cases with one fixture-only repair, not a fresh 123-case final-tree
run. The controlled native case uses an original-reset LCD prefix followed by
manual entry into the original E0 routine; its result is not boot evidence.
Both trees, exact commands and report hashes remain in
`artifacts/shared/ot756-port/serial-e0-v2-validation*.json`.

The independent reset run was:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/observe_m3.py $env:OT756_FIRMWARE --output artifacts/devices/alcatel-ot756/m3-context-observation-007 --counter-ticks 32 --max-quanta 30000 --lcd-capture --writable
```

Run 007 retains the final `14a9…` fingerprint before/after. Passive events
separately record original controller-reset retirement, transport return,
wrapper return and platform continuation at `0x03B48D10`. Native output is
zero and reply scratch remains unchanged. The E0 component is idle with one
attempt, error and cleanup, and no token or pending event. These are scoped
**PASS** observations; the entire run is **FAIL**, exit 1, at the later F0
entry in the milestone table. Both original receive frames are captured.

There are 19,437 returned quanta / 19,437,000 requested instructions /
6,411,438 pre-instruction entries, with 15,336 memory imports / 282,525 bytes.
Only bootstrap-current TCB publication is observed; no regular frame, enqueue,
dispatch, IRQ or observer error. Fresh writable NOR has no completed/pending
operation or saved delta. The same native logo remains visible. M2/M3, Home,
games and native settings remain incomplete. Full regressions remain deferred
for this and the next milestone; current-tree packaging remains NOT_RUN.

## Earlier pair-table checkpoint and native continuation 006

Policy `ot756-memory-imports-thumb-status-nor-array-pairtable-v5` adds only
the original pair table's initial null-source, zero-byte copy. Full original
caller/code, both frames, fixed table owner, input tuple and live native pool
allocation must agree. It reads no zero-length payload, writes no destination
and invalidates no code cache. Native allocation, pointer publication, pair
stores, count updates and cleanup remain instructions. Older policy states
reject before session replacement. See [the contract](rom-library.md).

The frozen executable/test fingerprint is
`bc86c2fa95330ac60deeae045f1ce0768aaab937d7ff8caf0d4b7cb7784cf34d`.
With `OT756_FIRMWARE` configured, the focused command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_pair_table.py tests/test_ot756_rom_library.py -q --junitxml=artifacts/devices/alcatel-ot756/hle-investigation/zero-pair-table-routes/focused-001.xml
```

Result: **230 passed**, zero skips, 201.19 seconds, unchanged source/test tree
from before collection through completion. This comprises 33 new cases and
197 existing memory-import/table/NOR/cache cases. The one natural-seed then
controlled native append/growth/retirement fixture (111.906 seconds) is included,
not an additional pass. Manual later entries and free/clear fragments are
routine evidence, not a complete lifecycle API or boot. Canonical reports and
exact identities are `artifacts/shared/ot756-port/pair-table-v5-*`.

The independent original-reset run was:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/observe_m3.py $env:OT756_FIRMWARE --output artifacts/devices/alcatel-ot756/m3-context-observation-006 --counter-ticks 32 --max-quanta 30000 --lcd-capture --writable
```

Run 006 retains the same fingerprint before/after. Separate passive events
record the zero-copy candidate, its virtual completion, original pointer-store
retirement, original pair/count publication and the original return to
`0x03B2FC5E`. The native tuple is `0x80000001 / 0x80010000` at allocation
`0x03008948`, with global count 1. Production guards include the complete
caller literal pool; the observer's independent span list covers the pair
routine/pool and caller body, omitting that additional caller pool.

The overall result is **FAIL**, diagnostic exit 1 at the serial transaction in
the milestone table. There are 19,436 returned quanta, 19,436,000 requested
instructions, 6,410,559 pre-instruction entries and 15,336 completed memory
imports / 282,525 bytes. No completed-instruction count is claimed. Serial is
idle after six earlier transmit-only transfers / 13 bytes; its existing
discarded-token contract does not authorize this new receive path. No regular
context, enqueue, dispatch, IRQ or observer error is observed. Fresh writable
NOR has no completed/pending operation or saved delta. The native logo remains
unchanged. M2/M3, Home, gameplay and native settings durability remain incomplete.
Full regressions remain deferred for this and the next milestone; current-tree
package rebuild and G1/G2/G3 are not passed.

## Earlier external-port checkpoint and native continuation 005

The executable/test fingerprint is
`23a2b8beb9e7c820b4b2e6951a4485b7f2596cac02323d3327cfb4991781edcd`.
The [external-port component](external-port.md) owns two exact halfword
configuration registers and supplies an explicitly virtual unavailable input
to one original startup consumer. Native code returns error `0x11001020`;
its platform caller continues and overwrites that return itself. No command,
reply, ready bit, interrupt completion or host capability is added.

With `OT756_FIRMWARE` configured, the focused integration command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_external_port.py tests/test_ot756_machine.py tests/test_ot756_serial_state.py tests/test_ot756_startup_lifecycle.py -q --junitxml=artifacts/devices/alcatel-ot756/hle-investigation/e810-routes/focused.xml
```

Result: **172 passed**, 140.65 seconds, zero skips. A missing-field validation
precheck was reordered during that run; its loaded-source fingerprint was not
recorded, so this batch is earlier integration evidence, not a final-tree claim.
After source/test freeze, the changed module was verified with:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_external_port.py -q --junitxml=artifacts/devices/alcatel-ot756/hle-investigation/e810-routes/focused-final.xml
```

Result: **103 passed**, 37.30 seconds, zero skips, on the fingerprint above.
These cases overlap the 172-case batch. They include original-instruction RMW,
status-helper and failure-return fixtures, state round trips/reset and rejection
before live-session changes; manually entered fixtures are not boot evidence.
Canonical copied test reports are under
`artifacts/shared/ot756-port/external-port-checkpoint/`.

The independent original-reset command was:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/observe_m3.py $env:OT756_FIRMWARE --output artifacts/devices/alcatel-ot756/m3-context-observation-005 --counter-ticks 32 --max-quanta 30000 --lcd-capture --writable
```

Run 005 has the same executable/test fingerprint before/after. Its passive
observations establish the original error return at `0x03B48C5A`, entry into
`0x03B4790C`, and retirement of that routine's first flag-pointer load.
The external endpoint records one unavailable probe. This boundary passes;
the overall run is **FAIL**, diagnostic exit 1 at the new zero-byte import
shown in the milestone table. It records 18,067 returned quanta, 18,068,000
requested instructions and 5,112,276 pre-instruction entries; the final failed
CPU request is not a returned quantum. Imports complete 15,238 calls /
243,965 bytes. Only bootstrap-current TCB publication is observed, with no
regular context construction, enqueue, dispatch, IRQ or observer error.
The native startup logo remains unchanged. Fresh writable NOR has no completed
or pending operation and no saved delta. Home, games and native settings remain
unverified. Full regression testing remains deferred for this and the next
milestone; G1/G2/G3 have not passed. Current-tree packaging is NOT_RUN.

## Earlier cache and native continuation 004

The executable/test fingerprint is
`a195d9675584e4aa0e0108b133dfb9d606b9a2cdc7d95a33af1c2a5b2a4c25bd`.
The host-only immutable-image/NOR verification cache avoids repeated full-image
hashing for canonical immutable backing. Owner references, copied/current code,
caller/frame/allocation constraints, NOR mode/pending transactions and bounds
remain checked live; mutable/noncanonical image fixtures retain full checks.
The cache is excluded from save-state serialization and rebuilt lazily after
restore. Guest memory operations, virtual time and policy
`ot756-memory-imports-thumb-status-nor-array-tablecopy-v4` are unchanged.

With the supported external image configured, the changed module command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_rom_library.py --junitxml=artifacts/shared/ot756-port/cache-design/unit-file.xml
```

Result: **197 passed**, 43.31 seconds. The separately selected 21 cache cases
are included in those 197, not additional passes. The whole original table/
allocator fixture was rerun on this cached tree:

```powershell
.\.venv\Scripts\python.exe -m pytest -s -p no:faulthandler tests/test_ot756_table_native.py --junitxml=artifacts/shared/ot756-port/tablecopy-native-cached.xml
```

Result: **1 passed**, 37.36 seconds. This controlled routine fixture uses native
heap initialization then manually enters the table API; it is not boot, Home or
scheduler evidence. Cache design and exact identities are retained in
`artifacts/shared/ot756-port/cache-design/run-manifest.json` and
`tablecopy-native-cached-manifest.json`.

The independent original-reset continuation command was:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/observe_m3.py $env:OT756_FIRMWARE --output artifacts/devices/alcatel-ot756/m3-context-observation-004 --counter-ticks 32 --max-quanta 30000 --lcd-capture --writable --prefix-quanta 10000 --compare-prefix artifacts/devices/alcatel-ot756/m3-context-observation-003/summary.json
```

At 10,000 quanta, all compared summary fields and logical RGB match run 003;
the same live machine then continues. This prefix comparison is **PASS** for
those observations only: run 003 has no complete RAM/banked-register hash, so
full-state equivalence is not proved. Source fingerprints before/after are the
same `a195d967…` identity. The native startup PNG retains SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.

Run 004 is **FAIL**, diagnostic exit 1 at halfword MMIO read `0x0600E810`:
Thumb SVC PC `0x03B24E1E`, LR `0x03B24E1D`, SP `0x2A2C`, CPSR
`0x40000033`. It records 17,966 quanta, 17,966,000 requested
instructions and 5,076,336 pre-instruction entries; completed instructions remain
unmeasured. The memory HLE records 15,160 calls / 236,400 bytes and the passive
observer sees 12,341 NOR-source candidates. Only bootstrap-current TCB publication
is observed: no regular context construction, enqueue, native dispatch, IRQ
entry or observer error. Fresh writable NOR has zero completed/pending operations
and no saved delta. Reset, admission and startup-LCD milestones recur; M2/M3
and Home do not pass. See [native context evidence](native-contexts.md).

No current-tree package rebuild or full suite was run. Full regressions remain
deferred by the operator for **this and the next milestone**. The older wheel
below is tied to its `aaef77…` source and does not validate this newer HLE tree.

## Earlier table-copy continuation 003

Policy `ot756-memory-imports-thumb-status-nor-array-tablecopy-v4` implements
the native table routine's append/deletion no-ops and two opposite overlapping
suffix moves. The complete routine, frame, native pool slot, allocated header,
class descriptor and shared trailer are checked before completion. Allocation,
search, pointer/entry publication, counts and free remain original instructions.
See [ROM-library contracts](rom-library.md).

The changed memory-import module passed **176 tests**, 45.37 seconds, with
the supported external image. Its production SHA-256 was
`c29a8ab5de2d1fef73b731e80c2ccac71d7f840fe2d4d8301789705659c889f8`;
the checked unit file SHA-256 was
`ebc0fa5e3f68d915dcb8df0843829336188d1db72713566aecf3e211b62d5fa0`.
The independent whole original table/allocator fixture then passed **1 test**,
32.78 seconds. It observes genuine heap publication, then manually enters the
original routine with controlled arguments and stack. Native growth, both
overlap directions, full-capacity append, count updates and cleanup pass without
manufactured heap metadata. This is a routine fixture, not boot or dispatch.
Exact commands and setup corrections are in the linked contract; copied JUnit
results are `artifacts/shared/ot756-port/tablecopy-focused.xml` and
`tablecopy-native-fixture.xml`.

Original-reset continuation `m3-context-observation-003/` uses the executable/test
fingerprint `51d85577d6cea212df72de1a364036947c64ee3080837da8e31180aacd33ec14`,
unchanged before/after, fresh writable NOR and the same explicit startup profile:

```powershell
.\.venv\Scripts\python.exe artifacts/devices/alcatel-ot756/hle-investigation/observe_m3.py $env:OT756_FIRMWARE --output artifacts/devices/alcatel-ot756/m3-context-observation-003 --counter-ticks 32 --max-quanta 10000 --lcd-capture --writable
```

Result: **BUDGET_EXHAUSTED**, exit 2, after 10,000 quanta, 10,000,000 requested
instructions and 3,561,120 pre-instruction entries. The helper completed 7,507
calls / 177,643 bytes; 6,065 NOR-source candidates were observed. Only bootstrap
context publication was seen, with no regular frame, enqueue, dispatch or IRQ
entry and no observer errors. All reset/admission/startup-LCD boundaries recur;
the same logo is captured. There are no completed/pending NOR operations or
saved deltas. This is not a completed M2/M3 boot.

The budget ends at Thumb SVC `PC=0x13AAE`, `LR=0x13AAF`, `SP=0x2934`,
`CPSR=0x33`, just after the original copied 8-byte NOR read wrapper. Recent
sources advance by eight bytes to `0x029C0278`, record 79 in physical block 14
(native logical block 24). Binary termination and image metadata independently
show a bounded directory walk; this is progress, not an observed infinite loop.
Repeated full-image checks made this diagnostic replay expensive. The cache and
larger bounded continuation are validated separately in run 004 above.
Full regression testing remains deferred for this and the next milestone.

## LCD-startup checkpoint (`dc3bede`)

The executable/test fingerprint is
`aaef77e86ce2cffcf1423eb37f83c6a382c24cf7800c2ede0a9a9eb6544f4bc7`.
Documentation revisions are recorded separately. With all three external images
configured, the changed-module and selected shared-device batch was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_signal_config.py tests/test_ot756_pwm.py tests/test_ot756_clock_control.py tests/test_ot756_lcd.py tests/test_ot756_lcd_state.py tests/test_ot756_lcd_capture.py tests/test_ot756_milestone_tool.py tests/test_ot756_rom_library.py tests/test_ot756_machine.py tests/test_ot756_serial_state.py tests/test_ot756_startup_lifecycle.py tests/test_device_definitions.py tests/test_memory_alias.py tests/test_machine_selection.py --junitxml=artifacts/shared/ot756-port/lcd-startup-checkpoint-focused.xml
```

Result: **593 passed**, 189.99 seconds. The capture/state/milestone checks are
included in this count. Separately, `tests/test_ot756_lcd_native.py` passed
**6 cases**, 29.47 seconds, with `OT756_FIRMWARE` configured. Those controlled
fixtures seed original reset and then enter original blit APIs with synthetic
pixels; they validate wire packing, not native Home or an additional boot route.
The 67 LCD unit cases are included in the 593-case batch. These are scoped
checks, not the full repository suite. The operator explicitly postponed full
regressions for **this checkpoint and the next milestone**; G1/G2/G3 remain
unpassed and no absence-of-regression claim is made.

The named original-reset acceptance command was:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario lcd-startup --config artifacts/devices/alcatel-ot756/phone-startup-inputs.json --output artifacts/devices/alcatel-ot756/lcd-startup-checkpoint --max-quanta 10000
```

The explicit JSON profile selects `startup_latch=16`,
`hold_startup_contact=true`, and `counter_ticks_per_opportunity=32`; see the
[reproducible guide](README.md). `LCD_STARTUP_FRAME` is **PASS**, exit zero at
the requested stop: 2,069 quanta, 2,069,000 requested instructions and 2,060,456
pre-instruction entries. Completed instructions remain unmeasured. Original
instructions initialize the selected profile, write all 20,480 logical cells
and retire display-on. The live `lcd.png` is 128×160 with seven colors, showing
the ALCATEL startup wordmark and URL. Its SHA-256 is
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`.
Logical coordinates and RGB channel projection are explicit virtual policy;
physical panel wiring/orientation remain UNKNOWN. No GUI replacement or Home
screen is supplied. Fresh storage has no completed NOR writes or pending operation.

The passive `m3-context-observation-002/` continuation reaches the same startup
frame, then stops diagnostically after 2,494,000 requested instructions and
2,423,059 entries. The copied import PC is `0x00010E8E`, LR `0x03B72A3D`,
SP `0x291C`, CPSR `0x33`; `r0=0x030025D4`, `r1=0x030025D0`, `r2=0`.
The original BL is at `0x03B72A38`. This checkpoint has no implemented contract
for that zero-length append. Only bootstrap-current publication at `0x03B80138` was observed:
TCB `0x1A3C` has zero saved SP/stack base, with no initialized application
frame, enqueue, dispatch or trampoline event. See [native contexts](native-contexts.md).
This was that checkpoint's blocked M2/M3 boundary, not a completed scheduler milestone.

The LCD-checkpoint wheel was built using `pip wheel . --no-deps --no-build-isolation
--no-index --no-cache-dir`, installed into a separate ignored prefix and run
from outside the checkout in Python isolated mode. It has 198 members,
186 project Python files, six data files and all 17 OT-756 modules; all audited
member bytes match the source/metadata and no forbidden inputs were included.
All 53 loaded project modules came from the installed prefix. The installed
original-reset route independently reaches `LCD_STARTUP_FRAME` with the same
work counts and PNG hash. The 638,911-byte wheel SHA-256 is
`8eecebcf51aa41d7de8bcf17072fe713491d8ecf6b8723d606c558b46fe08565`.
Reports are under `artifacts/shared/ot756-port/lcd-startup-wheel/` and
`artifacts/devices/alcatel-ot756/installed-lcd-startup-checkpoint/`.
An ignored audit initially expected an all-white frame; its expectation was
corrected against the already completed native run, without rerunning the guest.
A current frozen-executable build and full suite are **NOT_RUN**.

## Earlier board and LCD continuation

The runs and counts in this section precede the current checkpoint above.

After checkpoint `66bbc25`, bounded D800/C0, display-pin and clock-selector
configuration lets original startup reach the LCD probe. See
[board configuration](board-config.md) for exact instruction guards, virtual
initial fields and the separate focused checks. These register endpoints retain
native writes; they generate no readiness or task result.

`LCDController` supplies a virtual `0x0773` probe response only at the original
guarded probe and records bounded controls/raw wire traffic. Native instructions
select the real profile, run its initialization state machine, set the full
128×160 window, transfer 10,240 words (20,480 halfword bus samples), and call
the original panel-on helper. The native entry word is `0x1230`. The full
stream contains 29 distinct words and 1,579 nonwhite samples; its retrospective
virtual projection shows the ALCATEL startup logo and URL. The earlier claim
of a uniform white clear incorrectly generalized from the bounded white tail.
This is startup evidence, not Home. Physical panel identity, orientation,
wrapping and color wiring remain unresolved; logical projection is virtual
policy cross-checked against controlled original blits. See [LCD evidence](resources.md).

The later `hle-lcd-enable-resume/` run stops at copy8 source `0x0281FFF8`,
length 8, destination `0x29A4`, copied Thumb BX `0x10E8E`, LR `0x13AAF`,
SP `0x2934`, CPSR `0x33`. The memory HLE deliberately rejected bus-owned NOR
sources under its first policy; it did not read dummy mapped bytes or modify
the destination. The run has 2,235,000 requested instructions and 2,226,371
observed entries, exit 1; its source fingerprint is
`871d28c54d0c9dd36afae5d5f76256e65ab21ca866a7c512d14da55b65c0e580`.
This is an M2 continuation with a diagnostic stop, not a completed milestone.

LCD unit checks passed **46 cases**. The integration/archive command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_lcd_state.py tests/test_ot756_machine.py::test_external_state_roundtrip_and_foreign_identity_rejection tests/test_ot756_machine.py::test_external_malformed_board_and_core_archives_reject_before_session_change --junitxml=artifacts/shared/ot756-port/lcd-state-focused.xml
```

It passed **13 cases**, 18.35 seconds, before the later display-on context
extension (the 46 unit cases cover that extension). State configuration includes
LCD and revised board/PWM policies; older incompatible diagnostic states reject
before live replacement. No full suite was run.

## Earlier guarded-HLE checkpoint

The following results describe earlier executable trees, not the current LCD checkpoint.

The main focused executable/test checkpoint fingerprint is
`a8a66d869d158cc434530e4e34153f3a67b270febead159bf7f333e6f85d6168`.
Documentation revisions are recorded separately in the ignored checkpoint manifest.
The following focused command configured all three available external images:

```powershell
$taskTests=(Get-ChildItem tests/test_ot756_*.py -File).FullName
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler @taskTests tests/test_device_definitions.py tests/test_memory_alias.py tests/test_machine_selection.py tests/test_savestates.py::test_json_arm_context_preserves_all_banks_and_real_exception_return tests/test_savestates.py::test_external_firmware_restore_and_identical_native_continuation --junitxml=artifacts/shared/ot756-port/hle-checkpoint-focused.xml
```

Result: **673 passed, 2 skipped**, 128.63 seconds. The 539 OT-756 cases
contributed 537 passes and two Windows symlink-privilege skips. The selected
shared/existing-device checks contributed 136 passes, including actual LG and
OT-715 save/load continuation. This was a focused checkpoint, **not a full suite**.
No full rerun was performed, following the operator's instruction. G1/G2/G3
remain unpassed; this result does not establish absence of all regressions.

Read-only review then found that constructing a reset/restored machine dropped
the live host `stop_at` setting. Both construction paths now retain it; a state
load uses the active session's boundary, not a boundary from the archived session.
Two original-reset regression cases exercise those behaviors without changing
the retired machine or NOR. The repair command, with `OT756_FIRMWARE` configured,
was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/stop-boundary-repair/focused.xml
```

Result: **56 passed**, 73.60 seconds. The repaired executable/test fingerprint is
`c4635fc38919e40c7fc8f2d3c25b88dbe154e228c68dab9c7e829ee2f7775993`.
The 673/2 result above predates these two construction arguments and two new
tests; it is not reported as a second completed run on the repaired tree.

The original-reset boundary checks were:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario startup-admission --config artifacts/devices/alcatel-ot756/phone-startup-inputs.json --output artifacts/devices/alcatel-ot756/hle-checkpoint-admission --max-quanta 10000
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario cold-off --output artifacts/devices/alcatel-ot756/hle-checkpoint-cold-off --max-quanta 10000
```

Both are **PASS**, exit zero at their named boundary. The first profile selects
source latch `16`, holds matrix contact `(sense=4, drive=2)`, and advances 32
virtual raw ticks per returned CPU opportunity. It reaches native
`STARTUP_ADMISSION`; the observer then releases the contact. The default cold
source-zero profile reaches `POWER_OFF` through original delay/poll/OFF
instructions. Neither boundary passes Home, scheduler dispatch or ordinary
power-key behavior. See [startup input evidence](startup-inputs.md).

Continuation under the powered profile in `hle-pwm-resume/` executes eight
guarded fills (328 bytes), six native serial transmissions (13 bytes), native
resource startup and stored PWM configuration. It stops strictly on
`LDRH [0x0600D800]`, PC `0x03B706F8`, LR `0x03B706F7`, SP `0x2A24`,
CPSR `0x33`, after 1,441,000 requested instructions and 1,431,940 observed
instruction entries. These are not completed-instruction or clock measurements.
That M2 stop was preserved rather than supplied a whole-aperture zero.

Equal-prefix held/released-contact runs have identical banked CPU, mutable RAM,
board time and instruction-prefix hashes before the first native sense read.
The contact alone changes the returned active-low bit: held reaches admission
after all eight resamples; released follows native cold OFF. Native resource
`1A` is opened, queried and closed with its real descriptor/refcount; native
length API execution was not observed. These are narrower native observations,
not full resource or keypad/menu acceptance.

The first HLE checkpoint wheel was built with `pip wheel --no-deps --no-build-isolation
--no-index`, installed into a separate ignored prefix, and run outside the
checkout with Python isolated mode. All 91 loaded project modules came from
that prefix; all 185 project Python files and six data files matched the wheel
and source, including all 16 OT-756 modules. Original reset reached
`STARTUP_ADMISSION`, exit zero, with the explicit powered profile and no saved
NOR. The wheel/member-content audit found no supplied firmware/C, private
inputs, dumps, states or credentials. Its SHA-256 is
`ad4fbfb877b3ffe65ffc27b7645e72c6a065e1f375e20966bec06ca22e296411`.
Reports are in `artifacts/shared/ot756-port/wheel-admission-checkpoint/`.
This validates that installed diagnostic route only. A then-current frozen-executable
build and full suite are **NOT_RUN**.

After the `stop_at` repair, a fresh wheel and isolated installation repeated
the same original-reset admission route successfully. Its 197 members,
185 project modules and six data files passed the same byte/privacy audits;
all 91 loaded project modules came from the installed prefix. This repaired
wheel SHA-256 is
`a39d55f6267241b1ac17f2ae6ba87461efc0c23f725eb0aee20ceec3c62e0f5d`.
Its focused-test, package and native-run manifests remain in
`artifacts/shared/ot756-port/stop-boundary-repair/`, separately from the earlier
`a8a66d…` wheel. No full suite or frozen-executable build was added.

## Historical foundation validation

The results below precede the guarded-HLE checkpoint. Their source fingerprints
and package hashes describe those older trees, not the current HLE implementation.
In particular, fingerprints `583267e5…` and `22b667ca…` below are historical
foundation/package closures, not today's G1 baseline `79f21aa6…`. Current
gate status is in the table above and the [day-wrap record](day-wrap.md).

The initial targeted baseline command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_firmware_formats.py tests/test_cpu_model.py tests/test_core_machine.py tests/test_memory_alias.py
```

Result: 109 passed, 13 skipped. Shared modules were unchanged; this was not a
full-suite baseline. Optional native hook coverage was unavailable and the older
device images were not configured for this initial check. Later inspection of
`C:\firmware` found the supplied LG/OT-715 files; their hashes were checked and
the final full regression command configures both, alongside OT-756.

Original reset/native-run evidence lives in ignored model folders; manifests
include tree fingerprint, firmware identity, policy, storage, requested work,
observed milestones, exit status and bounded instruction/MMIO history.
Instruction entries are pre-instruction observations; completed-work and
physical board time remain unmeasured and are never equated to those counts.
The explicit virtual epoch advances the free counter and pending NOR by the
profile's raw ticks per returned CPU opportunity, independently of status reads.
Bank timer IRQs and idle fast-forward are not implemented.

Final-source native acceptance commands (the external image is selected through
`OT756_FIRMWARE`) were:

```powershell
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario reset --output artifacts/devices/alcatel-ot756/acceptance-reset --max-quanta 10000
.\.venv\Scripts\python.exe scripts/validate_ot756_milestones.py $env:OT756_FIRMWARE --scenario cold-home --output artifacts/devices/alcatel-ot756/acceptance-cold-home --max-quanta 10000
.\.venv\Scripts\python.exe run.py $env:OT756_FIRMWARE --machine alcatel-ot756 --headless --fresh-nvram --output artifacts/devices/alcatel-ot756/acceptance-budget --max-quanta 1
```

Results: reset **PASS**, scoped to M1 relocation (exit 0); cold-home **FAIL**
at M2's native `0x0400EC10` fetch after kernel entry (exit 1); one-quantum run
**BUDGET_EXHAUSTED** (exit 2). Their manifests identify the tested code/policy
and fresh storage separately. Budget exhaustion is not a boot pass.

The first OT-756-focused batch ran the six `tests/test_ot756_*.py` files with
`OT756_FIRMWARE` configured: **163 passed, 2 skipped**, in 27.81 seconds.
The two skips require Windows file/directory symlink-creation privileges.
A passed isolated resource fixture is not a reset-to-resource-manager or
reset-to-Home pass.
The later completed serial full run includes all final OT-756 cases:
**174 passed, 2 skipped**. The subsequent repair changes only an OT-715 fixture.

The first full repository attempt, with only OT-756 configured and no native
helper built, produced **35 failed, 3,826 passed, 5,157 skipped** in 127.24 seconds.
All failures were existing counter/repeated-store tests requesting a missing
native helper. The development environment was repaired using pinned
`ziglang==0.14.1` in the ignored virtual environment. The original build scripts
compiled the unchanged helper and VOX decoder. The two failing files then ran
**39 passed** in 5.61 seconds; no source or expectation was changed to bypass them.
A subsequent all-image attempt was **STOPPED** near its beginning after review
found that the milestone tool used argument-error exit 2 for a protected-output
alias. That semantic diagnostic now exits 1, preserving exit 2 for exhausted work;
its targeted regression case passed. The full command was restarted after that
repair batch, rather than treating a run collected before the fix as final.
That all-image run was also **STOPPED**, at 22%, when read-only review reproduced
a lifecycle bug: resetting a state-rewound session reloaded newer disk NOR.
The repair retains the live committed sectors, cancels pending work and resets
locks without writing the delta file. The same review found that malformed
saved board configuration could authorize an unsupported register read; bounded
board/history/core-counter validation now rejects it before active replacement.

The affected repair command, with `OT756_FIRMWARE` configured, was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_machine.py tests/test_ot756_flash.py
```

Result: **54 passed**, in 36.42 seconds. This includes writable/read-only
state-rewind/reset, pending-operation cancellation and seven malformed-state
rejections that retain the active CPU/NOR.

The subsequent all-image serial full command completed with **1 failed,
8,994 passed, 34 skipped**, in 3,006.11 seconds. Its collected source tree was
`583267e5222e539fedde7ab752d7bda3a805085e46e976e3e2e3d5476fb45822`.
The sole failure was the existing OT-715 signed VOX parameter fixture: its
mock stream omitted the idle prestart-cleanup state inspected by the existing
guard. The exact case also failed in a separate unchanged `d47f8bc` source
export with the same image/libraries. This establishes a pre-existing fixture
defect, rather than an OT-756 or native-compiler regression.

The fixture now calls the real production prestart initializer, with its
machine bound, to construct empty ownership state. Native publication assertions
and production guards remain unchanged; no case was skipped or weakened.
The affected command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot715_vox_factory_resources.py tests/test_ot715_vox_clock.py
```

Result: **167 passed**, in 23.60 seconds. Proof, failed results and repair
metadata remain under `artifacts/shared/ot756-port/vox-regression-diagnosis/`.
The attempted whole-suite rerun used four workers on the eight-logical-CPU host,
with every collected case and all three external firmware inputs configured:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -n 4 --dist=loadfile --junitxml=artifacts/shared/ot756-port/foundation-regression-accepted/pytest.xml
```

`pytest-xdist==3.8.0` and `execnet==2.1.2` are development-only tools in the
ignored virtual environment, with installation metadata retained locally;
they add no runtime or package dependency. The operator explicitly requested
no full rerun; the controller and all verified workers were stopped at about
28%, and the run is **STOPPED**, not PASS or a completed failure result.
No further full rerun was performed. The final repaired tree therefore has
the focused verification above and **no completed full-suite result**.
Its 9,026 collected test IDs match the preceding serial run exactly; collection
membership does not establish execution coverage.

The completed serial run's 34 skips comprise three optional NumPy-dependent
acoustic-analysis modules, 23 native-only export cases under the Python backend,
and eight Windows symlink-privilege cases (including two OT-756 cases). None is
a firmware-input skip: all three external images were configured. Unexecuted
optional analysis and skipped scenarios remain unverified. Full results and
stop records are retained under `artifacts/shared/ot756-port/`.
At that historical closure, a repository regression pass alone did not satisfy
the then-blocked native M2/M3 acceptance. Their later scoped results and the
current G1 status are recorded separately above.

Native observer source SHA-256:
`33c427756e2ab8858e297d831af494de272a39130620e706f9829c9f46fbfc44`.
Built observer DLL SHA-256:
`df95808228fff6067f662139e14d724cfa2b14890b3f53f19c92d15a4738875a`.
The toolchain, build output and package reports remain ignored under
`artifacts/shared/ot756-toolchain/` and `build/`.

The isolated installed-wheel smoke reached `KERNEL_ENTRY` with the original
external image and exited zero at that requested stop. The wheel contained the
OT-756 modules/contract and no firmware, reference inputs, saved NOR or states.
Its runtime used installed package metadata without Git/source-tree dependency.
This does not establish window, gameplay, persistence or complete packaging
acceptance for a finished phone.

The normal `scripts/build.ps1 debug -NoInstall` build also passed, including its
frozen runtime self-test (1.2 million CPU self-test instructions and the existing
160-sample VOX check). The packaged executable's original-reset run reached
`KERNEL_ENTRY` and exited zero at that requested stop. A 983-file content audit
found no supplied firmware/C/scanner/handoff, phone state, runtime captures or
development compiler. This is a debug diagnostic package; a release build and
complete phone-feature acceptance remain NOT_RUN.

Both historical wheel and debug-package checks were repeated after that
lifecycle repair on source fingerprint
`583267e5222e539fedde7ab752d7bda3a805085e46e976e3e2e3d5476fb45822`.
The subsequent VOX fixture-only repair changed no production/runtime file in
that closure. These package results do not cover the later startup/runtime
changes or today's G1 baseline. A new package build is NOT_RUN. The wheel SHA-256 is
`7318ba4cb0057a6416fb0fa138c6a288562f8040b4950b72f4e051a5ac238595`;
the debug executable SHA-256 is
`43691a65201dca3c9fd207ad031d26f9b25dd3ff99b25b9917055955a66ba9e7`.
Reports are under `artifacts/shared/ot756-port/lifecycle-freeze-package/`;
model run manifests remain under the OT-756 artifact directory.

The tested source fingerprint for that historical foundation repair batch is
`22b667ca086aaddf811745e7273b5ce764b3916ded8df58da96b7e1a059a1bba`.
It covers Python, JSON, PowerShell and project configuration in the source/test
tree; native component hashes are recorded separately above and in the ignored
gate manifest. It is not today's G1 fingerprint. Documentation changes do not
change executable fingerprints; their own audit identity is recorded separately.

## Memory and virtual policy decisions

| Half-open runtime range | Backing and permissions | Lifetime / evidence |
| --- | --- | --- |
| `[0,0x1000)` initially | RX alias of hash-checked raw `[0xC00000,0xC01000)` | Virtual reset window until exact original scatter-store replay |
| `[0,0x60000)` after remap | Independent RWX low RAM | Native vectors, code, stacks and observed heap clear; chip capacity UNKNOWN |
| `[0x03000000,0x033CEBB8)` | Independent RWX runtime RAM | Binary/native copy/clear extents; exact end guarded, physical capacity UNKNOWN |
| `[0x033FE000,0x033FF608)` | Independent RWX native copy/transform RAM | Exact original metadata extent; virtual initial zero, native copy/transform and mutable state; surrounding gap and rounded tail remain unavailable |
| `[0x03800000,0x04000000)` | RX original upper image half | Verified original code/resource addresses; protected from guest mutation |
| `[0x02800000,0x03000000)` | Bus-owned lower NOR array/status | Original lower-image bytes; only descriptor-selected volume can mutate |
| `[0x02EC0000,0x03000000)` | One contiguous protected original-NOR execute/command view; explicit virtual permission | ARM/Thumb in all seven architectural modes, exact current opcode/image and live idle ARRAY; genuine tail bounds, protected command ownership, uncancellable NOR/adjacent-RAM repair and unchanged-successor retry; [current policy](flash-execute.md) |
| `[0x02800000,0x02EC0000)` | 54 sectors, 128 KiB each | Selected software volume, not proof of whole chip geometry; protected remainder |
| `0x0400xxxx` imports | Physical backing UNKNOWN | Known memory ABI imports have guarded virtual contracts; no physical alias or imported code is installed |

Virtual policies are explicit: ARM SVC reset with IRQ/FIQ masked, fresh zeroed
RAM, selected reset/startup inputs and counted gate initial depth zero with
post-increment acquire return. Ordinary launch retains the Home-tested
held-startup contact, latch 0x10 and cold cause 1 inputs. Its corrected runtime
clock uses `counter32768`, `instruction-budget` epochs, `quantum=2000` and four raw
ticks. The minimal diagnostic constructor retains its no-contact/zero-latch/
one-tick defaults. The explicit legacy opt-out and existing archives retain
their complete matching profile identities. Continuation248's historical
IRQ-logger stop and the later repairs have their separately recorded scopes.
Neither policy is physical calibration. NOR's 3/20-tick program/erase delays, instantaneous
unlock configuration and reset cancellation are virtual. None establishes
factory clock rates, electrical reset values or physical remap control.
Banked stacks are installed by original instructions. IRQ exceptions use native
vectors; no host handler invocation or scheduler replacement is installed.

Headless startup LCD capture is available from accepted native wire writes.
The virtual `0x0773` probe selects the original profile; controlled native blits
validate 16-bit and paired 18-bit packing. Logical wrapping and RGB channel
projection remain explicit virtual policy, with physical wiring/orientation
UNKNOWN. Host contact labels and native keypad/menu routing are supported;
the physical matrix's electrical wiring remains inferred. Startup contact
admission and release execute in original firmware.
The selected revision ID, preserved clock/PWM fields, serial token completion
and cold-OFF preparation delay are explicit virtual policies; see
[board/serial evidence](serial-evidence.md) and [memory imports](rom-library.md).

## Decisions and open limits

The native ROM resource `0xA6` contains a valid GulosTale 1.7.0 JAD/JAR,
including executable MIDlet entry, timed frame/render loop, press/release and
cleanup bytecodes. Native execution reaches the title, loading/render paths
and the original first-level exit branch in199. Position/countdown shortcuts
are explicitly part of that accepted practical route; unassisted play, later
levels and clean application return remain unverified. See
[game evidence](games-evidence.md#native199-practical-first-level-playability-with-shortcuts)
for exact identities, native controls and acceptance limits. User-storage game
bytes are not treated as bundled ROM.

The image is raw, with no container-relative payload offset. Its C SHA-256 is
`699666e3087874f0f315ab55db82328980b7d5b1ece7702b9a1fa06e57d3a01b`,
matching the supplied report; this is separate from the binary identity.
The reviewed scanner SHA-256 is
`8b182c03c95964a9b52c1315853ee42b90ca4ba1d424c0a8b341d57d0bb69f0f`.
The scanner was used only as a candidate generator; its actual `--load-base`
argument annotates a flat view and does not establish hardware mapping.

No global `0x2D000000` alias is installed. The decompiler/supplied ROM view at
`0x30000000` is recorded by the parser but is not mapped as physical mirroring.
Native literal/branch relationships establish the bounded executable/resource
window and separate calibration-record window described in reset evidence.
Mutable scatterload RAM has independent backing. Ordinary guest writes cannot
change executable NOR or calibration records.

Factory fields are present. The optional [property-word](property-word.md),
[serial-material](serial-material.md) and [NOR-property](nor-property.md)
contracts supply explicit virtual hardware inputs; native correction, hashing
and comparison remain unchanged. They do not recover physical identity or
replace factory-record bytes. No manufactured resource handles, GUI replacement,
scheduler HLE or task/GUI function replacement exists.
NOR program/erase is restricted to the binary-derived software volume and
owned commands; code/metadata remain protected. Manufacturer/CFI identity remains
unresolved. The selected LCD dialect and packing have bounded native validation.
Physical wrapping/color wiring remain unresolved; host key labels and native
contact routing have their separately documented scope.


## Archived guide progress


The following paragraphs preserve earlier run-specific findings and limits;
their then-current unverified milestones are superseded only where stated above.

The [virtual battery](battery.md) now reaches an original native report of
**100% with normal voltage status** in saved-reset continuation097. Sampling,
calibration, filtering and output stores execute as instructions. Boot work
has resumed toward No-SIM and SIM insertion. Native098 draws the camera-themed
beginning of the startup animation, as identified by the user. This does not
establish a full-battery LCD icon or completed boot.
Focused checks and the preserved concurrent-tree result are recorded in the
battery guide. Full regression remains deferred.

**The native No-SIM screen is now observed in saved-reset continuation114.**
The original LCD output reads "SIM card is absent or cannot be read" in Russian.
This passes the requested partial milestone; the whole run later stops at a
separate timer-body check. Its [application-activity correction](source0-mailbox-availability.md#application-activity-does-not-authorize-timer-inputs)
passes83 selected checks and lets116 run3000Q without a trap, retaining the
same screen (whole result BUDGET_EXHAUSTED2). That absent-card run does not
establish inserted startup, Home or a fresh-storage full boot. See the
[capture, checkpoint and exact scope](boot-progress-2026-10-23.md#native-no-sim-partial-milestone).

The [local test SIM](sim-card.md) adds a bounded virtual byte controller,
`--sim`, insertion/ejection through host reset, and in-flight card save states.
Controlled original-instruction fragments cover ATR and T=0 traffic. Original
reset117 receives both ATR bytes through native IRQ8 and completes its first
architectural return before a separate timer-bank read stops the second callback.
Full inserted-card initialization and Home remain unverified.
The later [bank0 timer](card-timer-bank.md) lets118 complete94 SIM commands and
13 file reads before a separate nested source1 context guard. The camera-themed
startup animation remains visible; full handset readiness and Home are unproved.
The [Source1 frame extension](source1-nesting.md) then passes the legitimate
nested interrupt.120 continues20000Q without a trap, reaching113 card commands,
14 read file IDs and3246 completed NOR operations. Its whole result remains
BUDGET_EXHAUSTED2 at125992Q; the camera frame is unchanged.277 selected current
checks pass across the recorded first runs and affected-only repairs, plus
five repeated rejection checks. Full regression remains deferred.
The later [inherited-register correction](irq-registers.md) passes60 selected
checks and lets123 draw native wallpaper, date/time and soft-key labels beyond
the camera animation. A separate ARM LCD redraw guard stops the run; completed
Home and interactive input remain unverified.
The [ARM transparency extension](lcd-transparency.md) passes that redraw and
continues6000Q without a Trap.124 retains native wallpaper/date/time/soft-key
output, with35 selected LCD checks passing after one fixture-clock correction.
Its whole result remains BUDGET_EXHAUSTED2; Home identity/input and fresh boot
acceptance remain separate.
The [native keypad endpoint](native-keypad.md) now routes physical SELECT
press/release through IRQ2, the scanner/client messages and the active standby
callback, including its return.201 selected keypad/state checks pass. The next
screen construction stops on a native FFFF child-index read; interactive menus
and a fresh-storage full boot remain unverified. Full regression stays deferred.

Known HLE services now follow the [general availability rule](hle-availability.md):
ordinary new callers use the understood service without application-specific
allowlists. Memory imports, passive counter fields, stored configuration, PWM
and CP14 output have been generalized; unsafe memory/protocol use still rejects.
The [mailbox migration](mailbox-availability.md) now removes producer/callback
catalogs and supports opaque127-word storage, causal demand and independent
known replies. The [stable queued ACK repair](source0-mailbox-availability.md#a-queued-acknowledgment-survives-journal-aging)
then passes the aged-history stop in native087. The [GIF import service](gif-library.md)
passes088's missing0400193C import. Native091 reads/decodes the image through
the original callback, row consumers and cleanup.092 next reaches simultaneous
queued/deadline events. Their [arbitration repair](source0-mailbox-availability.md#simultaneous-pending-events)
lets093 draw a native battery-discharged warning, the first visible GUI beyond
the logo. The [general NOR-property service](nor-property.md) passes its next
caller restriction;094 reaches a separate halfword source0600F804. Those
historical runs do not establish No-SIM or insertion.
Selected checks and remaining migration limits are recorded in the guide.

This is an **incomplete instruction-level bring-up**. Original reset,
scatterload, native allocation/resource work, initialized task entry and
scheduler dispatch execute on the shared ARM/Thumb engine. The scoped M3
acceptance run043 also joins timer IRQ, native deferred work, waiter resumption,
callback/free/poll and architectural IRQ return. The first requested repository-wide
wrap-up suite preserves11 failures; three test-only repairs pass all215 checks
in the four affected modules. Full002 preserves one LG Composer failure after
12070 passes/34 skips; the unchanged-code isolated recheck passes. Full003 was
stopped before the user-requested deterministic LG Composer harness repair.
Its provisional81 checks and separate final80 host checks pass. Full004 was
stopped by the user's explicit request to skip testing and commit. G1 remains
NOT_PASSED; no current full-regression pass is claimed.

The user's earlier 2026-10-19 follow-up requested a full regression after the keypad
layout change. The
[completed attempt and repair check](keypad-regression.md) preserve
12,678 passes, 5 stale-fixture failures and 34 skips, then all 5 affected cases
passing after fixture-only repairs. No clean full-suite pass is claimed.
The larger port still targets native SIM-unavailable output and local SIM
insertion. The [latest continuation](boot-progress-2026-10-23.md) clears the
allocation-helper, F804 input and later address-field stops, then reaches a
separate native timer-frame boundary. The [nested IRQ extension](nested-irq.md)
passes that body/header path; the [command10 extension](power-command-pulse.md)
then retires the nested mailbox ACK. The [deadline latch correction](deadline-timer.md)
passes the next timer collision;108 reaches78285Q before a separate NOR
byte-lane ancestor-frame restriction. The [general writer ABI](nor-byte-tail.md)
passes it and reaches93911Q/11288 completed NOR operations in110, then stops
at a separate Source0 event-kind check.538 selected checks pass. The
[pending-peer repair](source0-mailbox-availability.md#pending-peer-admission-within-one-cpu-quantum)
then passes105 selected runtime/archive checks and reaches the No-SIM screen
in114. Full regression
remains deferred at the user's request; focused changed-unit checks continue.

Native startup writes a complete 128×160 ALCATEL logo through the LCD controller.
The logical projection uses documented virtual panel policy. Home, interactive
menus, complete animation/gameplay and durable native settings remain unproved. A native
No-SIM screen is an authorized partial criterion and is observed in114.
The historical captures and exact validation scopes are in [status](OT756_STATUS.md).

Boot investigation uses [saved progress](saved-boot-progress.md). Latest050 executes the original task1007
logger but confirms an external-device initialization timeout; the earlier
virtual-unavailable route skipped IRQ10 installation. The [bounded look-ahead](startup-lookahead.md)
separates that completion-policy gap from the pending native GUI handoff and
later SIM transport. No-SIM remains unobserved. The public-logger repair has56
final focused passes; the later full-run result is recorded separately above.

The opt-in [indexed external link](external-link.md) requires native reset
and initialization. Fresh-storage053 executes the original upload, IRQ10
installation/dispatch and startup-ready callback. The bounded loader-header
contract now admits the later task1007 C017 frame. Available-policy062 executes
the91729-word second upload, consumes command62's reply and separate causal
mode-completion event, returns from the native wait and issues66. Its budget
ends with the logo unchanged; No-SIM remains unobserved. Latest ordinary state
is062p12. Old post62 checkpoints without the causal event are rejected.
Retained-storage063 also passes the native bootstrap scanner's three writes
and reaches link initialization. These metadata writes are not durable-settings
acceptance. Failed runs and prior storage remain preserved.

The later native D140 mailbox caller is now supported without adding a packet
or response type. Native066 completes ready3/RX2 and card-channel initialization.
After a trace-only logging repair,067 also completes the original external
reset/mode1 callback and67 reply. The later CC/C8 parameter pair is now modeled;
native069 executes its original stores. The parameterized035E transport then
retires ready4 in071, and073 executes the later C0 setting and gain-packet
enqueue. The committed-prefix protocol then permits the native reservation:
075 independently publishes/ACKs035E and0243, reaching ready6/RX2. The next
stop is another task's native header caller at1565C/SP314F9B8. CPU-only popup
work is observed, while the LCD remains the logo. Latest safe state is075p2;
focused015 passes59 checks on its recorded tree. Earlier channel/mailbox
selections retain their own results in the linked status.
The bounded polling optimization reduces repeated status reads with equal
guest state in matched native trials; UI FPS is unmeasured. Validation and
exact limits are recorded in [status](OT756_STATUS.md). No-SIM and insertion remain
unfinished; full regression remains deferred.

The historical optional mailbox run completes both native
transmissions, including012B/027C and the native ACK. The [common CP14 output
endpoint](debug-channel.md#historical-bounded-output-leaf-contract-v3) has67 selected
passes; the [card-channel prefix](card-channel.md) has68. Historical restored005
executes the prefix/delay/return, then stops at the next C300 write:
`03BB9A26`, halfwordA352 to `0600C300`. No-SIM and SIM insertion are unfinished.

The historical fourth [finite header caller](startup-task-config.md#finite-task5001-header-field-caller)
has38 selected checks PASS (new5001 six+retained32). Same-tested resume011
passes that native header query, then wholeFAIL1 is a different20-byte CP14
sender atFC967C/LRFC9543/SP3154B58. That former scope is superseded by the
common output endpoint above; no new
LCD/No-SIM/Home or completed boot is established.

The historical guarded [CP14 debug sender](debug-channel.md#finite-task5001-sender) has
31 selected checks passing (stream15+initializer16); its initial31PASS/2FAIL
fixture run remains preserved. Same-tested restored010 emits four native marker
words and20 stream words, then wholeFAIL1 is a separate task5001 header query
at1565C/LR1BF83/SP3154B00. Mailbox RX replies and No-SIM/SIM insertion remain
unimplemented; no new LCD surface or complete boot follows.

The optional [task1008 query-status input](task-query-status.md) now admits
exactly two E0 wire replies; default `null` preserves the negative route.
Initial19PASS/1FAIL, repaired4 archive passes, retained51 and registry5 retain
separate attribution. A later actual-handle guard correction has29 selected
passes (final21 new plus8 negative-tail cases). Reusing the untouched fresh
checkpoint, resume002 completes the first native E0 reply/cleanup with byte0;
the second transport completes but is preempted before RX/cleanup. Native18
status/collection/disable now run, then wholeFAIL stops at a distinct mailbox
write06003804/045D before final ACK. No SIM/No-SIM result follows from the
virtual bits or this bounded progress.

The opt-in [native mailbox TX owner](dsp-mailbox.md) models only the first
resource-pointer bank writes, readback, header and strobe. Final38 checks PASS;
earlier30/37 and registry5 retain separate scopes, including the30-run
metadata-only fingerprint change. Final resume003 repeats native publication,
retires deadline18 ACK and reaches task2001's callback-drain clock query.
WholeFAIL1 there (`15538`, SP314FDF8) remains a separate guarded frame. At that
boundary DSP completion/replies, callback completion, second-query RX/cleanup
and No-SIM remained unobserved; this restored progress is not a complete cold boot.

The finite [task2001 callback-drain field reader](task-frame-fields.md#finite-callback-drain-caller)
now has27 selected checks PASS. Probe019's wrong expected return and the
initial22PASS/2FAIL expired-frame fixture assertions remain preserved; repaired24
and final27 selections are separate. Resume004 still FAILS before its first
clock read because an independent, non-due queued program is active. A narrow
callback-only coexistence guard preserves the old producer scope. Resume005
then advances into the native callback selector-enqueue path and wholeFAIL1
moves to the separate control read06004008 atB725EE/LRB725E1/SP314FDB8.
It does not complete the callback or establish No-SIM/SIM/Home/M4/G1.

The later [finite selector gate alias](mailbox-control.md#finite-task2001-selector-gate-alias)
has17 selected checks PASS on the same tree used by resume006. It reuses
stored4008=0 through the original AND/zero store and preserves the old012B
record; no ready or DSP-result input is created. Resume006 passes that control
boundary and completes both native task1008 E0 reply cleanups, then wholeFAIL1
moves to task1008's distinct header read1565C/LR1BF83/SP314C81C. Both virtual
replies0 are data, not SIM presence. No new LCD surface, full callback or
No-SIM/SIM/Home/M4/G1 acceptance is established.

The [finite task1008 header reader](startup-task-config.md#finite-task1008-header-field-caller)
has24 selected checks PASS and preserves the original task1007 route. It owns
only the last native24-byte direct-arena allocation and initialized4016 prefix,
not either optional-ring flag. Same-tree resume007 passes the1008 header path,
then wholeFAIL1 is the same1565C helper under a different task/frame,
SP031523D0/R1003150D38. That caller remains strict and its task identity is
not yet established here. This is bounded progress, not No-SIM/Home/M4/G1.

The subsequent [finite task5000 header caller](startup-task-config.md#finite-task5000-header-field-caller)
has32 selected checks PASS (10 new,14 retained1008, eight retained1007).
Probe023 preserves three mismatched prior-caller annotations; original code
independently establishes the actual descriptor/4018 prefix. Same-tree
resume008 passes the5000 header path, then wholeFAIL1 is timestampB72062/
LRB5CF41/SP315F510 in Thumb/UND mode (CPSRBB). Its cause was UNKNOWN at008
closure; a later exception trace identifies the original CP14 debug-data write
atFC967C entering vector4. No assist is implemented and the timestamp guard
stays strict. No new
screen, No-SIM/SIM/Home/M4/G1 acceptance follows.

Explicit [property-word](property-word.md), [serial-material](serial-material.md)
and [NOR-property](nor-property.md) inputs preserve native correction, hashing
and comparison. The corrected [source1 quiet sample](source1-sample.md) has42
selected checks PASS. Restored continuation002 completes six samples and the
second material initializer: four serial transactions and two NOR-entry calls
are retained across the checkpoint lineage, and native CD683A is reached.
Later restored continuations execute the [fixed-global SDK allocator/name
imports](fixed-global-fill.md#reusable-native-sdk-ownership-and-restored006)
from native task5001, then the [task2001 frame-field getter](task-frame-fields.md).
Resume007 stops at the separate deadline18 configuration read. The new
[deadline18/source0 V2 contracts](deadline-timer.md#active-v2-and-source0-selection)
have38 core checks and10 new active fixtures PASS, with a separately repaired
aged-history fixture. A fresh V2 checkpoint continuation programs native
target407 at frame405. Later [native task configuration](startup-task-config.md)
continues through task1007 fields, task1005 E000 stores and task1008's0810 RMW;
resume004 then FAILS at a new serial-query context. The later fresh v7
checkpoint's resume001 completes the first new error tail (cleanup17), then
FAILS at a [distinct mode80 logger timestamp](log-timestamp.md#latest-task1008-mode80-boundary).
The new [task1008 error-log timestamp contract](error-log-timestamp.md) is
implemented with a fresh-reset state-policy boundary. Its22 controlled checks
and separate59 retained checks PASS. A new cold checkpoint saves the original
prefix with the owner dormant. Its restored continuation completes the first
error log's two counter pairs, then FAILS at a separate task-origin queued25
write (`1BD1E`, LR `B7E175`). The second caller remains fixture-only.
At terminal frame407 the modeled18 due event latches, but native18 status,
collector and ACK are not observed. These
diagnostic continuations are not fresh cold boots or readiness/GUI acceptance.
Native No-SIM, Home and SIM insertion remain unobserved; configured inputs are
not recovered physical identity.
Earlier guarded failures remain in their component evidence.
Two additional [finite task1008 error queries](serial-evidence.md#task1008-finite-e0-tail-extension)
have selected validation; only the first completes in native continuation.
The [day-wrap record](day-wrap.md) separates the native limit, initial full-suite
failures, selected repair/recheck validation and stopped003/004 closures.

The [performance investigation](performance.md) covers native-hook filtering,
quiet-source IRQ prechecking, unchanged-pixel assignment and RGB projection
caching. An early original-reset comparison is 1.68× faster with equal complete
state; this is not native display FPS or a timer calibration. The requested
full-suite wrap-up remains NOT_PASSED after full002's one failure and
stopped003/004, separately from those selected checks.

The ordinary launcher now uses [exact-image auto-detection and Home-tested HLE
startup defaults](launch-defaults.md). No JSON profile is required; the SIM is
absent unless `--sim` is supplied. The model owns its board, storage and policy;
unsupported audio/AT/typing remain unavailable pending their own implementation.
