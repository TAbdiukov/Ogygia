# Original OT-715 boot with a local SIM

The September 27 integrated run reaches the original menu using the optional
local test SIM. Rendering, menu logic, key translation, task scheduling and sound
queue production all execute the original ARM/Thumb instructions. The host
supplies the documented peripheral/HLE boundaries; it does not replace the UI.

## Final source: uninterrupted reset

The independent final run, `artifacts/devices/alcatel-ot715/ot715-final-menu-reset`, starts at the
real reset vector with a fresh NOR image, inserted local test SIM and the final
production source (`3a64fc5`). Source and native-helper hashes are checked
before/after; they are identical to the audited executable payloads. There
are no additional firmware hooks, mid-run code updates or host writes to CPU
registers/guest RAM. All progress is original execution and physical contacts.

| Native input and checkpoint | Device tick | Actual screenshot |
| --- | ---: | --- |
| Reset, before menu input | 18249 | `boot-ready.png` |
| Select held 64 ticks, released 750: Phonebook carousel | 19063 | `1-select-released.png` |
| Down held 64 ticks, released 750: SMS highlighted | 19877 | `2-down-released.png` |
| Select held 64 ticks, released 750: SMS submenu | 20691 | `3-select-released.png` |

All three frames were visually inspected. Native UI consumption is two Select
presses and one Down press; all three key-tone data/acknowledgement/stop/release/
cleanup sequences complete, with no remaining sound transaction. Final counts
are 107 card APDUs, 1,414 context switches, 109,379 GUI stores, 60,800 LCD word
writes, 37 capture opportunities and 23 changed frames. Protected NOR remains
unchanged at every checkpoint. The process exits successfully after 498.4 host
seconds. This is a full boot/navigation measurement, not a frame-rate claim.

The final packed-display SHA256 is
`878fb5c9f29684b33fd236d023b1ecbe7d781ea3761062f1f758376342daac5a`.
Per-stage CPU/device summaries and PNGs are retained in that ignored directory;
the log is `artifacts/devices/alcatel-ot715/ot715-final-menu-reset.log`. This independently confirms
**MILESTONE_INTERACTIVE_MENU** and supersedes the earlier retained-guest
qualification below. The complete menu run uses source; executable validation
separately covers identical embedded modules and packaged runtime smoke checks.

## Earlier retained-guest evidence

Use the supported external KK188451 image, default OT compatibility settings
and `--sim`. Its SHA256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
The retained integrated run and captures are under the ignored directory
`artifacts/devices/alcatel-ot715/ot715-sim-timer-reset/`. Firmware and runtime captures are not
repository inputs.

The run begins at the real reset vector. At tick 12188 the original UI service
query returns zero and writes presence byte 1; the native manager and provider
also reach state 1. By tick 16248, the original SIM driver has exchanged 106
APDUs, including configured EF-SPN data, IMSI and all five SMS and phonebook records.

At tick 16248 the run originally stopped before publishing `035E,0000,0000`.
After adding the bounded [audio-disable transition](ot715-dsp-audio-disable.md),
only the host device/guard classes were updated. CPU registers, low RAM,
initialized RAM and NOR were verified byte-for-byte unchanged before resuming
that exact header instruction. This is a retained-guest integration result,
not a claim that the final source was independently rerun from reset in one
uninterrupted process. The original packet completes at tick 16250.

At 18248 the native display still shows the dated phone/loading screen. A
physical Select contact is held for 64 device ticks and released for 750.
The original UI consumes Select at 18258, translating logical code 18 to code
13. By 19062 the original carousel shows Phonebook highlighted, Internet above
and SMS below (`main-000032.png`, `sim-select-released-summary.json`).
Its first generated key tone has completed its data transfer, acknowledgement,
stop, release and cleanup. There are 1,324 context switches, 91,992 native GUI
stores, 53,200 LCD word writes and 19 changed frames. Protected NOR is unchanged.

A second physical contact, Down for 64 ticks followed by 750 released ticks,
moves the highlight to SMS, with Phonebook above and Notes below. The saved
`sim-menu-down-released-summary.json` at 19876 records 1,368 context switches,
102,428 GUI stores, 57,795 LCD word writes and 22 changed captures
(`main-000035.png`). Both generated key tones have completed all transport and
cleanup stages. This establishes **MILESTONE_INTERACTIVE_MENU** by manual
visual comparison and native input evidence; it is not an automatic heuristic
or a host-injected firmware milestone.

Select again opens the original SMS submenu. The checkpoint at 20690
(`sim-sms-select-released-summary.json`, `main-000038.png`) has 1,414 context
switches, 109,379 GUI stores, 60,800 LCD word writes and 24 changed frames.
All three key-tone requests complete. No trap or protected-NOR change occurs.
No message was composed or sent, and no network I/O was added. The retained
diagnostic process was then closed with all summaries and captures saved.

## Scope of the result

This is a visually verified original menu reached through native input. It
does not establish GSM registration, calling, audible playback, every local
application or settings persistence. The SIM is synthetic and local; measured
hardware clock rates remain unknown. Capture times are deterministic device
ticks, not milliseconds.

Repeated samples at `0000544A..0000544E` do not by themselves show a stuck
CPU. The original frame-snapshot poll completes and is called again by the
running idle evaluator. Device snapshot counts, task switches and the UI
response establish progress; no busy-loop bypass was added.
