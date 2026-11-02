# Approved first WT stop-service test policy

The separately approved policy now has controlled runtime evidence through
the native software state2 store. Exactly seven notifications were used; the
real frame queue and end handler perform cleanup. The next essential analog
read remains diagnostic. See [runtime findings](runtime-discoveries.md#approved-bounded-stop-reaches-real-native-cleanup-and-state2).
The preparation tests and limits below retain their individual historical scope.

## Selection and scope

The user separately approved this bounded policy on 2026-11-03. The active
unlocked profile explicitly selects `wt_stop_policy='virtual-first-stop'`.
Intrinsic `VirtualWTStopService.enabled` remains false and standalone profile
selection still defaults to `strict`. Neither passive observation nor profile
selection reconstructs a missing request or repairs an invalidated one.

This approval covers at most seven guarded notifications and 42 exact H16 test
reads for one continuously observed native stop request. It is separate from
the already-spent initial playback test2. The chosen mailbox/status/control
inputs are deliberately virtual conventions, not recovered DSP behavior,
physical playback or an implemented audio engine. Later unknown behavior stays
diagnostic. Selection itself does not establish native stop completion or a
host-key UI transition.

The preparation evidence below retains its original disabled-policy scope and
zero-input live captures. The isolated tests supplied their labelled test
inputs; the historical captures are not relabelled as selected-policy results.

The candidate is confined to the first playing-stop request for native object
`12748`, through the actual normal MMI key-down/service call chain. It neither
writes ordinary guest memory nor invokes a firmware callback from the host.
The CPU executes the unchanged CIRQ dispatcher, DSP mailbox ISR, registered
HISR, synth task, command producer and queued cleanup path.

## Evidence and corrected hypotheses

The controlling image is the external ALNL1 unlocked image, SHA256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
Firmware/reference C and captures remain external.

**CONFIRMED raw:** playing state3 enters the stop-byte store at `080E90CE`.
The native jump-table bytes `23 03 10 04 06` at `080E90C8` route state3 there;
`080E90D8` belongs to the separate state6 branch. The actual post-store site
is `080E90D0`. The ordinary stop byte changes from0 to1, followed by the native
bounded poll at `0821AE48`. That poll sleeps2 native ticks between attempts;
its wait interval does not establish a DSP notification period.

**CONFIRMED runtime:** the complete external pre-store capture is
`runs/cold-unlocked-normal-standby-20261103/first-native-playing-stop-pre-store-checkpoint`,
diagnostic SHA256
`d73732229e7b4b7ed8b2d07e999f582ed09a6925cfcfa7f2111114f539d39088`.
It has actual state3/stop0, native MED frame `27FE4`, the normal MMI down
return chain, and the spent initial reply's continuously observed request.
The isolated regression executes the original STRB and observes its commit;
the sole ordinary-memory difference is the firmware's byte store itself.

An earlier observer mistook a debugger pause/resume at that same unexecuted
pre-store instruction for another stop. Its subsequent committed capture,
diagnostic SHA256
`0d343cee8331f6b17e4147b18a2050fdae99882912312b406bcb150706e72bce`,
retains that invalidation and is not repaired into an eligible live request.
The observer now accepts a repeated pre-instruction observation only when no
store has been observed and every register, device/kernel clock, predecessor
and native context is identical. Real stores, changed context or later stops
retain their strict behavior. A new source-cold observer run is being used for
fresh eligibility.

**CONFIRMED fresh disabled eligibility:** the completed source-cold observer
run now retains
`runs/cold-unlocked-wt-stop-observer-20261103/first-native-playing-stop-committed-checkpoint`,
diagnostic SHA256
`8420c8935709990cd0094c43138f31379d219f059bb2121a830b23750d479999`.
The final provider was constructed with empty history before the first
postboot contact test. Its installation preserved CPU/RAM/clocks; the install
record identifies source SHA256
`9de826414bbae01abcb79ad4b6853434ce0f90ddd115d192b439cba8864a1374`.
The real stop store occurred at device221858119, with commit221858120 at
CPU195350121/PC080E90D0. The captured owner has exactly one request, no
invalidation and zero issued notifications, and remains disabled. Complete
ordinary RAM, authored-word/configuration maps and bounded private host
metadata are retained externally. This new token does not repair or replace
the earlier invalidated request history.

**CONFIRMED primary and raw:** logical DSP2-to-CPU source31 resolves through
the native inverse table to physical31 and installed handler `080E9BAD`, label
`L1D_DSP22CPU`. Native ISR `080E9BAC` reads halfword `80320010` and scans DSP
mailboxes. An ordinary notification19 reaches `080F1090`, matches slot19 at
`FC90`, and activates the registered native HISR callback `080DCBB1`.
Its task-level handler is `080DCD15`.

Matching family `l1audio/dspsyn.c` calls these `DSPSYN_Tick` and
`DSPSYN_Tick_Task`; `l1audio_def.h` defines `DP_D2C_WT=19`. Original C
`sub_DC964/sub_DCAC8`, `sub_E90F0/sub_21AC28` and `sub_13D868/sub_13D8DC`
corroborates the software lifecycle. Runtime/raw instructions govern where C
folds data, loses a value or differs from this image.

**UNKNOWN:** the physical mailbox selection, status bits, periodic timing and
DSP execution. AFE sample-service interrupts target the DSP; they do not
establish a CPU notification19. Command-budget value18 is not a hardware
deadline. Key timing is not an evidence-backed cause for source31.

## Exact approved convention

Each of seven explicitly virtual source31 pulses admits the following ordered
halfword accesses only:

| Native access | PC | Selected test input/output |
| --- | --- | --- |
| Read `80320010` | `080E9BB6` | Virtual status0, discarded by this raw ISR |
| Read `58000004` | `080E9BBC` | Virtual quiet-lane0 |
| Read `58000008` | `080E9BDE` | Virtual ordinary notification19 |
| Write `58000008` | `080E9BEE` | Actual MCU consumed-mailbox clear0, captured |
| Read `5800000A` | `080E9BF0` | Virtual quiet-lane0 |
| Read `5800000C` | `080E9BFC` | Virtual quiet-lane0 |
| Read `5800041C` | `080DCBB6` | Virtual control2 for events1–6; virtual idle-test0 for event7 |

The approved limit is seven IRQ pulses and42 halfword test reads. The quiet
lanes, ignored status0 and chosen mailbox08 are explicit conventions, not
recovered reset data or an observed physical waveform.

The first event becomes eligible one nominal device tick after the real stop
store commits. Every later event becomes eligible one nominal tick after
verified native progress, with both the real tick handler and HISR return
observed; event2 additionally requires the native task to have produced its
stop command. This is a labelled virtual scheduling convention. It is not a
periodic DSP clock or a value inferred from the sleep loop.

The selected input does not overwrite the authoritative MCU control word.
It remains1 until the CPU itself authors3. The event7 test0 does not replace
that authored3 or claim physical DSP idle.

## Native progress gates

The isolated unchanged-code experiment establishes this finite sequence:

| Event | Required/native result |
| --- | --- |
| 1, control2 | The real task processes stop1, clears it at `0813D390`, sets software state5, fills four native buffer slots, and retains ending-state1/end-commandFFFE |
| 2–5, control2 | One native buffer consumed per notification; head advances0→4 while tail remains4 |
| 6, control2 | The empty-buffer branch authors halfword3 at `080DCCA8` and clears its native end-command |
| 7, idle-test0 | The real task receives ending data1, queues callback `080D97F5`/argument0 and waits for ordinary audio-frame queue consumption |

**DISPROVED:** one notification/idle0 would complete the stop directly.
The current ending state initially is0; native software must first create the
actual ending token and process its command buffers.

Guards bind the exact external image/live code, actual MED task and parent
MMI call chain, state3/stop0→1 store, native callbacks, one active object,
registered source31/notification19, untouched initial buffer indices and
pending AFE/VBI/analog output predecessors. The spent initial reply remains
historical evidence. Any later control rewrite invalidates it except the
candidate's exact, actually captured native control3 request.

Each returned input rechecks live code, native registration, base operand and
all predecessor identities. Every next event requires its own verified
software state, exact ring indices and observed native stop clear. There is
no held-state reconstruction, generic mailbox service, eighth event, second
playing-stop request, restart or arbitrary DSP read. Disabling an owner after
publication does not expose stale fallback readback.

## Queued cleanup remains native work

The real queued callback clears ordinary AM software state, authors its
existing SHERIF output parameters, and requests VBI notification839 at
`080D9844`. The candidate captures only that exact pending MCU output with
the correct dequeued queue2/2, native callback/caller frame and register
operands. Raw `080D977A` advances the consumer before invoking the callback.
Raw `080D9048` loads literal `45B74` from `080D9050`; its byte store at+4
authors the audio-clock-off request `45B78=1`. It does not change AM countdown
`45BB0`. The corrected exact guard requires AM words `(0,0,2,2)` and that
separate request byte1, with the setter/literal included in live code checks.

**DISPROVED constructed hypothesis:** the earlier positive fixture expected
`(0,1,2,2)` because it misidentified the helper's literal as the AM base.
The approved real run completed all seven notifications and its real TDMA
frame before exposing this mistaken passive guard at the native839 write.
The complete external checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/approved-wt-stop-to-native-vbi839-checkpoint`,
diagnostic SHA256
`2dc41364816eb66f9422923692fe9980796157da31cc0a8cea38979f36689286`.
It preserves all seven input records, the native stop request/clear/control3,
queue2/2 and the actual literal/register/frame provenance. Runtime wins over
the mistaken constructed fixture; no event history is reset to fix the guard.

The subsequent `5800037E` clear has a separate opaque owner: the CPU clears
low2 bits while all upper14 bits remain unknown. It supplies no new DSP test
value. Its pinned register/flag clobber path and partial-word provenance are
documented separately in the [audio-off evidence](opaque-audio-off-control.md).

No extra TDMA pulse, queue consumer update, function call or software state2
is emitted by the WT candidate. The existing timed-device/native-frame path
must perform queue work. A later observation of the real state2 store is
diagnostic evidence of native software progress, not physical DSP completion.
Unknown later essential behavior remains diagnostic.

## Validation and acceptance limit

The preparation's focused component/native suite passed58 checks with zero skips
using the external image and actual pre-store capture. It covers disabled
observation, exact pause replay, missing/changed request provenance, later
stop rewrites, ordered widths/PCs/base operands, changed code/parents after
publication, strict future reads and finite progress.

The native seven-event test executes the original stop store on the captured
ordinary RAM, then delivers the proposed inputs through the real controller,
CIRQ dispatcher, ISR, HISR and task. It observes seven real handler passes,
the native command producer, stop3, ring head0→4 and queued shutdown2/1.
No guest RAM is patched and no firmware callback is invoked by the host.

This is an **isolated synthetic device/exception fixture**: its chosen IRQ
stack and frozen TDMA counter do not reconstruct a complete banked CPU/device
checkpoint. It ends at the native frame-queue wait. It does not establish
full timed cleanup, native state2, a physical host-key event or a visible UI
transition. The separately approved selected-policy run must still establish
timed cleanup, native stop completion and the visible UI transition through
runtime evidence; these isolated checks establish none of those results.

At preparation, the exact839 guard had positive and negative constructed
component coverage and had not been accepted by a live firmware run. Separate
external isolated research reached the native pre839 write but stopped there
without accepting it or supplying the later37E operation. That research does
not extend the native regression or establish state2.

After correcting the actual839 context, the focused component/native suite
passes60 checks with zero skips in2.76 seconds. It includes the original58
coverage, the actual separate request-byte guard, and execution of the
original839 halfword store using the complete real seven-event checkpoint
and its actual bounded host history. That regression advances only one native
instruction, retains all seven input records and authored control3, changes no
ordinary RAM/SRAM, and generates no further interrupt or input. It establishes
passive acceptance of the authored output in the isolated regression, not
state2 or a new live UI transition.

Tests use `OT208_UNLOCKED_FIRMWARE` and
`OT208_WT_STOP_PRESTORE_CHECKPOINT`; missing external evidence skips. No
skipped check is counted as passing.
The actual839 regression additionally uses `OT208_WT_STOP_VBI_CHECKPOINT`.

`tests/test_ot208_wt_stop_observed.py` separately restores the actual exported
host observation fields from the fresh committed capture. It verifies that
disabled observation supplies nothing and that explicit isolated selection
admits the first event only at the real request's captured deadline. Ordinary
RAM, SRAM and authored word1 remain unchanged. The earlier invalidated capture
still rejects input without repair. These checks use
`OT208_WT_STOP_OBSERVED_CHECKPOINT` and
`OT208_WT_STOP_INVALIDATED_CHECKPOINT`; they do not activate the live process.

Before the actual839 correction, the broader candidate/predecessor union passed491 checks with zero skips.
After the final guard hardening, the affected141 checks passed with zero
skips; the final58 focused checks also include the three constructed839
cases added without changing that reviewed source. These are scoped unions,
not a new full-repository regression claim.
The final configured affected union, including the three added839 cases,
three actual-host-token checks, Board/profile integration and device
definitions, passes147 checks without skips in16.48 seconds. The reviewed
component source at that preparation milestone was SHA256
`9de826414bbae01abcb79ad4b6853434ce0f90ddd115d192b439cba8864a1374`.
