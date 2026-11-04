# OT-208 runtime discoveries

Device findings and confidence are maintained in
[the OT-208 evidence](../docs/devices/alcatel-ot208/runtime-discoveries.md).
This requested reconnaissance entry point is retained alongside the repository's
device-owned documentation structure.

## Intake — 2026-11-01

- CONFIRMED: external firmware is 4 MiB, SHA-256
  `899bcb9800241602227efc53a38bde33661ed2513c4aa74c8e9209e98102a5b0`.
- CONFIRMED: supplied scanner was rerun against the original image and C export.
- CONFIRMED: prepared C copy adds a policy preamble and differs from original C;
  this is not a different firmware image.
- UNKNOWN: CPU revision, chipset, RTOS, physical memory map, LCD and keys.
- Runtime execution has not yet been used to promote any platform hypothesis.

## Accepted startup frame — 2026-11-01

The original image now produces its authentic 128x128 ALCATEL logo through
native LCD transfer and integrated PNG/raw capture. See
[first-frame acceptance](../docs/devices/alcatel-ot208/first-frame.md) for the
command, exact source/frame hashes, assertions and limits. Native key-event/UI
transition acceptance remains open; the strict continuation stops at the
Security Engine rather than fabricating transformed output.

## Explicit unlocked continuation — 2026-11-01

The newly supplied directory matches the earlier unlocked package. Its explicit
hash-guarded scatter profile now executes its own bootstrap/logo and801 native
volatile NOR program halfwords, then requests enabled mode14 decryption. The
original image retains its separate mode2 boundary. See
[native continuation and cipher-call evidence](../docs/devices/alcatel-ot208/runtime-discoveries.md#native-storage-continuation-and-exact-cipher-call-capture--2026-11-01).

Disproved hypotheses: the alternate folder adds original-chip outputs; its
placeholder signature block avoids all later cipher use; an odd requested mode
can enable passthrough despite native code clearing DIS. Actual call inputs,
source digests and zero returned output words are retained without reading
device outputs. Native key/frame-transition acceptance remains open.

## Native SIM failure and cleanup — 2026-11-02

- CONFIRMED: unlocked execution reaches native task/message initialization,
  first SIM failure handling, commanded shutdown and FIFO cleanup. An independent
  clean-source launch also completes the native parameter rewrite and reaches
  the second activation's full CONT read, `0817EE62`, after86,276,372 CPU
  admissions/device97,801,454. A subsequent approved-policy clean launch
  completes one additional native attempt and its cleanup, then reaches
  RETRY0100 at`0817EE30`, CPU88,155,260/device99,680,342. Home and physical-key/UI
  transition acceptance remain open.
- EMULATOR POLICY: the separately approved virtual no-response and first
  shutdown inputs use genuine native commands, timed interrupt requests and
  firmware handlers. They establish neither physical card presence nor chip
  completion timing. The separately approved bounded extension covers exactly
  three remaining initial pairs, each guarded by its own native requests.
- DISPROVED: the event-clear call leaves LR equal to its outer return address
  `0817EEB1`. Actual execution and the copied RTOS implementation leave
  caller-saved LR=`40003E29`, while POP-to-PC restores execution independently.
  Full native-call regressions replace the earlier seeded-register fixture.
- DISPROVED: later workers return through `F6EF9`. Raw `F6EF8` is a branch
  back to the same call; the saved worker return remains `F6EE1`.
- DISPROVED: every worker preserves native global`67CFB=1`. Actual second-worker
  entry clears it; raw code takes the alternate two-store limit clear and
  CONF40. The corrected predicted CONF sequence is43/40/00. This retains native
  output requests without inventing another hardware result.
- UNKNOWN: later initial retry responses and complete UI readiness. Native selector
  changes are recorded as requested SIMSEL pin levels, without assuming a
  board voltage mapping.

See [SIM shutdown evidence](../docs/devices/alcatel-ot208/virtual-sim-deactivation-candidate.md),
[FIFO cleanup](../docs/devices/alcatel-ot208/sim-shutdown-cleanup-evidence.md)
and the [device runtime ledger](../docs/devices/alcatel-ot208/runtime-discoveries.md)
for the exact cold-versus-controlled scope, immutable capture hashes and
remaining diagnostics. Firmware, reference C and captures remain external.

Controlled continuation now completes all three additional native SIM
failure/shutdown/cleanup epochs and reaches686 approved FM address failures.
Native timer/BSI parameter writes are retained under verified disabled output
gates. The current stop is runtime DSP command3 at5000008A/080EE04E,
96,584,242 CPU admissions, with127,176 NOR programs, one startup-logo frame and
zero UI key callbacks. DSP completion and RF outputs remain unknown; Home/key
acceptance stays open. The user has lifted the earlier commit hold and permits
finished, checked changes to be committed and pushed.

The guarded runtime owner now records the first native command3 as pending,
without DSP execution or a response. Controlled execution continues77 native
instructions to H16 FF1E at802000B8/080EDF72, CPU96,584,319. This is another
timing-table parameter boundary; it does not establish a command3 result.
Old boot/calibration aliases remain retired ahead of their historical owners.
See [runtime request evidence](../docs/devices/alcatel-ot208/dsp-runtime-request-evidence.md).

The next controlled continuation traverses all four bounded timing groups
and records four pending command3 requests. Its current stop is the native
A2 mode observer at080ED3DA, CPU96,586,257/device108,111,339. A separate
complete MCU zero-mode writer has occurred after the first request; this is
being checked as fresh MCU data, not a DSP completion. Added BDL1..3 positions
remain passive and distinct from existing timed BDL0. Home/key acceptance
remains open.

The 2026-11-03 fresh reset run independently records all four runtime DSP
requests and accepts a fresh MCU A2 word using its own1/4 baseline followed
by the actual2/8 writer. Its loaded Board stops at the A4 observer. A controlled
debug-routing refresh passes A4 and reaches a changed R1=11 context at the next
command observer080ED48A, CPU96,586,289. Unknown command/cache data is still
diagnostic there pending a longer native clobber proof. The device ledger
records separate immutable cold and controlled checkpoints.

The extended native command observer now completes at080ED4F6 with its cache
still unknown. Controlled runtime advances to a genuinely functional B0
receive-data read at081835CE, CPU96,743,559/device108,268,641. It feeds persistent
native calculations, so neither a debug representative nor the earlier
calibration test input is supplied. FM address failures reach724; Home and
physical-key/UI-transition acceptance remain open.

An independent reset run with the complete constructor wiring reproduces
the same essential B0 stop at96,743,559 CPU admissions, with no model refresh,
CPU/RAM patches or scheduler substitutions. The device ledger separates its
source acceptance from the later additional slot3 retirement regression.
All12 receive-result halfwords now remain diagnostic, including deferred
50000110/116/118; historical MCU words there cannot become new DSP results.

The separately approved nine-word receive test pass and verified fresh-request
frame-input reuse now advance native execution through a second MCU command
batch. All8 commands remain pending; no DSP completion is claimed. The real
deferred slot3 consumer stops at H16 50000110/0818365E, CPU96,903,505, with756
FM address failures. The nine-word provider supplies nothing there. See the
device ledger for immutable captures, finite source/input scopes and tests.
The [Home look-ahead](../docs/devices/alcatel-ot208/home-lookahead.md) separates
the remaining FM/MMI route, queued L1 work and unverified dependencies.

The separately approved first deferred triplet now executes through native
conversion, channel3 filtering and result publication. All eight requests
remain pending; the finite providers stop at9+3 words. At CPU96,903,784 the
next actual boundary is the second batch's immediate B0 read at081835CE.
A separate, default-off [identified-job continuation](../docs/devices/alcatel-ot208/virtual-receive-job-underflow-proposal.md)
was subsequently approved and explicitly selected. Controlled execution
processes547 total results while retaining548 pending commands, then stops
at the first actual548-credit empty-request boundary at0818365E,
CPU115,873,956. Its changed callback/batch shape stays diagnostic pending
native evidence; the earlier finite providers remain unchanged. The original
startup logo remains the only frame and native UI key callbacks remain0.

The narrow empty-credit branch now executes the approved deferred548 triplet
without a fresh event. The next actual boundary is native H16 BSI control
80220004=177F at080E5838, CPU115,875,411. A separate source-cold CLI run at
4d8efb6 reproduces that essential write, with548 pending commands, all548
test triplets and all FM probes complete, without model refreshes or guest
patches. Its counter is115,875,405; see the device ledger for separate hashes
and scope. Active-bank validation/RF outcomes remain diagnostic, and Home/key
acceptance remains open.

Guarded native BSI output now proceeds with stable validation provenance and
no RF/status input. Three digital outputs later, logical request549 stops at
080EE04E because the request-capture guard wrongly counts an intervening BPI
output as receive-prefix data. CPU116,354,670, native programs138,210, all548
commands pending. The exact extra-write/prefix provenance is under analysis;
no counter is reset and Home/key acceptance remains open.

The first-gap proof then advances live execution through1096 native test
records, retaining1096 pending commands. At CPU138,914,731 the same exact BPI
gap recurs before request1097. Native flash writes reach190,112 and startup
record initialization is in group2. The bounded recurrence now rechecks every
actual gap and absolute cursor at the four nonterminal548-credit boundaries;
it never creates a gap from a counter ordinal. Native1097 and strict negative
regressions pass; later arrival, Home and physical-key acceptance remain open.

Native execution reaches a post-logo image transfer at CPU179,683,229. Every
pixel equals frame0 of the selected firmware GIF3449; enlarged gray fragments
are intentional asset content, not a display projection failure. The native
idle/image/refresh path executes, but Home/key acceptance remains open.
After a second identical transfer, MED audio setup reaches the next exact
MCU-output boundary681073B4=0088/080D97C4 at CPU184,939,918, before any host
key event. Raw/original-C/source evidence identifies a16-halfword coefficient
copy; unknown DSP execution and completion remain diagnostic.

That exact FIR copy and the documented disabled AFE0900 configuration now pass.
A fresh independently reset run reproduces the following deferred2212 stop
with complete RAM: current/previous flags2/2 coexist with one pending native
audio action, whose enqueue sets the ordinary current-frame bit. The old main
process's later diagnostic had no matching latest RAM; its partial copy is
marked invalid and not used. The new bounded coexistence rule passes139
configured component/profile/Board checks, including12 unchanged native reads.
No new hardware input scope or completion is supplied; Home/key remains open.

Controlled headless execution now passes the exact pending AFE start and its
unchanged900 configuration tail. It stops at the native H16 DSP-notification
write80320004=0838/08184B86, CPU184,997,352/device199,312,008. Matching RAM,
trace, diagnostic and frame are retained in the external
`afe-start-to-vbi-request-checkpoint` directory. Audio operation remains a
pending MCU request; all2220 receive requests remain pending. No DSP result,
completion or IRQ is supplied. Host/native key events remain0. Development
continues headlessly following the user's revocation of desktop/cursor control;
Home and physical-key acceptance remain open.

The exact VBI notification now passes through unchanged native code. Firmware
then marks its audio manager active in ordinary memory. Deferred2216 reaches
a new native bookkeeping shape0/1002 with a two-entry callback tail, at
CPU185,153,931/device199,468,587. The complete matching capture and raw/C
cross-check identify the CPU flag/marker producers. A narrow context extension
keeps the same approved job inputs, requires the actual pending AFE/VBI owners
and confines marker omission to the transition epoch. The189-check union and
final50-check affected rerun pass without skips, including12 unchanged native
receive reads. No DSP completion, added input scope or Home/key acceptance is
inferred. Desktop/cursor control remains disabled.

The audio context passes12 actual reads, then deferred2220 exposes the old
marker-count floor. The native transition omitted one marker callback; the
following normal callback tail still places its new marker after receive work.
The refined proof anchors the current555/pending854 observation to that actual
omission, preserves all counters, and requires real consumption and a fresh
request in each later epoch. All224 configured component/profile/Board checks
pass without skips. Saved MED state independently proves that the native
playback acknowledgement wait has already begun; no response2 is supplied.
Current Home and physical-key acceptance remain open.

Firmware consumes its queued marker itself, advancing555→556, and reaches
the next analog-audio output00FF@80500208 at080D8EAA, CPU185,317,338. The
primary manual recommends this word; a bounded owner captures its exact first
queued request while retaining unknown physical readback/stabilization. Native
helper-return and related AFE/VBI/Board checks pass413 cases without skips.
All2228 DSP commands and existing audio requests remain pending. No audio
reply, samples or physical-ready input is supplied; Home/key remains open.

The exact analog request passes. A headless diagnostic breakpoint reaches
the actual first-sleep playback poll08188112 at CPU185,320,692. The native
request remains1 and no DSP reply2 is supplied. The original request has aged
out of the bounded MCU history, so the prepared input owner correctly rejects
held bootstrap. A fresh reset now observes request provenance with its input
disabled. The separate one-reply candidate remains unapproved and explicitly
strict in the active profile;481 relevant checks pass without skips, with
positive branch fixtures explicitly separated from live eligibility.

The fresh reset now supplies actual positive provenance: disabled observation
records the genuine initial request, then the exact first-sleep poll. Controlled
activation consumes the one separately approved reply2 while authoritative
MCU storage stays1. Native MED returns successfully and the unchanged image
decoder/LCD path renders every encoded frame of its five-frame animation.
Real-token and image/projection regressions pass; Home/key remain open. The
remaining approved receive input is the final triplet2740, whose empty audio
flag tuple0/1000 is the next captured narrow guard boundary.

That terminal context is now guarded only for result2740: empty source and
NULL-only callback FIFO, exact audio state, final input budget and actual
previous-marker consumption with retained disabled-DTIRQ history. The223-case
component union and configured31-case component/Board rerun pass without
skips. Earlier non-audio empty support stays unchanged. Native regression
publishes the final record at FIFO2740/2739 and rejects further input; later
native job consumption is still firmware work. All2740 DSP commands remain
pending. A direct channel885→filter885 assumption is disproved by the actual
native write to filter671; only the test expectation was corrected.

Internal headless LSK down/up reaches the native keypad worker and normal MMI
key preprocessing. The suspected wrong IRQ route is DISPROVED: source8 maps
to physical7 and the native KBD handler. Released ring01/02 shows down consumed
and up buffered. MMI now waits synchronously for native startup-melody stop;
MED state3/stopflag1 awaits its native synth task/end handler. No extra DSP
reply, notification or completion is supplied. The 88-check routing union
passes without skips; physical host-key and visible UI transition remain OPEN.
See the device's keypad-route and native-audio-stop evidence records.

A separate normal-profile cold reset at88d7047 renders native no-SIM standby
screen36E5 after the complete startup animation, CPU194,612,953/frame8. Native
softkey setup finishes at0801C642/CPU194,613,970; first pixels alone precede
input readiness. Native software job consumption reaches2740/2740 while all
captured DSP commands remain pending. Exactly one approved startup-audio reply
is spent. The configured standby/routing/definition union passes66 checks with
zero skips. SIM-present Home and physical-key visible transition remain OPEN.
See docs/devices/alcatel-ot208/no-sim-standby.md for complete capture identities,
normal boot-power contact scope and the isolated/native key-registration proof.

The next audio-stop dependency now has a concrete disabled seven-event test
policy. Native isolated CIRQ/ISR/HISR/task execution produces state5, drains
four buffers, authors control3 and queues shutdown2/1; it does not establish
timed cleanup or state2. The new mailbox/status/timing convention remains
explicitly virtual and unapproved. A separate fresh headless run captures one
actual native stop store with zero new inputs and no invalidation; its complete
checkpoint is recorded in the device WT-stop proposal. An earlier debugger
pre-hook replay was falsely classified as another request; that hypothesis is
disproved, the old invalidated capture is preserved, and fresh history is used.
The following partial clear preserves14 unknown bits, with exhaustive native
convergence and later-read diagnostics. The final affected147 checks pass with
zero skips; physical-key UI-transition acceptance remains OPEN.

The user now approves the bounded seven-event stop policy. Actual controlled
firmware consumes all seven inputs, drains its buffers, authors control3 and
queues839 through real frame work. Its own end handler reaches software state2
atCPU195,362,037. Runtime disproves the constructed AM countdown1 hypothesis:
literal9050=45B74 makes the native store target45B78, while AM45BB0 remains0.
The corrected guards and actual native tail pass208 configured checks with
zero skips. No guest memory patch, physical DSP completion or eighth input is
supplied. The following essential analog read80500208/D8EE8 is the next real
blocker; native UI callback/physical-key visible transition remain OPEN.

Primary R/W control evidence and all2048 reserved-bit native executions prove
one known-nonzero analog read while the actual prior FF request remains pending.
The new owner confines representative1F to the unchanged branch/clobber path,
preserving upper11 unknown bits and backingFF; it supplies no physical power
result or extra notification. Its configured168-check union passes without
skips. Actual execution completes the read, then stops at a different native
80500208 RMW consumer081842AC/CPU195,369,829. That separate partial clear and
queued request remain strict; the native UI callback count is still0.

Actual low2 control clear now completes through an unknown-preserving same-word
echo: known1C/mask1F, upper11 unknown, original FF request preserved. Its289-check
configured union passes without skips. The native zero request remains queued
2/1. The next MED operation is confirmed as keypad tone1001/Wood_mid, a different
SMF asset from startup. Its separate second16-word coefficient copy completes
through native code without resetting the first16 or issuing a new DSP input.
The next actual boundary is80400024/D8FDE atCPU195,378,139; key callback0 and
visible transition remain open. Commit hold is active; all further work stays
uncommitted until the user says otherwise.

The second MED configuration helper now runs read900/write100/read100/write900
through unchanged firmware and shared R/W latches. It preserves the first AFE
request/configuration records and supplies no operation status. The configured
new-cycle/Board/second-FIR union passes137 checks with zero skips. Actual next
blocker is operation-control read80400020/0818459C atCPU195,380,248; reserved
bits and physical engine behavior remain unknown. No new reply or native key
callback has occurred; all further work remains uncommitted under the user hold.

The following operation OR1/same-word echo and known900 configuration tail now
complete without exposing reserved-bit values: local operation mask0001/FFFE
and all old pending histories remain intact. The139-check configured union
passes without skips. Actual next boundary is the second outgoing MCU838
halfword at80320004/08184B86, CPU195,380,308. AM is3/3, analog-zero queue2/1,
authored playback control3. No new DSP input or native key callback occurred;
commit hold continues.

The actual second MCU838 output is now captured separately without changing
old838/839/7-input histories or authoredcontrol3. Its configured249-check
output/Board/operation union passes without skips. Actual runtime confirms
the next idle read5800041C/081880E6 atCPU195,382,129 comes before analog-zero
dequeue (still2/1); this disproves any required zero-dequeue-first ordering.
Raw firmware requires idle0, then authors1 and waits2. Currentcontrol3 is not
an observed hardware idle result; no new response is supplied. A separate
keytone policy is being prepared disabled, and both defaults remain strict.
Native callback0/frame14/screen36E5 and physical host-key acceptance remain
unchanged; all work continues without commits or desktop control.

The user separately approved the two bounded first-keytone inputs. Actual
idle0 is now spent once; a continuously observed CPU1 (ordinal35780), authored1
poll and genuine Sleep2 call follow. The start2 remains unused. During that
wait the native register queue advances2/2 and reaches its actual80500208/0
H16 output at080D8EAA/CPU195,383,673. This is not physical/readback zero; the
next output-only slice must preserve reserved uncertainty and old histories.
The209-check prepared union and61 post-selection checks pass with zero skips.
No native UI callback/new frame/physical-key acceptance or commit has occurred.

The second queued analog0 and native table-derived gain44 now execute as
CPU outputs, with no new hardware input. Their214-check and89-check relevant
unions pass without skips. FF/1C/zero histories remain separate, upper11
power-register read bits remain unknown and full reads stay diagnostic.
DISPROVED raw0C00 is not primarymute03FF; no variant reserved-bit semantics
are inferred. Actual next output is a new third80500208/FF atD8EAA,
CPU195387916, queue3/3 withFF/0/FF slots. Start2 remainsunused, Sleep2return
unvisited and native UI callback0/frame14 unchanged. No commits or cursor use.

The thirdFF output now completes with its own proof/history;373 relevant
checks pass without skips. ActualSleep2returns/kernel998 and approvedstart2
is consumedonce. Nativecode12hex dispatches then enters screen36ED; editor
replaykind0 inserts'*', later visiblyrendered inframe23 (1632changedpixels).
The replay is not an independentlyproved hardwareedge. DISPROVED unlocked
contact7LSK: driver0A→MMI12hex→Star is confirmed by actualinsertion code.
Unlocked hostcontrols now use the fullcomposedmap;64 checks pass0skip, and
the originalreal CLIlogo-cap check stillpasses. Physicalhostacceptance isOPEN;
freshsource-cold headlessprobe is running. Usercommit hold remainsactive.

The fullresetprobe reaches validnoSIMsetup/oneinternalStarcontact and native
7-eventcleanup, then stops atsecondFIR D97C4/CPU195371858. Freshflags77=1,
queue1/1/authoredFF/opaqueownersunissued differ from the paused1C/queued0
route, while allCPUregisters,MEDframe,asset/handle andAM2/2 match exactly.
DISPROVED cleanup-before-copy: nativeidle refresh and L1AUDIOwork are
asynchronous. SeparateimmutablependingFFproof is implemented;102 old/new
tests pass0skip. No cleanup/result is invented. Downstreamproofbinding and
retaineddevelopmentreset continue; firstfailedcapture is preserved and no
cleanreset/physicalacceptance is claimed. No commits or cursor automation.

The completed normal-profile reset `source-cold-native-star-final-20261103`
now exits0 with `headless_native_star_visible`, no error and identical start/end
source hashes. CONFIRMED no model upgrades, guest patches or reused NVRAM;
196,608,230 instruction admissions,10,293 run admissions,19 native frames and
508.507s host elapsed. This independent run supersedes the pending clean-reset
status above while preserving that failed first capture.

CONFIRMED pending-FF ordering preserves originalFF plus one separately captured
restartFF, with no partial1C, queued0 or thirdFF history. Native Sleep2 returns
kernel995→997 after continuous request ordinal35755; approved idle0/start2 are
each spent once. Internal contact7 reaches native code18 dispatch, and the
editor replays its stored trigger into UTF-16 `*`. This replay is not a second
independently proved hardware callback. Final screen36ED/frame19 has64 dark
glyph pixels and1632 changed pixels; saved framebuffer equals native RAM.
Manifest SHA256 is
`c3c3a4769a346729dc884685ccf6bd83ebdcbc2fb862ee60e25295dfd254db14`;
diagnostic SHA256 is
`3004dc142cea0a4a076e3d8c61bef55200bf040327b06b23085f0611cdf130e8`.
Five configured complete-run acceptance checks pass, zero skips. Full evidence
is in docs/devices/alcatel-ot208/native-star-ui-transition.md. Physical F3
acceptance, SIM-present Home and later hardware/audio behavior remain OPEN.
Commit hold and prohibition on desktop/cursor automation remain active.

The normal window run `physical-star-20261103-131613` independently renders
native `*` after window contact7, confirmed by the user. DISPROVED physical-F3
causation in this capture: initial contact7 has no host-scancode predecessor,
and the actual F3 scancode60 down/up occurs only after the native assertion,
when execution has already stopped. Late window events cannot be paired with
the earlier native callback/frame. Physical-key acceptance remains OPEN.

CONFIRMED next real blocker is a second playing-stop timeout: state3/flag1,
R4=R6=200 and200 actual Sleep2 iterations before081D3EAC/LR0821AE77. Literal
082482D8 and line2019 identify `..\\lc_6223\\l1audio\\jsmf.c`; the higher
ATHandler string lead was a disproved address transcription. The first seven
stop inputs remain spent; no second response or assertion bypass is supplied.
Diagnostic SHA256 is
`ad6543150271dfc985741d73a94b65cc6bf2500d12e284cbdcff74901efd0d94`.
See the device's second-playing-stop-timeout-evidence.md and native-star UI
evidence for chronology. Commit hold/no desktop automation continue.

OT-208 now uses the unified SharedPhoneWindow on normal launches. Native LCD
pixels and contact composition are retained; F2/F3/F4 are save/slot/load and
F7/F8 are Star/Hash.90 configured UI/launcher/state-action checks pass with no
skips. The real original native-logo archive reloads at the same10,350,516
admissions/PC081A3010 with no cipher input/output or further execution.

The dedicated state adapter passes51 reset/early-native/identity/ownership
checks and the scalar native meter import passes42 checks, both without skips.
The first current cold NoSIM save stops at real readiness194613970/frame8 but
refuses the generic functional read across an unknown shadow word. The new
archive-inspection hook preserves its bytes AND uncertainty; functional and
original native reads remain guarded. Eight focused regressions pass0skip.
The stdin retention helper exited too early, so this attempt produced no state;
diagnostic captures are not treated as resumable. A verified file-command
retainer is used for `cold-unified-nosim-state-v2-20261103`, with all emulator
source frozen for actual warm acceptance. No extra hardware input or commit.

CONFIRMED the v2 normal-source reset produces a genuine6,710,612-byte standby
archive at194,613,970 admissions/0801C642/frame8. Cold readiness448.307534s;
warm load1.701502s. SHA256:
`584d54d85174cfeda080318f31dd63992dbd268759a1ee62bc5b1bc2e32d1300`.
All18,041 canonical guest nodes, aliases, CPU banks/CP15, RAM/NOR and clocks
match on load. Actual original/restored internal-Star branches both reach
196,608,230 admissions/frame19/visible `*` and match all18,232 guest nodes again.
Three real-state/native-continuation and five current-source complete-run
checks pass with zero skips. The external baseline-copy amendment identifies
the cold CLI's actual frame8 raw image added to branch captures; no guest
execution or pixels are reconstructed.

CONFIRMED production `shared-ui-normal-warm-20261103` receives the user's
on-screen Star press/release after normal saved-state load. Contact7 precedes
native code18 dispatch through08027EC1, editor replay through08065C6D and native
frame19. RAM/raw/PNG agree; the user confirms `*` and closes normally. Result
`window_closed`, no error. Diagnostic SHA256:
`e60be10c829e739ae1763846c1bebe897493341449638844d6c79695283a297d`.
Three configured capture regressions pass with zero skips. Zero raw keyboard
records means this accepts the clickable host keypad, not physical keyboard
delivery. DISPROVED the earlier strict shared-F7 attempt proves keyboard input:
mouse-owned `Virtual:*` stops it at standby before any native callback.

Later normal-window contacts remain queued with consumer/producer03/10 and
state3/stopflag1 behind the second playing-stop; no additional MMI dispatch or
audio reply is supplied. Physical keyboard, further audio/key cycles and
SIM-present Home remain open. Unified UI and complete warm development states
are now usable. All changes remain uncommitted under the user's current hold;
no cursor/focus/OS-key automation occurred.

The user separately approved the bounded secondWT7-notification/42-H16 policy.
CONFIRMED real saved-pre-store execution observes a new token, runs native
ISR/HISR/task/ring drains and authors control3/second839 through AM4/4. The
initial retiredVBIguard interception is fixed by routing only that exact new
owner before the old provider; wrongPC/width remain diagnostic. No first-stop
or keytone budget resets. A pre-commit save with an armed deadline gate is
correctly refused; the runner instead observes commit without halting and
saves the coherent later pre-read point. No gate or diagnostic is cleared.

CONFIRMED actual `second-audio-off-20261103-163926` resumes that complete state,
executes the separate second5800037E masked clear, preserves unknownupper14
and reaches the firmware's own **second ready state2**. The first clear is
unchanged.186 focused newcomponent/SHERIF checks pass0skip, including real
archive/native tail and all16384 uncertainty-equivalence cases. Nine runtime/
routing and65 passive/capture/profile/nativeStar checks also pass0skip in
their distinct groups; no full regression total is claimed.

Next real boundary is D8EE8/80500208 atCPU198633640/device361549262, knownlow5=1F
and upper11unknown; a genuine pre-read archive retains all completedsecondstop
histories. A new separate nonzero-branch confinement is being tested. No new
MMI key callback or digit1glyph is accepted yet. Current nativeframe27 retains
the earlierStar. The approved-policy standby archive restores in2.314237s and
matches fullCPU/guest/memory/clocks at194613970admissions. Firmware/reference
inputs remainexternal; no commits, pushes or cursor/focus/OS-keyautomation.

### 2026-11-03 — native *1 and the next released End request

CONFIRMED `native-star-one-20261103-181521` continues the complete saved state
through the actual second keytone request55033, authored1 poll and Sleep2
kernel1868→1870. Two separately selected test inputs0/2 let unchanged firmware
dispatch native digit1 callbacks08031C65/08031C71 and render frame30 with *1.
RAM735C holds2A0031000000 and framebuffer59CE0 matches the native captured
RGB565 SHA e6f19a1e1b4c69730e8483e353c724a1d8f409e73527eb2a1f6dee715306cf8d.
The coherent archive SHA is18191168fe1d1dea7aa37c24ed89ae6d1b2229c51bf0bd7d7f1d6777f9003973.
No new contact was injected by this final continuation; a genuine released
digit1 was already queued. This is headless native acceptance, not a physical
keyboard test. Correct handler addresses are C65/C71, not the earlier A65/A71
transcription. All initial1/firststop7/firsttone2/secondstop7 budgets remain spent.

CONFIRMED a subsequent short internal End contact6/down+release from that
archive reaches a fresh third stop at080E90CE,199031752 admissions,
device365621888, AM5/5, registerqueue4/4 FF/FF/0/FF, releasedmatrix and editor*1.
Strict continuation still asserts at native jsmf.c2019. Merely releasing End
does not complete the audio wait. The genuine next-boundary.ppst precedes the
STRB; diagnostic RAM from the later assertion is not that pre-store state.

Under delegated Recommended decisions, a separate third WT policy now consumes
one actual pre/store/commit token, seven source31 notifications and42 guarded
H16 inputs. CONFIRMED `third-wt-stop-20261103-185556` executes native buffer
drain/control3/839 and reaches preD9856 at199041027 admissions. Its native state2
has not happened yet. The attempted H16 read5800037E at199041028 traps because
only mask0003 is known; upper14 remain unknown. Full pre-read state is saved.
No fourth stop, future tone reply, sound or physical DSP completion is supplied.

DISPROVED as a measured optimization: a direct single-known-word metadata
getter preserved all four 1M-admission end archives but showed no wall-time
benefit in the short matched experiment. It was removed. Fresh readiness views
remain: bounded matched editor runs improve median24.546s→23.197s (5.50%) with
complete graph/CPU/memory/history and all62 blobs identical. See device
performance.md for workload limits and separate standby cursor results.

CONFIRMED followup third-audio-off-20261103-191054 executes the third same-word
37E clear through native clobbers, retaining mask3/upperFFFC and both earlier
clear histories. Native ENDSTRB writes state2. A genuine preD8EE8 archive is
199045609/device365869261. Subsequent third-analog-nonzero-20261103-191602 and
fourth-fir-boundary-20261103-191633 execute the original nonzero and low2 paths
with known1F→1C and upperFFE0 unknown. The authority appends a cycle3 record;
oldFF/FF/second1C/zero/FF histories are unchanged. No analog ready/status result,
DSP work or guest ordinary-memory patch is supplied. All three source manifests
record no changes during execution. The standalone RAM files are after the
runner's additional1000-step continuation or trap; the coherent archives and
boundary diagnostics define the earlier pre-instruction states.

Next CONFIRMED boundary is a fourth FIR storeD97C4 at199056400/device365880052,
attempted199056401. AM6/6 is drained; registerqueue5/4 wraps slot0 with a pending
nativezero. Existing third-FIR owner correctly refuses reuse. End's visible
return and later reply are not established.55 focused analog-cycle checks and
208 affected authority/output checks pass0skip, including actual normal
archive roundtrip, original native tails and four malformed-state rejections.

The current-policy standby is prospectively upgraded without executing CPU or
writing guest memory. A fresh normal warm load/internalStar continuation
current-warm-star-20261103-191921 reproduces196608230/226715639/frame19 and two
callbacks, sourcechanges[]. Load4.007s+continuation4.706s on that run. This is
not a new physical-key test or a universal speed estimate; old archives remain
preserved and profile matching stays explicit. No commits/pushes/desktop input.

CONFIRMED fourth-programming-med-20261103-193134 executes the fourth native
16-halfword coefficient copy and known900→100→900 configuration leaf. Earlier
3FIR/2MED/2OP/3VBI records remain unchanged. The fresh aggregate starts from
the first actual FIR store and does not reuse an earlier job's credit. Its
next strict boundary is the first new AM callback-pointer storeD9F86.34 first-
slice checks pass0skip, including wrong source/PC/width/parent histories and an
unrelated-address fast-path check that avoids unnecessary snapshot creation.

CONFIRMED fourth-programming-am-20261103-193858 executes the native callback,
argument and producer6→7 stores plus commit, then the actual consumer6→7 store
and commit before BLX. Those continuously observed ordinary-RAM stores form a
separate AM handoff token; held7/7 alone is insufficient. No guest instructions
or ordinary stores are substituted by the model. The next essential read is
OP80400020 at18459C; pre-read199058605, attempted199058606.46 slice checks pass
0skip, including actual normal-archive execution and replay/missing-store/order
negatives. Both capture manifests have sourcechanges[]. Older audio budgets
remain1/7/2/7/2/7 and all2740DSP requests remain pending.

The next finite tone-start descriptor is implemented but remains STRICT and
disabled.38 labelled isolated protocol checks plus20 profile checks pass0skip;
synthetic metadata doubles establish protocol mechanics only. Actual E6 frame,
new request/wait and queued output contexts must be checked before selection.
This supplies no further input, physical DSP completion, Home or key acceptance.

CONFIRMED later native-end continuation supersedes that prepared boundary.
`keytone-cycle3-20261103-200401` prospectively selects the finite third-tone
policy under delegated Recommended decisions, supplies idle0, observes actual
MCU1 ordinal55699 with pre/store/commit and authored1 poll, then native Sleep2
kernel1895. A genuine preZero archive stops before199062028's unsupported store.
Zero/FF outputs in the following captures are original CPU stores, not hardware
ready values. Actual MED timer2F548 disproves reuse of second-tone timer2F5DC.
The dedicated actor retains zero/FF proof rows and authority tuples together,
unknownupper11FFE0 unchanged. FollowingFF pre199066268/device366349061 has
actualcursor55726 while requestordinal55699 remains unchanged.

The first generic zero capture stopped immediately at its starting D8EAA, so
its archive is preZERO despite later standalone RAM containing an acceptedzero.
`keytone-cycle3-zero-to-ff-20261103-201043` correctly skips that first matching
observer and captures the next original store as preFF. No history or guest
state is reconstructed. Full-wordzero/power-ready read remains unsupported.
111 power-owner checks,55 consumer checks and27 authority negatives pass0skip.

CONFIRMED `native-home-return-20261103-202222` executes nativeFF, original
Sleep2 return and the single selected2, then actualUI17/kind0/handler0800DECD.
It calls the native history/NoSIM entry; firstHomeframe31 renders PlaatsSIM with
Opties/SOS. SetupPC0801C642 at199735092 has original entry/exit and softkey
handlers; coherenthome-return.ppst stops199735093 with releasedEnd-up still
pendingring5/6. RGB565SHA b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc
matchesRAM59CE0. Another1M admissions runwithouttrap to200735093/device435948215,
frame32, sameHome, fivecallbacks, eightreleasededges and ring6/6 drained.
Allsourcehashes remainunchanged. Home-return/stateSHAs are recorded in the
dedicated device evidence and all virtualbudgets1/7/2/7/2/7/2 stay spent.
This is native no-SIMHome and internalEnd acceptance, not SIM-present operation,
physicalDSP/sound, sharedphysicalkeyboard or unbounded latercycles.

The normal unifiedUI SDLdummy preview and F2/F4 host actions preserve exact
scalednativeHomepixels and complete savestate history in5 actualarchive cases,
0skips, with guest execution/contact publication forbidden. Finalcurrent
launch/sharedUI/CLI/state/profile/routing group159 passes0skip. No commits or
desktop/cursor/OS-keyautomation. A fresh current-profile reset→NoSIM→Star run
also completes196608230/device226715639/frame19/twocallbacks, sourcechanges[],
no classupgrades/guestpatches/reusedNVRAM in563.967s. That cold duration is a
singleconcurrentlyloadedrun, not a speedimprovementclaim. The two separately
matchedperformanceexperiments retain their bounded11% and5.50% findings.

Final acceptance checks: nativeHome9, normalsharedHomeUI5, currentcoldreset4,
and currentlaunch/shared/profile/routing159 allpasswith0skips in their separate
groups. Historicalthirdclear/FIR/operation/migration group245 passes0skip after
fixingfixtureprofiles toexactcapture settings. A fullgraph-identity assumption
for an oldgolden is DISPROVED: three independentlyunissued observers didnot
exist in its source schema, so their passive cursors areNone; replay now records
actual36398MCUstores. CPU/RAM/devices/clocks/allolderhistories/aliases match.
The test projects only those three scalar metadatafields in detached
fingerprints after proving sourceabsence and unissuedstate; actualphones,
goldenarchives, runtime tokens and globalcomparison rules stay unchanged.
Currentcompletearchives stillcompare everycursor strictly. No skippedcheck is
counted aspassed and no newfull-repository regression total is claimed.

## OT-208 native IMEI and subsequent runtime features — 2026-11-03

CONFIRMED: independently retained audio epochs4..8 carry actual matrix input
through the original `*#06#` secret handler/09F4-09F5 response and native frame47.
The labelled virtual identity is135790246811222; native UTF16 text and RGB565
agree. Seven configured Hash/IMEI regression cases pass with zero skips. No
physical keyboard acceptance is inferred from internal contacts.

DISPROVED: consumed AM queue slots are zeroed. Original dequeue retains stale
function/argument bytes; a captured drained baseline and fresh three-store
enqueue prove wrapped tokens. No guest slot is cleared by the emulator.

Material state finding: preV27 archives omitted the guest BPI immediate-output
latch because its name collided with a generic host-field exclusion. V27 saves
that field; older exact identities keep unknown None with diagnostic reads,
without reconstructing a zero from logs. Seven configured latch checks pass.
Fresh persisted cold execution now preserves its real native zero and has
performed two native protected-file reads/checksum/update paths. Cold Home
durability is still being brought up.

The virtual SIM now executes original ATR plus SELECT/GET RESPONSE via native
send/receive DMA and a synthetic local backend. Hardware timing, radio/network
service and SIM-present Home remain unestablished. Native long-End is captured;
final off control remains open. Firmware/reference C stay external, no C is
compiled as emulator logic, no commits or desktop input automation were made.

## OT-208 checked runtime continuation — 2026-11-04

CONFIRMED: renewed Git authorization supersedes the historical holds above.
Commit groups now combine meaningful, related checked fixes; cursor/focus/OS
input automation remains disabled. The shutdown/scan-cancellation/SIM setup
batch passes238 focused checks with zero skips and is pushed as626339b.

CONFIRMED: the persisted boot executes its own cancel4/0 operation, caps the
old native job at164 and drains old results through163. Its original164 DSP
commands remain pending,477 continuation words are spent and replacement-job
command165 remains diagnostic. No cancelled target or queue is patched.

CONFIRMED: native long-End cleanup consumes its one explicitly selected virtual
off0, performs the actual bounded AFE clear and starts the separately identified
Feeling_Off_mid programming path. Original FIR16/MED4 and fresh AM24-to25
enqueue/dequeue execute unchanged. The next operation and final off remain
separate acceptance work. That programming/state slice is pushed as e853888.

DISPROVED: the reference C's missing UART cause4 branch describes the unlocked
binary. Raw08101F74..84 and actual execution include it. An isolated six-byte
virtual-wire experiment consumes all six bytes through native H16 RBR reads
at081AC480 and stores them in native buffers; it produces no TX or AT reply.
DISPROVED: IRQ.active must still be populated at the IIR read. The actual
dispatcher masks and acknowledges the mapped source before calling the ISR.
The source request and exact native dispatch suffix are required instead.
All2048 unknown upper-IIR patterns converge at08101F64, with no guest store
while unknown bits are live. A separately captured logical9/UART1 path
converges at08101FDA and consumes its own six bytes; its context/register
clobbers are separately verified. The46 focused checks pass0skip. This development
component is not installed by normal endpoints; production RX IRQ, general
UART/AT and physical timing remain unsupported or UNKNOWN. See the device's
uart-native-receive-lookahead.md for source/state hashes and scope.

The subsequent checked runtime slice executes replacement MCU outputs165..168
with their own native stores/commits and then the final original164 triplet.
The original continuation ends at480 words; the new job remains at zero input
words in this slice. The genuine next consumer is global165/relative1, with
separate queue/channel/gain provenance. Full V33 archives retain both owners.

The TEST SIM third SELECT7F20 now executes real INS, positive-time DMA2-byte
send, local9F16 result, native IRQ and cleanup through the fourth pre-INS.
DISPROVED: any retained receive record should suppress T0END. Only an unfinished
receive owner may do so; the completed first GET RESPONSE was hiding a later
send result. The IDLE fence remains unchanged. SIM-present Home is still open.

Shutdown's new known0 operation executes native OR1/configuration clobber and
nine-prefix/838 publication before the next essential idle read. Its historical
earlier clear receipt remains immutable; a separately proved new native write
supersedes only the current partial representative. No new idle/start value or
final-off event is included in this checked slice. The immutable-index runtime
regression group passes120 cases with zero skips.

Measured display optimization: identical validated native pixel canvases reuse
immutable RGB projection bytes while all source reads, validation, metadata and
events remain fresh. The1000-repeat captured-buffer workload's median falls
from28,287.494ms to717.600ms (97.46%). All six control archives agree within
their corresponding Home/editor workload, including seven actual editor
frames, apart from creation timestamps.84 LCD/display checks pass0skip. This is
a bounded host-projection result; overall native throughput remains unproved.

The next checked shutdown slice prospectively selects one labelled Feeling_Off
idle0/post-native-wait2 policy. Actual execution consumes only idle0, observes
a fresh native MCU1/pre/store/commit and reaches Sleep2. Reply2 remains unused;
the next actual blocker is the distinct queued MCU analog FF output. V34 adds
the separate controller and passive final-shutdown receipts. Synthetic original-
code receipt tests do not establish native final-off/storage-drain acceptance.

The host bridge now verifies resource99 through its real catalog/caller/parser
instead of stale Wood MediaParameters. Its original SMF renders39 notes and
90,205 mono16-bit frames at22,050Hz using labelled approximate host voices.
Sixteen new bridge checks include the actual native commit and normal shared
UI with SDLdummy playback, followed by complete-state load/rebind with no old
sound replay. The host renderer runs outside CPU callbacks and grants no guest
reply, IRQ, wait return or power completion.

The fourth TEST SIM GET RESPONSE executes native INS/START, positive-time
16+6-byte DMA/refill, SW9000 and native IRQ/result cleanup. Its next fifth
setup remains diagnostic under a different actual SIM-task stack frame.
DISPROVED: prior SP+74 was a universal saved-return location; the fifth call
stores status9F16 there. Proper task-stack/request provenance is required,
not another unexplained stack-pointer exception. SIM-present Home remains open.

The curated V34/controller/lifecycle/SIM4/host-audio source tree passes120
focused checks with zero skips in167.17s. Separate legacy/native Home,
Hash/IMEI, shared-window/CLI and launch checks on8b0f600 pass94 with one
missing-original-image fixture skip; that original logo-cap case then passes
with its external image configured. The existing Home/IMEI acceptance is
preserved; none of these results closes final shutdown or SIM-present Home.

## OT-208 scan pipeline, cold SIM and shutdown FF — 2026-11-04

The explicit finite job2 policy now preserves its own first-nine, deferred,
software-end and per-request receipts through the first native548-credit
pipeline. Actual execution reaches548 captured new commands,547 software
results/1641 deliberate zero words, including a real band transition. All548
new commands and the original164 remain pending as DSP work. The next empty
deferred548 read is diagnostic in this checked slice; no later native credit
or new job is inferred. Genuine whole-state round trips include partial input,
later native batches and the first548 boundary. A selection fingerprint delta
was only unordered set iteration, not lost state; only set/frozenset ordering
is canonicalized, preserving all values, ordered history and aliases.

The native TEST SIM now uses registered task-stack and captured request-frame
provenance across later SELECT, GET RESPONSE, STATUS and READ BINARY commands.
DISPROVED: every receive call comes from the automatic GET RESPONSE caller.
The primary native APDU caller also receives, including actual STATUS.

The standard16-byte BCCH test file is tagged on new OT208 cards only; legacy
three-byte saved cards and the shared backend remain unchanged. A fresh reset
exposed a real routing regression: a future transfer owner intercepted ordinary
cold W32 STOP0. Only actual START8000 now enters that owner; the existing strict
idle controls validate STOP/ACK. Genuine reset replay executes those controls,
ATR and native BCCH READ16 through IRQ/cleanup, then46 complete APDUs. Its next
DSP read is5800037A@080ED036, native argument/RAM byte2. A preliminary77A/OR1
description is disproved by the archived address/instructions: this path clears
bit0. Separate opaque-clear evidence is being prepared; it is not this slice's
runtime support.

V36 accepts the real queued Feeling_Off FF output with low5 known and upper11
still unknown. Earlier zero/input histories are immutable and joined through
the actual successor receipt. The native Sleep2 returns, consumes its separately
guarded start2 and reaches a distinct stop caller; strict continuation retains
the native wait-limit assertion. Program validation no longer requires a retired
temporary parameter buffer to survive after native MED returns, while fresh
admission still checks that real buffer. Final storage/RTC shutdown is open.

The curated combined source passes126 focused cases with one missing optional
fresh-reset fixture skip; that genuine BCCH case passes separately after
configuration. The later pipeline's63 cases also pass with zero skips on the
final immutable source tree. Compile and whitespace checks pass; firmware,
reference C, compiled helpers and captures stay external to commits.

## OT-208 native credit, shutdown stop and CPU confinement — 2026-11-04

CONFIRMED: the empty548 triplet uses the actual disabled timing state and
retained request/withdrawal token, without creating another timing request.
The native code publishes result548, then its own add/store/return changes
the issue limit548→1096. Separate receipts retain every pre/store/commit and
return observation; a later limit alone cannot reconstruct the history. New
virtual words total1644. All712 original/new DSP requests remain pending work.

CONFIRMED: Feeling_Off's independent stop consumes seven bounded notifications
and42 guarded H16 status reads, after an actual native stop request. Native AM
advances26/26, the object's state becomes2 and the CPU clears off13 with only
low2 known. The following analog nonzero test uses known low1F, retaining
unknown upper11; every compatible value takes the same eight-instruction path.
No new power-completion input is needed. The next native low2 clear remains
diagnostic in this slice; final storage/RTC/off acceptance is still open.

CONFIRMED: the TEST SIM boot's real mode2 clear executes the original SHERIF
read/shift/echo and caller clobber. Its halfword authority is representative0/
known1/unknownFFFE, not a known full zero. The old OR1 owner remains unissued.
Subsequent unchanged execution reaches a timer IRQ after FM sample770's LDRH
and before extraction. R0 has known NACK bit4000 and unknown DIN lanesBFFF.
No interrupt is delayed and no upper lane is declared known. Proper native
interrupt spill/restore confinement is the next blocker, not new SIM card data.

DISPROVED: a whole analog word must be known to prove nonzero; known nonzero
low controls suffice on this verified discard path. DISPROVED: a retired MED
temporary must remain unchanged after its native owner returns; fresh admission
still checks it, and completed provenance uses the recorded receipt and ROM.
The earlier77A/OR1 and universal SIM return-slot hypotheses remain disproved.

See [current runtime findings](../docs/devices/alcatel-ot208/runtime-discoveries.md),
[CPU confinement](../docs/devices/alcatel-ot208/cpu-control-confinements-v38.md),
[resource99 stop](../docs/devices/alcatel-ot208/shutdown-resource99-stop.md) and
[native receive credit](../docs/devices/alcatel-ot208/receive-job-epochs.md).

## OT-208 interrupt-safe FM continuation — 2026-11-04

CONFIRMED: finalV40 executes the original IRQ/context-save path at sample770,
the already-supported SIM command61 diagnostic, original LDM exception return
and unchanged FM extraction. Its normal complete archive is at CPU100336454/
device111861536. Both source-derived saved R0 copies remain tainted after the
register's native extraction; no IRQ is deferred or unknown GPIO lane learned.
DISPROVED: task-dispatch diagnostics need to consume the entire saved frame.
Only fresh known header and return-PC fields are required; full bounds and
essential-field rejection remain intact. The combined85 checks pass0skip.

An unchanged continuation reaches896 completed FM masks and64 test-card
transactions, then diagnoses the first receive consumer's changed slot/caller
at081835CE. This is the next evidence task, not SIM-present Home acceptance.
See [native IRQ evidence](../docs/devices/alcatel-ot208/fm-irq-spill-evidence.md).

## OT-208 registered receive and second scan window — 2026-11-04

CONFIRMED: the first NVRAM-interrupted receive executes nine already-selected
virtual words and publishes three native results. Its saved source is a closed
registered-task tag, separate from BPI initial-setup evidence. The following
clean deferred boundary has66 test-card transactions. DISPROVED: callback high
registers must be the old MMI constants, or R8/R9 must derive from saved R8/R9;
the actual copied IRQ code stages saved R5/R6 instead. Required task/frame/
FIFO/timing evidence stays explicit and missing tags reject.

The checked second-job window retains1096 captured pending commands and1095
native software results/3285 virtual words, including real startup-audio and
omitted-marker transitions. The next empty1096 input remains diagnostic in
this slice; no further limit or DSP completion is inferred. Immutable groups
pass101/0skip and152/1older-fixture-skip; skips are not passes. Existing native
Home/IMEI and headless shared previews remain checked.

## OT-208 deferred receive and final cleanup — 2026-11-04

CONFIRMED: the separate registered NVRAM deferred caller executes its three
selected virtual words. Unchanged continuation reaches72 TEST SIM transactions
and73 completed payload transfers before the boot-only IDLE fence rejects its
nonzero start history. DISPROVED: resetting the old quiet owner is justified;
START8000 and the pending card reply remain actual state, with previous native
STOP/ACK history retained.

CONFIRMED: second-job input1096 and the original CPU1096→1644 credit return
execute with3288 virtual words and an append-only native receipt. Output/input
1097 remains a separate guard. CONFIRMED: the separate shutdown branch executes
its final queued zero and AFE cleanup, then reaches a new SIM probe before
storage/RTC/off. DISPROVED: its passive programming cursor must remain frozen
after cleanup; only typed monotonic cursor advancement is admitted, with all
captured sources/hashes and semantic fields retained. See the
[current findings](../docs/devices/alcatel-ot208/runtime-discoveries.md) and
[final cleanup record](../docs/devices/alcatel-ot208/shutdown-final-cleanup.md).

## OT-208 completed-transfer fence — 2026-11-04

CONFIRMED: the actual prospective native DMA status read and IDLE discard
execute with73 completed transfers, retained START8000, unchanged earlier
cleanup and a still-pending SIM reply. The normal state at102033965/device
113559047 preserves both separate receipt owners and the old boot-only fence.
The actual later reply wakes the original IRQ path and reaches its separate
discarded read40000F7E; that fence remains diagnostic. DISPROVED: the IDLE proof
automatically covers the later interrupt context or authorizes resetting the
retired DMA owner. See [completed-transfer evidence](../docs/devices/alcatel-ot208/sim-dma-completed-emi-fence.md).

## OT-208 first IRQ discard and native shutdown storage — 2026-11-04

CONFIRMED: original IRQ LDRH/MOVS3 now completes after the actual73rd card
response, with a normal full archive and all prior DMA/IDLE/status/IRQ records
retained. DISPROVED: the next IRQ is another SIM response; its actual CTIRQ1
wake precedes the pending card deadline and remains separately diagnostic.

CONFIRMED: the later shutdown SIM test masks only retained virtual OFF0 low
controls and returns in five native admissions. Original NV/disk/FS calls and
both RTC power-down stores then execute. Physical PMIC response remains
UNKNOWN; virtual cut and host durability are separate acceptance checks.
DISPROVED: exact replay of a passive saved preinstruction hook is necessarily
a second native call. Same-PC/tick/full-source replay is idempotent while new
calls and changed evidence remain strict. See
[current detailed findings](../docs/devices/alcatel-ot208/runtime-discoveries.md).

## OT-208 persisted cold Home and separate IRQ sources — 2026-11-04

CONFIRMED: the exact persisted cold checkpoint renders native Plaats SIM /
Opties / SOS with1124 pending replacement commands/3357 virtual words and all
164 original commands still pending. DISPROVED: background RF completion is
required before Home. The first cold key and exact later post-shutdown volume
remain separate acceptance paths; the latter now passes normal tracing,
registered-IDLE deferred input and original164's final triplet without
spending replacement words.

CONFIRMED: the pending-card CTIRQ1 IRQ discard executes without publishing a
card reply. A later native77th response reaches a different IRQ source phase.
DISPROVED: current response metadata can replace a missing continuously
observed publication receipt. See [current findings](../docs/devices/alcatel-ot208/runtime-discoveries.md)
and [checked scopes/skips/reruns](../docs/devices/alcatel-ot208/cold-home-validation.md).

## OT-208 prospective SIM-response IRQ — 2026-11-04

CONFIRMED: actual controller begin/publication/IRQ synchronization from a
genuine earlier pending state supplies a passive receipt for native response77.
The original discarded read executes with unchanged memory, older IRQ owners,
DMA/card histories and input budgets. The already-published old archive cannot
gain that missing receipt by loading. DISPROVED: a fabricated pre-deadline
observation clock is needed; future and actual-due source validation are
separate. The234-case gate, independent69-case integration and three native
IMEI checks pass without skips, with overlaps recorded. This is not
SIM-present Home acceptance. See [the detailed evidence](../docs/devices/alcatel-ot208/sim-t0-publication-receipts.md).

## OT-208 cold-key allocation and reboot source joins — 2026-11-04

CONFIRMED: the original allocator registers cold startup player12700; the
first native stop writes12701 and executes seven notifications/42 test words
through native control3. DISPROVED: earlier heap12748 is a fixed device address.
The next RF/audio callback retains flags2/1002 and an undrained native shutdown
queue, so final state2 and visible cold-key Star remain separate work.

CONFIRMED: the exact post-shutdown volume's first9/deferred3 source joins use
their own captured timing/FIFO receipts, preserving native conversion and all
prior histories. A same-frame timestamp earlier than the first input rejects.
The later first548 boundary has different absolute credit coordinates and
remains strict. No DSP command is completed or extra input credit inferred.
See [current findings](../docs/devices/alcatel-ot208/runtime-discoveries.md).

## OT-208 post-shutdown Home and native settings — 2026-11-04

CONFIRMED: the actual completed547 receive receipt qualifies first548 and the
original CPU548→1096 credit. Normal complete-state continuation reaches the
stock17/17 post-shutdown cold-Home checkpoint, with original pixels and both
DSP jobs still pending. An independent single frozen-source run from clocks0
reaches the same native Home. DISPROVED: the second half of a Thumb
BL is an executable caller hook; its failed capture was replaced by a fresh
actual-entry replay, with no imported receipt.

CONFIRMED: native OK/Down callbacks open Menu-opties, Settings and Display,
then Languages selects English and exports changed native storage. DISPROVED:
an old Home label and screen fields establish the rendered frame. Visible
English and changed storage are followed by a separate continuous cold boot:
the original firmware consumes the exact changed container and renders
**Insert SIM / Options / SOS**, all17 guards, CPU85254646/device146575302.
No warm state, host text, patch or history reconstruction is used; this closes
native language persistence for the tested route. See
[current findings](../docs/devices/alcatel-ot208/runtime-discoveries.md).

## OT-208 native TEST SIM Idle and complete large states — 2026-11-04

CONFIRMED: the original139-transaction TEST SIM continuation reaches native
Idle/Searching screen2AF9, Radio/Dir. softkeys and installed digit-DOWN handlers,
with only boot edges and no postboot key. It continues to CPU221223769 with
123 LCD transfers,8208 existing virtual words and no error or new input scope.
Network registration remains unsupported. DISPROVED: the100000-object archive
failure is a native firmware blocker. Trusted bounded host capacity preserves
complete100030/109060-object states and native twin continuations.
See [native SIM Idle](../docs/devices/alcatel-ot208/sim-native-standby.md),
[state capacity](../docs/devices/alcatel-ot208/save-state-graph-capacity.md) and
[scoped trace measurements](../docs/devices/alcatel-ot208/performance.md).

CONFIRMED: the first SIM-present Star uses native allocated player127D8, whose
stop byte lay outside an older fixed host-hook range. Binding the hook from
its actual captured pre-store source preserves store/commit ticks334979512/513
and native seven-notification cleanup through state2. No new input scope is
selected. The next completed-DMA fence lacks a prospective status receipt and
remains diagnostic; SIM-present visible Star is still open. The earlier
contact20-labelled-Star probe is rejected: contact20 is End, contact7 is Star.
See [write-observer evidence](../docs/devices/alcatel-ot208/first-wt-write-observer.md).

CORRECTION: native right-softkey pixels read Dir.; Menu was an earlier visual
transcription error. The original/native/shared-window RGB hashes are identical.
The screen ID and literal handler0809EE21 retain their evidence; no new handler
semantic is inferred. Normal CLI/shared UI load, presentation and full-state
save also pass with dummy SDL and zero host/OS input.

CONFIRMED: the first native FIR store seals actual cold handle12700/MED12820,
its first-stop source, ILM/caller and code, then native FIR/MED/operation/838
outputs reach E6 with zero keytone test inputs. DISPROVED: legacyMED127D8 is
a fixed device address. The pending first-tone RF callback consumes only the
existing3+9 words and preserves all pending commands. Independent V48 native
IMEI/English restore/deferred-callback integration passes5 cases,0skip;
physical DSP completion and cold-key visible Star remain separate.
See [detailed evidence](../docs/devices/alcatel-ot208/cold-first-tone-programming.md).

CONFIRMED: a separate prospective accepted-status receipt qualifies the native
IDLE discard after all139 SIM transfers were really cleaned up. Reset-owner
uncertainty and previous histories remain intact; the next IRQ wake stays strict.
DISPROVED: a new response/publication must be invented to cover this card-idle
branch. Cold first-keytone also reaches actual idle0→fresh MCU1/poll1→Sleep2
without reply2 or a fake sleep return. Migration and full native/state checks
pass for these separate sources. See [retired status](../docs/devices/alcatel-ot208/sim-dma-retired-emi-fence.md)
and [first keytone](../docs/devices/alcatel-ot208/cold-first-keytone-start.md).

CONFIRMED: subsequent first-cold-tone receive callbacks allow the actual Sleep2
return, its existing reply2 and native Star handler. Visible cold Star remains
open at receive1140. A separate retired SIM139 IRQ proof also executes the
original F7E discard after the real CTIRQ2 wake, without supplying a response
or IRQ. Complete archives and both V48/V49 migration checks pass. See
[receive/tone continuation](../docs/devices/alcatel-ot208/receive-active-first-tone.md)
and [retired IRQ continuation](../docs/devices/alcatel-ot208/sim-dma-retired-irq-fence.md).

EMULATOR POLICY: OT-208 HLE is globally default-allow for callers. Only an
explicit evidenced blacklist can deny a caller; the blacklist is empty.
Historical fixed SE/NVRAM caller lists no longer authorize services, and
native argument decoding does not depend on those addresses. Unknown cipher
operations and essential hardware behavior remain diagnostic. See
[HLE access evidence](../docs/devices/alcatel-ot208/hle-access.md).

CONFIRMED: the original editor now renders the first `*` after persisted cold
Home, through both native callbacks and a released internal contact. Its next
archive hits the200000-node host bound; this is not a successful Star state.
The virtual SIM's next native status/IDLE loop also executes after proving its
incoming scratch registers are overwritten before use. No new hardware reply
or HLE caller restriction is added. Final common-source integration40 passes
without skips. See [cold frame](../docs/devices/alcatel-ot208/persisted-cold-star-frame.md)
and [native status liveness](../docs/devices/alcatel-ot208/sim-dma-native-status-scratch-registers.md).

CONFIRMED: a normal native replay now saves the cold Star's entire354133-node
graph and restores/continues identically under a trusted500000-node bound.
Ordinary and byte/member bounds remain unchanged. The next actual SIM timer
wake also passes using its real CTIRQ1 source, with old CTIRQ2 receipts intact;
the pending native Star reaches its next MED/audio layout check. MEASURED:
private read-only request lookup lowers median process CPU31.964% in its
bounded native window with identical whole states/events and default-allow HLE.
See [complete state](../docs/devices/alcatel-ot208/persisted-cold-star-archive.md),
[timer proof](../docs/devices/alcatel-ot208/sim-dma-observed-ctirq-causes.md) and
[performance](../docs/devices/alcatel-ot208/borrowed-request-performance.md).

CONFIRMED: the local TEST SIM now renders its native `*` editor, including64
actual glyph pixels and Save/Clear, with a complete109250-node normal state.
Native uncleared-packet padding is retained in full; declared bytes stay strict.
TDMA enable bits and controller masks use their correct separate indices after
the actual DTIRQ-disable store. All139 SIM histories and spent audio/RF budgets
remain intact; HLE stays default-allow. The earlier blank partial editor with a
Star text buffer is explicitly not glyph acceptance. See
[SIM key evidence](../docs/devices/alcatel-ot208/native-sim-star-transition.md).

CONFIRMED: the accepted SIM glyph already has ring2/2, preserved over100000
native admissions without new contacts. The1/2 release description belonged to
the older partial editor. Native no-SIM RSK reaches SOS confirmation36EE with
the firmware's112 buffer; its queued tone performs ordinary CON1 OR3C after
the original startup receipt retires. The SIM lane's second WT stop uses actual
registered player127D8, not12748; its seven notifications/42 ordered inputs
complete and its clean pre-VBI full state restores exactly. The next audio-off
control still assumes the old stop-byte address and remains diagnostic.
Outgoing SOS/cancel and all SIM/speakerphone/headset combinations are UNKNOWN.
See [SOS confirmation](../docs/devices/alcatel-ot208/no-sim-sos-call.md) and
[registered stop](../docs/devices/alcatel-ot208/second-wt-registered-stop.md).

CONFIRMED: native SIM second-stop/control2/analog cleanup retains actual player
127D8 and the initial FF/zero/FF producer history. Its next wake is real GPT0
hardware9; retain that expiry/status/phase proof separately from both older
CTIRQ causes. One actual Clear release is delivered; the next native FIR is
still a separate frontier. Native no-SIM prompt ToneOn overlaps WT7/42, and
the CPU emits VAFEON1 before its unknown limiter-control OR1. Only one control
bit is established by the confined echo; upper15 remain unknown.

DISPROVED: one headset LISR/ACK completes a stable plug. The original50-tick
timer qualifies the held input through a second native LISR and deferred AUX
callback. A fresh one-action replay reaches microphone-bias STRH20 before it
is supported, retaining139 SIM histories and exact normal full-state equality.
No ADC classification, outgoing SOS acceptance or complete hands-free matrix
is established. See the [eight native call cases](../docs/devices/alcatel-ot208/sos-test-matrix.md).
