# OT-715 status

Work resumed on 2026-09-24. Furthest reached milestone:
**MILESTONE_FIRST_KEYPAD_IRQ**, with original reset, OS bootstrap, 38 native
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
reacquires the gate within one instruction slice. A real reset reached tick 7293,
308 context switches and 25 native idle/wake/restore cycles. The outstanding 1280
transaction completed with the firmware's own 1281 response and status 5.
Both original resource 5102/5103 writability checks then completed with unchanged
NOR contents. The UI task is processing event 6100 and has selected a native view.

The complete six-byte 1303 table and one-byte 1304 count now define a
provisional off/on output. Original range checks, messages, timer requests and
driver stores execute; higher levels remain rejected. A fresh full reset passes
that boundary and stops at missing field 1118 in the native event-160B handler
at tick 7293. Its physical meaning is under investigation. No pixel write is
established yet.
No recovery, assertion, scheduler or self-test branch has been bypassed.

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
- LCD command/GRAM backend and RAM-surface observer, host window and keypad.
  Selected native panel is100x150; the separate known RAM surface is160x104.
- NOR command lifecycle, delayed status and atomic sparse NVRAM. Original
  filesystem writes are confined to fifteen64-KiB data sectors03A00000..03AF0000;
  code/resources remain protected. Firmware/reference inputs are not bundled.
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
Newer output resources and the passive UI-key observer still need final packaging.

Next: follow the first GUI application message after resource initialization. Unknown
DSP commands, clock encodings, real factory calibration and warm-reset retention
remain open. See [startup evidence](docs/ot715-startup-power.md),
[clock resources](docs/ot715-clock-resources.md) and
[frame IRQs](docs/ot715-frame-timer.md), and the
[offline DSP boundary](docs/ot715-dsp-mailbox.md) and
[resource writability checks](docs/ot715-resource-probe.md),
[output profile](docs/ot715-output-resources.md) and
[passive UI-key evidence](docs/ot715-ui-keys.md).
