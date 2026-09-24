# OT-715 status

Work resumed on 2026-09-24. Furthest reached milestone:
**MILESTONE_FIRST_FRAMEBUFFER_WRITE**, with original reset, OS bootstrap, 38 native
RTOS task contexts, scheduler execution and timer callbacks. The display task
runs its event loop. No recognizable frame, menu or game is established yet.

## Current boundary

The former missing-startup-source shutdown 40 is resolved by supplying a real
virtual power-key action, source latch and factory capability. Original code
derives and accepts startup flag 1. The original sixfold clock comparison also
passes after native clock-table writes select the virtual fast CPU clock.

The bounded offline DSP mailbox now completes original packets 012B,
0437/1/3024/1 and 0336/1/3023 through the native receiver, callbacks and queues.
Both original self-tests return success, without a deferred fatal error.
The native main-loop idle entry at 03C0B20E now sleeps and wakes through the
original interrupt path. Pending interrupts are delivered after the original
outermost gate-release load, avoiding starvation when the firmware releases and
reacquires the gate within one instruction slice. A real reset reached tick 7368
and 333 context switches. The outstanding 1280 transaction completed with the
firmware's own 1281 response and status 5. Original resource 5102/5103 checks
complete without changing protected NOR. The UI task selects a native view,
runs both widget callbacks and submits its first complete LCD update.

All 15,000 pixels of the 100x150 display were written through the original LCD
routines. The captured frame is blank white; this is not recognizable UI or an
interactive menu. A full reset also observed 3800 original main-GUI RAM stores;
its decoded frame matches the LCD capture exactly. Both surfaces remain blank.

The complete 1303/1304 off/on output profile and provisional 1118=0 analog delay
pass their original consumers. The latter takes an existing no-schedule branch.
The later shutdown reason46 was caused by releasing the automatic power key
before the UI's second startup check. The contact now remains held until the
original check and branch accept startup at03DB4C92, then releases normally.
A full-reset timing probe passes that check at tick7299 and reaches a new
boundary at tick7319/336 switches: NOR query-mode halfword read03A00000 from
copied PC0000803C, after native command98. The compatibility board now supplies
an explicit virtual query identity, validated through the original probe and
caller; its next full-reset run is in progress. Physical chip identity remains
unknown.
This corrected startup path has not yet drawn a frame; the blank full-frame
capture above belongs to the earlier shutdown path. No recovery, assertion,
scheduler or self-test branch has been bypassed.

Strict mode still stops at erased resource record03FFE014 for tag10.

## Hardware and explicit HLE

- Separate OT raw loader, real vector execution, executable aliases and a
  provisional low-RAM remap; original code performs scatter loading.
- IRQ controller, three compare timers, free-running counter, frame timebase,
  native software-timer callbacks and command-service IRQs. Gate-release replay
  executes the original load once and then uses normal CPU exception entry.
- Guarded default power-key press/release through the real matrix and IRQ2;
  `--no-auto-power-on` disables the action. Strict mode never performs it.
- Two bounded factory clock rows; original writes set selector 10, modeled as
  sixfold CPU work per peripheral slice. Physical encoding/Hz are unknown.
- Stateful serial FIFO, virtual battery/ID ADC, offline DSP power/frame
  handshakes, independent delayed auxiliary power and native idle/wake flow.
- A delayed, three-command offline DSP mailbox: provisional no-patch identity
  and timed self-test operation, with native TX/RX ownership and acknowledgement.
  Unknown packets remain explicit blockers; DSP code is not emulated.
- Silent audio/output configuration, including a bounded two-level digital
  output profile and retained 06008020 stores; bounded memory-range models,
  strict active-comparator boundaries and no invented unknown ready flags.
- LCD command/GRAM backend and native main-GUI RAM observer: 100x150 pixels,
  vertical halfwords, 3800 native bytes including two hidden rows. The separate
  160x104 candidate/game surface is retained. Host window and matrix input remain
  independent of LG. Windowed sessions now run until closed or explicitly stopped.
- NOR command lifecycle, delayed status and atomic sparse NVRAM. Original
  filesystem writes are confined to fifteen64-KiB data sectors03A00000..03AF0000;
  code/resources remain protected. Firmware/reference inputs are not bundled.
- Explicit virtual flash query personality20:A0 and opaque identity
  `OT715EMU00000001`, without inferred geometry, new write permissions or
  replacement downstream checks. Strict mode still has no identification data.
- Image-specific factory data, narrowly guarded packed-flash byte loads and
  preservation of already-zero resources 5102/5103 during native writability
  checks. That rule grants no new writable region or flash completion.
  Unsupported data, consumers and hardware accesses remain explicit blockers.

HLE is enabled by default only for OT-715. Use
`--no-factory-resource-fallback` for strict diagnostics. Virtual board inputs,
clock ratios, ADC data and offline/silent peripherals are documented deviations;
there is no physical-frequency or cycle-accuracy claim. Timing remains quantized
by CPU instruction slices. Original calibration validity flags remain unchanged.

## Validation and next work

Focused native tests cover all three startup prerequisites, original clock
writes/comparison, independent power domains and command/countdown IRQ causes.
The resumed LG source smoke run reached its usual boot/display/input checkpoints
with unchanged main-frame SHA256
`a4ce742c28bc3db650832aeb0da845fe443a8a9aa997370d10c82700d0020e1e`.
The selected broad suite reported1409 passes, one subsequently corrected test
fixture and two Windows symlink skips. All84 IRQ/lifecycle follow-up checks pass
after the final IRQ change;109 boundary checks include both backend modes and a
full-reset wake/restore/scheduler continuation. The c20fc61 debug/release packages both pass strict/default OT and LG checks.
The newer e2f8041 debug/release executables are built and pass strict OT startup
and the original erased-resource diagnostic, plus LG400 boot/display/input with
the same frame hash. All five protected installed user files remain unchanged.
The e2f8041 release default-HLE run also reproduces the source's blank full
frame and old shutdown boundary. These executables precede the late key-release
fix; that fix still needs packaging.
GUI/display/input/LCD tests pass120 checks with the external
image. Analog-delay tests pass23, including real tracing; CLI tests pass63 with
two Windows symlink skips. The latest source full reset validates both the
main-GUI observer and LCD backend, with identical normalized pixel hashes.

The late startup/CLI suite passes134 tests with two Windows symlink skips;
42 further focused checks include original instructions reaching the release
hook in both backends and five native held/released/alternate-source branches.

Next: model the observed flash-identification transaction, then follow view
and input events toward a recognizable frame. The original shutdown branch remains intact. Unknown
DSP commands, clock encodings, real factory calibration and warm-reset retention
remain open. See [startup evidence](docs/ot715-startup-power.md),
[clock resources](docs/ot715-clock-resources.md) and
[frame IRQs](docs/ot715-frame-timer.md), and the
[offline DSP boundary](docs/ot715-dsp-mailbox.md) and
[resource writability checks](docs/ot715-resource-probe.md),
[output profile](docs/ot715-output-resources.md),
[analog delay](docs/ot715-analog-delay.md),
[display evidence](docs/ot715-display-input.md) and
[passive UI-key evidence](docs/ot715-ui-keys.md).
