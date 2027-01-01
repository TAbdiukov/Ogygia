# OT-756 registered-key feedback

A held key starts with the ordinary blue keypad highlight. When the phone's
native key router receives its press, that key turns green with a bright
outline and a check mark. This redraw does not wait for a new LCD frame.
Release the key when the green indication appears; the phone can render its
response later.

The highlight clears on host release, including while an existing minimum
guest hold is still paced. It also clears on native release, focus loss, menu
entry, phone stop, reboot, state load and window close. Multiple host bindings
for one contact keep their acknowledgement until the final owner releases.
Rotated D-pad buttons follow the corresponding native contact.

## Observation boundary

A window-local observer watches the original Thumb key router at
`0x03B4C0EC` in SVC state. Register R0 carries the logical key and R1 carries
press `0x1680` or release `0x1684`. Only a currently held host contact can gain
the indication. Snapshot `0x1682` and repeat-candidate `0x1683` messages do not
count as a press. The observer verifies the supported immutable firmware and
original router bytes. It owns one sparse code hook and no guest fields or
saved state. Unavailable observation leaves the ordinary press highlight.

The indication means the native key router received the contact. Client masks,
application handling and rendering continue through the original firmware.
[Native keypad evidence](keypad-evidence.md#original-scan-messages-and-client-filtering)

## Headless verification

On 1 January 2027, a continuation of the supported TH42V-3EALRU1 image used
the same stock-NOR Home save as the [view-name check](view-names.md).
The saved counter was 93,561. A single public Select contact reached the
original router at quantum 93,565 with instruction width 2 and event `0x1680`.
The observer reported Select registered after that quantum, at counter 93,566.
Host release immediately cleared it. The native release receipt `0x1684`
arrived at quantum 93,571. After 500 further quanta the active view was the
native main menu, 264.

Read-only hooks immediately before and after the observer confirmed identical
full CPU contexts at both receipts. The observer added no machine fields.
The probe and report remain external at `C:\captures\ogygia-key-feedback`.
Controlled regression tests cover guarded receipt classification, save-state
exclusion, repaint without LCD progress, keyboard/mouse releases, minimum-hold
pacing, multiple owners, rotation and cleanup/replacement boundaries.
