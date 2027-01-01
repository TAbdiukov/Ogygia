# OT-756 native view names

The host window gauges, Home initialization notice and headless WAP campaign
progress use these aliases. Numeric view IDs remain available for diagnostics.
Other views retain their numeric identifiers.

| Native view | Host alias | Meaning |
| --- | --- | --- |
| 27 (`0x001B`) | Home (static) | Home with a still-image background |
| 28 (`0x001C`) | Home (animated) | Home with the GIF background route |
| 264 (`0x0108`) | Main menu (12 items) | The phone's twelve-icon main menu |
| 172 (`0x00AC`) | Contacts | Initial directory after confirming the main menu's default fifth item |

Contacts names the initial directory view. The verified inserted-SIM route
shows **SIM directory** and an empty-directory message. This alias does not
identify every phonebook submenu. Main menu keeps its name when selection
changes; its highlighted item is separate from the view identifier.

The Home route names follow the recorded
[handset observation](u4-runbook.md#stages-and-timeouts) and
[Home initializer evidence](console-progress.md). The active view comes from
the top of the native GUI stack, rather than its temporary working cursor.
[GUI context](native-home-context.md)

## Native menu and Contacts check

A headless continuation on 1 January 2027 used the supported external
TH42V-3EALRU1 firmware and an unmodified Home save at quantum 93,561.
The save SHA-256 is
`ef428f20d3ed827eed5b54288aae074fdb4fd28db9f8e644d343d93bc2abc91f`.
The runtime profile retained stock NOR timing (`fast_nor=false`). No desktop
input was used. Two released Select contacts followed the ordinary keypad
route; no D-pad contact changed the default selection.

| Observation | Quantum | Native view |
| --- | ---: | ---: |
| Home after 20 warm-up quanta | 93,581 | 27 |
| First Select press / release receipt (`0x1680` / `0x1684`) | 93,585 / 93,589 | — |
| Main menu header installed | 93,638 | 264 |
| Menu capture after 1,000 stable quanta | 94,638 | 264 |
| Second Select press / release receipt | 94,641 / 94,645 | — |
| Contacts header installed | 94,787 | 172 |
| Contacts capture after 1,000 stable quanta | 95,787 | 172 |

The captures visibly show the twelve-icon **Directory** menu with its center
item selected, then **SIM directory**. Their native RGB SHA-256 values are
`fbc3bc75952f4673026d60b5e033acc26b382bea977c59c4cea9f56b0b54e84c`
and `07de90ac129f9427df5e219b225a200f201be0b638b2ee3a9eb5fa7086d4c948`.
The probe, report and PNG captures remain external at
`C:\captures\ogygia-view-aliases`. This establishes the observed menu-to-Contacts
route; the aliases are host presentation and change no guest state.
