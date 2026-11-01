# Native keypad and UI observation points

## Confidence and accepted scope

Matrix access widths and callback indexing are CONFIRMED from raw instructions.
Phone labels are STRONG INFERENCE from the firmware's own factory keypad test.
Host SDL contact ownership is tested. A running original-firmware key callback
followed by a changed frame is **not accepted** while secure boot is incomplete.

The firmware installs its own keymap through RAM42DD8; no table is prefilled.
Factory test label pointers at ROM08276620 (copied to RAM82DC) pair with key
codes at082562D0. Original0818D10C finds the key code and updates its grid;
080E12B8 draws the corresponding label.

| Label | Firmware code | First physical matrix contact |
| --- | ---: | ---: |
| LSK / RSK | 10 / 11 | 7 / 21 |
| Left / Right | 14 / 15 | 16 / 3 |
| OK | 20 | 18 |
| Send / End | 16 / 17 | 14 / 17 |
| Star | 18 | 15 |
| 1 / 2 / 3 | 1 / 2 / 3 | 11 / 4 / 25 |
| 4 / 5 / 6 | 4 / 5 / 6 | 10 / 1 / 22 |
| 7 / 8 / 9 | 7 / 8 / 9 | 9 / 2 / 23 |
| 0 | 0 | 0 |

Up12, Down13 and Hash19 have no matching physical contact in the supplied
matrix. Codes21/22 remain unlabeled. The host does not invent those bindings.
The separate boot power marker is logical23/contact6, derived from native
table[40] and tested by the original boot-cause function.

## Required native transition chain

Active-low halfword banks are80110004/08/0C. Physical edges queue logical source8
only after the executed inverse IRQ map is verified; native hardware line7 then
enters the real vector40000D78 when CPSR.I permits. The firmware owns its
handler, deferred work, matrix comparisons and messages.

Original08030AD0 loads signed halfword kind/code at event offsets4/6 and calls
0801EFD8. That dispatcher stores code/kind at RAM712BE/712C0 and selects the
callback at7132C+16*code+4*kind. Original0801F0AA is `BLX r4`; the observer
asserts that its actual handler matches the native table.

For OK, down/up slots are7146C/71470. For LSK they are713CC/713D0. Future
acceptance must pair a physical host down/up with those executed callbacks
and a different original frame. A synthetic SDL event, controlled unmasking
test, host-button highlight or automatic boot contact alone cannot pass.
