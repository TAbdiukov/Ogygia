# OT-715 local test SIM controls

The OT-715 path has an optional synthetic local SIM with a built-in test provider
identity. The card supplies subscriber files and card protocol responses; it
does not provide GSM calls, network registration or a radio connection.

The dashboard inserts the local test SIM by default. Choose **Absent** under
**Launch settings… → Local test SIM** to start without it.

To start with the card inserted from the command line:

```powershell
ogygia-release.exe "phone.dat" --sim
```

`--no-sim` explicitly starts without it. With neither flag, the OT profile's
`sim_inserted` setting applies; its default is `false`. `--operator-name Test`
overrides the built-in `sim_operator_name`. Names must contain 1–16 printable
ASCII characters, without percent signs. These flags are parsed by the selected
OT machine; LG retains its existing controls and profile.

In the OT window, **F9** inserts or ejects the card **and reboots the phone**.
The title shows the current action and reports the reboot. Repeated
key-down events cannot repeatedly reboot the phone. F9 does not generate a
phone keypad event or draw a replacement SIM dialog over the original display.
The same host window and event queue survive the reboot. Held F9 remains
suppressed until release or focus loss, while contacts on the retired phone are released.

The complete firmware reset executes again. The existing C300 endpoint receives
the card, asserts only IRQ source 8 and advances with the existing device tick.
Insertion alone supplies no ATR, callback or firmware-ready flag: the native
driver must perform its reset sequence. Card-detect wiring for a live insertion
after an earlier failed probe remains unknown, which is why the host action
restarts instead of asserting an invented hotplug event.

Committed NOR bytes survive the restart, including changes held in memory when
the NVRAM file is read-only. `--fresh-nvram` applies only to the initial boot;
F9 does not erase saved settings. An unfinished peripheral transaction is
abandoned at reset rather than completed early. Capture numbering continues.
The local card's files, PIN configuration and retry count survive this phone
restart; its protocol/PIN-verification session starts again. The card files
currently have no separate persistent file across emulator process restarts.

The card backend is enabled only in OT compatibility mode. Combining `--sim`
with `--no-factory-resource-fallback` fails explicitly; it never silently enables
HLE. Strict mode exposes no local card control. The shared card-protocol class
was moved unchanged from the LG implementation; the two phones retain separate
serial hardware, IRQs, firmware callbacks and host controls.

Focused integration checks cover CLI/profile precedence, original reset/vector
execution, strict mode, source-8 wiring, device advancement, F9 press/repeat
handling, yielding before another guest instruction, committed NOR preservation
in writable/read-only modes, capture numbering, card-file ownership and save
failure. These checks establish the host/card boundary; successful original
SIM initialization and menu behavior must be established by native-driver and
full-boot tests, not inferred from card insertion or these host-control checks.

The integrated September 27 reset now establishes that distinction: the
original UI query at tick 12188 returns success with presence byte 1. By tick
16248 the native driver has completed 106 card transactions, including the
configured provider name, IMSI and all five SMS and phonebook records. The firmware's
provider and SIM manager both reach state 1 without host-written readiness
flags. This proves native recognition of the inserted card; an interactive
menu is still a separate bring-up milestone. See [serial evidence](ot715-sim-serial.md).
