# OT-715 Games and host-control runtime evidence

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

## Evidence and limits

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

Key-tone HLE remains silent; no claim is made about audible game sound,
gameplay, saved scores or settings persistence. This run neither sends SMS
nor initiates calls or real network traffic. No additional LG regression or
production behavior change was needed for this exploration.
