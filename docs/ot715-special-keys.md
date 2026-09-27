# OT-715 special keypad contacts

Evidence is from the external raw image with SHA256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The Hex-Rays listing helps locate consumers, but the following values and
branches are checked against original Thumb instructions and tables.
All logical and UI codes in the table are decimal.

| Contact (drive, sense) | Logical code | UI code | Game action | Interpretation |
| --- | --- | --- | --- | --- |
| `(0, 4)` | 15 | 12 | 0 | Ordinary contact; end-key label unconfirmed |
| `(1, 4)` | 18 | 13 | 7 | Existing Select/confirm |
| `(2, 4)` | 16 | 14 | 1 | Back, confirmed in the native SMS menu; text deletion untested |
| `(3, 4)` | 24 | 15 | 0 | Ordinary contact; send-key label unconfirmed |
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

A fresh original-firmware boot with the local NTS SIM entered the SMS
submenu through physical Select presses. Pressing only contact `(2, 4)`
at tick20691 reached original logical dispatch `03C0A940` at tick20698
with `R0=16`, `R1=1680` hex. The original UI consumer `03DF0E86` ran at
tick20699 with translated `R0=14`, event kind `R4=1` and `R2=16`.
The release reached the same consumer at tick20759 with `R0=14`, `R4=0`.
The displayed SMS submenu returned to the SMS carousel by tick21505.
The original key-tone lifecycle completed, no trap occurred, and protected
NOR bytes stayed unchanged. This confirms **Back navigation**, without
establishing text deletion or any End/Send/Power behavior.

Local captures are in ignored `artifacts/ot715-host-ui-milestones`:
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
Thumb states. Physical labels for End,
Send and runtime Power remain unknown; no corresponding named keys or
host bindings are added on the basis of the table alone.
