# Game timing investigation

Under the inferred `650/3` Hz timer rate, the original Corsair and Stone Axe
delay tables request approximately **4–5 updates per second**, before the time
needed to process and draw each update. Stage 1 waits **249 ms**. A December
2026 headless comparison measured Stone Axe at **1.40 → 2.12 changed frames per
second** after reducing host observer and timer-admission costs. The timer
period comes from the firmware. LG's manual lists the game and its controls
without specifying frame rate, and physical-handset cadence remains unmeasured.
[LG W5200 owner's manual, p. 81](https://gscs-b2c.lge.com/open/downloadFile?fileId=KROWM000022791.pdf#page=194)

The original investigation found two compounding costs: the former 100 Hz
host timer stretched the firmware's delays, and rendering/MMIO plus callback
scheduling added time before the game registered its next timer.

## Stone Axe follow-up, 2026-12-30

An initial 12-second active Stone Axe profile spent 10.35 seconds in Unicorn
execution itself and 1.26 seconds in the two Python MMIO write callbacks,
including 53,895 architectural stores. Capturing 13 LCD frames took 83 ms in
total. Separate exact-address code hooks add lookup work inside Unicorn even
when their Python callbacks never run. Enabling the existing native dispatcher
first raised an unprofiled 20-second sample from 1.20 to 1.75 changed FPS.
Coalescing the MMIO mappings alone showed no clear gain and was discarded.

The LG runtime now groups long-lived exact-address observers using the shared
[native dispatcher](../../shared/native-hooks.md#explicit-exact-address-dispatch).
Boot and ABI hook precedence is preserved. Flash byte restoration uses
one-shot Unicorn hooks, because enrolling a new dispatcher callback for every
image store exhausted its lifetime capacity during one exploratory startup.
The original hook implementation remains available with older helpers or the
Python observer backend. Repeated LCD byte stores take a direct device path
that preserves their byte shadows, counters, SIM observation and recent write
records. First accesses, other widths and verbose diagnostics retain context.

Once the original timer is ready, elapsed-time runs cap the CPU slice at
10,000 instructions so the scheduler revisits tick delivery and safe-point
admission sooner. The 100,000-instruction default still bounds deterministic
work. Both timings execute the same original game and use its existing
54-tick stage-one delay at `650/3` Hz.

Two 20-second stage-one samples per mode ran headlessly on the same Windows
host with Unicorn 2.1.4, CPython 3.15.2 with JIT enabled, fresh NVRAM and frame
dumps enabled. Both modes included the direct device path. The comparison
changed only the code observer dispatch and elapsed-time slice bound.

| Observer and elapsed-time slice | Changed LCD FPS, median (range) | Median update interval across runs |
| --- | ---: | ---: |
| Separate hooks, 100,000 instructions | 1.40 (1.25–1.55) | 682 ms |
| Native dispatcher, 10,000 instructions | 2.12 (1.95–2.30) | 452 ms |

All four samples stayed in the original active game state and reached their
sample length without a diagnostic. The update interval still includes guest
drawing and LCD transfers, safe timer delivery and host execution. The result
leaves a gap to the delay-only 4.01 updates/s estimate for this stage.
The median rearm-to-next-update interval fell from 402 to 260 ms. The median
update-to-rearm interval fell from 278 to 193 ms.
The final 12-second profile processed 90,226 architectural stores over 22
updates. The device write method averaged 7.2 µs per call, down from 10.7 µs
in the initial profile. Unicorn execution still accounted for 8.58 seconds of
that profile. Corsair also reached its original stage-one gameplay and
produced 27 changed frames in a separate 15-second smoke run.
An active Stone Axe save replayed for 370 deterministic slices with both hook
backends. The five LCD hashes and their slice numbers, four completed
directional key callbacks, RAM, NOR, banked CPU state and device state matched.
The focused regression passed 577 cases with `W5200_FIRMWARE` set to the
external V309 image. Six Python observer variants skipped native-only cases,
and eight Alcatel cases were deselected.
Profiles, per-frame timings and navigation receipts are in the ignored
`artifacts/devices/lg-w5200/stone-axe-performance/` directory.

## Implemented correction

The default is now the exact rational rate **650/3 Hz**. HostTickClock uses
integer nanoseconds, numerator and denominator throughout; it preserves
fractional ticks, large elapsed deltas and delayed delivery without floating
point drift. Existing integer clock overrides remain valid. Deterministic
instruction-based scheduling is unchanged.

Repeated one-byte stores to the two known LCD data ports no longer collect
an expensive native task/PC diagnostic context on every byte. The firmware
still executes every store; shadows, commands, counters, poll resets and
recent byte history remain active. Omitted context is explicitly marked, never
filled with a stale task identity. First accesses and other MMIO retain fresh
context; `mmio.lcd_data_context=true` restores full per-byte diagnostics.

Corrected defaults, same external image and copied NVRAM, unprofiled 15-second
samples of active stage 1:

| Game | Before (100 Hz, full LCD context) | Corrected defaults | Changed frames in corrected sample |
| --- | ---: | ---: | ---: |
| Corsair | 1.27 FPS | **2.80 FPS** | 42 |
| Stone Axe | 1.07 FPS | **2.27 FPS** | 34 |

Artifacts: `artifacts/devices/lg-w5200/games-fixed-corsair` and `artifacts/devices/lg-w5200/games-fixed-stone`.
Both samples completed without a diagnostic at the exact rate, with each LCD
flush changing the frame. Host load influences these measurements. Original
update work and safe callback scheduling still reduce the attained rate below
the nominal delay-only cadence; no instructions or game updates are skipped.

A controlled 54,000-store device benchmark fell from 1.079 seconds to 0.0848
seconds (12.7 times faster for that call path, not the entire emulator).
`artifacts/devices/lg-w5200/performance-lcd-diagnostics/comparison.json` records the comparison.

## Original firmware evidence

All observations used the external reference image with SHA256
`a0314fdbe71140b1553a2681a1a3d40126112deb8ce64e7869bf6db709cb71ed`.
Decompiler offsets are file offsets; this image's eight-byte header makes
`runtime = file_offset + 0x00FFFFF8`. The C is supporting evidence only.

The original game timer wrapper, file `0x001E0C8C` / runtime `0x011E0C84`,
calculates:

```text
duration_ticks = floor((13 * requested_delay + 30) / 60)
```

Its original divider takes divisor in R0 and numerator in R1. The wrapper
stores the resulting duration in one of the timer records at `0x08152A48`,
then calls original `sub_288A8`. Runtime hooks observed request 250 followed
by duration **54 ticks** in both games; startup requests 500 and 300 became
108 and 65 ticks.

The conversion strongly supports millisecond inputs and a timer rate of
**650/3 = 216.666… Hz**. It rounds a millisecond duration to GSM frame units:
8 timeslots of 3/5200 second give one 60/13 ms frame. This physical interval is
specified by [ETSI TS 145 002, section 4.3.1, page 19](https://www.etsi.org/deliver/etsi_ts/145000_145099/145002/13.01.00_60/ts_145002v130100p.pdf#page=20).
The link between this software timer and GSM frame time is an inference from
the firmware conversion and the original timer callback described in
[native RTOS evidence](native-rtos-discoveries.md#safe-original-timerkey-callbacks); a physical handset has not been measured.
The handoff left the physical timer frequency UNKNOWN. Its silence did not
establish the subsequently chosen 100 Hz default as correct.

At 100 Hz, 54 ticks take **540 ms**. At 650/3 Hz they take **249.23 ms**.
Thus the former clock stretched this wait by about **2.17 times**, even when
its monotonic clock accounting has no lost ticks.

Both games contain this ten-stage delay table:

```text
250, 240, 240, 230, 230, 220, 220, 210, 210, 200
```

| Game | Original table address | Active game state | Period choice |
| --- | --- | --- | --- |
| Corsair | `0x0142822C` | Game ID 3; byte `0x080165AA` = 4 | `sub_1E8564` selects the stage entry; `sub_1E9BD4` runs gameplay |
| Stone Axe | `0x0141A180` | Game ID 1; byte `0x08016548` = 2 | `sub_1E81C8` selects the stage entry when gameplay starts |

At the inferred timer frequency, the first and last stages request waits of
249.23 and 198.46 ms: approximately **4.01 and 5.04 updates/s before work**.
Menus, instructions and stage selectors have separate 500/300 ms periods;
they must not be used to estimate active gameplay FPS.

Corsair's STAGE screen waits for Confirm. Digits select a stage; digit 5
selects stage 5 and does not start play. After Confirm advances its instructions
and transition screens, the ship enters the playfield before state 4 begins.
The benchmark checks these original state transitions rather than treating
a changing title image as successful gameplay.

## Measurements before correction

On this Windows host, source at `4ec4f8b` plus the observer-only benchmark,
Unicorn 2.1.4 and the native observer DLL, 2026-09-14. Both clocks used the same
copied NVRAM input, production 100,000-instruction quantum, stage 1, both display
paths, normal frame dumps, and original SDL/key/timer/GUI execution. SDL used
the dummy display/audio drivers. Each sample starts only in active gameplay
and lasts approximately 15 seconds. Profiling was off for these comparisons.

| Game | Clock | Changed frames | Changed LCD FPS | Median update interval |
| --- | ---: | ---: | ---: | ---: |
| Corsair | 100 Hz default | 19 | 1.27 | 754 ms |
| Corsair | 217 Hz diagnostic | 31 | 2.06 | 464 ms |
| Stone Axe | 100 Hz default | 16 | 1.07 | 887 ms |
| Stone Axe | 217 Hz diagnostic | 27 | 1.80 | 545 ms |

Every flush in these windows changed the framebuffer. Source captures are in
`artifacts/devices/lg-w5200/games-final-corsair-{100,217}` and
`artifacts/devices/lg-w5200/games-final-stone-{100,217}`. Each contains its own `benchmark.json`,
configuration, firmware/NVRAM hashes, timing rows, original PNG/raw frames,
key steps and milestone results. All four runs reached `sample_completed`
without a diagnostic. These values vary with host load and instrumentation;
earlier exploratory Corsair runs measured about 1.1/1.6 FPS.

217 Hz was the nearest supported integer approximation during the initial
investigation, about 0.154% above 650/3 Hz. Exact fractions are now supported. The approximation is useful for comparison,
not an exact calibration. It affects all firmware software timers, not just games. Headless deterministic runs are
instruction-scheduled and cannot be compared as wall-clock FPS benchmarks.

## Where the remaining time goes

Original `sub_1E0CDE` consumes an expired timer, calls the game engine, then
rearms that timer **after** the update returns. Original `sub_28990` advances
the shared tick counter by an elapsed delta and signals the native timer task.
Coalescing elapsed ticks preserves clock time, but cannot replay game updates
whose next timers have not yet been registered.

In the 217 Hz runs, median engine-entry-to-rearm time was about **137 ms for
Corsair** and **230 ms for Stone Axe**. This includes original drawing, LCD
transfer, any intervening guest task work and emulator overhead; it is not a
measurement of game logic alone. Timer wakeup, delivery and callback safety
add further latency. Whole 100,000-instruction quanta and the required guest
resume slice also constrain when callbacks can start.

The host framebuffer capture/decode/file-save path took median **4–6 ms** per
flush in these runs. That is distinct from executing the firmware's LCD
transfer: each original byte store still enters the Python device model, which
formerly collected task/PC diagnostic context for every byte. A separate eight-second **active Corsair**
profile recorded 54,532 device writes, spending **2.86 seconds** in `Devices.write`; **2.29 seconds** were
task/PC context collection (included in the 2.86 seconds). The raw profile is
`artifacts/devices/lg-w5200/games-active-profile/profile.pstats`. This profile motivated the implemented LCD diagnostic fast path; PNG
rendering was a much smaller cost.

Process CPU usage during the four active samples was approximately **99% of
one core**. Low machine-wide CPU percentages can hide this saturation. A faster
clock alone therefore cannot achieve the nominal 4–5 update cadence here.

## Reproduce

The commands below remeasure the current implementation at 100 Hz and at its
corrected default; the historical table also includes the former LCD overhead.

The benchmark uses external firmware and optional copied NVRAM; neither input
is committed or modified. Omit `--nvram` for fresh initialization. Output
contains captures and local test state and should remain ignored.

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_games.py C:\firmware\w5200.bif --game corsair --nvram C:\states\w5200.nv --tick-hz 100 --output artifacts\devices\lg-w5200\corsair-100
.\.venv\Scripts\python.exe scripts\benchmark_games.py C:\firmware\w5200.bif --game corsair --nvram C:\states\w5200.nv --output artifacts\devices\lg-w5200\corsair-corrected
# Repeat with --game stone-axe.
```

The source benchmark sends mapped key transitions headlessly. `--seconds`
sets the active sample length, `--startup-budget` bounds navigation, and
`--no-dump` disables routine numbered frame saves. Pass `--separate-code-hooks`
and `--quantum 100000` to reproduce the follow-up comparison mode. Omitting both
options uses production defaults. `--profile` writes `profile.pstats` for
hotspot attribution and adds overhead to the measured frame intervals. A run
that leaves active gameplay reports that shorter window explicitly. A timeout,
diagnostic, or fewer than five observed updates/changed frames exits nonzero.

Initial investigation validation: the four external-firmware benchmarks above completed, script
compilation passed, and the existing timing/native-callback/display tests
passed **87/87**. No skipped firmware check is counted as a pass.

The implemented correction represents 650/3 Hz exactly. Further performance
work should preserve original guest drawing,
MMIO shadows, unknown-access diagnostics and elapsed-time accounting. Increasing
the clock until a desired FPS appears would mask processing delays rather than
establish accurate handset timing.

The Converter and Ring-tone navigation fixtures now express their existing
one-second post-key pause in host seconds. At the corrected clock, the former
100-tick pause was only 462 ms; callback completion alone did not guarantee
that the next menu would accept its shortcut. The pending-layout word was
zero during this failure, so adding that guard did not fix it. Original
callback, changed-frame, repeated-edit and strict-diagnostic assertions remain.

Correction validation: **879 tests passed** with `W5200_FIRMWARE` set to the
external reference BIF (`artifacts/devices/lg-w5200/games-final-pytest.log`). This includes exact
rational clock boundaries/backlogs, legacy integer configuration, repeated
short runs, MMIO shadow/context behavior and original firmware regressions.

Both debug/release packages rebuilt and passed the frozen runtime self-test,
original firmware input/AT/audio/display checks and distribution checks. Their
deterministic keyboard runs produced the same LCD hash. Packaged gameplay also
passed all 16 checks at 650/3 Hz: debug Corsair reached ID 3 / phase 4 with
16 callbacks and 26 distinct post-input frames; release Stone Axe reached ID 1 /
phase 2 with 14 callbacks and 28 distinct frames. These bounded functional runs
are not FPS benchmarks.

```powershell
.\.venv\Scripts\python.exe scripts\validate_game_package.py C:\firmware\w5200.bif --mode debug --game corsair --window-loop --timeout 240 --output artifacts\devices\lg-w5200\game-package-corsair-debug-window
.\.venv\Scripts\python.exe scripts\validate_game_package.py C:\firmware\w5200.bif --mode release --game stone-axe --timeout 240 --output artifacts\devices\lg-w5200\game-package-stone-release-quanta
```

The validator uses normal mapped keys, minimum host ticks and guest quanta,
and verifies original game state plus current-run frame/trace hashes. Its
`--window-loop` option runs the normal frontend with subprocess-local SDL dummy
drivers. The first host-tick-only debug attempt queued all keys during a native
safe-point deferral; adding quantum gaps still missed the intended menus in a
headless debug attempt. Neither failed attempt is counted as gameplay validation.
The normal window loop passed. Scripted absolute deadlines remain sensitive to
host/guest scheduling; the source benchmark instead waits between completed key
callbacks and checks the original key descriptors. No firmware state or GUI
handlers were changed to make these runs pass.

| Package | Executable SHA256 |
| --- | --- |
| Debug | `a7eaa6607dad49058457174f30892baa80cee2401e6eaa0611a8bae6999a15da` |
| Release | `02a25d6343bd59d85726ba2d093ad30c15f6e5158af504950fe05fa05d005ceb` |

Detailed package results: `artifacts/devices/lg-w5200/perf-native-final-validation.json`,
`artifacts/devices/lg-w5200/{debug,release}-interactive/package-verification.json`, and the two
game output directories above. Firmware, reference inputs and runtime state
were excluded from both distributions.
