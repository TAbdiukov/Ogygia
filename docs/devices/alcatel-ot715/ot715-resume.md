# OT-715 historical work handoffs

These September 2026 checkpoints preserve the bring-up sequence, including
then-pending rebuilds, stopped boundaries and next steps. They are closed
historical records, not current instructions or release status. Subsequent
native boot, Games, storage, sound and shutdown evidence is indexed by the
[device guide](README.md) and [current status](../../../OT715_STATUS.md).

## Shared-window checkpoint, 2026-09-27

Production checkpoint `ca241cc` is pushed and included in both rebuilt
debug/release packages. Source/runtime/native-helper and clean-package audits,
windowed OT startup and bounded LG display/input checks pass. All 22 current
installed firmware/save/capture files are preserved. Later changes only record
these results and refresh packaged support documents.

Both phones now use `phoneemu.window.SharedPhoneWindow` with immutable
per-phone definitions. LG's host layout/features are preserved; OT supplies
OK/C/Phone labels, physical contacts, Reset/SIM and scale controls. The common
footer reads “With 🩶 by Tim Abdiukov.” Internal `select`/`back` names remain
compatible. Phone contact15 is explicitly a strong inference of the handset
symbol; logical24 is a configurable shortcut and stays unnamed. No call/end
or power HLE is added. See [shared UI](../../shared/shared-host-window.md) and
[special-key evidence](ot715-special-keys.md).

Current validation: 174 shared/LG host checks passed without skips; 282 OT
checks passed with two existing Windows symlink skips. LG native-frame host
output is byte-identical before/after extraction. New shared-window QA uses
existing native captures and exact-pixel comparisons; it is separate from a
fresh full boot with this renderer. Package checkpoint details are in
[current status](../../../OT715_STATUS.md).

Native progress reached the Killer Expo launcher at tick27389 through mouse
OK in the earlier host window. The retained diagnostic process then exited
on a Windows command-file sharing error before New game was selected; there
was no firmware trap. All 34 native checkpoints preserve protected NOR.
Games work is recorded in [runtime findings](ot715-games-ui-progress.md).
Next: select New game and verify gameplay, then settings/save persistence.
The helper needs atomic command publication and sharing-error retries; the
production window/session does not use that mailbox file.

## Host controls checkpoint, 2026-09-27

Production `9aeed4c` adds an OT-only pygame control panel: clickable numeric
keys/joystick, Back, Reset, SIM insertion/ejection and integer zoom. It keeps
the original LCD visible after a firmware diagnostic; only host actions run
until reset/close. Committed NOR and card files survive Reset, including
read-only sessions deliberately ignoring stale saved files. LG and generic
production code are unchanged. See [host window](ot715-host-window.md).

Back `(drive=2,sense=4)` is now confirmed: original IRQ/scanner/translation
produces logical16/UI14, returning the SMS submenu to the carousel. Escape
and Backspace use this physical contact. End/Send/Power and text deletion
remain unproven. See [special keys](ot715-special-keys.md).

Validation: 266 selected OT cases passed with two existing Windows symlink
skips; after the stale-file reset fix, all 28 reset/SIM integration cases
passed. The unchanged LG host/display/session selection passed 112 cases.
Builds and later native Games/window evidence are tracked in the current
[status](../../../OT715_STATUS.md); do not infer a playable game from its splash.

## Resumed checkpoint, 2026-09-27

**Original interactive menus now work with the local test SIM.** The user
resumed work after the historical pause below and authorized SIM insertion
without calls or network I/O. Default OT HLE remains enabled. Launch with
`--sim`; F9 inserts/ejects and restarts through the real reset vector while
retaining committed phone NOR. Enter/Select opens the original menu.

The reset-origin run in `artifacts/devices/alcatel-ot715/ot715-sim-timer-reset` reaches native SIM
presence at tick 12188 and 106 APDUs by 16248. Its audio-disable boundary was
resolved in `3a64fc5` by changing only the host adapter, with CPU/RAM/NOR
invariance checked before continuing the stopped instruction. Physical
Select/Down/Select then opens the carousel, selects SMS and opens its submenu.
By 20690 there are 1,414 context switches, 24 changed frames and three complete
key-tone lifecycles; protected NOR is unchanged. That retained process is
closed. The final uninterrupted reset in `artifacts/devices/alcatel-ot715/ot715-final-menu-reset`
independently reproduces all three actions through tick 20691, with 107 card
transactions, three complete key tones and unchanged protected NOR. Its final
SMS submenu was visually inspected. That process also exited successfully.

Relevant changes are the channel-6 and board events (`4508acd`, `25c4117`,
`7dd5333`), native key tones (`9570381`, `41b0f2d`), shared card/OT serial and
controls (`b51bcee`, `d58c5df`), native sound allocation/release (`7ab81aa`,
`48c9dbc`), SIM idle resources (`861dc9d`) and audio disable (`3a64fc5`).
The shared pending-hook filter (`9f6c079`) makes the measured short reset
3.33x faster without changing emulated timing. Both current executables are
built and their source/runtime audits pass. Build outputs and firmware remain
excluded from Git; installed packages receive the current generated support
documentation separately from the executable payload.

All 3,780 originally collected regression cases were executed in two parts.
Four stale OT test assumptions were repaired and passed focused reruns; no LG
test failed. Two Windows symlink-privilege checks skipped. Both packaged LG
display/input smoke checks and strict OT checks pass. See the current status
for the exact validation scope and remaining unverified features.

See [interactive boot](ot715-interactive-boot.md),
[SIM controls](ot715-local-sim-controls.md),
[SIM serial evidence](ot715-sim-serial.md) and
[performance](ot715-host-performance.md). The absent-card SIM warning below
is expected native behavior, not the inserted-card result. Games, audible
audio and user settings persistence remain unproven.

Use focused OT checks during bring-up and full LG regression at the final
checkpoint. Keep OT hardware local, generic behavior generic, and do not
force native UI readiness or skip unknown peripheral transactions.

## Paused checkpoint, 2026-09-24

The user requested builds, pushed changes/findings and a pause for the weekly
usage limit. Production checkpoint **cde22f7** is pushed to origin/main. Both
debug/release executables now include the guarded sound-cleanup path and pass
their clean/installed runtime self-tests; all 47 embedded OT modules match the
checkpoint. Package validation results are summarized in OT715_STATUS.md.
Final integrated reset `artifacts/devices/alcatel-ot715/ot715-cleanup-reset-probe` independently
reaches8891/477 switches/27 DSP completions/5 native reply acknowledgements.
The original cleanup token is observed, reserved and completed once. Five
changed startup-animation frames render; protected NOR is unchanged. The
fresh stop is the same channel6 CE36 request atC1BADC. Both live probes are
closed. This supersedes earlier diagnostic-only qualifications below.
No ADC6 production change was made. The next boundary and unfinished fixture
are documented in [ADC6 resume findings](ot715-adc6-resume.md). No further
research or background continuation should run until the user resumes.

Work resumed on 2026-09-24. See [OT715_STATUS.md](../../../OT715_STATUS.md) for the
current milestone and limitation. A recognizable original startup frame now
is proven from a fresh reset; an interactive menu is not established. LG and generic CPU production code remain unchanged.

## Latest fresh-reset checkpoint

`artifacts/devices/alcatel-ot715/ot715-stream-probe` now confirms the original startup image from
reset at7536:38 task contexts,431 context switches,16 completed DSP transfers,
5700 GUI stores,1900 LCD word writes and all 15,000 pixels. Protected NOR is
unchanged. Packed LCD SHA256 is
`d55ef02e12b6974cf736e859e01150a875c6805a446e9672b696cb2eb07df558`.
This supersedes the earlier diagnostic-only screen evidence below. It is a
startup screen, not yet an interactive menu.

A subsequent retained-guest continuation passes A800 initialization and the
original131E baud setter, then stops at7552/00006022 on sound data packet
`093C,003B,1003,9204,7402,05F7,0316,7402,0400`. Only the host-owned tag13 record
was updated for131E; original CPU and RAM were verified unchanged before
continuing. Native config writes produce divisor29/high0/line-control70.
The next guarded093C adapter now passes all eight native data transfers,
7552..7802/completed7804. Actual112-byte payload equals the original100-byte
startup stream plus native twelve-byte padding. At8352 the ring is drained
(read/write112,amount0), but state3 still waits for playback completion. No B7
has been generated. Combined stream/DSP validation passes 493 tests with no
skips; independent57-case review also passes. See the stream document for
source/cursor/clock guards and evidence. A bounded silent endpoint is next.
See [serial baud evidence](ot715-serial-baud.md). The installed91f27aa packages
still predate these changes; a current rebuild and package validation are pending.

The subsequent fresh `ot715-baud-probe` reset independently passes A800 and
131E, retaining the original startup frame and reaching7552. A diagnostic
continuation adds the bounded silent endpoint before any data transfer. All
eight native chunks pass, B7/ID0 is delivered once and acknowledged through
original code, then execution reaches7818/454 switches on0225/2. Original
state8 cleared flag03098738 and scheduled action6 three frames ahead; native
cleanup is deferred until that action. Protected NOR is unchanged.
Endpoint/native checks pass85 cases and mailbox integration passes 6, no skips.
See [silent endpoint](ot715-sound-endpoint.md). No menu interaction is claimed.

The guarded stop now publishes7818/completes7820; release publishes7842 and
completes7844. Native state8 sends1919, clears dispatch/action state, releases
clock client6 and queues its own callback. Sound-service cleanup reaches
7848 on batch0243/E0E7 +035E/8300/0. Passive entry/copy/return observations
confirm the original1919 caller and successful queue slot; no parameter HLE
has yet been added. See [stop/release](ot715-dsp-stream-stop.md).
The frozen7c7ccdf broad selection passes 1,044 tests with no skips; later
stop/release checks pass283. Fresh source LG400 retains all 15 milestones,
two completed key callbacks and unchanged pixels. These overlap earlier runs.
Raw review also corrects the old5011 theory: successful-start100A can produce
that UI reply; completion100B takes a different notification path. Current UI
waits must be observed, not inferred from the older pending-request snapshot.

The new sound-cleanup observer now verifies originalC046A4 ->C029E2 and
successful57C6 copy before admitting0243/E0E7 +035E/8300/0. It uses a separate
one-use token from mode11 initialization. Diagnostic continuation completes
the27th DSP transfer at7850, resumes original1922/1005 processing at7874 and
reaches8891: ADCchannel6 lacks a configured sample (CE/36, startC1BAC0).
Protected NOR remains unchanged; the original startup image has animated
through five changed captures. This is still not an interactive menu.
The old guest's observer token was reconstructed only from its recorded
native entry/copy/return proof; a fresh integrated reset is running separately.
At7848 the UI task7 outer IRQ frame resumesC30E7A inside its native pixel-fill
loop, with empty deferred queues. No further5011 startup bypass is justified.
See [cleanup evidence](ot715-sound-cleanup.md).

## Earlier radio omission and DSP checkpoints


Fresh tracing now confirms both uninitialized radio inputs:137EE reads2117
through null03098630 (so its0231 parameter0018 is vector data), and1610E reads
2009 through null030959D8. A new one-use OT-only offline policy omits both
enqueue tails at13802/16116 while preserving native dirty stores, PUSH/POP,
callback bookkeeping and cleanup. No0231 mailbox acceptance was added.
The combined selection passes 238 tests, no skips, including38 native omission
cases on both backends. Both91f27aa packages pass self-tests, strict/default OT,
LG400/all 15/two keys/unchanged frame and clean-stage audits. All five protected
user files remain unchanged, and both frozen HLE modules match current source.
The clean source reset now passes both omissions once and reaches7480/422
context switches. Original widget59/62 drawing executes3378 GUI stores, but
the capture remains blank white with no LCD transfer. Clock client6 is the
next guarded boundary. Its raw index5 mapping is now implemented (65 clock
tests pass); retained-guest continuation with only synthetic1902 byte6 changed
then reaches DSP batch0437/1/1CBA/0 +04F5/1458/0/FF at00006022.
The new guarded silent transport completes it at7482. Original drawing then
transfers all 15,000 LCD pixels and shows the Alcatel phone/www.alcatel.com
startup screen (packed SHA d55ef02e12b6974cf736e859e01150a875c6805a446e9672b696cb2eb07df558).
At7512 the next original packet is0225/3, from0309797E/80; its bounded transport
now completes7514. The next stop is7536/431 switches atPC7700 readingbyte
0600A818 (bit3 busy poll), with no earlier A800writes. Its separate serial
idle/configuration model now passes native init: control79, divisor0029,
line-control70. The next getter is131E; it selects a baud-table entry and is
being added separately. A800 serial/machine checks pass25 tests without skips. Raw upstream evidence identifies .SEQ sound playback.
No asynchronous B5/B7 audio lifecycle response is modeled yet. This screen
is retained-guest diagnostic evidence; full integrated reset remains pending.
A subsequent fresh reset now confirms client6, both omissions and the same
7480 eight-word stream boundary with protected NOR unchanged. LG source400 passes all 15 milestones,
two keys and unchanged frame; generic/LG code remains unchanged.
The integrated twelve-file DSP/clock selection passes 436 tests with no skips
(177.01s); original packet producers execute in the new tests. The subsequent fresh reset is recorded in the latest checkpoint above.
See [offline radio sleep](ot715-offline-radio-sleep.md) and
[sound stream](ot715-dsp-stream.md).

The fresh `ot715-dsp-activation-probe` reset now publishes the three-command
batch at7427 and completes it at7429. Original100E handling also executes at7428
and retains the already-inactive optional feature. At7448/414 context installs,
native recovery reports20/B801: the outgoing queue has a two-word packet plus
a null-pointer descriptor interpreted as240 words. The127-word allocator
correctly rejects242. Trace the pointer producer; do not infer a missing DSP
reply or bypass the native allocation error. No GUI/LCD pixels were written.

Both19aa3b6 binaries pass self-tests, strict OT reset/blocker, default 1300,
LG400/all 15/two keys with unchanged frame, clean staged audits and preservation
of all five installed user files. Activation completion is source-run evidence;
the packaged checks stop earlier. Eight additional native allocator tests pass
on both backends. See [DSP activation](ot715-dsp-activation.md) and the status file.

## Earlier sound resource and DSP batch checkpoints

The next completed reset, `ot715-activation-clock-probe`, passes client8 and
stages `(013A,0B37,F008,0,0,0,0,0,0,0,0,0,0115)` at tick7427/409 switches.
Its actual source buffers are03097922,03098808..1C,0309776E. Header0D11 and
native command count3 establish publish0103. A prior documentation error is
corrected: factory163C2 uses queue0309813C, because both Thumb literal loads
resolve16440. No RAM alias or firmware correction was needed.

The new bounded offline transfer has a two-tick silent completion and no
fabricated RX or guest state. Its authorization consumes one completed native
factory generation and retains that reservation across later queue reuse.
The combined factory/sound/mailbox/activation/guard selection passes 298 tests
with no skips; a fresh reset is running. See [DSP activation](ot715-dsp-activation.md).
Both5ca7cb4 debug/release packages pass self-tests, strict OT reset/blocker,
default 1300, LG400/all 15/two keys, unchanged LG frame, clean audits and all five
protected-user-file checks. Those packages precede this new transport change.

New source continuation: `ot715-factory-block-probe` passes missing1401 using
an explicitly invalid 64-byte block. Original checksum failure and default
packet construction execute: 17 getters, 63 checksum loads, 16 indexed pointers,
eight default stores, one completed producer. At tick7427 the next boundary is
clock client8 at C02482, through CC199C(6) ->16CFA -> C02482. The packet has not
yet reached the DSP mailbox. No DSP0B37 acceptance was added. See
[factory block evidence](ot715-dsp-factory-block.md). The focused suite now has
229 passes; a fresh source LG400 run retains all 15 milestones, two key callbacks
and the unchanged frame hash. Client8 now maps to provisional class1 only via
the original activation-index6 request/release wrappers. Its native reference
counts, idempotence and guard boundaries pass 17 new checks; the combined
activation/factory/clock/boot selection has140 passes. A fresh reset and both
package rebuilds are in progress. See [activation clock](ot715-activation-clock.md).

The preceding source reset reached tick7427/409 switches and missing1401 through
the frame/IRQ callback chain CB4365 -> CC0539 ->16D13 -> C3A609 -> C215BC.
Protected NOR remains unchanged. There are still no GUI pixel writes or a
recognizable frame on the corrected startup path.

Native1706(channel0),1702(mask bits10/11) and1700(eleven-byte rows10/11) now run
with explicitly provisional zero parameters. Mode11's original signed-byte
producer queues0243/E100. The firmware combines035E/8300/0000 and0243/E100 into
one five-word transfer at7400; publish0102 counts its two commands. The delayed
silent transfer completes at7402:13 transactions,4 replies/acks in total.

Authorization is tied to original57C6's successful queue copy, then actual
source addresses observed at39136. A failed enqueue grants nothing. Staging
reserves one token and completion consumes it; wrap, replay and changed sound
state are covered. No native queue, timer, callback or sound result is replaced.

The next static sound transition can read100E bit11 in C03808. A guarded
provisional zero adapter exists with20 isolated native cases, but this full
reset has not yet consumed100E. Do not claim it is a recovered factory value
or a demonstrated full-reset branch. See [sound resources](ot715-sound-resources.md).

Validation:219 focused sound/resource/mailbox tests pass. Both rebuilt packages
pass runtime self-tests, strict OT startup/original-blocker checks, default-HLE
1300 checks and all 15 LG400 milestones with two keys and the unchanged frame
hash. All five protected installed user files remain unchanged. Generic CPU
and LG production files are unchanged. Latest source evidence is ignored
`artifacts/devices/alcatel-ot715/ot715-sound-feature-probe`; package logs use `ot715-sound-feature-*`.

## Previous action timer and DSP checkpoint

The former sound-service stall was caused by shadowed action countdown
06006014/18. The new 18-bit counter expires through400C.bit2 and executes
original8622 -> CA2C -> CC7CE0. DSP045D setup has no reply; its original deferred
callback makes the selector queue ready. Exact027C/FF06 gets delayed02A8/0006;
original parsing and C1E0FA callbacks run. Native1916 reaches C043B2 -> C043A2
and restores event set1005. Queued sound events then execute normally.

The three literal audio table rows at C464D8..C46504 are the only accepted
035E configurations; they are retained silently with no fabricated RX packet.
Native software timers handle the caller's next transition. Both observed
8000/0000 and8300/0000 complete. The latest source reset reaches tick7301,
325 switches and missing resource1706 in native C046F0 -> C0477C. No GUI writes
or recognizable frame yet. Protected NOR is unchanged. See the new
[action](ot715-action-timer.md) and [DSP](ot715-dsp-resource-setup.md) evidence.

Both rebuilt debug/release packages pass default-HLE1300 original-reset/action/
selector checks, strict OT startup/blocker checks, all 15 LG400 milestones,
two key callbacks, unchanged frame hash, runtime self-tests and clean audits.
All five protected installed user files remain unchanged. Source code remains
isolated to OT; generic CPU and LG production files are unchanged.

Ignored evidence: ot715-audio-table-probe, ot715-action-audio-default-packages.json,
ot715-action-audio-package-{debug,release}.log, ot715-action-audio-package-audit-*.json.
The 1706 raw consumer loads an unsigned byte indexed by saved0307EB88; index0
was observed. Avoid treating the decompiler's constant-index rendering as fact.

## Previous checkpoint (superseded by action/DSP work)

Source and both executables include the late automatic startup-key release
(be5745c) and explicit virtual flash query identity (c5cbd3a). The original UI
check accepts the still-held contact at 03DB4C92; the host releases it at tick
7299. The original copied NOR probe and its caller complete with virtual
identity OT715EMU00000001. No CPU return value or downstream check is replaced.

The clean packaged release run completes its 12,000-quantum budget without a
trap, at tick11999/367 context switches and 307 idle/wake/restore cycles. A
separate source run with one physical Select press/release reaches tick12099
and 377 switches. It observes both IRQs but no native UI key consumption.
Neither corrected-startup run has written GUI pixels or sent an LCD frame.
The older blank complete frame below belongs to the early-release shutdown
path; do not describe it as a normal UI boot.

The current native UI stack waits for event5011, class4/service1/operation90,
after request5010 through DC8EA8 -> DC612C -> DC2E6E. Service1 is a native sound
controller: handler D1920A dispatches operation90 to D18E52, which starts
playback through D199DC -> C0592E and retains the request pending a reply.
The resulting native1905 packet source51/destination0F remains associated with
the hardware/display service queue. Resolve its delivery and completion before
adding an audio HLE response. Renderer task1620 waits for a draw request.

Evidence: ignored ot715-flash-identity-probe/{summary.json,trace.jsonl,
low-ram.bin,initialized-ram.bin}, ot715-c5cbd3a-release-default/summary.json,
and ot715-ui-shutdown-entry-chain.md. The source run preserves protected NOR;
changes in its data partition are legitimate native filesystem writes.

Both c5cbd3a packages pass runtime self-tests, strict OT startup/original-blocker
checks and LG400 boot/display/input checks (all 15 milestones and two key
callbacks, unchanged frame hash below). Both clean815-file stages pass audits.
All five protected installed user files remain unchanged. The longer default
run above is release-only; no equivalent full debug run is claimed.

Latest focused checks:134 startup/CLI passes with two Windows symlink skips,
42 startup branch/guard checks, six original flash-identity probe/caller cases
and73 existing flash/bus/resource checks. These suites overlap. All firmware
checks used external inputs. The executable code is c5cbd3a; documentation can
be refreshed in the staged and installed packages without rebuilding binaries.

## Changes since the paused checkpoint

- Default OT compatibility supplies a virtual power-key action through the
  original matrix and source latch. Original code accepts startup flag one;
  the missing-source shutdown is resolved. Strict mode supplies no action.
- Original clock-table writes select the provisional sixfold virtual CPU rate.
  The native clock comparison passes; peripheral time still advances per slice.
- The bounded offline DSP mailbox completes its identity and timed diagnostic
  exchanges through real IRQs, native receive/callback code and task queues.
  Both original startup self-tests pass without a deferred fatal flag.
- Independent auxiliary power, frame command-service IRQs and main-loop idle
  are modeled. The outermost gate-release load now completes before pending
  IRQ/FIQ arbitration, fixing starvation across short critical sections.
- The original startup service returns 1281/status 5 after request 1280. The latest
  full-reset capture reached299 context switches and 25 idle/wake/restore cycles
  before an uncommanded NOR zero-fill at resource 5102 stopped it.

The zero-fill is a native writability check, not a NOR programming command.
Resources5102 and 5103 already contain zeroes in the supplied image. The guarded
compatibility rule preserves those bytes and lets the original comparison
decide its path. Both clears now pass in a full reset without expanding the
writable partition or fabricating a flash completion. That run reached tick 7291
and 306 context switches, then stopped on field 1304 in an active UI event handler.

The complete two-level 1303/1304 virtual output profile now passes original
range checks and produces native off/on stores. An inaccessible layout byte
also preserves downstream stream-field alignment. The new passive UI-key
observer can distinguish native select/down consumption from a mere keypad IRQ.
A fresh full reset passes the output and1118 delay boundaries, runs both native
widget callbacks and updates every LCD pixel. Its first frame is blank white.
At tick7368/333 switches, DSP packet0129 at6022 exposes a native shutdown,
reason0x46. Native UI action03D8BF40 enables the close request when the automatic
power key has been released before the later startup check. The action now
holds the real contact until that check accepts startup at03DB4C92, then
releases normally. A full-reset timing probe passes this point at tick7299;
at7319/336 switches it reaches NOR command98 identification and blocks on the
unconfigured query halfword at03A00000 from copiedPC803C. That is the current
boundary. Its normal startup continuation has not yet drawn a frame.
The main GUI buffer is still zero; recognizable UI and menu interaction remain
unproven. The new main-GUI observer follows descriptor03093078 and its owned
3800-byte100x150 allocation, distinct from the legacy160x104 candidate surface.
It passes focused native tests and a full reset:3800 native RAM stores produce
the same decoded pixels as the complete LCD update. Both captures are blank.
Windowed OT sessions now continue until closed or explicitly stopped.

## Validation

The selected broad suite reported1409 passed, one failed and two skipped. The
failure was an older timeout fixture that now needed an explicitly delayed DSP
reply; the subsequent84-test IRQ/lifecycle suite passes after the generalized
IRQ boundary change. Another109 checks cover that boundary, including original
idle IRQ/FIQ entry and full-reset wake, restore and later task scheduling.
The two skips were Windows symlink-privilege cases. No skipped firmware check
is counted as passing. External inputs use OT715_FIRMWARE and W5200_FIRMWARE;
run pytest with -p no:faulthandler on this host.

The source LG smoke reached its usual 15 milestones and two key callbacks, with
main-frame SHA256 a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e.
The resource-probe and flash-bus checks pass 33 tests. Existing flash checks
pass 51 tests, including all nine external-image cases. Both c20fc61 packages pass strict OT, default-HLE6000 and LG400 checks, with
all five protected installed user files unchanged. The subsequent output
profile passes 58 output/factory and 35 stream checks; the passive key observer
passes 63 checks across both backends. CLI/automatic startup checks pass 63 with
two Windows symlink skips. The e2f8041 debug/release executables are now built;
strict OT startup/original-blocker and LG400 checks pass in both, with unchanged
LG pixels and all five protected user files preserved. The release default-HLE
run reproduces the old blank-frame/shutdown boundary. Both clean815-file stages
pass package audits with external input names/hashes excluded. The late
key-release correction was subsequently packaged at c5cbd3a. The GUI/display/input/LCD run
passes 120 tests, analog delay23 (including real Trace), and final CLI63 with two
Windows symlink skips.

The late startup/CLI run passes 134 checks with two Windows symlink skips, and
42 focused checks cover the real release-hook execution in both backends,
native held/released/alternative-source branches, and rejection guards.

## Local evidence and packaging

Ignored artifacts include ot715-irq-boundary-probe/{summary.json,trace.jsonl,
low-ram.bin,initialized-ram.bin}, ot715-ui-startup-1280-chain.md,
ot715-resumed-final-regression.log and ot715-generalized-irq-followup.log.
They contain external-image runtime evidence and must not enter commits.

Build with scripts/build.ps1 debug, then release. This stages clean packages
and merges generated files into the installed folders without deleting user
firmware, saves or captures. Audit the clean staging paths recorded in
build/package-staging/latest-*.json. The canonical installed release directory
contains user inputs and is deliberately not a clean package audit target.
