# OT-715 status

Furthest native milestone: **MILESTONE_FIRST_TIMER_IRQ**. The original RTOS
has initialized 38 native task contexts and performed 145 observed native
context installations.
Original clock, NOR unlock, panel, calendar, filesystem,
analog/battery and output initializers complete with the compatibility profile.
The original frame countdown expires, enters its native interrupt handler and
wakes the real timer task through software IRQ 19. Its callbacks run, and the
display task has passed its startup barrier.
The GUI, interactive menu and games are not yet established.

## Current boundary

Strict mode stops at erased resource record `03FFE014` for tag `10`.
The default compatibility profile supplies guarded synthetic data
for this exact image. Native task configuration and the original compiled
tag `31` now load. The optional analog watcher and auxiliary-port configuration
also initialize. Native timer waits and the power-idle/wake path now complete.
The display task enters its event loop. Guarded factory field `1107` supplies
four provisional analog flag bytes; the original uncalibrated response remains
active. Guarded `1159`/`114E` data now lets the original analog control and
zero-period initialization finish. The `130E`–`1314` stream initializer also
finishes; unknown processing parameters remain copy-only and guarded.

Work is paused at the user's request. At device tick 7512 the firmware has
requested shutdown with reason `0x40`; execution stops on unimplemented power
command `0x0010` at `03C0B27E` in the original shutdown routine. The reason was
set by native `03D42B36` after its startup-source checks found no accepted cause.
The upstream input/flag cause is not yet established. Do not bypass this
shutdown or assume that an automatic power-key press is the correct fix.
No LCD GRAM write, captured frame or recognizable screen has been reached.
No callback or scheduler bypass is used.
Original filesystem code has completed 23 NOR program operations with no failed
operations. Only the evidenced data partition is writable; firmware code and
resources remain protected.

## Implemented hardware and HLE

- Separate raw loader, real reset vectors, shared executable aliases and a
  provisional low-RAM remap. Original ARM/Thumb code performs scatter loading.
- IRQ controller, three timers and free-running counter, with synthetic and
  isolated native exception/dispatch tests. The separate frame timebase drives
  the native callback countdown and delivers its first real boot timer IRQ.
- Command-driven CPU idle pauses at the original instruction after the store,
  advances hardware time, and wakes on an unmasked hardware cause. Native gate
  release, exception delivery and power-restore instructions execute afterward.
- Reset/clock controls; finite serial FIFO with timed conversion requests and
  explicit virtual battery/ID samples; offline DSP revision, delayed power
  acknowledgment and request/valid/release frame snapshots.
- Disabled comparator bank and retained range configuration, with strict
  active-comparator boundaries and no invented completion events.
- Silent output/PWM configuration retaining original register calculations.
  No audio samples or unrequested completion events are fabricated.
- Firmware RAM-surface observation and selected-panel LCD command/GRAM capture;
  host window and numeric/star/hash/arrow/select keypad matrix. Selected native panel is
  100x150; the known 160x104 RAM surface remains a separate observation boundary.
- NOR command state, delayed program/erase status and sparse atomic NVRAM deltas.
  The original filesystem descriptor bounds fifteen 64-KiB writable sectors at
  `03A00000..03AF0000`. Other regions remain protected. Empty-lock-set unlock is
  idempotent and grants no write permission.
- Category traces for MMIO, polls, exceptions, task dispatch, IRQ, timers, serial,
  DSP, output controls, keypad, graphics and flash, with access widths and CPU state.

HLE is enabled by default and OT-specific: bounded factory resources, virtual battery and
board inputs, offline DSP/frame responses and silent output configuration.
Four guarded odd-halfword loads in the original flash byte packer consume only
their meaningful low byte; upper discarded bits remain unspecified. This
instruction compatibility rule is confined to this exact OT image and routine.
Native getters, arithmetic, polling and returns execute unchanged. No scheduler,
GUI/application, SIM or modem-service replacement is active. See
[factory data](docs/ot715-factory-resources.md),
[analog](docs/ot715-analog-resources.md), [serial](docs/ot715-serial.md),
[DSP](docs/ot715-dsp.md), [frame timer](docs/ot715-frame-timer.md),
[power idle](docs/ot715-power-idle.md), [display/input](docs/ot715-display-input.md),
[flash](docs/ot715-flash.md) and [bring-up](docs/ot715-bringup.md).

## Limits and next work

Physical clock rates, remap trigger, some IRQ routing/acknowledgment, nonbaseline
clock modes, calibration, LCD optics, NOR identity and erase geometry outside
the filesystem partition remain unresolved. Time is in deterministic device
ticks, not measured ARM cycles. Native filesystem writes can persist in a separate
NVRAM file; settings/menu persistence has not been reached. The remaining native boundaries are investigated one at a
time, without global unknown-read defaults. Resume by tracing the incoming flags
at `03D42A20`, then investigate the legitimate power lifecycle. See the
[saved handoff](docs/ot715-resume.md). No further research is running.

```powershell
.\dist\w5200emu-release\w5200emu-release.exe C:\firmware\ot715.dat
```

Use `--no-factory-resource-fallback` to disable HLE for strict diagnostics.
Use `--headless` for diagnostics and `--stop-at MILESTONE_OS_BOOTSTRAP` for an
early bounded check. `--nvram`, `--fresh-nvram` and `--read-only-nvram` control
separate storage. Rebuilds stage clean packages and preserve user files beside
the installed EXEs. Firmware and reference inputs are never bundled.

## Validation

External original-instruction tests cover the completed initializers, timed ADC
and frame requests, native timer callbacks, idle/wake and unchanged executable
NOR. Checkpoint `4be76ad` passes 1,085 selected tests; two Windows symlink
checks skip because the host lacks symlink privilege. Tests without supplied firmware skip.
Current production changes are confined to OT-715; generic and LG behavior is
unchanged. The LG source baseline passes all 15 milestones and two key callbacks,
with its prior framebuffer hash unchanged. Both rebuilt Windows EXEs pass their
runtime self-tests, strict-mode OS bootstrap and original erased-directory
diagnostic. With no HLE flag, both reproduce the source's `1159` boundary and
CPU/milestone/resource state. Both also pass the LG 15-milestone/two-key-callback
baseline with the same framebuffer hash. Rebuilds preserved the five existing
user firmware/state/capture files byte-for-byte. Earlier variable LG GUI
readiness results remain documented in
[regression evidence](docs/ot715-bringup-regression.md).

Later source additions pass 39 analog-control tests and 76 stream/factory tests
with external firmware; related analog suites pass 43 tests. These are focused
checks, not another full-suite result. The debug/release EXEs remain at validated
checkpoint `4be76ad` (boundary `1159`); the later source changes have not been
rebuilt into EXEs because work is paused.
