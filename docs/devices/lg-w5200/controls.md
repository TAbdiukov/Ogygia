# Display and host controls

The renderer reads the firmware-owned framebuffer at its LCD flush hook. Main
pixels use `x * (height / 8) + (y >> 3)` within each contiguous bitplane; the
second plane begins at byte 2048 for the default 128 x 128 display. The secondary
screen is 96 x 64 with one 768-byte plane. Dumps retain the unmodified RAM bytes
and a PNG plus JSON decoder metadata. Repeated identical flushes are logged but
only changed frames are decoded and written. Identical framebuffer bytes also
reuse their hash through the shared capture path; each original flush still reads
RAM and retains its counter and trace. `main-latest.png` and `main-latest.raw` identify
the latest captured main screen.

The default least-significant-bit-at-top interpretation and white-to-black
palette `[255, 170, 85, 0]` are configurable emulator interpretation choices.
Physical intensity ordering remains TENTATIVE pending runtime glyph calibration.
Scaling uses integer nearest-neighbor pixels. Both LCD panels are visible by
default; `display.show_secondary=false` hides the secondary panel while its
firmware buffer continues to update.

## Emulation menu and Auto scale

Use **Phone → Reboot phone** to boot the firmware again with saved phone data.
Use **SIM** to insert or eject the test card. The action changes to **Eject SIM (F9)**
when the card is inserted. **NVRAM** contains storage import, export and
**Reset NVRAM**, which opens a confirmation with Cancel selected. Shared
[portable NVRAM](../../shared/nvram.md) bundles include device/configuration
metadata and remain separate from complete save states.

Open **Emulation** to change these live options:

- **Show secondary screen** hides or restores the original secondary LCD.
- **Scale** has an **Auto** button, **- / +** controls, and an editable numeric
  field. Click the number, type a value from 1 to 16, and press Enter. Escape
  cancels editing. Auto is the default and picks the largest whole-pixel zoom
  that fits both visible LCDs and every keypad button in the available canvas.
  Auto computes the resolution-based floor directly and can exceed the manual
  16x limit on large desktops.
- **Direct typing** enables typed text for the firmware's original character
  input path. It is disabled by default.
- **Numpad** selects **Phone layout** (the default: PC Numpad7 is phone 1) or
  **Original** (PC Numpad7 is phone 7, matching the PC key labels). Held phone
  keys are released before the mapping changes. Explicit custom bindings retain
  precedence.
- **Screen and D-pad rotation** shows Rotate buttons below the LCD. It is
  disabled by default. Rotation remaps keyboard arrows and the on-screen D-pad
  to visible-screen directions: after a clockwise quarter-turn, screen Up sends
  native Left. Rotating releases a held direction; release and press again to
  use its new mapping. Digits, OK, softkeys and volume are unchanged. Firmware
  buffers and native frame captures retain their original orientation.
- **Save state**, **Next slot** and **Load state** correspond to F2, F3 and F4.
  F3 cycles slots 1–5; the window displays the selected slot. These slots are
  separate from phone NVRAM. See [save states](../../shared/save-states.md).

The window is resizable. Auto starts within the current desktop's dimensions
with room for window decorations and follows subsequent resizing. The available
canvas is kept separately from the smaller natural window size produced by an
integer zoom. Hiding the secondary display therefore gives the main LCD the
largest fitting zoom, and showing it restores the appropriate smaller zoom.
Switching from a manual scale to Auto reuses the full available canvas; the
window's own resize notifications do not reduce that canvas. An explicit user
resize establishes new available bounds. Fixed zoom retains that integer scale; the window has a minimum size that keeps the LCDs
and all keypad controls accessible. Changes take effect immediately for the
current session; use the configuration file or command-line overrides for
persistent defaults. The attribution footer reads “With 🩶 by Tim Abdiukov”; the
gray heart is drawn independently of installed fonts. The menu releases held phone keys when opened and consumes
its own mouse and keyboard input. An outside click closes it without pressing
an underlying phone button. Up/Down or Tab selects a menu row, Enter activates it,
and Escape closes the menu.

## Physical phone keys and optional text

The phone-key bindings use Pygame/SDL physical scancode identities. They never
inspect typed characters, `event.key`, Unicode text, keyboard layout, or NumLock
state. Optional typed text is a separate input route: SDL TEXTINPUT preserves the
keyboard layout, case, composed characters and input method. Mapped phone keys
keep their established meaning and their accompanying text event is suppressed,
so pressing Numpad7 does not enter both phone digit 1 and a second character 7.
Typing in the scale editor never reaches the firmware.

Typed characters go through the firmware's semantic character queue, rather
than being reinterpreted as physical key codes. The active firmware editor,
character repertoire and fonts determine what can appear; an editor may ignore
characters inappropriate for its context. The host reports characters it cannot
represent through this firmware interface. Printable BMP text is eligible except
for the firmware's reserved `0x2100..0x2214` command range; control characters,
surrogates and characters requiring more than one u16 are rejected. Committed
SDL text from AltGr layouts is preserved, including Ctrl+Alt modifier states.
Non-text keys continue to use the known phone-key bindings below. Unmapped
nontext function/modifier keys have no evidenced firmware meaning and receive
no invented handset code. Host-reserved F9 remains the SIM control. See
[optional text input](text-input.md) for the original character mechanism,
verified W/SMS editor behavior, and font/widget limitations.
The default **Phone layout** numeric keypad coordinates increase rightward and
upward. **Original** instead matches each Numpad digit to the same phone digit:

| Host physical position | Phone digit | Firmware code |
|---|---|---:|
| Numpad7 / (-1,+1) | 1 | 6 |
| Numpad8 / (0,+1) | 2 | 11 |
| Numpad9 / (+1,+1) | 3 | 16 |
| Numpad4 / (-1,0) | 4 | 7 |
| Numpad5 / (0,0) | 5 | 12 |
| Numpad6 / (+1,0) | 6 | 17 |
| Numpad1 / (-1,-1) | 7 | 8 |
| Numpad2 / (0,-1) | 8 | 13 |
| Numpad3 / (+1,-1) | 9 | 18 |

Other default controls are ergonomic emulator UI policy, not claims about
historical handset geometry. Physical adjacency descriptions appear in the
binding trace. The clickable keypad exposes every implemented logical key.

Overlapping keys follow the original scanner's single-key selection: the lowest
held firmware code wins, with a release before each changed selection. Adding or
removing another held contact also restarts the selection, as the original
scanner does. Enter and Numpad Enter share one phone contact. This applies during
startup as well as normal use; see [boot key rollover](boot-key-rollover.md).

| Host physical location / identity | Firmware key |
|---|---|
| Below digit grid / Numpad0 | 0 |
| Right of Numpad0 / NumpadDecimal | # |
| Above digit grid, middle operation / NumpadMultiply | * |
| Lower right tall keypad key / NumpadEnter | OK |
| Navigation arrow cluster | Up, down, left, right |
| Main return position / Enter | OK |
| Far left function-row key / Escape | End/Power |
| Upper right erase position / Backspace | Clear/C (legacy logical name `Back`, code 15) |
| First function position / F1 | Left softkey (code 23) |
| F10 | Call |
| F11 | Right softkey (code 21, opens Names from Home) |
| Editing cluster upper right / PageUp | Volume up |
| Editing cluster below PageUp / PageDown | Volume down |
| Numpad + / - in Original layout | Volume up / down (native codes 5 / 10) |
| Numpad - / + in Phone layout | Volume up / down (native codes 5 / 10) |
| Function positions F5 and F6 | Flip open and closed |
| Function positions F7 and F8 | Hook off and on |

Hook off and flip open codes are STRONG INFERENCE. The original key tables and
phonebook runtime confirm the right softkey's code 21. The virtual softkeys
are named by position because the firmware assigns their actions by screen.
**Call**, **Clear/C**, and **End/Power** sit below **Down**. The paired rows
below the digits are **Volume + / Volume -**, **Hook on / Hook off**, and
**Flip open / Flip closed**. Window focus loss
releases held keys. OS repeat events are ignored so each press has one down and
one up event. Keypad MMIO remains the machine's stable no-key state when logical
injection is active.

Use the right softkey to open Names. Clear/C erases text or returns in some
menus. On Home, a short release and a hold both reach Voice Memo. The hold
opens the original recording screen. See [original key and Voice Memo evidence](names.md).

An empty `input.bindings` uses the defaults. A nonempty array replaces host
bindings; each row requires `host_physical` and `phone_key`, and can override
`firmware_code`, `host_position: [x,y]`, and `host_adjacency`. Unknown logical
keys require an explicit u16 firmware code. The on-screen arrangement is a
separate emulator convenience. `input.virtual_rows` can specify arrays of one
to four logical key names per row; omitted implemented keys are appended so all
controls stay accessible. An empty array uses the default arrangement.

Key messages contain a u16 code and u8 action (1 down, 0 up). The original
`sub_4C678` allocates a four-byte payload but initializes only those three
semantic bytes; its final padding byte is not part of the key contract. Pool identity belongs to the kernel allocator: the
encoding helper requires the actual pool/class rather than inventing ownership.
Runtime evidence takes precedence if that inferred allocation contract changes.

## Keypad availability on Home

In headless V309 runs, the original Menu key opened Home's menu after 120
seconds of guest timer time in both **No action** and **Optimized defaults on
first startup only**. **Flip closed** set the native flip byte at `0x08139A33`
and the original UI ignored the Menu key until **Flip open** cleared it.

The firmware also has a Keyguard handler at `0x011DCF94`. Home event `0x2132`
can launch it from `0x01132A54`. The checked Home key routes, the two-minute
idle run and a scan of 7,280 named firmware resources exposed no producer for
that event or persistent automatic-lock setting. This leaves other event
sources and longer timeouts unverified.

## Hidden host-window validation

`tests/test_host_ui.py` exercises the actual Pygame event queue using SDL's
`dummy` video driver, so the tests do not open a visible window. Contradictory
key symbols, Unicode text and NumLock flags still map physical `KSCAN_KP7` to
phone 1 / firmware code 6. The tests cover repeat suppression, late key-up
after focus loss, keyboard and mouse release on focus loss or quit, and mouse
capture released outside a button. These are simulated SDL input regressions;
they do not establish that a physical keyboard was pressed during the test.

`tests/test_emulation_ui.py` covers Auto scaling and resize boundaries, live
secondary visibility, scale entry and validation, dropdown focus isolation,
optional text entry, AT checkbox synchronization, desktop bounds across
secondary-display toggles, restart/delete confirmation, retained UI state after
restart, and Original/Phone numpad transitions.

Rendering checks compare every LCD output pixel against integer nearest-neighbor
scaling and verify that all implemented controls, labels and the attribution footer fit the window
at scales 1 and 4, with and without the secondary display. Run them with:

```powershell
& ./.venv/Scripts/python.exe -m pytest -p no:faulthandler -q tests/test_host_ui.py
```

The QA artifact `artifacts/devices/lg-w5200/host-ui-qa/host-window.png` is an 872 x 618 capture of
the real host surface at scale 4, visually checked for clipping. Its 128 x 128
LCD comes directly from `artifacts/devices/lg-w5200/gui-flip-probe-scheduled/main-latest.raw`,
SHA-256 `6a6114b961b10a09e9bd6cb292c6f54a153081b0794c122686d4b08fe92fcf2d`.
The source is an original firmware error dialog captured during a development
probe, rather than a claim that normal handset startup has completed. Adjacent
`host-window.json` records provenance and geometry. The helper
`render_host_qa(frame_path, output_path)` in the test module can capture another
external 4096-byte runtime LCD dump without changing or embedding its contents.


## Interactive firmware validation

Normal writable-NVRAM startup without a card displays the firmware's Insert SIM screen.
`examples/dial-1.json` waits for that nonblank frame and sends physical Numpad7
(code 6) down/up through the same physical mapping used by SDL controls. Original
firmware callback code allocates event 0x1A01 for GUI task 64; the expected payloads
are `06000100` and `06000000`. A no-input run at the same quantum/tick preserves
Insert SIM while the input run opens the original number-entry screen.

`artifacts/devices/lg-w5200/host-ui-interactive/host-window.png` is the corresponding validated
872x618 host surface. Its LCD is the captured firmware frame, with exactly 4x
nearest-neighbor pixels and the then-current 27 clickable controls visible. The automated
input script and simulated SDL tests do not claim a person's physical keypress.

**Interfacing → Native AT** selects Off, a dedicated Console, Command line
(stdin/stdout), or raw TCP socket. Endpoints start Off and close on reboot or state load.
See [shared AT controls and settings](../../shared/at-interfaces.md).
