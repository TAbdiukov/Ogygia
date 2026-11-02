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
