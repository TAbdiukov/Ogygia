# Shared phone host window

LG W5200, OT-715, OT-756 and OT-208 use `phoneemu.window.SharedPhoneWindow`, extracted from
the existing W5200 pygame interface. It owns the LCD layout, keypad buttons,
top menu bar, integer scaling and the “With 🩶 by Tim Abdiukov”
footer. The heart is drawn as a small gray symbol so it does not depend on an
installed emoji font. Phone menus and applications still render through
original firmware; the host controls never enter LCD captures.

On-screen OT-715, OT-756 and OT-208 taps are queued with separate held/released
intervals in guest time, so quick clicks remain visible to the native matrix
scanner. See [rapid keypad clicks](rapid-keypad-clicks.md) for policy,
cancellation rules and native OT-715 `*#06#` validation.

All devices default to **Auto** scale. The initial window is centered in the
usable monitor area, reserving room for the taskbar, title bar and window
borders before selecting the largest fitting integer LCD scale. On Windows,
the created window's actual frame is measured after initial placement; Auto
uses that full client allowance instead of a fixed desktop-clearance reserve.
The monitor, window and SDL client dimensions stay in the same DPI coordinate
space. Platform fallbacks retain a desktop safety margin. Explicit manual scale
choices remain available.

The complete keypad block is vertically centered between the menu strip and
the status/footer area. Its minimum window height accommodates every row,
including LG accessory controls, OT-715's Personal row and OT-756's alternate key row.
The keypad buttons and labels grow when the main LCD's shorter edge exceeds
400 window pixels. Auto includes the keypad dimensions when choosing zoom.
Resizing, zoom and rotation recompute this placement without changing guest
pixels. **Emulation → Screen and D-pad rotation** shows the optional rotation
buttons centered below the main LCD. The curved arrows turn the display and
the readout between them shows the angle in degrees. A rotated screen remaps
the host arrows and four clickable D-pad positions to screen-relative directions.
Rotation uses the zoom you had before turning as its upper limit. It can
step down when the full layout needs more room and restore that zoom when
the layout fits again. Fitting considers the current monitor and any window
size you set. Resizing or choosing a scale from **Emulation** sets a new
baseline. On hosts that allow window positioning, rotation shifts the window
only as far as needed to keep its frame in the monitor's usable area. Wayland
leaves placement to the desktop compositor.
After a clockwise 90° turn, the visible **Up** button and keyboard Up deliver
the original phone's Left contact. The phone's key codes and framebuffer remain original. Digits,
OK, C, softkeys, volume and other contacts keep their existing actions; a game
using digit controls still uses those same digits.

Changing rotation releases any held directional contacts at their old native
codes. A held keyboard direction cannot start its newly mapped action through
an OS repeat: release and press it again. Other held contacts are unaffected.
Releases for focus loss, snapshots and reset use the contact actually delivered,
so turning the screen cannot strand an old direction. The highlighted host
button follows screen-relative intent. Host menus themselves always use the
ordinary screen directions.

The shared status row remains visible for every phone. Routine orange notices,
such as saving or loading a slot, trying to load an empty slot, or typing
outside a supported text field, clear after **seven host seconds** and reveal
the retained idle/progress status. A new notice restarts that interval,
including repeated identical text. Expiry uses host time, works without new
LCD frames, and causes one redraw. Stopped emulation, other save/load errors,
restart failures and browser/file-dialog errors remain visible until replaced,
cleared or the phone is rebound. Callers use `set_notice(message, timeout=None)`
for these persistent errors.
The LCD layout reserves the status/footer area even when a phone supplies no
help line, preventing notices from overlapping LG's secondary display.

## Per-phone definition

An immutable `PhoneWindowSpec` supplies the title, keypad rows and printed
labels, keymap factory, scale validation and supported menu actions. Its optional
`direction_keys` lists the phone's logical Up/Right/Down/Left names in clockwise
order; the shared shell resolves their original keymap codes. This is a model
adapter contract, not a list of hard-coded OT-715 or LG key numbers. Phones without
a D-pad leave it empty and retain their ordinary input behavior.
Blank keypad cells are allowed. Optional splash, help text and keypad sizing
let a phone adjust its presentation without copying the renderer.

### Firmware library

Launch Ogygia without arguments or use `--dashboard` to open the firmware
library. Choose **Open firmware folder…** to browse the dumps in a directory.
The library initially scans the working directory's `firmware` folder.
**File → Refresh** rescans the current folder. **File → Open firmware file…**
or **Ctrl+O** launches an individual image. Cards show the device's release
year from its bundled definition.
The library sorts oldest first, with LG W5200 first among the 2002 phones.
Other same-year devices sort by model name. Firmware variants stay next to
each other, and models without a release year appear last. OT-208 cards
identify the verified locked and unlocked variants.
Select a card and choose **Run selected** or press Enter. The phone's
**File → Return to dashboard** closes the phone through the normal storage
cleanup path and returns to the same library folder.

Right-click a firmware card to configure future dashboard launches of that
model. You can also select a card and choose **Launch settings…** or press
**F2**. The form shows the local SIM, available
hacks, startup optimization override and screen palette as supported by
the selected firmware. **Save** applies the choices to subsequent launches.
Use the default or phone preference in each row to clear its override.
On LG W5200, OT-715 and OT-756, **Enable Internet at startup** is off by default. The
**WAP gateway** uses the same editable dropdown and saved address as the
phone's Internet menu. Open the list with the chevron or **F4**. Choose a
preset, select **Enter a custom gateway…**, or type directly in the address
field. It accepts DNS names, IPv4 addresses and bracketed IPv6 addresses.
For OT-715, the picker and selected gateway show **Compatible with OT-715**,
**Incompatible with OT-715**, or **OT-715 compatibility unverified** from
retained endpoint evidence. Incompatible entries remain selectable. These
labels do not resolve DNS or probe gateways; the phone-window **Probe** button
is a separate, explicit check. The three bundled 15pmm01 endpoints are verified
compatible; other endpoints remain unverified. Compatibility with the phone
does not guarantee that every requested website will work.
The port defaults to UDP 9201. **Allow remote gateways** permits both WAP
connections and probes to use DNS names or non-loopback IPs. With it off,
WAP connections and probes stay on numeric loopback addresses on this PC.
The OT-756 and unlocked OT-208 have color LCDs, so their launch settings omit
LCD palettes. The locked OT-208 has no launch overrides. The dashboard's
**Screen** menu controls the monochrome previews independently.

`phoneemu.firmware_preview.capture_firmware_preview` identifies the original
firmware and decodes its artwork directly. It returns a native-size Pillow
image with its palette eligibility and default palette. Hover or use the
arrow keys in **Screen** to preview a monochrome palette. Click a swatch
or press Enter to remember the choice for the dashboard. **Device default**
restores each phone's colors. Native RGB artwork keeps its original colors.
The dashboard and Player use Lanczos filtering for fractional resizing
and replicate pixels evenly at whole-number enlargements.
The library identifies files in a worker, publishes the sorted cards and then
decodes their previews in the same order. It keeps the displayed images for
repainting and reads each source again on refresh. Preview extraction reads
the firmware directly without starting the guest.

| Firmware | Resource evidence | Default preview |
| --- | --- | --- |
| LG W5200 V309 | Thumb `0x011C51E0` indexes the wallpaper bank at `0x0131432C` in `0xA00`-byte steps. The fourth image starts at `0x0131612C` and holds four vertical pixels per byte, least significant pair first. | “Горы” (Mountains), 128×80, LG Blue |
| OT-715 BF51G | The startup animation bitmap at file offset `0x120062` has byte dimensions and 19 vertical pages. Each column's two bytes hold eight 2-bit pixels in the original LCD packing. | Handset startup image, 100×150, OT-715 |
| OT-756 TH42V | An on-device GIF at file offset `0x57E9D8` contains the original startup logo. | Alcatel startup art, 128×160, native RGB |
| OT-208 locked and ALNL1 | A GIF at offset `0x2A1A14` in the mapped ROM is shared by both variants. The unlocked loader verifies and composes the original scatter package before reading the resource. | Alcatel startup art, 128×128, native RGB |

### Media Player

The dashboard's **Media Player** menu opens one Player for the current
firmware folder. Use the device tabs, **Ctrl+Tab**, or the scrollable
**Device** menu to switch between phones. When tabs exceed the available
width, **All devices…** opens the same menu. **Firmware** lists the images
and variants for the active phone when more than one is available. **Choose
firmware…** adds a local image to the Player.

An open handset offers **File → Media Player…** with its device and firmware
selected. The Player loads the active phone's cover and sounds on demand.
Choose an entry in the **Guest sound library** or use **Open sound file…**
for a host file, then choose **Play** or **Save as WAV…**. For a guest library
selection, **Save original…** copies the exact sound file bytes in their
native format and suggests the library filename. The Player uses the same
firmware artwork as the dashboard and opens its own window and audio output
in a separate process.

The Player starts with the **Screen** palette selected in the handset window
or dashboard that opened it. **Device default** uses each phone's original
preview colors. Palette changes in the Player apply only to that Player window.

| Model | Formats | Guest library |
| --- | --- | --- |
| LG W5200 | SMAF/MMF | Supported Yamaha sample and score resources in the supplied ROM |
| OT-715 | VOX, SEQ, IAL | Named ringtone and game-sound banks in the supplied ROM |
| OT-756 | MIDI, PCM WAV, supported SEQ and IAL | Original sound catalogue and supported files in the current committed sound folders and Inbox when opened from an active phone |
| OT-208 | MIDI | Factory ringtones and F1 Race music from locked and unlocked ROMs |

The guest list groups sounds by the device's banks or folders. OT-715 uses
its A3 ringtone catalogue and A6 Games bank. OT-208 separates the ringtone
table from F1 Race. OT-756 uses its factory bank and native folders, including
Melodies, Composer and any populated sound folders or Inbox in the committed
snapshot. W5200 lists its SMAF resources together. Click a group heading to
collapse or expand it, or use **Left** and **Right** for the current group.
Collapsed groups keep their headings visible so you can move between banks
without scrolling through every sound. Arrow keys move between the visible
sounds.

The decoders use Ogygia's existing host sound models. Synthesized voices,
nominal IAL tuning and some SMAF timing are approximations. WAV export uses
the complete decoded mono PCM at its rendered sample rate. Guest file
browsing for W5200, OT-715 and OT-208 currently covers the original ROM
resources. OT-756 takes a read-only snapshot of committed NOR at Player
launch. Open a new Player from the phone to see later storage changes.

Use `ogygia --player` to open the Player on its own, add `MODEL [FIRMWARE]`
to focus a phone, or use `--firmware-directory DIR` to scan a different folder.
Existing headless MIDI commands remain available.

### File transfer

An opt-in `file_transfer_supported` adds **Interfacing → Send file to phone…**,
including for a device without serial channels. The shared window and session
handle file selection, the progress panel and transfer results. Each model
declares its supported media and uses its original filesystem routines.
See the [OT-715 file transfer](../devices/alcatel-ot715/file-transfer.md) and
[OT-756 file transfer](../devices/alcatel-ot756/file-transfer.md) guides.

`set_file_transfer(progress)` supplies an optional host-only transfer card.
Its byte bars and stage checklist display device-supplied facts; drawing it
does not read guest memory, call firmware, poll a native queue or advance time.
Active cards can be hidden and reopened from the host status area without
cancelling the transfer. **Cancel** is available while the device can drop a
queued request or stop at a safe native return. The card shows cancellation
separately from success and failure. The card handles its own input before
handset mapping, including paired key releases, and preserves phone controls
outside it. Terminal results stay visible with a **Dismiss** action. Java
request acceptance alone never marks the installation step complete.

The [OT-208 adapter](../devices/alcatel-ot208/shared-host-window.md) presents its
native128×128 canvas and composed unlocked contact map. It uses the same **Reboot phone**
and five-slot controls, with [complete saved continuations](../devices/alcatel-ot208/save-states.md)
that retain native clocks, uncertainty and finite virtual-input budgets.
The on-screen Star button reached the native `*` editor from a complete
no-SIM standby archive. Physical keyboard acceptance remains open. The
explicit virtual TEST SIM boot policy reaches native Idle/Searching. The
locked image stops at its native logo. See
[OT-208 runtime milestones](../devices/alcatel-ot208/runtime-feature-milestones.md).

The window exposes [raw UART0/1 endpoints](../devices/alcatel-ot208/serial-interfaces.md).
Unlocked sessions use [durable storage](../devices/alcatel-ot208/persistent-storage.md)
by default and support the shared [portable NVRAM menu](nvram.md).
The SIM menu reboots the phone with the chosen local card state.
Direct typing and Open ROM are unavailable. A stopped guest blocks further phone
contacts and refuses a save while a host contact is held.

The [OT-756 adapter](../devices/alcatel-ot756/host-window.md) supplies its
128×160 native LCD projection, physical keypad and Phone/Original numpad
arrangement. Its native key/menu, number/SMS/browser-URL typing, local SIM,
NOR persistence and active saved continuations have their own
[device evidence](../devices/alcatel-ot756/README.md). Reboot, SIM and five-slot
controls use the same shell. Serial services appear in Interfacing according
to the model's registered adapters; audio remains unavailable.

The W5200 wrapper supplies its existing scancode bindings, accessories,
two-screen descriptors and LG startup animation. Its Emulation menu retains
secondary-screen visibility, scale, direct typing and numpad layout.
NVRAM, reboot and SIM controls retain their session contracts.
Neither LG firmware key codes nor the LG splash live in the shell.

The OT-715 adapter supplies its single evolving LCD descriptor, configurable
numpad arrangement and physical matrix contacts. Its **Phone** menu offers **Reboot phone**
and its separate SIM menu handles insertion/ejection. Secondary display
is omitted. LG, OT-715 and OT-756 expose the common NVRAM import/export/reset actions
and use the shared Interfacing menu for
their declared serial services. The global `allow_any_input` preference applies
to phones that expose **Direct typing** in the Emulation menu.

LG calls its original semantic-character producer; OT-715 uses guarded native text
insertion, cursor commit and view rendering in supported edit fields. Main
keyboard digits supply text when enabled; numpad, Backspace and Enter retain
their physical phone mappings. Unicode BMP characters remain limited by original
glyph coverage; OT-715 number fields retain their native supported characters. See
[OT-715's native typing path](../devices/alcatel-ot715/ot715-direct-typing.md).

**Optimizations** is available on OT-715, OT-756 and unlocked OT-208. The slider
defaults to **Optimized defaults on first startup only** until a mode is
explicitly saved.
Each phone applies its own native settings and stores its preference separately.
The terminal prints a **Startup optimization** line for each change as the
preset is applied. Each line shows the old and new values with the raw codes.
[OT-715 startup settings](../devices/alcatel-ot715/startup-optimizations.md) ·
[OT-756 startup settings](../devices/alcatel-ot756/startup-optimizations.md) ·
[OT-208 startup settings](../devices/alcatel-ot208/startup-optimizations.md)

The adapter preserves keyboard/mouse ownership
when two host inputs hold the same phone key, and translates restart requests
to the OT-715 session. The confirmed OK and C contacts retain their existing
diagnostic names `select` and `back`; labels do not change firmware behavior.

All four phones default to the Phone numpad arrangement and offer Original in
Emulation. Rotation buttons below the LCD are visible by default on OT-715
and hidden by default on LG W5200, OT-756 and OT-208; the menu or editable host settings can
change their visibility. Rotation turns the
displayed host image and remaps D-pad input to follow it, while retaining the
firmware framebuffer, dimensions, pixels and native captures. Host settings
express clockwise degrees 0/90/180/270.

LG's Numpad +/− sends Volume Up/Down in Original layout. Phone layout reverses
these so the upper minus key sends Up and the lower plus key sends Down.
PageUp/PageDown retain Volume Up/Down in either arrangement. The shared policy
chooses a direction and LG supplies its established dedicated volume key code.
OT-715's volume adjustment uses its native navigation contacts, so its redundant
Volume buttons and PageUp/PageDown/Numpad +/− aliases have been removed; regular
Up/Down remain available as described in its
[device controls](../devices/alcatel-ot715/ot715-host-window.md). Live layout
changes release old held mappings before accepting another press.

F2 saves, F3 cycles slots 1–5 and F4 loads. The same actions and selected slot
are available through the shared window. Phone/Call is F10; LG's right softkey
is F11. OT-756 uses F5/F6 for softkeys and F10/F11 for Accept/Deny.
OT-208 uses F5/F6 softkeys, F7/F8 Star/Hash and F10/F11 Send/End; these
bindings replace its historical diagnostic-window F3/F4 Star/Hash shortcuts.
F12 captures a PNG in the shared window on all four models. For W5200
profiles with an existing F12 phone binding, the emulator tries Insert
first, then Home, End, Delete, Numpad Divide, Tab, Space and Pause.
Host menu shortcuts never emit phone contacts. See
[host preferences](device-contracts.md) and [save states](save-states.md).

## Menu bar

On devices with a monochrome LCD, **Screen** appears next to **Phone**.
Related blue and amber swatches sit together above the standalone palettes.
Hover or use the arrow keys to preview a palette on the live LCD. Click a swatch or
press Enter to apply it. Esc closes the menu and discards a pending preview.
Ogygia remembers the applied choice separately for each phone model, including
across launches. Use `--host-set screen_palette=green` or a host config to
override the remembered palette at launch.
See the [palette evidence and RGB values](screen-palettes.md).

- **File** offers **Take screenshot (F12)** alongside opening another ROM
  and closing the emulator. Each visible LCD with a firmware frame gets a
  PNG at native resolution with the current rotation and selected palette. The
  W5200's secondary LCD gets a separate file with the same timestamp and a
  `-secondary` suffix. The File menu closes before capture. PNGs are saved in
  `screenshots` under the run output folder with local timestamps in their
  filenames, including when emulation is stopped. The status row shows the
  saved filename for five seconds and indicates when a secondary PNG was
  also saved. The console prints the full paths.
  The platform file chooser
  starts no new phone until the current runtime has saved storage and completed
  cleanup. Detection is fresh: the selected ROM does not inherit the old phone's
  machine/profile/NOR arguments. Cancelling or a chooser failure retains the phone.
  A stopped OT-715 phone can also open a selected image after successful shutdown;
  its old diagnostic is retained. Failed storage, snapshot or summary cleanup
  prevents launch. OT-208 reports Open ROM as unavailable and requires a
  separate launch with its explicit variant/profile. The host handoff validation is recorded below.
- **Emulation** contains scale, numpad arrangement, save-state actions, rotation
  preferences and each phone's supported options.
- **NVRAM** contains **Import…**, **Export…** and
  confirmed **Reset NVRAM** for LG, OT-715 and OT-756; OT-208 reports those
  actions as unavailable. Import/export use a platform file
  chooser and the shared portable format with device/configuration metadata;
  imports reboot the current device using its own local storage path. Reset
  NVRAM deletes local settings and boots fresh model-correct storage. See
  [portable NVRAM](nvram.md) for compatibility, read-only and failure behavior.
- **Phone** contains **Reboot phone** and **Change language**. Rebooting runs
  the current firmware again and retains saved phone data. **Change language**
  opens a guide to changing the setting in the phone's own menus. Optional files under
  `devices/<machine-id>/language-guide.json` supply each phone's instructions.
  A missing/malformed guide produces an unavailable message rather than stopping
  the emulator. Bundled guides use short key-oriented lines; OT-715 additionally
  recommends **Tools → Settings → Input mode → Latin**. LG's
  native shortcut is F1 → phone 4 → phone 3 → phone 4; OT-715 uses Enter → Down
  four times → Enter → phone 6 → phone 4 on the supplied SIM-present image.
  See each device's language evidence for confirmation and configuration limits.
- **SIM** contains insertion and ejection with the F9 shortcut. Phones
  without a SIM host action omit this menu. An unavailable local card interface
  shows a disabled action. OT-208 reboots to apply the selection and
  places its **Why start without a SIM?** guide here.
- **Interfacing** exposes the emulated phone's AT and serial channels and the
  optional **Send file to phone…** action. OT-715's **Wired AT** submenu puts
  the cable and reboot button above the connection choices. Off, Console, Command line
  (stdin/stdout), and TCP socket select one owner. Settings and unavailable
  reasons follow the running manager. See [AT interfaces](at-interfaces.md).
- **Internet** is available on the verified LG W5200 V309 image, OT-715 and OT-756. **Enable Internet**
  toggles the connection. **WAP gateway…** probes and saves the UDP destination.
  The Dashboard uses the same picker. **Loopback** lists the local gateway,
  **15pmm01.com** lists the provider's public WAP gateways, and **Custom**
  offers manual entry and the invite-only `wap.open.id.au:9201` preset.
  The directory starts with bundled entries. Opening the picker after 30 days
  refreshes the shared local cache over HTTPS, and **Refresh** requests an
  update at any time. The picker displays the provider's Description column
  and shows the last successful update in UTC beside the **15pmm01.com**
  heading, just before **Refresh**. A failed refresh shows a notice and keeps
  the previous list and timestamp.
  When editing OT-715, the list adds its static compatibility label to each
  endpoint and shows an incompatible verdict in amber. The same verdict appears
  beside the selected gateway in Dashboard launch settings and in the phone's
  gateway editor. Entries remain enabled, including incompatible ones.
  Selecting a remote preset enables **Allow remote gateways** in the editor.
  The Open ID probe checks the source IP against the invitation list before
  sending WAP Connect. With Internet off, gateways can be saved offline.
  **Listen to dial-up** appears when the Internet adapter supports a virtual
  circuit-switched data bearer, currently on the W5200. The monitor is off at
  startup and can be toggled during a connection. It plays simulated tones
  from live bearer activity and follows the emulator's volume and mute settings.
  [15pmm01.com directory](https://15pmm01.com/wap/en/) ·
  [LG W5200 Internet setup](../devices/lg-w5200/README.md#internet) ·
  [OT-715 Internet setup](../devices/alcatel-ot715/README.md#internet) ·
  [OT-756 Internet setup](../devices/alcatel-ot756/README.md#internet) ·
  [Open ID invitation protocol](#open-id-wap-invitations)
- **Screen** previews and applies the shared LCD palettes. This tab appears on
  phones with monochrome LCDs, immediately before **Help**.
- **Help** opens [Legacy Computing Wiki](https://lpcwiki.miraheze.org/wiki/Main_Page)
  or the [ROMphonix Club support Discord](https://discord.gg/83qJNqt48c) in the
  default browser, only after selecting the corresponding action. A browser
  failure leaves the phone running and displays a notice. **About** uses the
  same in-window popup as Change language, with the current phone, version,
  supported device names, Apache License 2.0 and “With 🩶 by Tim Abdiukov”. Version
  comes from `phoneemu.__version__`, also used by package metadata; device names
  come from bundled definitions, so another supported phone needs no UI edit.
  The logo's vector landscape uses the selected **Screen** palette. The
  birds and water animate while About is open. Click the water for a
  left-to-right dolphin breach, with spray and expanding waves that fade over
  about two seconds after landing. A jump runs to completion
  before another can start. Click the sky to add a sun, then click elsewhere
  in the sky to turn it off. Water clicks keep the sun and glitter visible.
  In **One Day**, click the sky to add a crescent or
  click a twinkling star to toggle it.
  Both lights cast glitter that follows the ripples, including the ripples
  from the dolphin's landing.

Mouse or keyboard navigation consumes host menu input and releases held phone
contacts. Left/Right switches open menu groups; Up/Down selects an item and
Enter activates it. Escape dismisses the menu or guide. The language guide also
blocks save-state shortcuts until dismissed, as does About. Long help text stays
inside the window and can scroll with the wheel or Up/Down/Page Up/Page Down.
The phone keypad remains clickable after dismissing the popup.
OT-715's C and Phone contacts share the Down row; their firmware codes are unchanged.

### Open ID WAP invitations

The gateway operator verifies users through Discord and adds their chosen
source IPs to the server's WAP allowlist. During **Probe**, Ogygia sends
`GET https://wap.open.id.au/access` to the resolved WAP server address
with the same IP family. The server must check the request's observed IP
against the same allowlist it uses for UDP traffic.

The HTTPS endpoint returns `200` with `{"allowed":true}` for an invited
address or `403` with `{"allowed":false}` for a denied address. Serve both as
`application/json` with `Cache-Control: no-store`. A confirmed invitation
continues to the phone's regular WSP probe. Ogygia reports an unavailable
or invalid invitation decision if the HTTPS check fails.

## Host text rendering

`phoneemu.host_font.HostFont` renders
at twice the font size and smooths back to the original **rendered surface**
dimensions. Measurements, line spacing, popup wrapping and keypad geometry
retain their previous values; `Font.size(text)` alone does not always report
the rendered height. This applies to shared menus, notices, footer/key labels
and the AT console. Firmware LCD pixels retain their original nearest-neighbor
scaling and are not filtered.

Each font keeps a bounded 128-label cache, avoiding repeated rasterization of
static controls; returned surfaces remain independently mutable. Transparent
glyphs are filtered before an optional background is composited, preserving
the exact background color without requiring a display mode.

## Adding or amending a phone

Provide a display view with `config`, `frames`, `screen(name)` and `trace`, plus
a keymap exposing logical identifiers, binding metadata and press/release
transitions. The shell returns opaque key identifiers and host commands; the
machine adapter decides how to deliver them. A keymap can consume scancodes
or provide `transition_event(event)` for its own keyboard policy.

Select supported features in the model specification. Optional startup art
must be host-only; no model-specific firmware, device state or MMIO belongs in
the shared shell. Resets attach a new display/keymap through `rebind_display`;
adapters whose resets preserve the host session can retain physical-input
latches and queued release/close events explicitly.

Wrap each startup preset setting change in `phoneemu.startup_settings.apply_setting`.
Use the yielded flag to skip writes for matching values and keep the scope
open until the device accepts the write. A setting backed by several records
can use one scope with the combined values. The scope formats the console
report after the operation succeeds.

## Validation history

These records retain the implementation checkpoints and their original scopes.
They are not a new run of the current checkout. Source/module/support-file
counts and executable hashes refer to the packages built at each checkpoint;
separate focused selections are not summed into a full-suite result.

### Shared NVRAM controls and startup placement, 2026-10-25

All three adapters expose the same Import/Export/Reset NVRAM controls. The
[portable NVRAM guide](nvram.md) records their data/configuration boundary and
device integration validation. Storage reset keeps its explicit confirmation;
import and export use the platform file dialogs and retain the active phone
when cancelled.

A native Windows placement probe used synthetic, read-only LCD/keypad fixtures
with the shared renderer. The selected monitor's taskbar-free work area was
1280×680 at `(0, 0)`; conservative client limits were 1216×568. Each phone
selected Auto 2×, with these measured outer window rectangles:

| Device | Left, top | Right, bottom |
| --- | --- | --- |
| LG W5200 | 324, 30 | 956, 627 |
| Alcatel OT-715 | 340, 69 | 940, 588 |
| Alcatel OT-756 | 324, 47 | 956, 609 |

All windows, title bars, controls and the shared Reset NVRAM confirmation fit
inside that work area. This historical probe used the monitor under the pointer,
excluded its taskbar and reserved 64 horizontal/112 vertical pixels for window
frames and desktop clearance. The current Windows fit measures the actual
frame/title insets, subtracts only those from the taskbar-free work area and
centers the complete outer window. Other platforms or unavailable monitor/frame queries
use conservative desktop bounds. Only initial placement is centered;
subsequent layout changes retain the user's window position. This is host
presentation evidence, not original-firmware boot or native menu acceptance.

The fixed 112-pixel reserve could unnecessarily reduce OT-756 from 3× to 2× on
a 1280×680 work area: its 3× client needs 616 pixels of height. For
8/31/8/8-pixel left/top/right/bottom frame permits 641 client pixels, so 3× fits
with its 655-pixel outer height. At the exact 655-pixel work-area boundary 3×
still fits; one pixel less selects 2×. These calculations include the keypad,
menus, status and footer. No DPI-awareness setting, handset controls or saved
user scale preference is changed.

Focused placement, shared window, emulation controls, LG host UI and OT-715
window checks pass **162/0 failures/0 skips**. An actual hidden Windows SDL
fixture also selects OT-756 3× on this host, with client 744×616 and outer bounds
`(260,12)..(1020,667)`, wholly inside 1280×680. Its actual frame insets are
8/31/8/8; Windows reports 150% monitor scaling and the process retains its
existing 96-DPI logical coordinates. No firmware, guest input or visible window
is used for that host probe.

Ignored evidence is under `artifacts/shared/auto-scale-fit/`:
`focused-002.xml` SHA-256
`101ebd530e3e9cd11f78688d17434e12be16529ea6543223fc1d27cee8ecd60c`,
and `native-hidden-window.json` SHA-256
`a9737020a2c163914539bdc4afd348bb6e0e486d45cdb32f2ec27f64aa4fe76e`.
The first focused selection retains 68 passes and one stale NVRAM-test failure;
unchanged HEAD reproduces it, and the separate fixture-only menu-routing repair
passes before the final 162-case selection. Full firmware regression remains a
separate final gate.

### Host-control and Personal-key checks, 2026-10-06

The File-menu handoff correction passed 117 focused cases with two Windows
symlink-privilege skips; complete regression was recorded separately.

The removal and full-width Personal control passed 216 focused host UI/input
tests, including checks that OT-715's former volume shortcuts produce no matrix
transitions and LG's dedicated volume mappings remain intact.
Debug and Release were rebuilt and installed; staged/installed runtime self-tests
and four bounded package UI runs (both phones in both builds) passed. Private
evidence is under `artifacts/shared/ot-volume-cleanup-20261006/`; this is a
focused host-control check, not another complete native boot/game regression.

The earlier October 6 volume/Personal-key addition passed 390 focused
UI/configuration/input tests with both
external firmware images available, including original OT-715 scanner/translation
and LG input firmware tests. Minimum and large layouts were visually reviewed;
labels fit, keypad margins are equal, and controls stay clear of the LCD/status
area. The Help support link label is **ROMphonix Club Discord server**.
Debug and Release were rebuilt and installed through the preserving merge
workflow; both staged and installed runtime self-tests passed. Current native
Personal-key consumption is recorded with the
[OT-715 key evidence](../devices/alcatel-ot715/ot715-special-keys.md).

### Help and language-guide checks, 2026-10-06

The Help/Latin update passed 191 focused host-window, device-registry and AT-menu
checks with no skips. These cover explicit browser actions and failures,
About input isolation, future-device discovery, menu bounds and scrolling.
Package metadata resolves the same version as About. Scale-1 captures of both
phone wrappers were visually inspected; private screenshots are under each
device's `artifacts/devices/<machine-id>/help-menu-20261006/`, with shared test
logs and the rendering helper in `artifacts/shared/help-menu-20261006/`.
This is host UI validation, not a fresh firmware boot or a full-suite result.
Debug and Release rebuilds passed staged/installed runtime self-tests. Final
package audits matched 147 compiled source modules and 218 bundled support files;
existing user firmware/storage/state hashes remain unchanged.

### Font and AT follow-up checks, 2026-10-06

The font/window/UI selection passed **159 tests, no skips**. Tests cover
surface dimensions including descenders and empty text, blended transparency,
opaque backgrounds, the built-in and matched AT monospace fonts, the bounded
cache and independently mutable output.
Scale-1 Interface/About/keypad captures for both phones show unchanged geometry
and byte-identical guest LCD crops. Private comparisons are under
`artifacts/shared/font-review-20261006/`. These are host-rendering checks, not
fresh native boot measurements or claims of whole-phone speed improvements.

A separate cable/shared-window/AT selection passed **394 tests, no skips**,
including both devices' original firmware AT replies through TCP, the graphical
console and process pipes. This selection retained native cable resets and
in-flight serial save-state checks; it did not rerun the broad boot/game/settings
milestones. Logs and final captures are ignored under
`artifacts/shared/cable-font-fix-20261006/`.

Debug and Release were rebuilt and installed in the normal `dist` folders;
both staged and installed runtime self-tests passed. Four installed-package
native AT exchanges and four bounded graphical firmware runs passed, covering
both phones in both builds. These use isolated private storage and external
images, not user saves or embedded firmware. Final static package audits verify
the compiled source and bundled documentation against the checkout and check
the protected user firmware/storage/state hashes.

### Notice, rotation and package checks, 2026-10-06

The notice/rotation/window/action/font/startup-host/session/package selection
passed **604 tests, with four Windows symlink-privilege skips and no failures**
in 56.77 seconds. Both external firmware paths were available. This is one
affected-source run, not a full repository suite. Notice tests use injected host-monotonic
timestamps rather than real sleeps and cover deadline replacement, persistent
faults, unchanged-frame expiry, single repaint, retained status, reset/disposal,
guest-input ownership and notice bounds for both phones. This is still host
contract validation rather than a fresh
complete native boot/game run. Private logs are under
`artifacts/shared/display-rotation-20261006/final-host-complete.log`; native and
package results are separate.

Debug and Release were rebuilt and installed on 2026-10-06 through
`scripts/build.ps1`; all four staged/installed runtime self-tests passed.
Archive inspection matched all **154 project Python modules** to the final
source, with Debug/Release optimization accounted for, and matched **224 support
files** plus the unchanged native helper. All five pre-existing installed
firmware/save files retain their hashes. The clean packages contain no supplied
firmware, phone saves or reference recordings; their six bundled pygame demo
WAVs match the installed dependency assets. Package evidence is ignored under
`artifacts/shared/display-rotation-20261006/`.

All four installed-package firmware window smokes passed with deterministic
timing, SDL dummy output, a clockwise 90-degree host rotation and fresh isolated
phone storage. LG Debug/Release each completed exactly 400 quanta with native
first/nonblank-frame, key-received and frame-after-key evidence; the intentional
budget exit was 2. OT-715 Debug/Release each reached its original first framebuffer
write after 3,644 quanta and exited 0 at the requested milestone. Actual host
window construction appears in every trace, with no traps or failed assertions;
both external firmware hashes remain unchanged. These are bounded package
smokes, not new complete boot/game/persistence or audible-audio runs.

The shared rotation update passes **299 focused host-window, input and device
contract tests, with no skips**, including all four quarter-turns for both
bundled phones. These prove the delivered native direction, button highlight,
keyboard/mouse ownership, releases during rotation, focus and snapshots,
pending release across OT-715 rebind, non-direction contacts and host-menu
navigation. A future-phone fixture uses opaque names/codes, and an LG custom
binding distinguishes logical direction from an aliased numeric code. Private
logs are under `artifacts/shared/display-rotation-20261006/`. These are host
input/presentation checks; native firmware and package runs are reported
separately.

### Menu and language-guide checks, 2026-10-05

The separate SIM menu and shorter language guides passed **116 focused UI
checks**, with no skips or failures, in 5.04 seconds on 2026-10-05. This covers
mouse and keyboard card actions, availability and capability gating, F9,
restart/rebind latches, shared and LG input ownership, existing save-state
shortcuts and missing-guide handling. Hidden SDL captures show the new SIM,
Phone and language views at the minimum host layouts for both devices; text fits
and the guides send no guest input. OT-715's digit 6/4 shortcut proof uses original
restored menu checkpoints; see [OT-715 language instructions](../devices/alcatel-ot715/language-instructions.md).
Evidence is ignored under `artifacts/shared/menu-guides-20261005/`. These focused
checks are separate from the final full-suite and packaged-device validation.
An additional LG/shared display and typing selection passed 123 component checks
with no skips in 1.89 seconds; it does not claim a new LG firmware boot.

The earlier three-group menu-bar update passed **320 focused checks**, with **five explicit skips**:
two Windows symlink-privilege checks and three external-firmware smokes in the
selection without firmware environment variables. This covers original keypad
ownership, host-only guides, global opt-in typing, cancelled/failed ROM selection,
storage/cleanup before launching another ROM, and stopping input after closing.
Native firmware validation and package results are recorded separately in
[current status](../devices/alcatel-ot715/OT715_STATUS.md). Hidden SDL visual checks used an original
OT-715 home capture and an explicitly blank LG layout fixture; menu/guide text fits
and the OT-715 C/Phone contacts remain on the Down row. Captures are ignored under
`artifacts/shared/menu-bar-20261005/`.

The complete source suite at the menu checkpoint subsequently passed **4,897 tests**, with 25
explicit skips and no failures, with both external firmware paths available.
Fresh debug/release packages match all 127 source modules and 197 support files,
including both guides and the working packaged Tcl/Tk 9 runtime. Six bounded
firmware package smokes and three runtime self-tests passed. Debug was installed;
release used `-NoInstall` to retain the user's running session. See the separate
[earlier validation and package evidence](../devices/alcatel-ot715/ot715-boot-measurement.md#earlier-published-source-validation-before-the-asynchronous-audit)
for exact scope, hashes, skipped checks and live-capture exceptions.

### Earlier shared-window extraction checkpoints

The following records describe earlier implementation checkpoints.

On 2026-09-27, **174 shared-window and LG host/display/session tests passed,
without skips**, using the external LG firmware where required. The same
native-frame LG screenshot is byte-for-byte identical before and after the
extraction (`artifacts/devices/lg-w5200/ot715-shared-ui-lg-before.png` and `-after.png`, 616×526).
Generic capability tests also instantiate a separate fixture phone with
opaque key identifiers, different geometry and a reduced menu.

The earlier OT-715 window/CLI/display/LCD/reset/SIM/native-keypad/startup-resource
selection passed **282 tests**, with **two existing Windows symlink-privilege
checks skipped**. Its tests cover the OK/C/Phone labels, original contact
translation, independent key ownership, reset latches, pixel bounds, shared
menu/footer and display-failure cleanup. The full LG firmware regression was
not repeated for each UI increment; the preceding full checkpoint remains
documented in [status](../devices/alcatel-ot715/OT715_STATUS.md).

The historical debug and release packages from production commit `ca241cc` pass source
identity checks for all 106 embedded project modules, native helper ABI/export
checks and staged/installed runtime self-tests. Each also opens the shared OT-715
window under SDL's dummy driver and reaches the native Thumb bootstrap,
preserves strict OT-715 diagnostics, and passes a bounded LG display/input run.
All 22 installed input/save/capture files at that checkpoint retained their prebuild hashes.
Clean package audits exclude supplied firmware, references and runtime captures.

| Executable | SHA256 |
| --- | --- |
| Debug | `4fa4182f2e4c53fff9f14d413967da1d07b0f711da0ad2ac2ae6b65b00d4de5b` |
| Release | `9c6608936a5ba0918b2431426e73d5618927ca38d621be9800d5f6c0a58be83a` |

Detailed package evidence is local to
`artifacts/shared/unified-phone-ui-package-checkpoint.json`; build outputs and
firmware remain outside commits.

See [OT-715 controls and evidence](../devices/alcatel-ot715/ot715-host-window.md),
[LG controls](../devices/lg-w5200/controls.md) and [architecture](architecture.md).
