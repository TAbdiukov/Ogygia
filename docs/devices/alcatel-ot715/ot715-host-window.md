# OT-715 host window

OT-715 and LG W5200 now use one [shared host window](../../shared/shared-host-window.md),
based on W5200's existing interface. The LCD, clickable keypad, top menu bar
and “With 🩶 by Tim Abdiukov” footer use the same
renderer. Each phone supplies its own key labels, input mapping and supported
options. No LG firmware key codes or services are used by the OT adapter.

## Controls and handset labels

Quick on-screen taps retain a minimum held/released interval in guest time and
are queued in order. Native `*#06#` rendering is verified with all five clicks
arriving in one host event batch; see [rapid keypad evidence](../../shared/rapid-keypad-clicks.md).

| Host control | Phone/session action |
| --- | --- |
| OK or Enter/numpad Enter | Existing joystick center contact, internal name `select`, logical18 |
| C, Escape or Backspace | Existing `back` contact, logical16; original firmware decides the action for the current screen |
| 📞 (gray handset) or F10 | Contact `(0,4)`, logical15; inferred correspondence to the single printed phone-symbol key |
| Up/Down/Left/Right or keyboard arrows | Existing OT joystick contact patterns |
| Personal, full-width button | Contact `(3,4)`, logical24/UI15; original configured short/long shortcut |
| Numbers, `*`, `#` | Corresponding physical contacts; PC numpad follows the Phone arrangement by default (Numpad7 sends 1), with Original available in Emulation |
| SIM → Insert SIM / Eject SIM, or F9 | Change local card presence and reboot the phone |
| Phone → Reboot phone | Boot with the current card and committed phone data retained |
| NVRAM → Import NVRAM… / Export NVRAM… | Load/save portable phone storage with device/configuration metadata |
| NVRAM → Reset NVRAM… | Confirm deletion of local storage and restart from the original image baseline |
| Phone → Change language | Display [native language instructions](language-instructions.md); no guest change |
| File → Open firmware | Save/close this phone, then detect and open the selected external image |
| Emulation → Scale | Auto, minus/plus, or a typed integer scale |
| Emulation → Direct typing | Opt in to host text through guarded original text-widget APIs |
| F2 / F3 / F4 | Save / cycle the five save-state slots / load |
| Emulation → Screen and D-pad rotation | Show curved arrow buttons centered below the LCD, visible by default at 0° |

The handset labels **OK** and **C** come from the user's physical-phone
observation. The original binary confirms their native key translations,
and C has returned the SMS submenu to its carousel in a full boot. The Phone
contact and native translation are confirmed; correspondence to the printed
phone-symbol key is explicitly a **STRONG INFERENCE**. The host draws a gray,
antialiased handset independently of platform emoji fonts; its logical `phone`
contact and F10 binding are unchanged. It is one control, without invented
separate Send/End/Power contacts. The distinct
logical24 path configures shortcuts and is exposed as Personal key following
the [Alcatel user manual](https://manualzz.com/doc/6934644/alcatel-lucent-ot-715-owner-manual),
pages 11 and 49. C and Phone appear
at the same level as Down in the host keypad. See
[special-key evidence](ot715-special-keys.md).

Personal is a host control for the proved configurable shortcut path and spans
the three-column keypad width. The user reports no separate Personal button
on their handset; correspondence to a physical key or handset variant remains
unresolved. Its native contact, translation and setting consumers are established.
The full-width bottom row keeps the number pad contiguous and presents this as
an additional shortcut without implying a physical position beside the joystick.
It retains the other buttons' height for a consistent click target.

The same manual, pages 12 and 20, assigns volume adjustment to the navigation
key. The original Volume buttons sent the same native contacts as Up/Down;
their navigation behavior was intended by that mapping. The redundant Volume
buttons and PageUp/PageDown/Numpad +/− aliases have therefore been removed.
Use regular Up/Down for navigation or native volume adjustment according to
the current phone screen. Keyboard and mouse inputs share canonical contact
ownership, so releasing one does not release another held input. Runtime Power
remains unestablished and is not exposed as a guessed matrix key.

Click and hold a phone key long enough for the firmware to scan it, then
release. The host sends contact transitions, not fabricated UI events. C may
have different effects in different firmware views; text deletion is not
implemented by the host. No call, hangup, radio or networking HLE is added.
Moving off a held mouse button, losing focus or closing the window releases
that window's contacts. Independent keyboard/mouse owners do not release one
another's held key.

The SIM control is disabled when strict mode has no local card adapter.
Insertion and ejection reboot the phone because live card-detect behavior remains
unresolved. The OT menu omits unsupported secondary-screen controls.
All phones share [NVRAM import/export/reset](../../shared/nvram.md); a fresh
OT-715 boot retains the supplied image baseline and model initialization
corrections. The default scale is Auto, with the initial window centered and
fitted inside the usable desktop. **Emulation → Direct typing** is disabled by default.
When enabled, supported native edit fields receive printable BMP characters
through original insertion, cursor commit and view-render routines. Original
glyph resources determine what can display; number fields retain their native
supported characters. Main keyboard digits supply text, while numpad, Backspace and Enter retain
their physical phone actions. Host typing does not fabricate keypad codes or LCD
pixels. See [native typing evidence and limits](ot715-direct-typing.md).
Both phones expose their implemented channels in **Interfacing**, with shared
dedicated Console and TCP endpoints. The OT-715 cable action reboots the phone with
the selected cable state. See [AT interfaces](../../shared/at-interfaces.md). Both phones expose numpad arrangement,
save states and optional rotation. LG keeps its full
existing controls and confirmation flow.

## Display and session behavior

The LCD contains only the existing firmware framebuffer/controller capture,
scaled by an integer with nearest-neighbor pixels. Startup text and the
control panel are host-only and never enter captures. The shared layout keeps
keypad, footer and status outside the LCD; its minimum size follows the phone's
screen and keypad. Original Games screens may be landscape content within the
portrait LCD; no orientation guessing changes those firmware pixels.
**Screen and D-pad rotation** is enabled by default for OT-715 in both the
bundled host settings and the standalone window adapter. Its buttons appear
below the screen, with an initial angle of 0°. An explicit host preference or
`--host-set rotation_controls=false` overrides that default; the Emulation
toggle remains available. When turning the LCD, the window uses the requested
manual zoom if the new layout fits. It temporarily steps down by whole zoom
levels in a smaller window and restores the requested zoom once it fits.
Keyboard arrows and the on-screen D-pad follow the rotated screen. Physical digits retain
their original game actions. Native LCD captures remain unchanged. Save-state
controls use F2/F3/F4 consistently across phones, so the Phone contact uses F10.
See [host settings](../../shared/device-contracts.md) and
[save states](../../shared/save-states.md).

The first captured frame changes automatic startup status to “Running original
firmware.” This does not assert that boot or menu loading has finished. A
firmware diagnostic freezes guest execution and keeps the last frame visible;
only host controls run until a reboot, a SIM change or window close. Headless runs still exit
on diagnostics. Closing after a diagnostic preserves its error status.

**Reboot phone** starts at the original vector, preserving committed NOR bytes, card
files and capture numbering. Volatile RAM and unfinished transactions start
fresh. A failed save/restart retains the original machine and reports the
error without retrying a trapped instruction. An explicitly fresh read-only
session does not reopen an ignored stale save file. Local card files survive
phone resets, but still do not persist across emulator process restarts.

`ot715.window.OT715Window` is the small model adapter; the legacy
`ot715.display.OT715Window` import remains available. It applies the shared
shell's transitions to OT matrix contacts and translates host restart requests
to the OT session. Firmware drawing, CPU and hardware behavior are unchanged.

## Runtime evidence and verification

The OT-only rotation-default change passed 17 focused host UI checks, with
zero skips: per-device defaults, explicit JSON/TOML preferences, original
pixel preservation across rotation/rebind, four native D-pad mappings,
shared optional controls and keypad placement after resize. These checks use
host-only display/input fixtures and do not claim firmware execution. The
starting angle remains 0°; the generic host profile keeps its explicit value.

The earlier `9aeed4c` host window was attached to an original-firmware run with
CPU/banked-register/RAM/NOR invariance checks. Mouse OK reached the native
Killer Expo launcher; C returned the SMS submenu to its carousel. That proves
the native input paths, not a fresh full boot using the later shared window.
See [Games and host-control evidence](ot715-games-ui-progress.md).

The previous isolated-window checkpoint passed 266 selected OT checks with
two existing Windows symlink skips, followed by 28 reset/SIM cases after a
review fix. Current shared-shell validation is recorded in
[OT715_STATUS.md](OT715_STATUS.md). Firmware, raw captures, QA screenshots
and executables remain outside commits.
