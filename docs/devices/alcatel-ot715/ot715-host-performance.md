# OT-715 instruction observer throughput

## October 4 quiet interrupt-controller queries

OT's pending-line properties now return zero before scanning all 28 source
configurations when no unmasked source is pending. An active source still
uses its live configuration, including direct changes and restored lists;
there is no routing cache or change to masks, pending causes, gates, IRQ
delivery or device timing. Generic and LG code are unchanged.

Six alternating baseline/current samples of 200,000 property queries each
reduce median quiet-controller wall time from 0.415621 to 0.024356 seconds
(17.06x), and masked-pending queries from 0.439971 to 0.027029 seconds
(16.28x). This measures isolated Python controller queries, not original
firmware or whole-phone throughput; it makes no reset-to-menu speed claim.
The focused IRQ/timer/gate/software-source selection passes **129 tests,
no skips**, with seven external-image cases explicitly deselected. The added
regression checks avoided quiet routing scans, retained masked causes, live
configuration changes and subsequent mask/clear transitions. Measurements,
reproducer and test log are under
`artifacts/devices/alcatel-ot715/milestone-performance-20261004/`.

The proved pending DSP snapshot cache also permits a finite batch of up to
4,096 original reads instead of 128. Each batch remains clipped before the
next sampled trace, 4,096-read warning and 65,536-read blocker. Every native
hit still checks PC, full CPSR, width and effective address; device/slice
boundaries drain counts and invalidate authorization as before. The final
64-read ring and all original instructions, quanta and device times remain
unchanged. No native DLL or generic behavior changed.

Six alternating original-loop samples (60,000 instructions/20,000 reads
each) reduce median wall time from 11.54 to 4.28 milliseconds (2.69x), with
identical CPU/device state, polling history, rings and events. Four separate
150-quantum continuations from the fresh post-audio home checkpoint match
complete guest graphs/blobs, all CPU banks, mapped memory/NOR hashes and
diagnostic events; their noisy medians are 1.172 and 1.136 seconds. That is
**no meaningful whole-phone speedup evidence**. The polling selection passes
**40 tests, no skips**, with one external-byte check deselected, including
a batch larger than the history ring, exact trace/warning/blocker limits and
existing mode/address/code/transaction invalidation cases. The same artifact
folder contains `poll-budget-benchmark.json` and `poll-cap-tests.log`.

## October 4 clock domains and native read filters

The compatibility profile now advances the free counter by `6144/325` counts
per board phase, retaining an integer remainder. This corrects the inferred
18.9046-fold counter/frame mismatch described below. Strict mode retains its
previous ratio. The three compare counters remain in guest-work time so the
original baseline/new-times-six CPU calibration still executes unchanged.
`free_counter_ratio` is an explicit OT profile setting, not a CPU-frequency claim.

Windowed Auto mode uses elapsed monotonic host time after native frame-timer
initialization, at an inferred `5200/3` board phases/second. Headless Auto mode
remains deterministic. `--realtime`, `--deterministic`, and the `timing_mode`
host setting select this policy. Unconsumed host time remains debt: advancement
stops at DSP, serial/SIM, ADC, flash and mailbox deadlines, and at frame edges.
The next frame waits for both consumption and return of original handler
`61CC..61F8`; otherwise its native status-drain loop could discard a new frame
without calling `6186`. CPU instructions, scheduling and IRQ dispatch remain native.
An exact, pending DSP snapshot wait may cross one masked frame edge to its
causal completion deadline. The frame cause remains a coalesced one-bit latch;
freezing every board clock under IRQ masking would deadlock the native critical
section. An unread SIM byte likewise gates the next byte, not unrelated DSP time.

Elapsed mode can yield after the original `544A` load commits at `544C`, when
that load proves the DSP snapshot is still pending. It resumes the original
shift/branch/load sequence after normal device advancement. No PC skip, forced
ready bit or invented instruction-quantum charge is used. Deterministic mode
retains the full loop; `native_poll_cache=false` disables both accelerations.

Additional optimizations preserve deterministic guest execution:

- A generic native MMIO filter serves finite runs of an already-established,
  unchanged read. OT alone authorizes the original `544A` halfword load from
  `06006028` while a requested DSP snapshot is pending. Every hit checks PC,
  full CPSR, width and live R3+8. Device advancement, writes and mismatches
  invalidate authorization. Counts, the last 64 accesses, sampled trace events,
  the 4096-read warning and the 65536-read blocker remain intact.
- A generic native memory-read observer skips Python only for complete,
  supported-width accesses to synchronized NOR in ARRAY mode. OT disarms it
  before commands, pending operations and temporary overlays. Query/status
  reads, busy-poll consumption, boundary failures and ARM7 corrections retain
  the original device path. Legacy helpers keep the complete Python observer.
- GUI code fingerprints are checked once per unchanged generation. Host writes
  and guest writes through either code alias invalidate that check; live GUI
  ownership, allocation and bounds checks remain per write.

The counter-only fresh reset reached 107 SIM APDUs and 18 changed frames at
tick 16499 without traps. The native polling filter produced the same guest
checkpoints. Isolated cached/uncached load tests match CPU, DSP, read counts,
recent accesses and traces, including both polling thresholds. A running GUI/
SIM checkpoint also resumed with matching CPU, RAM, NOR and device state.
Elapsed pacing exposes additional previously unvisited analog resource paths;
their exact typed guards are documented in the analog-delay evidence.

A controlled original-loop benchmark executed 60,000 Thumb instructions and
20,000 reads per sample, alternating four cached and four uncached samples.
CPU/device state, read counts, recent-access rings, poll histories and traces
matched exactly. Median wall time fell from 0.841 s to 0.051 s (16.37x);
median process CPU time improved 14.83x. This measures the polling hotspot,
with cooperative pacing disabled, rather than total handset startup.
Ignored evidence: `artifacts/devices/alcatel-ot715/ot715-poll-cache-benchmark-oct04.json`.

A fresh elapsed boot reached the original home screen with 106 native SIM
APDUs. A complete late save state restored the original startup DSP history;
500 deterministic continuation quanta matched all ARM banks, RAM/NOR hashes,
IRQ, timers, bus history, factory guards, SIM and display with polling caching
off/on. That sample took 15.56 s / 3.87 s, but overlapped the final test run and
is not a controlled whole-phone speed claim. After load, physical OK/Down/OK
opened the original SMS submenu at tick62198 and completed three key tones
without changing protected NOR. Earlier experimental archives omitted callable
DSP guard state; they are not evidence of valid sound/input restoration.
Evidence: `artifacts/devices/alcatel-ot715/ot715-complete-state-boot-20261004/`,
`artifacts/devices/alcatel-ot715/ot715-late-complete-state-validation-20261004/` and
`artifacts/devices/alcatel-ot715/ot715-restored-complete-menu-20261004/`.

These changes do not yet establish a five-second reset-to-menu time. Startup
still includes substantial original CPU/IRQ/rendering work, and elapsed-time
debt explicitly reports when the host cannot service the inferred board rate.
Historical measurements below describe their original checkpoint and settings.

## September 27 startup profiling and overhead reductions

A fresh headless original-image run with the local SIM reproduced the slow
startup without a host window. At ticks 3500–3650, 223,402 of 223,629 MMIO reads
were timer reads. Under cProfile, MMIO callbacks took 9.793 of 11.725 seconds;
bus diagnostic recording took 6.801 seconds, including 5.263 seconds building
CPU position/mode context. Surface refresh took 0.010 seconds and trace handling
0.055 seconds. These nested times overlap; they must not be added together.
This segment is CPU-bound polling, not frame saving or a deliberate host sleep.

The implemented, timing-neutral optimizations are:

- Read live PC/CPSR together using reusable binding buffers. The shared ARM
  helper has no hardware addresses; only OT-715 opts into it. No register value
  is cached, and normal LG register access is unchanged.
- Cache bounded, exact OT device routes while preserving ordered boundary
  checks, unknown accesses, per-read device calls and diagnostics.
- Let quiescent NOR array loads use their already synchronized mapped bytes
  after width/bounds validation. Commands, status, pending repairs and ARM7
  unaligned correction keep their existing paths.
- Remove unused LCD context construction and GUI dirty-row calculations after
  the LCD becomes the active source. Firmware/descriptor checks remain intact.

The same 150-tick profile now makes 4,512,207 Python calls versus 8,094,096
(44% fewer). Unprofiled ticks 1000–3500 took 76.174 seconds before and 62.196
seconds after in these samples, but another phone session began during this
comparison: these are not a controlled end-to-end speedup claim. The firmware
still runs substantially slower than the user's roughly five-second reference.
The separate clock-domain finding below is deliberately deferred.

Focused combined validation: **397 passed, no skips**, covering generic CPU
state/exceptions, OT routing, NOR bus, GUI observation, IRQ delivery and native
reset boot, using the external firmware. Additional display/NOR tests were
run during development. No full LG regression was repeated for this checkpoint.
Ignored phase profiles and state checkpoints are under
`artifacts/devices/alcatel-ot715/ot715-startup-perf-baseline` and `artifacts/devices/alcatel-ot715/ot715-startup-perf-optimized`.
Use `scripts/profile_ot715.py EXTERNAL.dat --sim --warmup 3500 --quanta 150
--output artifacts/devices/alcatel-ot715/NEW-DIRECTORY` for another isolated headless sample. It uses
fresh in-memory NOR and never reads or saves the user's NVRAM.

Both executable modes can be built without touching a running phone using
`scripts/build.ps1 -Mode debug -NoInstall` (or `release`). The reported clean
package directory is complete and self-tested; keep its files together.

Final checkpoint: **all ten saved states through tick 14000 match exactly**
before/after, including CPU, device snapshots, low/initialized RAM and NOR hashes,
12 changed frames, 7,738,756 reads and 277,707 writes. Only the isolated NVRAM
pathname was normalized for comparison. Later timing samples overlapped builds
and are excluded from speedup claims. Debug and release packages passed runtime
self-tests and original-firmware 350-quantum smoke runs; all 106 embedded source
modules matched current source. The profiling helper's short smoke run passed.
New packages are under `dist/w5200emu-performance-20260927-debug` and
`dist/w5200emu-performance-20260927-release`; the running installed release and
its files were not replaced. Audit: `artifacts/devices/alcatel-ot715/ot715-performance-packages.json`.

The September 2026 OT-715 investigation measured substantial host overhead in
two global instruction hooks: NOR array restoration and executable-memory alias
invalidation. Both correctly ran before every instruction, but entered Python
even when their work queues were empty. This was independent of firmware
assertions and trace output. No guest CPU budget or device timing was increased.

## Evidence and measured limits

With tracing disabled, a fresh original-firmware reset lasting 350 deterministic
quanta produced 529,200 calls to each observer. A profiled run spent 3.325 host
seconds overall; the exact-PC OT compatibility observers ran only 1,057 times
and accounted for 0.022 seconds. NOR data reads and MMIO still have meaningful
cost, so this change does not promise the same speedup throughout the phone UI.

The production implementation was then measured with the same source, firmware,
native alignment/history observers and default device timing. The older ABI1
helper selected the full Python pending-hook fallback; a separately built new
helper selected the native pending flag. The table is one short, unprofiled
sample on the development computer, not a frame-rate or MHz specification.

| Workload | Python pending hooks | Native pending hooks | Ratio |
| --- | ---: | ---: | ---: |
| 1,000,000-instruction isolated RAM loop | 2.695 s | 0.344 s | 7.83x |
| Original firmware reset, 350 quanta | 3.075 s | 0.924 s | 3.33x |

Both reset runs ended at device tick 349, PC `03C12FE2`, with 5,458 MMIO reads
and 199 writes. Their CPU registers/CPSR, all mapped low RAM, 2 MiB initialized
RAM, 6 MiB NOR, milestones and IRQ/timer/serial/flash/frame/board-event/DSP/mailbox
snapshots matched exactly. Both repair flags were inactive at the end.
The original external firmware SHA-256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Ignored diagnostic artifacts are under `artifacts/devices/alcatel-ot715/ot715-host-profile/`, including
`production-pending-results.json`; firmware and captures are not repository inputs.

## Ordering and compatibility

`NativeHooks.pending_code_hook()` is a generic, permanently installed
instruction hook. A producer arms a native flag when it queues work. The native
observer crosses into Python only while that flag is set. The consumer disarms
before draining, so a nested producer can rearm without losing new work.
Publication, guest execution and draining remain on the same host thread.

The observer stays installed before code translation. It runs at the next
**actual** instruction, including an already translated successor or a
nonsequential target reached by a load into PC. Nothing is deferred to block end
and no successor address is guessed. Existing NOR repair at run boundaries and
alias cache invalidation remain intact. The generic C helper knows nothing
about Alcatel, LG, flash commands or address maps.

The callback uses Unicorn's existing guarded Python wrapper, preserving
exception/interrupt propagation and hook lifetime retention. Closing the hook
disarms it and removes its retained callback. The DLL adds optional
`phoneemu_pending_code_filter` and `phoneemu_pending_code_size` exports while
retaining ABI1. An older helper uses Python for this feature and continues
using its native alignment/history support; a missing helper retains all Python
paths. Diagnostics expose the selected feature through
`native_hooks.snapshot()['pending_code']`; an individual hook exposes `backend`
and `active` for inspection. The standard native-helper build packages the new
exports without a separate build mode.

## Focused validation

The focused selection passed **101 tests, zero skips**, in 2.09 seconds:
`test_pending_code_hooks.py`, `test_memory_alias.py`, `test_ot715_flash_bus.py`,
`test_native_hooks.py` and `test_native_build.py`. Alias and flash tests run both
Python and native pending hooks, with explicit backend assertions. They cover
ARM/Thumb already translated successors, branch targets, status loads into PC,
self-modifying executable aliases, transient flash overlay restoration,
exceptions/interrupts, close/lifetime, rearming during drain and old-DLL fallback.

On Windows, the fixture-only `PHONEEMU_TEST_NATIVE_DLL` variable selects a staged
helper while another process still holds the canonical DLL. Native pending-hook
cases skip explicitly if the extension is absent; those skips are not a native
validation result. The measured run used a new staged DLL and had no skips.
The existing live emulator DLL was not replaced during this validation.

This change adds no HLE, guessed hardware behavior, firmware patch or CPU timing
policy. Full firmware/LG regression and packaged builds belong to the enclosing
integration checkpoint; these focused results do not substitute for them.

## Deferred investigation: independent timebase and frame rates

The later startup profile identifies a second issue beyond callback overhead.
This section records evidence only: **no timer cadence change is implemented**.
The source still advances the free-running `0600D000/4/8` counter by one per
device tick, independently retaining the existing compare-timer behavior.

The ignored `artifacts/devices/alcatel-ot715/ot715-startup-perf-baseline/3500-state.json` and
`3650-state.json` both show the original delay at `03C37A74..82`, with
R2=start1162, R3=target5514, R4=`0600D000`, and LR=`03C1A5F5`.
The original loads at `37A74/76` reread the counter until stable; the later
comparisons wait until it passes the target. This is a legitimate finite wait,
not the infinite loop suggested by the C representation's damaged wrap path.
The requested span is 4352 raw counts, and its nonwrapping exit is at 5515.

Raw caller `03C1A5D0..F4` reads elapsed time through `03C378E8(0)`, subtracts
the timestamp at `03080738`, compares with 150, and requests
`(150-elapsed)*32` raw counts if still short. The captured span is `136*32`.
The C representation incorrectly folds the saved timestamp subtraction into
an addition of one; the raw load at `1A5DC` and subtraction at `1A5E0` prevail.
It is a minimum elapsed-time wait, not an unconditional fixed delay.

The raw counter conversions support separate clock domains:

- `03C378E8` mode0 reconstructs `counter>>5` and applies an approximately
  `125/128` conversion at `37918..2C`; mode2 reconstructs `counter>>15`.
  Modes3/4/5 divide the upper counter limbs by 30/180/1800.
- `03C379CC..37A3C` computes elapsed whole units from `counter>>15`, plus
  ten fractional bits, then returns `1000*whole + (1000*fraction>>10)`.
  This is the existing **STRONG INFERENCE** for a 32,768-count timebase unit,
  conventionally seconds; it is not a measured oscillator or CPU frequency.
- Original copied converter `0000AF30`, at raw offset `00507188+AF30`,
  converts unit3 to `floor(13*N/6)+1`, unit4 to `floor(650*N/3)+1`, and
  units5/6/7 to `13000*N`, `78000*N`, `780000*N`. Its table and literals
  were checked in the external binary. The matching second/minute/six-minute/
  hour relationships strongly support `650/3` frame counts per timebase unit.

Together these conversions imply approximately `49152/325` free-counter counts
per frame. The compatibility board currently supplies only eight, because a
frame is eight abstract phases and the free counter advances once per phase.
That is a candidate **18.9046-fold relative-rate mismatch**. The captured
4352-count wait corresponds to about132.8ms under the inferred counter units,
but occupies544 current emulated frames. This does not establish real handset
startup duration; CPU throughput and other initialization work also matter.

A proposed next investigation is an explicit OT compatibility free-counter
ratio `6144/325` per abstract phase, accumulated with an integer remainder.
It must leave the three `06009000/9100/9200` compare timers independent:
native CPU calibration measures `0600910C`, not this free-running counter.
Original `03C38FBC` also writes `A814` to `0600D01C` (literals `C39078/7C`),
but its physical divider bits remain unknown; no specific register divisor
should be invented from that value. CPU selector0/10's sixfold work ratio
does not establish the absolute rate of either peripheral clock.

Before enabling a different ratio, test fractional/chunk accumulation,
48-bit rollover, stable consecutive reads, unchanged compare IRQ timing,
the original delay's wrap and nonwrap paths, actual calibration measurements,
and an uninterrupted reset with native UI/card/timer activity. Keep this
behavioral timing experiment separate from optimizations that preserve exact
guest state and device ticks. Neither the ratio nor a poll-loop shortcut is
part of the current performance changes.
