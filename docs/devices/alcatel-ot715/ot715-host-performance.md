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
That October 4 policy waited for both consumption and return of original handler
`61CC..61F8`. The later [acknowledged-frame investigation](ot715-elapsed-frame-boundary.md)
found that the return condition could deadlock a timer wait inside this handler;
the current policy clips only an unconsumed frame cause. Original `61F2` may drain
a fresh coalesced cause without calling `6186` again. CPU instructions,
scheduling and IRQ dispatch remain native.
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

**Historical checkpoint:** the following investigation predates the current
fractional free-counter compatibility ratio. That ratio is now implemented and
validated separately in [the virtual-clock notes](ot715-virtual-clock.md).
The one-count-per-phase description below records the earlier model, not the
current default.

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

## Follow-up: remaining host cost, 2026-10-04

The fresh unprofiled, writable-NOR startup experiment retains original reset,
firmware instructions, all device deadlines and host elapsed pacing. It disables
frame files and live audio, with inexpensive per-quantum timing and existing
frame/audio events; these observations add some overhead. An earlier read-only
NOR attempt was rejected as an invalid fresh-boot benchmark because it denies
the firmware's legitimate filesystem writes. No physical ARM clock is inferred
from requested instruction budgets or GSM radio timing.

A 150-quanta original home continuation under cProfile spent 1.535 seconds in
native execution and 1.901 seconds in Python callbacks. Ownership checks made
21,015 host memory reads, including repeated descriptor, owner and handle reads
before pixel stores. The OT display now caches that established metadata until
guest overlapping writes, host writes, mapping changes or complete-state loading
invalidate it. Descriptor/code/owner validity and framebuffer bounds remain
checked. Derived metadata is excluded from save states. An isolated stable
50,000-query ownership fixture improved 18.24 times; six alternating actual
home continuations retained exactly equal CPU banks, RAM/NOR, complete device
state and events, but did **not** demonstrate a whole-phone speed gain from
this cache alone.

A final review corrected the mapping guard to compare descriptor object
identities rather than value equality: equal geometry can describe different
RAM backing after a remap. The regression replaces RAM through the actual map
API with an equal-valued distinct record and erased ownership metadata, without
changing the host-write generation or mapping order. The final focused GUI
and complete-state selection passed 85 tests with zero skips; the updated
two-backend remap regression also passed separately. Transient cache fields
and state exclusions are unchanged. The cache and grouped-hook timing
measurements in this section precede that final safeguard and the rapid-key
lifecycle fixes; they describe those measured workloads, not a new final-build
startup benchmark.

Four separately installed, inactive native instruction gates cost 3.285 times
as much as no gates in an isolated original ARM loop. The OT path now optionally
groups its frame-return, executable-alias flush, NOR restoration and cooperative
poll-wait consumers into one native observer. Live per-consumer arm/disarm bits,
registration order and original successor boundaries remain unchanged. Generic
cores and LG retain separate observers by default; old DLLs and Python retain
the full separate-hook fallback. See the explicit
[callback and stop contract](../../shared/native-hooks.md#explicit-pending-consumer-groups).

Six alternating complete original home continuations with the staged group DLL
matched **all guest state and event history exactly**, including banked CPU
registers, every mapped RAM/NOR byte, state-graph blobs, IRQ/timers, poll repeat
diagnostics, task/device/DSP history and display state. Median 150-quanta time
fell from **1.167607 to 0.967200 seconds**: 1.207 times faster, or about 17% less
wall time for that workload. Four native role fixtures additionally exercise
alias code invalidation, original NOR command/status completion, the committed
DSP-load yield and the original frame handler's POP return. The focused
selection passed **200 tests**, with **16 intentional Python/no-group skips**;
no native role was skipped. Windows Unicorn emitted handled access-violation
diagnostics during initial CPU construction, while pytest completed with exit 0;
these results are not an assertion that the platform diagnostics are resolved.

The fresh 5,000-quanta runs reached identical marker quanta/device ticks and
final CPU state:

| Existing event | Separate gates, host seconds | Grouped gates, host seconds |
| --- | ---: | ---: |
| First uniform white LCD | 6.006 | 4.769 |
| First nonuniform LCD | 13.372 | 12.343 |
| Original startup SEQ request | 19.870 | 16.961 |
| Native playback start to completion | 8.374 | 8.815 |
| Entire bounded run | 44.065 | 44.244 |

The sequence remains 3.051888 seconds of generated PCM and 5,290 board phases
of lifecycle wait. Its host completion and animation are still stretched by
CPU throughput and bounded elapsed-clock debt. Total CPU time was essentially
unchanged (42.8125 versus 42.7969 seconds); **an overall startup speedup is not
established**. The first nonuniform frame is only a display marker, not proof
of the animation start or home transition. This bounded run does not measure
the final home transition or meet the user's roughly 5–6-second whole-startup
target. No clock rates, IRQ/frame gates, guest instructions or scheduler work
were skipped or accelerated to obtain these measurements.

The current fractional timer ratio has already removed the old dominating
`03C37A74/76` free-counter wait from this run (one late pre-frame 50-quanta
window made only 42 MMIO reads). A generic two-PC poll shortcut is therefore
not justified by the current evidence. Next profiling should isolate the
animation's original graphics/IRQ work and remaining native memory observers,
while separating instruction throughput from abstract board phases and host
debt. Reproducers, staged DLL and JSON/CPU profiles are under ignored
`artifacts/devices/alcatel-ot715/performance-followup-20261004/`.

A further grouped 500-quanta cProfile continuation from the verified original
home checkpoint took 3.420 seconds (3.328 CPU seconds), with 711,182 accounted
MMIO reads. Native execution consumed 1.769 self seconds; Python callbacks
consumed 1.451 cumulative seconds. The largest host paths were device reads
(0.730 cumulative seconds), device writes (0.496), LCD transfer observation
(0.346) and poll-accounting flushes (0.252); cached GUI write guards took only
0.056. Executable-alias translation invalidation was absent from the leading
costs. This is attribution under profiling, not a new physical speed claim.
The repeated-read native filter still validates PC, CPSR and the original
effective-address register for every load; weakening those checks would
invalidate its exact-context contract. Optimizing that validation or LCD
observation requires another bounded equivalence measurement.

One such measurement tested Unicorn 2.1.4's documented public
`uc_reg_read_batch(uc, ids, values, 3)` against the three scalar reads, retaining
the same cache layout and every PC/CPSR/effective-register check. A temporary
helper improved an isolated one-million-load fixture by only 1.041 times,
within substantial run variation. Six alternating complete home continuations
again matched all guest state/events, but the batch median was slower
(3.521 versus 3.109 seconds for 500 quanta). **The batch optimization was not
adopted.** Its helper and reproduction results remain ignored artifacts, and
the production cache continues using all three scalar checks.

## Exact-address observer cost, 2026-10-05

The current OT constructor registers 147 exact-address code observers in
addition to the native pending group. Although their Python callbacks run only
at matching PCs, Unicorn's code-hook list adds host cost to unrelated original
instructions. A one-million-instruction ARM fixture, with identical guest CPU
state and zero matching callbacks, took a median 0.017090 seconds without those
registrations and 0.343718 seconds with them: 20.11 times as much host time.
This measures that isolated hook-list cost, not whole-phone performance.

An optional native sorted-PC dispatcher now keeps every guarded exact-address
callback active while replacing the linear hook-list scan. The OT path opts in;
LG, bare cores, older helpers and Python retain their separate-hook behavior.
Live deletion/addition, userdata, errors and supported stop/order semantics
remain explicit in the [shared contract](../../shared/native-hooks.md#explicit-exact-address-dispatch).
No guest instruction, peripheral deadline or clock rate changes here.
The final focused sparse/group/admission-meter selection passed 51 tests with 24
intentional fallback skips; no native sparse or meter case was skipped.

Four alternating 150-slice deterministic continuations from a genuine fresh
native animation-end complete state matched every guest CPU bank, all mapped
RAM/NOR bytes, complete state-graph/blob hashes, recent-block order and all
66,918 trace events per continuation. IRQ/timer/MMIO/polling, task, flash and
DSP histories are included. Complete-state reconstruction retained each
explicit sparse/separate observer selection. These trace-enabled runs prove
equivalence for that workload; their wall times are not release benchmarks.

Fresh source-release measurements with writable isolated NOR and the same
default work policy reached the native Home descriptor marker in 78.217 host
seconds with separate exact-PC observers and 42.277 seconds with the dispatcher,
approximately 1.85 times faster for these individual runs. These are not repeated statistical
trials, and realtime IRQ/debt scheduling produced different quanta/guest times.
An earlier legacy trial hit a SIM-present wake boundary and is retained as a
failed trial, not folded into the successful comparison. These initial reports
pre-date the stricter committed Home-handler return and visible-LCD criterion;
the descriptor marker alone does not prove visible Home or input usability.
The optimized marker still takes 24.231 modeled seconds and does not meet the
real-phone 5–6-second target. Its native animation ended at 13.489 host seconds;
most remaining delay was between that event and the descriptor marker.

A separate 500-slice cProfile continuation from a fresh native animation-end
checkpoint advanced 2,910 phases and completed 1,106 original NOR operations,
with zero flash failures. It spent 7.610 instrumented host seconds: native
execution 1.185 self seconds and Python callbacks 6.098 cumulative seconds.
MMIO reads consumed 2.636 cumulative seconds, including 45,513 IRQ-controller
reads; bus diagnostics and CPU-context collection consumed 1.416 and 0.846
cumulative seconds. NOR successor restoration consumed 0.692 seconds with
11,048 restores and 22,120 translation invalidations. LCD/GUI observation was
absent from the leading costs. These overlapping attribution totals are not
an unprofiled speed benchmark. The continued NOR work supports separately
testing a real reset with firmware-prepared persistent storage; it does not
justify dropping flash status transitions or guest initialization.

Reproducers, staged native builds, the genuine animation-end checkpoint and
profiles are retained under ignored
`artifacts/devices/alcatel-ot715/host-throughput-20261005/`; fresh whole-boot
measurement reports are under `timing-search-20261005/`.

The earlier uncontended comparison repeats complete cold resets with identical
natively saved NOR, source, work policy and SIM, and requires committed native
Home return plus new LCD pixels. Both backends took 5.483 guest seconds;
legacy wall median was 72.171 seconds (range 69.629–74.713), sparse 41.197
(39.404–42.990), two repetitions each. Median CPU time fell 71.758→40.836 seconds;
loading was 0.308–0.426 seconds separately. This establishes a whole-phone
1.75× throughput improvement / 42.9% wall reduction for this route, with deeply
equal reported CPU/device summaries, identical saved NOR deltas and startup PCM.
Complete RAM/banked-register equivalence is tested separately above. It remains
far short of real-time execution. See the full stage table, slice-resolution
experiments and separate actual-window elapsed result in
[startup measurement](ot715-boot-measurement.md#earlier-uncontended-whole-phone-result).

After the final sound, UI and acknowledged-frame correction, four alternating
PC-zero resets again preserved identical guest stages and reported CPU/device,
NOR and startup PCM state. Another user emulator used approximately one CPU
core throughout; it was not stopped. Sparse Home wall times were 51.797 and
47.044 seconds, legacy 84.534 and 86.833. Their medians were 49.421 versus
85.683 seconds, or 42.3% less wall time / 1.73× throughput; CPU medians were
48.852 versus 85.188. These ambient-loaded final-source results must remain
separate from the earlier uncontended set. The final actual-window run passed
native boot without the counter trap at 40.644 host / 24.745 modeled seconds,
but elapsed debt and wall audio/display agreement remain unresolved. Full
stage/provenance tables are in
[final-source measurement](ot715-boot-measurement.md#final-source-whole-phone-result-2026-10-05).

## Crash recovery and remaining host leads

The computer restart interrupted the original full-suite attempts; those logs
do not establish passing tests. Surviving source/native hashes were checked,
and nine corrupted generated debug support files were repaired from the verified
staged package. Firmware and existing saves/captures remained unchanged. The
full-suite retry uses an ignored per-test full-GC plugin and resource ledger;
this test-harness policy is separate from production execution and speed trials.

A bounded core-lifetime probe created twelve cores with 256 sparse registrations
each. All weak references cleared after full GC, private memory returned from
about 42 to 19–20 MB, and no uncollectable objects remained. Plain cores also
retain callback cycles until GC. This excludes a permanent leak in that fixture;
it does not establish what caused the full computer crash. The earlier cached
MMIO test boundary passed separately (56 cases).

A further ignored prototype deduplicated only identical executable-cache
invalidation ranges in `AddressSpace.write_code`. Six alternating native
150-slice continuations matched all CPU banks, RAM/NOR, full graphs/blobs,
recent blocks and 66,918 events. Median wall time changed from 1.63910 to
1.60149 seconds (about 2.35%), with overlapping variation and traces enabled.
No whole-phone release improvement is proved, so the prototype was not adopted.

Stateful IRQ gate reads cannot use the constant DSP-read cache: they change
inhibit depth and interrupt eligibility. Removing those side effects or their
live ownership checks is not a justified optimization. Current leading costs
remain Python MMIO/context/diagnostic callbacks and NOR successor restoration;
the display/window is not the dominant path in the late profile. Isolated
benchmarks must remain separate from quiet, repeated reset-to-visible-Home runs.
