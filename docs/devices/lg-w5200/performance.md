# Performance measurements and timing policy

At the observer-optimization checkpoint, the original firmware/input workload
improved from 86.02 to 5.92 seconds on the test host, a measured 14.5x speedup.
Measurements below belong to that revision and host. Interactive timing uses
elapsed host time; the later timer correction sets the current inferred default
to `650/3` Hz. Historical 100 Hz startup durations are not current guarantees.
The firmware still executes its own bootstrap, scheduler, drawing and key handlers.

## What caused the delay

The original run consumed 85.55 CPU seconds in 86.02 wall seconds: 99.45% of one
core. This host has 12 logical CPUs, so a single saturated core appears as about
8.3% total CPU. The emulator was spending CPU time on Python instrumentation,
not waiting on the LCD or a sleeping UI thread. The ARM CPU remains sequential;
this revision reduces work per instruction rather than adding CPU threads.

A separate 200-quantum cProfile run observed 7.83 million Python callback entries:
5.18 million block callbacks and 1.24 million bootstrap-range instruction callbacks.
The full 400-quantum baseline also observed 92,018 semaphore waits and 91,961
semaphore-count signals. Capturing detailed state at every entry and return
repeatedly read guest structures. These observations did not need to occur in
Python on every ordinary instruction/block/service during normal operation.

Changes:

- A small native filter handles aligned memory reads without entering Python;
  exceptional reads retain the same ARM7 decoding, MMIO cancellation and traps.
  A native ring retains the last 32 translated blocks for diagnostics.
- Normal RTOS observation retains task creation/resume and queue creation/send/
  receive. Full service entry/return inspection remains available with
  `--set diagnostics.rtos_detail=true`. Original semaphore and allocator code
  still executes. Batching adjacent guest reads reduces task-context lookup cost
  without caching mutable guest state.
- Bootstrap observation records original copy/clear arguments at their BL call
  sites. Original helper instructions still perform every copy and clear, and
  the same scatterload/vector assertions run afterward. The copy loops no longer
  invoke Python once per instruction.
- Pillow performs planar framebuffer decoding in native code. The measured
  128x128 decoder improved from 16.38 ms to 0.21 ms. Pixel equivalence tests cover
  both bit orders, plane permutations, palettes and odd widths. Unchanged frames
  were already cached; window rendering was not the multi-second bottleneck.
- Windowed runs use monotonic host time for the original timer callbacks. The old
  policy required ten 100000-instruction quanta for each 100 Hz tick, tying UI
  timers to emulator throughput. The clock now starts only when the original
  timer is ready, preserves fractional ticks, and delivers elapsed deltas through
  the existing safe native callback path. Headless runs remain deterministic by
  default; either mode can be selected explicitly.

These changes do not add HLE success replies, patch firmware code, skip guest
functions or change the default instruction quantum. The native helper contains
only this project's observer code; the decompiler C and BIF remain external.

## Reproducible comparison

Fresh erased NVRAM, no inserted SIM, headless, 400 quanta, 39 deterministic ticks,
`examples/dial-1.json`, and the same externally supplied original firmware:

| Measurement | Before | After |
|---|---:|---:|
| Total wall time | 86.020 s | 5.916 s |
| Process CPU time | 85.547 s | 5.844 s |
| First main LCD flush (initial blank) | 12.301 s | 1.560 s |
| Original Insert SIM frame | 52.626 s | 3.657 s |
| First key-driven main frame | 54.634 s | 3.873 s |
| Complete original digit1 frame | 58.422 s | 4.114 s |

All eight main flushes have identical raw hashes at identical quanta. Secondary
flush/change counts, all observed RTOS service counts, milestones, both completed
key callbacks, 39 completed tick deltas and 20 scoped halfword corrections match.
The captured audio WAV is byte-identical (6488 mono samples). Comparison evidence:
`artifacts/devices/lg-w5200/performance/comparison.json`; raw runs: `baseline` and `optimized` in
that directory. The old baseline includes full diagnostics, whereas the new
normal mode selects essential observation; use full diagnostics when investigating
services at the acknowledged performance cost.

The comparison times `Machine.run` only, excluding process startup and final
snapshots. The optimized result is an unprofiled measurement; cProfile numbers above explain
hotspots and are not used to calculate its speedup. These are single-run local
measurements, not guarantees for every image, menu, storage device or computer.

```powershell
.\.venv\Scripts\python.exe scripts/build_native_hooks.py
.\.venv\Scripts\python.exe scripts/benchmark_firmware.py C:\path\to\w5200.bif --output artifacts/devices/lg-w5200/my-benchmark
.\.venv\Scripts\python.exe scripts/benchmark_firmware.py C:\path\to\w5200.bif --profile --output artifacts/devices/lg-w5200/my-profile
```

## Interactive validation

The actual default CLI window path (no explicit timing flag) was exercised with
SDL's dummy driver and a simulated physical Numpad7 scancode. It selected native
hooks and real-time timing, showed the original Insert SIM frame 2.543 seconds
after CLI start, delivered the original GUI key event in 59 ms, presented the
first changed firmware frame in 213 ms, and showed the completed digit1 screen in
518 ms. The final raw framebuffer equals the established digit1 oracle. Event
poll gaps were median 7.18 ms and 95th percentile 48.82 ms. Evidence is in
`artifacts/devices/lg-w5200/performance-window-complete`; this is not a human keyboard test.

A separate default real-time SIM run reached READY in 2.506 seconds, read the
configured provider and returned original CPIN/CIMI replies by 3.35 seconds.
The original startup dialog cleared at 14.511 seconds. Physical F1 injection then
produced the original Messages menu frame in 205 ms. The 16.98-second run completed
1663 ticks and 31 main flushes with no trap, timer acceleration or guest UI edits.
The firmware's startup dialog duration should not be confused with frame latency.
Evidence is in `artifacts/devices/lg-w5200/perf-sim-realtime`.

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_window.py C:\path\to\w5200.bif
.\.venv\Scripts\python.exe scripts/benchmark_sim_realtime.py C:\path\to\w5200.bif
```

### Boot event polling

In ordinary interactive launches, the LG window can process SDL events inside
a scheduler quantum. Unicorn runs up to 10,000 instructions before checking
whether another host poll is due. Timer updates, native callback admission
and quantum accounting stay at the outer scheduler boundary. Headless runs
and windowed runs with a positive quantum budget use the configured quantum
directly.

In two paired Windows dummy-SDL runs per variant, using V309, fresh isolated
NVRAM, no SIM and the native helper, the 95th-percentile event-poll gaps before
the first nonblank frame were 156–166 ms with the original loop and 25–28 ms
with the new loop. The new loop also rendered the original first nonblank
frame. These local timings measure host event polling during guest startup.

The window benchmark and headless comparison exercise different timing policies;
their frame quanta and elapsed ticks are not expected to match. Neither represents
a fixed FPS target: the original firmware decides when to flush its display.

## Normal launch and diagnostics

```powershell
.\dist\ogygia-release\ogygia-release.exe C:\path\to\w5200.bif --sim --operator-name "Kaleidoscope"
```

Keep the package directory intact. The native helper is included and selected
automatically. Source runs can build it with `scripts/build_native_hooks.py`;
missing/incompatible helpers fall back to Python under `cpu.native_hooks=auto`.
`summary.json` reports `native_hooks.backend` and `timing.mode`. Use
`--set cpu.native_hooks=python` for an independent fallback check,
`--set diagnostics.rtos_detail=true` for full RTOS inspection, and
`--deterministic` for reproducible quantum/tick experiments. The latter explicitly
retains the old instruction-based clock, even in a window.

The performance revision passed 465 tests with the original external image,
including backend equivalence, timer readiness and fractional accounting, original
bootstrap/assertions, key/no-key frame causality and supported audio. Native build
cache tests additionally verify source/ABI/DLL integrity; see [native-hooks.md](../../shared/native-hooks.md).

## Rebuilt executable checks

Both debug and release packages passed their frozen CPU self-test, all 15
original-firmware milestones, both key callbacks, exact framebuffer/audio hashes
and five original AT commands. Native alignment and block history were active
from each packaged DLL. Whole-process input checks took 8.76 seconds for debug
and 8.26 seconds for release, including startup, shutdown and diagnostic snapshots;
these totals have a different scope from the Machine.run comparison above.
`artifacts/devices/lg-w5200/perf-native-final-validation.json` records the executable hashes and
results. Both package-verification reports pass supplied-input exclusion, runtime
artifact exclusion, launcher integrity and current documentation/profile checks.

## Games

The later [game timing investigation](game-timing.md) distinguishes intended
firmware update periods from actual emulator FPS. Corsair and Stone Axe request
approximately 250–200 ms stage delays; their conversion strongly indicates
216.666… Hz timer units. The former 100 Hz default stretched those waits, and native
execution/MMIO observation adds further delay. Source benchmarks measured about
1.1–1.3 FPS at 100 Hz versus 1.8–2.1 FPS with a 217 Hz diagnostic override. The latter
was a global approximate clock experiment, not an FPS target. The corrected
default now uses exact 650/3 Hz; reduced per-byte LCD diagnostic work raised
measured Corsair/Stone Axe rates to 2.80/2.27 FPS. Guest rendering and device
store semantics are retained.
Use `scripts/benchmark_games.py` to reproduce active gameplay measurements.
