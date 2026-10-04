# Shared phone host window

Both phone profiles use `phoneemu.window.SharedPhoneWindow`, extracted from
the existing W5200 pygame interface. It owns the LCD layout, keypad buttons,
toolbar, Emulation menu, integer scaling and the “With 🩶 by Tim Abdiukov”
footer. The heart is drawn as a small gray symbol so it does not depend on an
installed emoji font. Phone menus and applications still render through
original firmware; the host controls never enter LCD captures.

## Per-phone definition

An immutable `PhoneWindowSpec` supplies the title, keypad rows and printed
labels, keymap factory, scale validation and supported toolbar/menu items.
Blank keypad cells are allowed. Optional splash, help text and keypad sizing
let a phone adjust its presentation without copying the renderer.

The W5200 wrapper supplies its existing scancode bindings, accessories,
two-screen descriptors and LG startup animation. Its Emulation menu retains
secondary-screen visibility, scale, direct typing, AT I/O and numpad layout.
The Delete NVRAM confirmation, Reset and SIM controls retain their session
contracts. Neither LG firmware key codes nor the LG splash live in the shell.

The OT-715 adapter supplies its single evolving LCD descriptor, configurable
numpad arrangement and physical matrix contacts. Its menu exposes scale; its
toolbar exposes Reset and SIM. Unsupported typing, AT I/O, secondary display
and erase controls are omitted. The adapter preserves keyboard/mouse ownership
when two host inputs hold the same phone key, and translates restart requests
to the OT session. The confirmed OK and C contacts retain their existing
diagnostic names `select` and `back`; labels do not change firmware behavior.

Both phones default to the Phone numpad arrangement and offer Original in
Emulation. Rotation buttons below the LCD are hidden by default for every
phone; the menu or editable host settings can enable them. Rotation turns only
the displayed host image and retains the firmware framebuffer, dimensions,
pixels and native captures. Host settings express clockwise degrees 0/90/180/270.

F2 saves, F3 cycles slots 1–5 and F4 loads. The same actions and selected slot
are available through the shared window. Phone/Call is F10; LG's right softkey
is F11. Host shortcuts never emit phone contacts. See
[host preferences](device-contracts.md) and [save states](save-states.md).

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

## Validation

On 2026-09-27, **174 shared-window and LG host/display/session tests passed,
without skips**, using the external LG firmware where required. The same
native-frame LG screenshot is byte-for-byte identical before and after the
extraction (`artifacts/devices/lg-w5200/ot715-shared-ui-lg-before.png` and `-after.png`, 616×526).
Generic capability tests also instantiate a separate fixture phone with
opaque key identifiers, different geometry and a reduced menu.

The current OT window/CLI/display/LCD/reset/SIM/native-keypad/startup-resource
selection passed **282 tests**, with **two existing Windows symlink-privilege
checks skipped**. Its tests cover the OK/C/Phone labels, original contact
translation, independent key ownership, reset latches, pixel bounds, shared
menu/footer and display-failure cleanup. The full LG firmware regression was
not repeated for each UI increment; the preceding full checkpoint remains
documented in [status](../../OT715_STATUS.md).

Debug and release packages from production commit `ca241cc` pass source
identity checks for all 106 embedded project modules, native helper ABI/export
checks and staged/installed runtime self-tests. Each also opens the shared OT
window under SDL's dummy driver and reaches the native Thumb bootstrap,
preserves strict OT diagnostics, and passes a bounded LG display/input run.
All 22 current installed input/save/capture files retain their prebuild hashes.
Clean package audits exclude supplied firmware, references and runtime captures.

| Executable | SHA256 |
| --- | --- |
| Debug | `4fa4182f2e4c53fff9f14d413967da1d07b0f711da0ad2ac2ae6b65b00d4de5b` |
| Release | `9c6608936a5ba0918b2431426e73d5618927ca38d621be9800d5f6c0a58be83a` |

Detailed package evidence is local to
`artifacts/shared/unified-phone-ui-package-checkpoint.json`; build outputs and
firmware remain outside commits.

See [OT controls and evidence](../devices/alcatel-ot715/ot715-host-window.md),
[LG controls](../devices/lg-w5200/controls.md) and [architecture](architecture.md).
