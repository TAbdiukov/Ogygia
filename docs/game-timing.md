# Game timing investigation

Corsair and Stone Axe are designed around approximately **4–5 updates per
second** during gameplay, before the time needed to process/draw each update.
The observed 1–2 FPS is slower than their requested cadence. These are game
update periods, not measured physical-handset FPS or the LCD refresh rate.

Two emulator costs compound: the current 100 Hz host timer stretches the
firmware's delays, and original rendering/MMIO plus callback scheduling adds
time before the game registers its next timer. This investigation adds a
repeatable benchmark; production clock/device behavior is unchanged.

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
the firmware conversion and original frame/tick dispatch described in
[gpio-runtime.md](gpio-runtime.md); a physical handset has not been measured.
The handoff left the physical timer frequency UNKNOWN. Its silence did not
establish the subsequently chosen 100 Hz default as correct.

At 100 Hz, 54 ticks take **540 ms**. At 650/3 Hz they take **249.23 ms**.
Thus the current clock stretches this wait by about **2.17 times**, even when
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

## Actual emulator measurements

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
`artifacts/games-final-corsair-{100,217}` and
`artifacts/games-final-stone-{100,217}`. Each contains its own `benchmark.json`,
configuration, firmware/NVRAM hashes, timing rows, original PNG/raw frames,
key steps and milestone results. All four runs reached `sample_completed`
without a diagnostic. These values vary with host load and instrumentation;
earlier exploratory Corsair runs measured about 1.1/1.6 FPS.

217 Hz is the nearest currently supported integer approximation, about 0.154%
above 650/3 Hz. It is useful for comparison, not an exact calibration. It affects
all firmware software timers, not just games. Headless deterministic runs are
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
collects task/PC diagnostic context. A separate eight-second **active Corsair**
profile recorded 54,532 device writes, spending **2.86 seconds** in `Devices.write`; **2.29 seconds** were
task/PC context collection (included in the 2.86 seconds). The raw profile is
`artifacts/games-active-profile/profile.pstats`. This makes per-byte MMIO
observation a concrete optimization candidate, rather than evidence that PNG
rendering is the main delay.

Process CPU usage during the four active samples was approximately **99% of
one core**. Low machine-wide CPU percentages can hide this saturation. A faster
clock alone therefore cannot achieve the nominal 4–5 update cadence here.

## Reproduce

The benchmark uses external firmware and optional copied NVRAM; neither input
is committed or modified. Omit `--nvram` for fresh initialization. Output
contains captures and local test state and should remain ignored.

```powershell
.\.venv\Scripts\python.exe scripts\benchmark_games.py C:\firmware\phone.bif --game corsair --nvram C:\states\phone.nv --output artifacts\corsair-100
.\.venv\Scripts\python.exe scripts\benchmark_games.py C:\firmware\phone.bif --game corsair --nvram C:\states\phone.nv --tick-hz 217 --output artifacts\corsair-217
# Repeat with --game stone-axe.
```

`--seconds` sets the active sample length, `--startup-budget` bounds navigation,
`--quantum` changes host slicing for diagnosis, and `--no-dump` disables routine
numbered frame saves. `--profile` writes `profile.pstats` and adds overhead;
do not compare a profiled FPS result directly with an unprofiled run. A run
that leaves active gameplay reports that shorter window explicitly. A timeout,
diagnostic, or fewer than five observed updates/changed frames exits nonzero.

Validation: the four external-firmware benchmarks above completed, script
compilation passed, and the existing timing/native-callback/display tests
passed **87/87**. No skipped firmware check is counted as a pass.

A calibrated clock change should represent 650/3 Hz exactly and validate other
phone timers. Further performance work should preserve original guest drawing,
MMIO shadows, unknown-access diagnostics and elapsed-time accounting. Increasing
the clock until a desired FPS appears would mask processing delays rather than
establish accurate handset timing.
