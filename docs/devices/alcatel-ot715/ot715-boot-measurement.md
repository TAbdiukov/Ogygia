# OT-715 startup measurement and work-rate search

The later [Film/Mozart pacing investigation](ot715-ringtone-pacing.md) separates
native note timing from host clip starvation and selects the half work allowance.
The prepared-NOR results below retain their original scale1 configuration and
are historical measurements, not timings for the new default.

Current fresh-reset measurements and the separate elapsed liveness correction
are in the [asynchronous audit](ot715-early-start-audit.md). The prepared-NOR
performance results below describe the preceding published source.

The approximately 50-second startup is substantially a host-throughput problem.
Repeated unthrottled resets with native saved NOR reached visible Home after
5.483 modeled seconds with either observer backend. Earlier published trials with
another phone process using one CPU core reduced median host time from 85.683
to 49.421 seconds (42.3% less, 1.73 times throughput). The earlier uncontended
comparison measured 72.171 → 41.197 seconds. Those conditions remain separate;
neither is the real handset's five-to-six-second host target. Modeled seconds
do not establish an oscillator.

## Reproducer and provenance

`scripts/measure_ot715_boot.py` starts an external image at PC/time zero. Image
loading and construction are timed separately. No checkpoint, guest register,
clock result, branch or peripheral reply is injected by the observer. It records
wall and process CPU time, board phases, frame counters, selectors, native timer
measurements, configuration and source/helper hashes in `measurement.json`.
Source identity is captured before imports and checked after the run; a changed
tree is unsuitable for a final performance comparison. `--meter` separately
enables native instruction admissions and reconciles completed/aborted attempts.
Requested instructions, committed instructions and CPU cycles are distinct.

`--causal` additionally records a sampled `causal.jsonl` timeline, complete
counts of emitted device/IRQ callbacks, and slice/wait observations. Use it with `--meter`
in a separate deterministic attribution run. It supplies no guest reads,
writes, time or interrupts, but its host overhead makes elapsed results
unsuitable for quiet performance comparisons. Noisy polls are sampled to
bound capture size; aggregate callback counts remain complete. Native filtered
gate reads do not emit individual trace callbacks, and sampled status values
or bundled IRQ deliveries cannot reconstruct every source's complete ordering.
Use unsampled producer/deadline edges and per-source pending counts for causal
claims. See the per-domain
[asynchronous audit](ot715-early-start-audit.md) for producer/consumer evidence
and current measurements.

```powershell
$env:OT715_FIRMWARE='C:\firmware\ot715.dat'
.\.venv\Scripts\python.exe -X utf8 -O scripts/measure_ot715_boot.py --output artifacts/devices/alcatel-ot715/boot-trial --timing deterministic
.\.venv\Scripts\python.exe -X utf8 -O scripts/measure_ot715_boot.py --output artifacts/devices/alcatel-ot715/window-trial --timing realtime --window
.\.venv\Scripts\python.exe -X utf8 -O scripts/sweep_ot715_work.py --output artifacts/devices/alcatel-ot715/rate-search --repeats 3
```

Use a new output directory for each trial. `--initial-nor phone.nv` copies native
saved deltas into each isolated PC-zero reset. Omitting it uses the supplied
firmware's original NOR baseline, which performs substantial first-use storage
work. Keep SIM policy, source, input sequence and initial NOR hash identical
within comparisons. `--legacy-observers` selects the previous hook implementation;
`--slice-divisor` subdivides CPU work without multiplying peripheral time.
`--nor-deadline-clock` selects the non-default NOR timing experiment; it must
not be mixed with default-policy performance measurements.
`--profile-stage after_animation` is an expensive attribution run, separate from
unprofiled release measurements. Captures, NOR and external inputs stay ignored.

Observational stages distinguish nonuniform pixels from an initial white clear,
startup score submission from native DSP completion, qualified animation end,
Home entry, its original PUSH/POP and committed caller return, and changed LCD
output relative to live GRAM at Home entry. Entry or descriptor fields alone
cannot prove a visible, usable screen. Physical OK/navigation is checked by the
[native milestone runner](ot715-milestone-validation.md), not inferred here.
Events may overlap. Instruction totals stamped inside a CPU call reflect the
previous completed call; run-boundary totals are the authoritative work counts.

## Earlier prepared-NOR whole-phone result, 2026-10-05

Four uninterrupted PC-zero resets alternated sparse/legacy/sparse/legacy after
the final sound guard, frame-boundary correction, shared UI and native milestone
helper were frozen. Work scale 1, divisor 1, quantum 1000, SIM policy and initial
native English NOR were identical. Python `-O` ran with trace categories, dumps,
profiling and instruction metering disabled. These are **ambient-loaded trials**:
the user's existing release process remained untouched and used approximately
0.97–0.99 CPU seconds per host second. No other diagnostic emulator was launched
concurrently. This measured load must not be combined with the earlier quiet set.

| Observation from guest reset | Guest seconds, both backends | Legacy wall median | Sparse wall median |
| --- | ---: | ---: | ---: |
| First genuinely nonblank LCD | 1.440 | 17.789 | 9.240 |
| Startup audio begins | 1.621 | 21.176 | 11.364 |
| Original animation ends | 4.426 | 66.702 | 37.276 |
| Native startup audio completion | 4.673 | 72.168 | 41.024 |
| Committed Home return and new LCD pixels | 5.483 | 85.683 | 49.421 |

Sparse Home wall times were 51.797 and 47.044 seconds; legacy times were 84.534
and 86.833. Median process CPU time was 48.852 versus 85.188 seconds. Thus the
whole-phone gain survived the final changes and observed host load; the 42.3%
wall reduction is not a microbenchmark claim. Loading/construction took
0.347–0.447 seconds, excluding the setup steps described above.

Quiet final trials deliberately leave requested/committed instruction totals
null; the earlier metered totals below were not remeasured. All four final
trials recorded 297 low-selector CPU calls covering 296 guest phases, then
9208 high-selector calls/phases; the original selector write occurred at phase
295. Native calibration remained baseline 3/new 0, accepted by its original
tolerance but under-resolved and unsuitable as physical-frequency evidence.

All four final reported CPU/CPSR and device summaries matched deeply, apart from
artifact paths. Their 5239 completed NOR operations had zero failures and the
same delta SHA-256 `3c738c8be5c106bc558bf0431b89edcc054376a1924672717a2a6b91560e734c`.
All five final trials, including the window below, completed original START,
eight DATA packets, STOP, cleanup and RELEASE, and produced the same 67294-frame
startup WAV SHA-256 `a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.
Reported snapshots are not a claim of byte-for-byte full-RAM equality; separate
continuation checks establish that stronger property.

One final actual-window realtime run passed the same native Home/changed-LCD
predicate without the free-counter polling trap. It was not repeated and is
not a realtime median or a sparse/legacy realtime comparison:

| Observation | Guest seconds | Host wall seconds |
| --- | ---: | ---: |
| First nonblank LCD | 3.729 | 7.073 |
| Startup audio begins | 5.678 | 10.383 |
| Native startup audio completion | 8.730 | 15.147 |
| Original animation ends | 8.917 | 15.461 |
| Visible Home | 24.745 | 40.644 |

Its Home process CPU time was 39.453 seconds. The elapsed pacer emitted 69361
phases: 42301 were serviced after its anchor and 27060 remained pending. Total
guest time was 42891 phases, including 590 before the elapsed anchor. Its NOR
delta differs from deterministic runs, so cross-mode NOR equivalence is not
claimed. The remaining guest-stage expansion, debt and wall audio/display
agreement remain unresolved even though the phase-dependent deadlock is fixed.

Final machine-readable results are ignored under
`artifacts/devices/alcatel-ot715/host-finalists-final-pacing-20261005/`.
The measured implementation/tool tree was
`a7eae447107ce3c3d135dbf35ee806f7b754f0e2d3ae8b16d43f32e014db5049`,
unchanged during every trial, with parent revision `3fe4189967519f107ee4ad92b039ba0bbca6a2e0`.
The helper was `6d707ce362319f51832673b449133100bbcb54d0c384be0c2138a3364f7b9f4d`
and the native DLL was `d319eae44636d608e79c24bee91d2f47afef658a6de6805340811d0428d88e4b`.
Firmware, initial NOR and host environment are the same as in the earlier set
below. The final regression ledger additionally hashes tests and other scripts;
its wider corpus hash is a separate identity, not a contradictory trial source.
The subsequent correction to `ot715.cli` permits File → Open after a guest
diagnostic while preserving that diagnostic and requiring successful shutdown.
It changes the overall implementation/tool tree to
`dce9c495a498017efe17038af0c1770e814634e82ca9c773f60fa51c0497e737`.
The measurement script never executes that CLI handoff path: its CPU, devices,
display, work policy and observers remain byte-identical to these trials.
The measured tree and later CLI-only correction are explicitly distinct; package
audits and the complete final regression run use the later source.

## Earlier uncontended whole-phone result

Four sequential cold resets alternated sparse/legacy/legacy/sparse observers.
Each started at PC/time zero, with the same committed-English NOR deltas, SIM
present, work scale 1, divisor 1 and quantum 1000. No complete checkpoint supplied
boot state. The source release used Python 3.14.7 `-O`, Unicorn 2.1.4, Windows 11
and an i5-8250U with 8 logical CPUs. Trace categories, frame files, profiling and
instruction metering were disabled; required compatibility guards remained
active. Loading/construction across the four comparisons took 0.310–0.367
seconds (0.308–0.426 across all eight trials). That timer covers machine
construction/helper metadata; it excludes process launch/imports, NOR copying,
window creation and reporting/cleanup. Guest reset begins after these setup
steps, so none of those values is executable-launch-to-screen latency.

| Observation from guest reset | Guest seconds, both backends | Legacy wall median | Sparse wall median |
| --- | ---: | ---: | ---: |
| First genuinely nonblank LCD | 1.440 | 14.661 | 7.684 |
| Startup audio begins | 1.621 | 17.394 | 9.472 |
| Original animation ends | 4.426 | 56.704 | 30.330 |
| Native startup audio completion | 4.673 | 61.071 | 33.740 |
| Committed Home return and new LCD pixels | 5.483 | 72.171 | 41.197 |

Legacy Home wall times were 69.629 and 74.713 seconds; sparse times were 39.404
and 42.990. Median process CPU time fell 71.758→40.836 seconds. Two repetitions
per backend establish a useful measured gain and its range, not a precise
population estimate. The comparable CPU/wall totals and small loading cost
identify host execution as the main deterministic delay. The animation overlaps
audio, and its completion does not force native DSP completion or Home readiness.

All four reported snapshots matched deeply, except output NOR/WAV paths:
current CPU registers/CPSR, full reported device/milestone summaries and 5239
completed NOR operations (zero failures). Saved NOR delta files were identical,
SHA-256 `3c738c8be5c106bc558bf0431b89edcc054376a1924672717a2a6b91560e734c`.
These boot reports do not contain every RAM byte or banked register; those
stronger comparisons belong to the separate continuation experiments below.
All eight finalist trials, including the variants below,
completed original START, eight DATA packets, STOP, cleanup and RELEASE.
Each generated 67294 mono 16-bit frames at 22050 Hz, duration 3.051888 seconds,
WAV SHA-256 `a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`.
PCM equality proves preservation of synthesis; it does not establish wall-time
audio/display synchronization in a phone that still cannot run in real time.

| Separate diagnostic trial | Home guest seconds | Home wall seconds |
| --- | ---: | ---: |
| Work scale 1, slice divisor 2 | 5.428 | 49.500 |
| Work scale 1, slice divisor 4 | 5.428 | 59.440 |
| Actual window, realtime | 24.735 | 41.245 |
| Explicit instruction meter, deterministic | 5.483 | 61.311 |

Smaller host slices retained the intended work rate, but shifted guest completion
about 55 ms and increased host overhead. That shift is a scheduling-resolution
effect; neither setting is promoted. The actual-window run accumulated elapsed
debt: its pacer emitted 69986 phases (about 40.38 seconds), of which 42284 were
serviced and 27702 remained pending. Total guest time was 42874 phases
(24.735 seconds), including 590 before the elapsed anchor. These distinct
origins must be retained; they do not establish a clock-frequency ratio.
Its audio began at 5.918 guest seconds and animation ended at 9.162, compared with
1.621 and 4.426 deterministically. Host debt and event consumption affect the
elapsed-mode model; this is not independent evidence of a slow physical ARM.

The meter run requested 55545184 instructions, admitted 54447038 and committed
54446853, with 185 aborted attempts. Low-selector requested/committed counts were
297000/296199, high-selector 55248184/54150654. Its 61.311-second wall time excludes
it from the quiet performance comparison. The meter distinguishes budget and
retirement, but does not classify every committed instruction as useful work,
polling or IRQ service. Profile costs and observed event waits are separate
attribution. Native calibration remained baseline 3/new 0: under-resolved.

Machine-readable reports, commands, captures and equivalence checks remain in
ignored `artifacts/devices/alcatel-ot715/host-finalists-after-crash-20261005/`.
Initial NOR SHA-256 was
`dc581da3b9aeea5c3d40e2f56b315a3ef3f89b2fbe44083bfb58fc81551c9c84`.
The frozen measured tree was
`7ef9fe943449b5c4bf4901348e40555a9fff73adde5efffa50d235b4ef158d39`,
with parent revision `3fe4189967519f107ee4ad92b039ba0bbca6a2e0` and native DLL
SHA-256 `d319eae44636d608e79c24bee91d2f47afef658a6de6805340811d0428d88e4b`.
This comparison predates the later pre-START configuration-refresh guard found
by fresh physical navigation. That narrow sound-route change, tool-readiness
corrections and final-source validations are reported separately; CPU work,
clock policy and native dispatcher are unchanged.

## What the coarse sweep established

The first bounded deterministic grid used identical native prepared NOR,
SIM present, quantum 1,000, slice divisor 1, and an 80-host-second budget.
Windows 11, Python 3.14.7 with `-O`, Unicorn 2.1.4, and an i5-8250U (four cores,
eight logical CPUs) were used. Required compatibility guards remained active;
expensive trace categories, WAV playback, frame dumps and the work meter were
disabled. Firmware SHA-256 is
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.

Each cell below is **guest seconds / host seconds** from first PC-zero execution.
The Home-entry column is deliberately an entry measurement; that early grid
predated the stricter LCD/committed-return completion predicate.

| Requested work scale | First nonblank | Audio begins | Animation ends | Home entry |
| --- | --- | --- | --- | --- |
| 0.25 | 3.655 / 5.611 | 3.662 / 5.975 | 6.523 / 14.861 | 7.905 / 21.130 |
| 0.5 | 2.178 / 6.481 | 2.300 / 7.212 | 5.138 / 23.008 | 6.246 / 31.567 |
| 1 | 1.440 / 11.354 | 1.621 / 13.490 | 4.426 / 39.454 | 5.454 / 52.131 |
| 2 | 1.108 / 15.561 | 1.298 / 18.834 | 4.131 / 73.252 | budget exhausted |
| 4 | 0.978 / 31.525 | 1.178 / 37.512 | budget exhausted | budget exhausted |
| 8 | 0.905 / 73.158 | budget exhausted | budget exhausted | budget exhausted |
| 16 | budget exhausted | budget exhausted | budget exhausted | budget exhausted |

Increasing work shortened CPU-bound guest stages toward a plateau but increased
host cost markedly. The original score still occupied 5,290 phases
(3.051923 modeled seconds; 3.051888 seconds of generated PCM). Animation ended
slightly before DSP completion; the observer does not force the two into an
additive schedule. No startup sleep requests occurred in this grid. Calibration
baseline/new deltas fell from 14/2 to 7/1, 3/0, 1/0, then 0/0: the high-rate
checks are under-resolved, even when their unchanged native branch accepts.

This full range does not establish a reliable complete-boot bisection bracket:
four trials exhausted their wall budget, high-rate calibration loses resolution,
and a lower allowance's shorter host time trades away guest-stage timing.
The search tool reports missing/failing trials and variability, refuses plateaus
or nonmonotonic/unstable brackets, and repeats candidates before refinement.
It rejects nonzero child exits and changed/unverified source even when a child
report claims completed boot. Every refinement must agree with its endpoints
and all prior monotonic evidence; a contradictory interior sample stops the
search rather than silently narrowing a false bracket.
No scale was promoted by that coarse sweep. Its defaults were 1,000/6,000
requested instructions per compatibility phase. The later
[ringtone/input investigation](ot715-ringtone-pacing.md) selected scale `"1/2"`
(500/3,000) while retaining the provisional sixfold selector relationship.

## Causes and implemented improvement

The [host profile](ot715-host-performance.md) identified 147 exact-PC observers
whose Unicorn registration list slowed even nonmatching original instructions.
The OT-selected native dispatcher retains their callbacks, order and guards.
An initial fresh-image realtime comparison improved Home-entry host time from
78.217 to 42.277 seconds (1.85 times). It used a weaker descriptor marker and
different initial NOR from the final repeated comparison above; it is historical
evidence, not another equivalent trial. The much larger isolated hook benchmark
must not be quoted as full startup speed. Complete-state/trace equivalence was
checked separately. LG and generic cores retain their default separate hooks.

The subsequent [acknowledged-frame investigation](ot715-elapsed-frame-boundary.md)
found a phase-dependent deadlock: an active handler could freeze the independent
free counter after acknowledging its previous frame. OT pacing now permits
the next coalesced edge after acknowledgement while retaining pending-cause
and device-deadline limits. Original delay/IRQ/DSP continuation and 21 focused
tests validate that correction; the earlier realtime table above predates it.
Repeated startup artwork is a native class11/state23 service-readiness view:
original unavailable-service replies, rather than a second score or pending
SIM-presence response, trigger it. Its provider initialization delay remains
an open lead, not a justification for fabricated successful replies.

Realtime pacing additionally carries host debt and clips advancement at pending
frame/serial/DSP/NOR boundaries so original handlers can consume events. Its
guest boot took about 24 seconds in those runs, compared with about 5.5 in the
deterministic grid. That difference needs continued scheduler/domain analysis;
it is not evidence for an ARM MHz correction. The later stage includes thousands
of real NOR transactions, MMIO gate/query work and callbacks. A profiled
500-slice continuation completed 1,106 NOR operations; MMIO/diagnostics and NOR
restoration dominated Python costs. Flash completion is poll- or time-driven,
so counting transactions times two phases would misidentify the wait.

The [complete native calibration](ot715-clock-calibration-evidence.md) establishes
a relative constraint only. Timer1's independent oscillator/prescaler, absolute
ARM rate, memory wait states, unsupported selectors and CLOCK_MODE reset remain
unknown. No MHz profile or later-phone ASIC/memory transplant is justified.
Next work should measure live kernel/IRQ and NOR phases with independent timing
anchors, then optimize an evidenced host path with full-state equivalence.

## Earlier published-source validation (before the asynchronous audit)

One complete final-source suite collected 4,922 tests: **4,897 passed, 25 skipped,
zero failed**, in 1,448.89 seconds. Both external OT-715 and W5200 firmware paths
were set and their hashes were unchanged. The skips were 17 intentional Python
pending-group variants, six intentional Python sparse-hook variants and two
Windows symlink-privilege checks. The 376-file implementation/test/tool corpus
remained `019780212f7aec68b030b1107e74625748d270191efbb22526f7a2e5ab6a707a`
before and after; the selected native helper remained `d319eae44636d608e79c24bee91d2f47afef658a6de6805340811d0428d88e4b`.

An earlier complete run was **4,885 passed, one failed, 25 skipped**: an old
wrapper imported a renamed frame-boundary test helper. Repairing that wrapper
and adding the later CLI handoff tests preceded the final complete run. Targeted
reruns and the earlier run are not aggregated into the all-green result.
The ignored `artifacts/shared/throughput-final-validation-20261005/` ledger
retains both results, precise skip categories and source identities.

The final suite used a host-only per-test collection harness to bound retained
test machines: peak working set was 226.4 MB and available system memory stayed
above 2.03 GB. This is test resource management, not a production performance
claim or evidence that antivirus caused the earlier computer crash.
Fresh native game and durable language evidence are reported in
[milestone validation](ot715-milestone-validation.md), including the explicit
170C projectile-sound blocker rather than an all-controls success claim.

The established debug and release builds both exited zero. Debug was staged and
installed; release used `-NoInstall`, preserving the user's running release
process. Three runtime self-tests passed (debug staged/installed, release staged).
Both new packages matched all 127 embedded source modules, 197 support files,
the native helper and separate model language guides. Packaged Tcl/Tk 9 DLLs
initialized their embedded script libraries and a hidden chooser owner; picker
cancellation was mocked, so this does not claim a manually exercised visible
file dialog. Renamed-file hash scans found no supplied private inputs bundled.

Six fresh, isolated, bounded package runs passed: OT SIM/no-SIM and LG no-SIM
physical-key/audio-worker routes in each build. Their expected budget exits are
not complete-UI-boot claims. All four OT runs produced the same startup WAV hash
above, eight DATA packets and one each of endpoint acknowledgement, STOP,
cleanup and RELEASE. Both LG LCD hashes were
`fd399a68d94c5e6646e8437c6d7820884a5619379c5536e242395eb98d567f05`.
Both external firmware images, NOR/saves and all 25,428 static protected files
were unchanged. Exactly two identified live `main-latest` display captures
changed while the old release process remained active; the initial failed
whole-inventory check and their sampled hashes were retained separately.

The six original smoke commands used their package working-directory default
NVRAM path; captures were isolated and each run explicitly reset initial NOR.
Installed storage matched its pre-build hashes afterward. The newly generated
LG W5200 NVRAM, named `phone.nv` by that release, was retained under its
smoke artifacts, leaving the portable package clean. The ignored smoke helper
now gives future runs an explicit output-owned NVRAM path. No user storage
file was relocated.

| New executable | SHA-256 |
| --- | --- |
| Debug | `1f8a5b21a0fa774a5b8a907acf83f794fbdd6193e2cf5fbd6e31008a73da6801` |
| Release | `b0c0b7b1b2e4930c307c902fb49d36f3536d48763a0aa1732fb02a00ba306acc` |

Build, audit, smoke and final commit/source mappings are retained in the ignored
shared validation ledger. The installed release is deliberately still the user's
old copy; use the newly staged complete package for these changes.
