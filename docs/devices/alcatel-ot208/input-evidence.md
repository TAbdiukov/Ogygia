# Native keypad and UI observation points

## Current unlocked evidence, 2026-11-03

**CONFIRMED:** matrix contacts, driver codes and MMI UI codes are separate
namespaces. The unlocked host bindings now compose all three native tables;
the earlier direct driver-code/factory-label comparison was incorrect.
See [the complete mapping evidence](unlocked-keypad-mapping.md).

| Label | MMI UI code | Driver code | Selected matrix contact |
| --- | ---: | ---: | ---: |
| LSK / RSK | 10 / 11 | 20 / 21 | 18 / 24 |
| Up / Down | 12 / 13 | 14 / 15 | 16 / 3 |
| Left / Right | 14 / 15 | 16 / 17 | 14 / 17 |
| Send / End | 16 / 17 | 22 / 23 | 8 / 6 |
| Star / Hash | 18 / 19 | 10 / 11 | 7 / 21 |
| OK | 20 | 18 | 15 |
| 1 / 2 / 3 | 1 / 2 / 3 | 1 / 2 / 3 | 11 / 4 / 25 |
| 4 / 5 / 6 | 4 / 5 / 6 | 4 / 5 / 6 | 10 / 1 / 22 |
| 7 / 8 / 9 | 7 / 8 / 9 | 7 / 8 / 9 | 9 / 2 / 23 |
| 0 | 0 | 0 | 0 |

Driver23 has contacts6,13,20,27,34. The host selects the already exercised
boot-power contact6 for End. The firmware still installs and uses its own
matrix map; the host supplies only contact edges.

The normal [shared host window](shared-host-window.md) uses F5/F6 for LSK/RSK,
F7/F8 for Star/Hash, Return or keypad Enter for OK, all four arrows for
navigation, F10/F11 for Send/End and Escape for End. F2/F3/F4 belong to common
save-state controls and never emit phone contacts. Digits retain their native
contacts, and every label also has a mouse button. The separate historical
`OT208Window`/physical probe retain F1/F2 softkeys and F3/F4 Star/Hash for
reproducibility. The original variant preserves its historical contacts;
normal locked-image launches remain limited to the startup logo. These
unlocked findings do not establish corrected original-image labels.

## Native transition chain

Active-low H16 matrix banks are80110004/08/0C. Physical edges queue source8
only after the executed inverse IRQ map is verified; hardware line7 then
enters the real vector40000D78 when CPSR.I permits. Firmware owns the handler,
deferred work, matrix comparisons and messages.

The matrix map pointer at42DD8 selects driver codes. Unlocked08039304/0803935C
then indexes the eight-byte KeyInfo rows at082535CC and writes the translated
UI code into the native event. Unlocked08030BDC loads signed H16 kind/code
at event offsets4/6 and calls0801F0E4. The dispatcher stores those fields at
712BE/712C0 and selects7132C+16*code+4*kind;0801F1B6 calls the actual handler.
The observer checks that handler against the native callback table.

For OK20, down/up slots are7146C/71470. For LSK10 they are713CC/713D0.
Contact7 instead translates driver10 to UI18, Star. It reached native handler
08027EC1, kind1, at CPU195393952 and changed the firmware display from no-SIM
standby to number-entry screen36ED. This was an internal headless contact
test, not a physical host key. The original pixels were rendered by firmware;
no semantic key message, callback or UI drawing was injected.

Physical host-key acceptance still requires an actual host down/up, its
executed native callback and a changed native frame. Dummy SDL events,
controlled unmasking, button highlighting and the automatic boot contact do
not satisfy that acceptance test. All current development remains headless;
desktop and cursor control are disabled.

## Historical correction and validation

The old inference labelled contacts7/21 as LSK/RSK,15 as Star and18 as OK,
and reported no Up/Down/Hash contacts. It compared raw driver values directly
with UI-code labels, skipping KeyInfo. The unlocked binary and executed Star
route disprove those conclusions. Earlier captures retain their real contact,
ring and IRQ observations; their LSK interpretation is superseded.

64 original/unlocked window checks pass with zero skips. They use dummy SDL
for contact ownership, repeats, release/focus handling, variant selection and
layout, plus the external unlocked image to verify every button against all
three native tables. They are not a physical input acceptance run.
