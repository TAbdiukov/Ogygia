# OT-756 boot progress and status gauges

Ordinary OT-756 launches report the phone's actual work counter at 5,000-quanta
steps up to about 70,000, formatted as `Boot progress: 5000/~70000 quanta`.
The phone window shows these messages in its status line and retains the
camera stage alongside later counter steps. Headless launches print the
messages to the console.
The estimate sets the reporting range. The selected work budget controls when
the emulator stops.
The Home notice ends reporting, including when Home is reached on a counter
step. This works during a single bulk headless run and in the windowed launcher.
The counter is neither elapsed seconds nor completed ARM instructions. Clock
defaults and device timing are unchanged.

Two additional convenience notices identify native startup stages. They can
appear after the estimate while Home is still pending. They do not inspect the
display or establish that a screen has been drawn:

- `Camera startup animation stage reached` observes the original native
  property/hash consumer at `03B5FC16`, under a valid native task/mode/stack.
  The native098 capture reached this consumer after animation rendering and
  cleanup with the camera artwork present. This is a correlated execution
  marker, not visual verification.
- The Home notice observes either original initializer `03D8EA06` for
  view 27 or `03D91C30` for view 28. It requires the matching native return
  at `03DF4350`, the same GUI task and stack, and a committed foreground
  owner of the corresponding view. The firmware uses the first halfword
  of the root header as the view identifier. The adjacent bytes and
  the optimization selection do not decide whether the notice prints.
  A restored Home state by itself does not satisfy this observation. The message is
  `Native Home initialization stage reached`.

Each milestone appears once per boot observer. Successful reset/load retires the old
hooks and starts a new observer; failed replacement retains the current one.
The four sparse instruction hooks, counters and message flags live only in
host memory. The camera stage retires its own hook, and Home retires the
observer and all remaining hooks. Supported image and original live-code bytes
are checked once on installation; the counter
path performs arithmetic only. Home owner checks start after the actual return
and run at most once per 500 quanta. There are no LCD reads, pixel checks,
projection calls or global instruction hooks. They add no save-state fields
and supply no guest values. Optional presentation or observation failures disable
reporting without stopping execution.
The separate [custom MIDI mode](host-midi.md) constructs no guest and emits no
boot progress.

## Live gauges

The OT-756 window shows a line like
`epoch 74500 | view Home (0x001B) | queue 0 | reclaim 5`
below the status. It remains visible after boot.

- **Epoch** is the current guest work counter, the same counter used for boot quanta.
- **View** is the native identifier from the top of the active GUI stack.
  The display shows hexadecimal IDs and labels 0x001B and 0x001C as Home.
  [Native GUI context](native-home-context.md)
- **Queue** is the number of pending native storage jobs in the initialized
  queue header. **Reclaim** is the raw native flash reclaim phase.
  [Native storage evidence](java-obex-export.md)

A dash marks an unavailable field, such as the queue before initialization.
The window samples at most once per host second as guest epochs advance, and
refreshes immediately after reboot or save-state load. A sample reads at
most six small RAM spans between work slices.

## Evidence and validation

The camera-stage detector follows the native098 property consumer. The Home
detector uses the same entry and return observed in the original native144
boot. Tests exercise all 14 progress steps, both Home views, one-shot
retirement, lifecycle and clock behavior, and rejection of incomplete
foreground owner proofs. [Property consumer](property-word.md) · [Native Home](home-acceptance.md) · [Console tests](../../../tests/test_ot756_boot_progress.py)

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
