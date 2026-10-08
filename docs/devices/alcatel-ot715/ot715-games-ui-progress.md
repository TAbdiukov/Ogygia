# OT-715 Games and host-control runtime evidence

This page retains revision-scoped menu/game/input observations from September
27 through October 5. Earlier silent key tones and game-audio blockers were
superseded by [native VOX playback](ot715-vox-playback.md) and the
[held-C cue](ot715-c-key-sound.md). Complete game-event coverage and saved scores
remain unproven; use [current status](../../../OT715_STATUS.md) for current policy.

The 2026-09-27 retained run starts from the real reset vector with the supplied
`00028ebf...5462` firmware, default OT compatibility HLE and an inserted local
test SIM. Original ARM/Thumb code handles all menu rendering and keypad events.
No guest registers, RAM or firmware instructions were patched. There was one
reset; the same process continued through each observation below.

## Native menu navigation

After reaching the original Phonebook and SMS carousel, physical matrix
`(2,4)` returned the SMS submenu to the SMS carousel. Passive native observers
recorded logical key 16 at `03C0A940`, then translated UI key 14 at `03DF0E86`
for press and release. This proves the Back navigation label; text deletion
semantics remain untested.

Further physical Down presses selected Notes, Personal Settings, Tools and
Games. At tick 24761 the original Games carousel has the Chinese label
`游戏` and a dice/card icon. An explicit RAM/device checkpoint was saved before
Select. Tick 25575 shows an original animated Games splash, which continues
to change through tick 26575. A splash alone does not prove a running game or
earn `MILESTONE_GAME_START`.

At tick 27389 the original launcher displays **Killer Expo** with Chinese
options Download, New game and Difficulty. This is a game launcher/menu,
not demonstrated gameplay. The current selection remains Download; it was
not activated.

## Attaching the host window

At tick 25575 the new `OT715Window` was attached to the existing display and
keypad. Only the host input module was reloaded to expose the verified Back
alias. This live host proof used the implementation frozen at `9aeed4c`; it
does not establish live validation of a later shared-window replacement.
The following values were identical before and after attachment:

- live R0-R15 and CPSR;
- register/SPSR views for all seven modes from independent saved CPU contexts;
- low RAM, initialized RAM and complete NOR hashes;
- keypad snapshot and emulated tick/quantum counters.

Saved context bank selection changed only the isolated host copy, never the
live guest. Raw opaque Unicorn context bytes were not used as an equality
contract because allocator metadata/padding can differ. SDL used its dummy
video driver; the complete host surface was captured, including the original
LCD pixels and clickable controls. This validates the event path without
opening an unattended desktop window.

An actual SDL `MOUSEBUTTONDOWN` on the window's Select button closed the
physical contact for 64 native ticks. `MOUSEBUTTONUP` released it, followed by
750 native ticks. The original UI observer consumed logical 18 / translated
13 at tick 26585; the original launcher appeared by tick 27389. The host
surface captures show the button pressed and released. No event was injected
directly into the firmware's UI queue.

The next planned input was keyboard Left to choose New game. Original
`03EE8A9E` maps logical 19 to action 3 when the selected game descriptor has
flags `0x1E` and orientation byte `030DA10C` is zero, as in the saved RAM.
This is the firmware's landscape translation; the host does not rotate keys.
That keyboard event **did not execute**: the ignored diagnostic command-file
loop encountered Windows `PermissionError / WinError 32` while unlinking
`live-command.py`. Its cleanup saved the final native state and NVRAM, then
exited. There was no firmware trap, and no state was fabricated to resume it.

The ignored diagnostic helper now retries transient read/unlink sharing
violations; that repair was syntax checked, not used for another reset in
this increment. Future commands should also be published atomically. This
issue is outside the production host UI/session path.
The next native validation is to select New game and exercise gameplay, then
verify keyboard and Back through the host window. Native Back was already
proven separately through the matrix path above; keyboard/Back SDL unit tests
are separate from this live guest evidence.

## Shared-window presentation follow-up

The later W5200-based shared shell was checked separately using the original
saved SMS submenu at 2x, SMS carousel at 4x and Games launcher at 4x, each with
Emulation open and closed. All six host captures preserve exact nearest-neighbor
LCD pixels and fit the OK/C/Phone controls, status/help text and gray-heart
footer. These are host-only render checks, not another native boot or proof
of gameplay. Captures and source hashes are recorded in
`artifacts/devices/alcatel-ot715/ot715-shared-window-qa/summary.json`.

The focused OT window/F9 selection passed **47 tests, no skips** with the
external image configured. Coverage retains physical contacts, independent
mouse/keyboard ownership, F9 and Reset latches across restart, focus and close,
strict-mode SIM disablement, controller geometry changes, exact LCD pixels,
and cleanup after SDL initialization/resize/zoom failures. No LG tests were
repeated for this subtask.

## Native gameplay confirmation, 2026-10-04

A new run of the current implementation began at the real reset vector with
the same external image and an inserted local test SIM. After the completed
startup sound, physical OK opened the carousel; five Down presses selected
Games. OK opened the animated splash, a wait allowed its native animation,
and another OK opened Killer Expo. In this landscape launcher, physical Left
selected **New game**, then OK entered the introduction. A further OK started
the game; the introduction alone is not gameplay evidence.

The original framework entered state `0x40` at tick 63155 and executed its
initializer `03EEC6D8`. By tick 63962, the original game update `03EE607E`
and renderer `03EE52AA` had each executed five times; by tick 64962 each had
executed ten times, with changing native LCD output. These observations earn
`MILESTONE_GAME_START` as runtime evidence. No production milestone hook was
added: it would need further task/descriptor validation to become an automated
assertion. The same fresh-reset process reached tick 66590 with 19 update/render
pairs, physical key callbacks, no firmware trap and unchanged protected NOR.
Captures are retained under
`artifacts/devices/alcatel-ot715/milestones-fresh-20261004/`.

### Causal input proof

Physical Up and Left reached the original game input `03EE519A` with actions
4 and 3. Movement between snapshots is insufficient to attribute a coordinate
change to those keys: the game also updates autonomously. Original code gates
joystick fallback on bit 1 of the resource byte addressed by `030DA230`.
The active resource `03AF1F23` contains `0x01`, so that fallback is disabled.
The five configured actions at `030DA119` are `0F 0D 0B 11 0E`: phone digits
6/4/2/8/5 select up/down/left/right/fire in this particular game configuration.
The host does not impose these directions or rewrite the game's controls.

To prove causality, two independent phones loaded the complete
`killer-native-ticks.ppst` saved by that fresh reset run. Their CPU banks,
RAM, NOR, IRQ/timers, keypad, tick and quantum state matched before execution.
Both ran exactly 814 deterministic quanta: 64 held-key quanta followed by 750
released-key quanta, or the same budgets with no key. Each executed five further
original update/render pairs. The no-key phone retained coordinates `(16,96)`.
The physical digit 6 reached `03EE519A` at tick 64968 with R0=15; passive
entry/return probes showed `(16,96)` changing to `(16,94)` within that same
tick at `03EE52A6` and its caller return `03EEC6FA`. Both ended without traps,
with unchanged protected NOR. This is a checkpoint-origin input comparison;
the reset-to-game milestone above comes from the uninterrupted fresh run.
No guest registers, RAM or code were fabricated for either comparison.

Paired summaries and final LCD images are in
`artifacts/devices/alcatel-ot715/milestone-game-input-20261004/`. Seven narrow
external-firmware tests execute the original translation and game handler for
the numeric directions, the disabled joystick fallback and a caller-owned key
reassignment. They supply ordinary function fixture data, not a saved phone
image or embedded firmware. This proves bounded input behavior, not complete
game completion, scoring persistence or game audio.

### Game save-state restoration

The first no-key comparison exposed a host restoration bug before key input.
The saved display had distinct 100x150 LCD and 160x104 game RAM descriptors;
the fresh constructor initially aliases its main and RAM descriptors. The
generic state graph reused that one object for both distinct saved nodes,
shrinking the RAM bound to 3750 bytes. Original ARM STM at `0002DC4C` wrote
`03029F28` inside the legitimate 4160-byte game allocation, causing a false
surface-bound trap. The graph now reuses each constructor object for only
one distinct saved node, while retaining aliases referring to the same saved
node. Additional data records use the model adapter's existing allowlist;
no device resources or guest state are synthesized to bypass the check.

Four generic identity/alias/cycle cases, an OT LCD/game descriptor restore
test executing the original STM and the seven input cases passed together:
**12 passed, no skips** with the external OT image. The subsequent paired
native comparison passed the former boundary. Unrelated full regression
results are recorded separately.

## Fresh automated route, 2026-10-05

The [physical milestone runner](ot715-milestone-validation.md) reached the
visible native Games splash, Killer Expo, New game and introduction from one
uninterrupted reset using the default work policy. Original state 40 initializer
`03EEC6D8` ran at phase 11016; five update/render pairs and changing LCD pixels
were present by 11772. This revalidates `MILESTONE_GAME_START` without relying
on the earlier capture times. Equal-origin key/no-input comparisons passed
digits 6/4/2/8, including original action 15 and causal digit 6 movement. The
final helper/source recheck is preserved in
`milestones-source-final-game-20261005`; every paired no-input branch ran the
same 22–24 quanta from identical CPU, RAM, NOR, IRQ and timer state.

Digit 5 reached original action 14 and projectile producer `03EE5110`, then
stopped at the separate 170C factory audio-routing boundary before the game
input caller returned. The complete game-control report therefore remains
unsuccessful; the five-control lifecycle and audible game effects were not
completed. The missing byte has no recovered default and remains
an explicit trap. Exact original caller/bit extraction and capture paths are
recorded in the linked milestone document.

Separate final-source up/left/down/right comparisons loaded only that fresh
run's healthy `native-gameplay.ppst`. All eight independent phones began with
matching guest state; each key/no-key pair ran 22 quanta. Original translation,
game handler and caller return consumed actions 4/3/5/2 while coordinates
remained (16,96) in both branches. This revalidates disabled joystick movement
through execution, not just its configuration byte. Its separate successful
capture is `milestones-source-final-joystick-20261005`, and does not erase the
projectile-audio failure in the complete game-control report.

## Default IRQ-filter revalidation, October 5

A new uninterrupted fresh reset with the default guarded IRQ read filter
reached state40 and original initializer `03EEC6D8` at phase11016. Five native
update/render pairs and changing LCD output completed by11772. Physical
6/4/2/8 reached actions15/13/11/17 and moved by `(0,-2)`, `(0,+2)`, `(-2,0)`,
`(+2,0)` against equal-work no-key branches retaining `(16,96)`.

Digit5 reached action14 at `03EE519A` and native projectile `03EE5110`, then
stopped at unknown factory sound170C. The complete runner correctly failed;
this is not a claim of complete game/audio support. A separate joystick-only
continuation from that fresh healthy VERSION2 archive compared eight phones
with identical initial CPU/RAM/NOR/IRQ/timer/time state. All four physical
arrows reached original actions4/3/5/2 and returned to `03EE52A6`; each
22-quantum key/no-key pair retained `(16,96)`, confirming disabled movement.

These are behavioral validations under concurrent test load, not performance
measurements. Source, external image, configuration, checkpoint and protected
NOR checks remained unchanged. Ignored reports are under
`artifacts/devices/alcatel-ot715/held-c-final-20261005/game/` and `joystick/`.

## Earlier capture evidence and limits

Ignored captures and summaries are in
`artifacts/devices/alcatel-ot715/ot715-host-ui-milestones/`; the process log is
`artifacts/devices/alcatel-ot715/ot715-host-ui-milestones.log`. `host-attachment-proof.json` records
the invariance checks. `games-entry-checkpoint-*` preserves the pre-entry
native state. `games-host-select-host-released.png` shows the complete host
window and launcher; its normalized LCD SHA256 is
`8a260b58cc9ee47f221e6eee635241778be60e557437ba4bfc7573f8bfabf27d`.
`closed-summary.json` records tick 27389, no pending keypad event and nine
complete silent key-tone lifecycles. Protected NOR matches the supplied image
at every saved checkpoint.

Key-tone HLE was silent in this earlier capture; it made no claim about audible game sound,
gameplay, saved scores or settings persistence. This run neither sends SMS
nor initiates calls or real network traffic. No additional LG regression or
production behavior change was needed for this exploration.

## Default diagnostic-policy revalidation, October 5

The fresh-reset game runner now **passes `MILESTONE_GAME_START` and all five
numeric controls** with the current `timer0_board_clock=true` and
`sound_diagnostics=true` defaults. It used physical contacts from reset through
Home, Games, Killer Expo, New game and the introduction. Original initializer
`03EEC6D8` reached state `40` at phase 16808; five native update/render pairs
and changed LCD pixels were present by phase 17920. This is firmware gameplay,
with unsupported sound requests declined separately by the
[diagnostic sound policy](ot715-sound-diagnostics.md).

Independent key/no-input comparisons began with identical CPU, RAM, NOR, IRQ,
timer and keypad state. Each no-input branch ran its paired input branch's exact
21–23 quanta and retained `(16,96)`:

| Physical digit | Original action | Position difference from no input |
| --- | --- | --- |
| 6 | 15 | `(0,-2)` |
| 4 | 13 | `(0,+2)` |
| 2 | 11 | `(-2,0)` |
| 8 | 17 | `(+2,0)` |
| 5 | 14 | `(0,0)`; original projectile producer `03EE5110` executed |

All five original `03EE519A` handlers returned. Digit 5's native fire flag became
9; its formerly blocking sound request was declined before sound ownership,
not replaced by a fabricated `170C` byte. Four further arrow/no-input pairs
consumed actions 4/3/5/2 and returned with unchanged coordinates, preserving the
disabled joystick fallback. Protected NOR, external image and recorded source
guards passed. The ignored reports and branch captures are in
`artifacts/devices/alcatel-ot715/diagnostic-default-milestones-20261005/game/`.

This supersedes the earlier digit 5 failure for the **diagnostic policy only**.
Audible projectile/key effects and their strict DSP lifecycle remain unproved;
the strict post-DATA action 6 ordering boundary described in
[frame-timer evidence](ot715-frame-timer.md) is still unresolved. These heavily
observed milestone runs are not normal release-speed measurements.
