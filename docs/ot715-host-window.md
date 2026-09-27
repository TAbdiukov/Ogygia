# OT-715 host window

The OT-715 window provides mouse controls around the original firmware LCD.
The screen image is the existing captured framebuffer/LCD output, enlarged by
an integer factor with nearest-neighbor scaling. No menu, application or phone
status is drawn into that image. The startup placeholder and control panel are
host presentation only and never appear in firmware frame captures.

## Controls

| Host control | Phone/session action |
| --- | --- |
| Click a number, `*` or `#` | Hold the corresponding physical keypad contacts |
| Click Up/Down/Left/Right/Select | Hold the existing OT joystick contact pattern |
| Keyboard arrows and Enter/numpad Enter | Joystick directions and Select |
| Back button, Escape or Backspace | Confirmed Back contact; text deletion semantics remain untested |
| Keyboard/numpad digits | Matching printed digit; OT does not inherit LG's numpad arrangement |
| Typed `*`/`#`, numpad multiply | Star/hash contacts |
| Insert SIM / Eject SIM, or F9 | Request card insertion/ejection and a firmware restart |
| Reset | Request a firmware restart retaining the current card and saved phone data |
| Minus / Plus / Auto | Change LCD zoom or fit it to the current window |

Click and hold a phone key long enough for the firmware to scan it, then release.
There is no high-level key injection or artificial minimum press time. Moving
the mouse off a held button releases that mouse press. Unrelated keyboard-held
keys stay down. Losing window focus, closing it or replacing the phone releases
only keys owned by this window.

The SIM control is disabled when the strict profile has no local card adapter.
The window requests a restart; the session performs it and retains NOR data.
It does not manufacture a live hotplug interrupt. See
[local SIM controls](ot715-local-sim-controls.md). Reset is a host command, not
an unverified phone Power contact.

The Back contact is evidenced by original firmware returning from the SMS
submenu to its carousel. It is distinct from LG's Back/softkey mapping; see
[OT special-key evidence](ot715-special-keys.md).

The window is resizable down to 380×440. A 640×480 window fits the original
100×150 LCD at 2×, with all controls visible; the minimum size fits it at 1×.
Manual zoom is capped by the available canvas and desktop, so controls and
pixels remain visible. Auto chooses the largest fitting integer scale. A
firmware surface changing from the provisional 160×104 view to the actual
100×150 LCD changes the display area without resizing the host window.

## Ownership and integration

`src/ot715/window.py` owns pygame presentation and input ownership. The existing
`ot715.display.OT715Window` import is re-exported for compatibility. Neither
module imports LG input mappings or LG firmware services. The visual palette
and familiar button style follow the existing W5200 host window without
modifying it.

The window keeps `pump`, `present`, `take_action`, `rebind` and `close`. Actions
are `insert_sim_requested`, `eject_sim_requested` and `reset_requested`.
`set_status(text)` changes routine host progress; `set_notice(text)` displays a
persistent error separately. Rebinding to a successfully reset machine clears
the notice and releases old phone keys while retaining held F9/mouse latches
until release. Queued key-up and close events survive reset and zoom.

The first actual LCD frame replaces the automatic startup message with
“Running original firmware.” This does not assert that startup or menu loading
has completed. Explicit session status remains authoritative. Dirty host
controls repaint during `pump`, including while a stopped session waits for
Reset or close; rendering does not advance phone time.

A firmware diagnostic freezes guest execution and leaves the window and its
last LCD frame visible. Reset or a SIM restart starts again at the real reset
vector; closing after a diagnostic preserves its failure status and report.
Headless runs still exit on the diagnostic. A failed save/restart keeps the
original machine and displays the error; it never retries a trapped instruction.
Reset retains committed NOR bytes even in a read-only session, plus local card
files and capture numbering. Volatile RAM and in-flight device transactions
start fresh. Local SIM files still do not persist across process restarts.

## Validation

Focused tests cover visible, non-overlapping controls at four window sizes and
both known surface geometries; exact LCD pixel scaling; mouse contact patterns;
duplicate Enter keys plus mouse ownership; focus/drag/close release; restart
latches; disabled SIM controls; preserved event queues; startup/status/notice
behavior; and the original LCD controller's geometry transition.

SDL dummy-driver screenshots were rendered using the existing external original
SMS-menu capture `artifacts/ot715-final-menu-reset/main-latest.png` and inspected
at 760×720, 640×480 and 380×440. Startup and persistent-notice layouts were also
inspected. Images are local QA artifacts `artifacts/ot715-host-ui-*.png`, not
committed firmware assets. This presentation check is separate from an actual
native keypad/IRQ/UI navigation run.

Validation on 2026-09-27: the focused window/display/SIM-latch/native-LCD selection
passed **43 tests, no skips**, with `OT715_FIRMWARE` pointing to the external raw
image. No LG code or LG regression suite was changed or rerun for this host-only
increment.

The combined host-window, CLI, reset, display/LCD, SIM integration and native
keypad/startup-resource selection then passed **266 tests**, with **two existing
Windows symlink-privilege checks skipped**, using the external OT firmware.
Reset checks cover inserted, absent and strict/no-card profiles, read-only
storage, preserved committed data and the original reset-vector destination.
Review then found and fixed reset unnecessarily reopening an ignored stale
save file. All **nine reset tests** pass, including malformed and obsolete
read-only save files; the current committed in-memory bytes remain authoritative.
The unchanged LG host/display/session selection also passes **112 tests, no
skips**. The full LG firmware regression was not repeated for this OT-only change.
