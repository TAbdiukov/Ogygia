# OT-756 boot progress and status gauges

Ordinary OT-756 launches report the phone's actual work counter at 5,000-quanta
steps up to about 70,000, formatted as `Boot progress: 5000/~70000 quanta`.
Windowed launches show these messages in the status line and print them to the
console. Headless launches print them to the console. The estimate sets the
boot counter reporting range. The selected work budget controls when the
emulator stops. Quanta count guest work opportunities.

Two notices identify startup stages even if they occur after the boot estimate.

- `Camera startup animation stage reached` observes the camera artwork in
  the first matching complete native LCD buffer. A few background, lens and
  body pixels identify the artwork in either supported pixel format. The
  earlier property/hash marker at `03B5FC16` ran after the artwork appeared.
- The Home notice observes either original initializer `03D8EA06` for
  view 27 or `03D91C30` for view 28. It requires the matching native return
  at `03DF4350`, the same GUI task and stack, and a committed foreground
  owner of the corresponding view. The firmware uses the first halfword
  of the root header as the view identifier. The adjacent bytes and
  the optimization selection do not decide whether the notice prints.
  A restored Home state by itself does not satisfy this observation. The message is
  `Native Home initialization stage reached: Home (static) (0x001B)` or
  `Native Home initialization stage reached: Home (animated) (0x001C)`.

Once the Home milestone is reached, the observer announces an expected
20,000 quanta of storage work. If work takes longer, it adds 40,000 quanta
to the estimate, for 60,000 quanta of extended Post-Home storage work.
These are presentation estimates, not native timing guarantees or stop limits.
The current and expected total use the full work counter, without subtracting
Home's counter. For Home at 54,506, a status is
`Post-Home storage: 60000/~74506 quanta · queue 42`.
After passing 74,506, it becomes
`Extended Post-Home storage: 75000/~114506 quanta · queue 42`.
The observer reports the initial queue length on the next epoch, then at
5,000-quanta boundaries. Reporting continues beyond either estimate until
the native queue reads zero. The final notice gives the full counter.
Reclaim still appears in the gauges.

Each milestone appears once per observer. Successful reset/load starts a new
observer and failed replacement retains the current one. The observer reads a
few LCD pixels at most once per 32 quanta while the buffer changes, and stops
checking the LCD once it matches the artwork or reaches Home. Home owner
checks start after the actual return and run at most once per 500 quanta.
Home retires all three sparse instruction hooks. Queue observation then uses
bounded RAM reads every 128 quanta and at reporting steps. The observer
creates no LCD projection and adds no saved state.
The separate [custom MIDI mode](host-midi.md) constructs no guest and emits no
boot progress.

## Live gauges

The OT-756 window shows a line like
`queue 0 | reclaim 5 | view Home (static) (0x001B) | epoch 74500`
below the status. It remains visible after boot.

- **Epoch** is the current guest work counter, the same counter used for boot quanta.
- **View** is the native identifier from the top of the active GUI stack.
  The display keeps hexadecimal IDs and labels the identified static and
  animated Home routes, Main menu (12 items), and Contacts.
  [View names and native verification](view-names.md)
  [Native GUI context](native-home-context.md)
- **Queue** is the number of pending native storage jobs in the initialized
  queue header. **Reclaim** is the raw native flash reclaim phase.
  [Native storage evidence](java-obex-export.md)

A dash marks an unavailable field, such as the queue before initialization.
The window samples at most once per host second as guest epochs advance, and
refreshes immediately after reboot or save-state load. A sample reads at
most six small RAM spans between work slices.

## Evidence and validation

A fresh default-clock boot captured the first complete camera artwork at
quantum 17,024 with a 32-quanta sampling interval. It matched the native098
LCD capture pixel for pixel. The Home detector uses the entry and return
observed in the original native144 boot. Tests cover both LCD pixel formats,
both Home views, console and GUI delivery, and the queue drain past the
estimate. [Property consumer](property-word.md) · [Native Home](home-acceptance.md) · [Progress tests](../../../tests/test_ot756_boot_progress.py)

### Optimized Home from save slot 2

A headless continuation starts from a copy of slot 2 at quantum 50,583.
The native view-27 initializer `0x03D8EA06` enters at 53,384 and returns to
`0x03DF4350` at 54,005. The reporter prints once at 54,506 with root 2
active and header `1b000b01`. A separate capture at 74,784 shows the
Urban Bridge background and native **Capture** and **Message** softkeys.
The continuation uses no handset contacts.

The copied slot SHA-256 is
`08a4b473471a1ed6cb78ec172d9ecfe72c830f4cf6ca17eee48cfb698a1adb4f`.
The trace validates the native owner and one-shot message under the
optimized profile. The screenshot is separate display evidence.

<a id="earlier-reporting-checks"></a>
<a id="historical-70000-quanta-estimate---2026-10-29"></a>

[Firmware regression results](validation.md) record the full suite scoping
and skip reasons.
