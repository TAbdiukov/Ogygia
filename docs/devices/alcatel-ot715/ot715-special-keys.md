# OT-715 special keypad contacts

Evidence is from the external raw image with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The Hex-Rays listing helps locate consumers, but the following values and
branches are checked against original Thumb instructions and tables.
All logical and UI codes in the table are decimal.

| Contact (drive, sense) | Logical code | UI code | Game action | Interpretation |
| --- | --- | --- | --- | --- |
| `(0, 4)` | 15 | 12 | 0 | Phone-symbol correspondence is a STRONG INFERENCE; firmware owns the action |
| `(1, 4)` | 18 | 13 | 7 | Handset label OK; internal name `select` |
| `(2, 4)` | 16 | 14 | 1 | Handset label C; internal name `back`; native menu return confirmed |
| `(3, 4)` | 24 | 15 | 0 | Configurable shortcut path; physical identity unconfirmed |
| `(4, 0)` | 25 | 12 | 0 | Separately queried startup contact; runtime power input unconfirmed |

## Confirmed original execution

The 25-byte table at physical `03C46F7E` (file offset `246F7E`) is five
sense rows by five drive columns. Row four is `0F 12 10 18 FF`; the
startup contact is row zero, column four (`19` hex). The drive mask table
at `03C46F79` is `1E 1D 1B 17 0F`.

Original scanner `03C0A656` scans drives three through zero. Drive three
with sense four skips the two-phase joystick check and creates an ordinary
key event, as do the other row-four contacts. Original `03C0A628` receives
the sense and drive; `03C0A8FA..03C0A908` uses those coordinates to load
the logical code. The generic UI translator `03DF0D70` uses the 21 pairs
at `03E00068`. Game translator `03EE8A9E` independently returns action one
for logical16 and seven for logical18. Action one alone is insufficient
to name a physical key or claim navigation.

The startup contact requires a different path. The normal scanner never
selects drive four; original event decoder `03C0A91A` also treats logical25
specially. The existing [startup resource](ot715-startup-key-resource.md)
and startup-power policy query this contact through original `03C0A9A4`.
Its UI code happens to equal logical15's translated code. That does not
establish an interchangeable electrical path or justify runtime power HLE.

## Native menu confirmation

A fresh original-firmware boot with the local test SIM entered the SMS
submenu through physical Select presses. Pressing only contact `(2, 4)`
at tick20691 reached original logical dispatch `03C0A940` at tick20698
with `R0=16`, `R1=1680` hex. The original UI consumer `03DF0E86` ran at
tick20699 with translated `R0=14`, event kind `R4=1` and `R2=16`.
The release reached the same consumer at tick20759 with `R0=14`, `R4=0`.
The displayed SMS submenu returned to the SMS carousel by tick21505.
The original key-tone lifecycle completed, no trap occurred, and protected
NOR bytes stayed unchanged. This confirms **Back navigation**, without
establishing text deletion or any End/Send/Power behavior.

Local captures are in ignored `artifacts/devices/alcatel-ot715/ot715-host-ui-milestones`:
`back-contact-native-events.json`, `back-contact-before.png`, and
`back-contact-released.png`, with per-stage summaries. They contain runtime
evidence and are not committed firmware or replacement UI assets.

`Keypad` therefore exposes `back` as this one ordinary contact. It follows
the existing physical press/release, IRQ2 and native scan path; it does not
inject a UI code, event packet, callback or menu transition.

## Scope and validation

No LG key code, host GUI behavior, firmware bytes or UI state supplies these
translations. `tests/test_ot715_keypad_firmware.py` executes the external
scanner, event-table lookup, generic UI translator and game translator for
the three additional ordinary contacts, checks release, and verifies that
the startup contact does not create an ordinary scanned event. The focused
external run passed **71 tests with no skips** across the keypad and
startup-key resource files. The named Back key is also covered by the
original scanner and IRQ2 handler/exception-return tests in both ARM and
Thumb states. The later Phone addition extends those tests through the same
original scan and IRQ paths: 58 cases passed, and the one host focus-loss
case passed after its assertion was migrated to the shared window keymap
API (59 total, no skips). Separate End, Send and runtime Power mappings
remain unestablished.

## Handset labels and the remaining contact

The user's handset description establishes a joystick center labeled **OK**,
a **C** key to its left, and one combined colored phone-symbol key to its
right. Host labels use that evidence; internal `select` and `back` names
remain compatible with existing input scripts. C's confirmed menu behavior
is return/back. Text deletion remains untested and is never implemented by
the host: the same physical contact reaches the original view's callback.

`phone` exposes `(0, 4)` / logical15 as a **STRONG INFERENCE** of handset
correspondence. The contact, scan result and UI translation are confirmed;
its correspondence to the printed phone symbol is inferred from the user's
description and the distinct native paths below. This does not establish
separate Send/End contacts, a power-on/off gesture, or successful calls.
No call, hangup, radio, network or power HLE is introduced.

Additional binary evidence follows the native event path beyond the key
translator. `03DF1184` and its table at `03E0002C` produce paired event bytes
7/8 for UI12, 11/12 for UI14 and 22/23 for UI15. `03DF0B8A` writes packet
event `6100` hex and category60. Native `03DC3768` and `03DC29C2` use the
category tables at `03DF7CDC`, `03DF7EC6`, and `03DF7EE6` to obtain global
UI event IDs 9/10, 13/14 and 24/25 respectively. These are paired input
events; their complete short/long timing policy is not established here.

The captured real menu state retains inherited context2, view19 hex.
Native `03DC2076` resolves its original callback tables as follows:

| Contact | Global UI event | Native callback and next action |
| --- | --- | --- |
| logical15 | 9 | `03D80BFA` → `03D80254`; requests context4/view119 when its state byte at `+3E` equals one |
| logical15 | 10 | `03D80BF2` → `03D80236`; requests context4/view116 under the same condition |
| logical24 | 24 | `03D80C2E` → `03D808CC`; reads setting `6260` hex with `03DDA14C`, then calls `03D806D4` |
| logical24 | 25 | `03D80C36` → `03D808F0`; reads setting `6261` hex, then calls `03D806D4` |

`03D806D4` selects among twenty shortcut actions. This makes logical24 a
poor basis for a guessed Send/End key. It is now exposed as **Personal key**,
following the Alcatel user manual's configurable short/long shortcut label;
the original `(3,4)` contact and setting consumers are unchanged.
The host label is now **Personal**, in a button spanning all three keypad columns.
The user reports no separate Personal button on their handset; correspondence
to a physical control or handset variant remains unresolved.
October 6 validation from a current-version Home checkpoint reached logical24,
UI15, original short callback `03D80C2E`, consumer `03D808CC` and selector
`03D806D4` with action13. Original release completed without a trap and
protected NOR was unchanged. This verifies native shortcut consumption, not
completion of its destination application. Private evidence is under
`artifacts/devices/alcatel-ot715/volume-controls-20261006/native/personal/`.
Views119/116 initialize through `03D58F98` and
`03D58422`. They build record-selection/list interfaces using classes10/11,
`03DCF526`, `03DCF754`, and `03DC6894`; `03DCF754` reads the retained-selection
settings `6259`/`625B` hex. Their exact displayed titles and call/hangup
semantics remain unverified, so the host uses the neutral name Phone.

The C listing locates these relationships (`sub_3380254`, `sub_3380236`,
`sub_33808CC`, `sub_33808F0`, `sub_3358F98`, `sub_3358422`). Raw instructions
take precedence: for example, the listing folds the class argument of
`sub_3358F98` to `FFFF`, while original `03D58FC4`/`03D58FD0` load the
actual halfword at `0309C8AA`. The listing's `MEMORY[3D]` conditions likewise
do not preserve the native base-pointer load and `+3E` byte access.
