# OT-208 performance evidence

## TEST SIM Stopwatch wall time, 2026-12-03

**CONFIRMED.** A running Split timing replay on the external ALNL1 image
advanced the screen from 0.48 to 1.45 seconds over 34,720,000 device ticks.
That span is approximately 1.002 nominal guest seconds and contains exactly
217 GSM frames. The native kernel counter at `40005ED8` advanced 217 times,
with no change to the timer profile. The instrumented short replay observed
the increment at `40000CCC` and the MMI task reading the counter via
`40000C44` and `081D4328`. The displayed value was sampled on native LCD
updates. The long run took 89.39 seconds of wall time while other local tasks
were also running. The tested guest clock did not account for the reported
30–40× wall-clock slowdown. Physical handset clock calibration remains
**UNKNOWN**.

A profile of the same saved Stopwatch highlighted stop-history copies on
unrelated MMIO reads, full BSI diagnostic snapshots on native receive
requests, and duplicate serialization of each accepted receive request.
The replay now checks the configuration address before looking up the
stop history, projects only the current BSI write-bank fields the existing
proof reads, and reuses the just-computed request digest in that read.

| Same 12,000,000-device-tick replay | Previous | Candidate |
| --- | ---: | ---: |
| Wall time | 33.10 s | 9.61 s |
| Process CPU time | 31.59 s | 9.53 s |
| Native kernel counter advance | 75 | 75 |
| Visible stopwatch | 0.48 to 0.77 s | 0.48 to 0.77 s |

Both runs used the 512-admission window budget and ended at the same device
tick, CPU admission, and native RGB565 frame. The saved machine state
matched apart from archive creation time. A separate earlier baseline took
23.30 seconds for the same interval. These samples measure one saved route
under local load. Real-time performance remains open.

## Cold startup to native standby, 2026-11-28

**CONFIRMED:** A headless cold run of the external ALNL1 package, with
empty writable NOR, no SIM and a 100,000-admission quantum, reached the
native `Plaats SIM` screen in 462.36 seconds. The previous build took
616.49 seconds under the same setup. Both runs rendered the startup logo
at admission 10,350,943 (2.75 and 3.26 wall-clock seconds, respectively).
Both reached the native ready checkpoint at PC `0x0801C642`, CPU admission
194,613,970 and device tick 221,121,969. Frame 8 had the same RGB565 hash,
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.
These local runs overlapped other workloads. They measure first-boot
emulator performance and still exceed the reported 10-second handset startup.

The flash setup hot path is four word accesses to `0x80010050` from the
[native copied NOR helper](unlocked-variant.md). The runtime bytes from
`0x3B4` through `0x3D7` matched the exact firmware's source block and
literal pool. The board now routes those accesses directly to its existing
retained EMI word when remap, flash ownership, live code and pending
device state agree. It still records each MMIO access and applies the
original poll accounting. Other contexts use the full diagnostic dispatch.
The two MED programming observers also check the candidate address and
caller before collecting request proofs.

In a separate alternating comparison of the first 18,000,000 admissions,
median execution time was 30.25 seconds through full dispatch and 10.26
seconds with the copied-helper route. All 143,514 ordered trace events and
the complete save-state contents matched, excluding the archive creation
timestamp. A direct-dispatch experiment for two TDMA time registers showed
no benefit on the tested replay and was dropped.

A later receive-job profile found 7,060 canonical digest calls in just
20,000 admissions. Repeated validation and hashing of accumulated native
request histories dominated that sample. This is a remaining optimization
target. Any change must preserve the live provenance checks, saved request
history and virtual-input limits. A reset with an existing external NOR
store took a different receive-job path and stopped at the current
underflow guard, so there is no complete persisted-boot timing here.

Timing logs, trace comparisons and the profile are external under
`research/ot208-startup-speed/`.

## Shared-window responsiveness and SIM history, 2026-11-28

The OT-208 launcher polls SDL between CPU runs on the same thread. Its
100,000-admission profile quantum allowed a single run to delay the next
window update even when a device deadline cut the run short. Like the
[OT-715 run loop](../../../src/ot715/machine.py), the unlimited OT-208
window now alternates short CPU runs and host polling. It caps each request
at 512 admissions. The model still schedules device deadlines and the
launcher uses the configured quantum for headless and explicitly bounded
diagnostic runs. The stopped window presents its status before the
diagnostic files are written. Complete diagnostic JSON uses compact encoding.

The busy native SIM logger spent much of its time copying the card and DMA
histories to compare them with their captured entry proofs. The hot SIM
status and logger checks now read current histories synchronously through
the original owners, following the [OT-756 allocation reductions](../alcatel-ot715/ot756-to-ot715-optimization-guide.md#2-remove-allocation-from-current-validation-not-validation-itself).
They still compare the full required fields and exact types. Custom snapshot
callbacks use their original path, public snapshots remain detached and
saved proofs own their copies. DMA configuration digests copy only the last
transfer and setup fields they project. All earlier rows are read live.

| Measured replay | Previous | Candidate |
| --- | ---: | ---: |
| Main-menu SDL poll gap, median / longest | 66.5 / 121.7 ms | 9.1 / 33.1 ms |
| Busy SIM execution, two samples at the same profile quantum | 4.54 / 6.64 s | 3.92 / 3.46 s |
| 137 retained DMA configuration digests, median | 1.943 s | 0.436 s |

The SDL measurement used the dummy display, real external ALNL1 firmware
and the same released TEST SIM main-menu archive. Both runs reached CPU
210883270, device tick 372728224 and frame 63. The separate 45-quantum
copy-versus-borrow controls compared the complete parsed diagnostics, exact
trace files, SRAM and remapped RAM for both the main-menu and busy-SIM
workloads. The two main-menu end-state archives also matched all 242
entries after excluding the creation timestamp. All 137 configuration
digests matched and the live DMA history compared equal before and after.

The shorter slices still allow an expensive single operation to delay a
window update. The busy SIM replay's longest sampled gap at 512 admissions
was 607 ms, compared with 1,025 and 1,430 ms in the two full-quantum copying
controls. An internal OK press and release at 512 admissions from the
reported Searching save state still rendered native main-menu frame 62
with RGB565 hash
`9e214749b17508f852d46171eb71d2b6e0c3a9e3f4393410b1d0bb693ec34d80`.
These are bounded replay results under local load. Evidence is external
under `research/ot208-throughput-20261128`.

## Accepted-write observer, 2026-11-03

**CONFIRMED profiling:** the first-keytone observer previously requested a
complete SHERIF snapshot after every accepted MCU write, although this part of
the observer consumed only `counts.writes`. Producing that snapshot sorts and
hashes the authoritative map and copies diagnostic history.

`VirtualKeytoneStart` now accepts an optional `sherif_write_count` callback.
The normal Machine supplies the actual owner's current write counter. The
observer still receives every accepted write, requires an exact positive
integer, enforces continuous increments after its idle input, and permanently
invalidates gaps, replays and subsequent control rewrites. It creates no input
credit before the guarded idle test. The full `_history` proof remains at
request, poll and wait boundaries; its ownership, firmware, word/mask, recent
store and cursor checks are unchanged.

The callback is host infrastructure, excluded from state archives and rebound
by the normal constructor. It is neither a cached cursor nor a saved permission.
An omitted callback, including an older object without the attribute, retains
the full-snapshot implementation. Public snapshots and guest policy identity
are unchanged. No native instruction, MMIO access, width, device event or clock
increment is omitted.

## Matched native measurement

The external research harness
`research/profile_keytone_cursor_pair_20261103.py` loads the genuine
`states/standby-second-stop.ppst` through the normal active-profile loader for
each sample. That archive's SHA256 is
`aaaf3727b9a0b5d4801430286a8ef641c8e22ee68f15765d3bd333c21f6020e9`.
Both alternatives execute 2,000,000 native instruction admissions without a
contact, guest patch or extra input. The reference leg changes only the host
callback to `None`, selecting the preserved full-snapshot fallback.

Evidence is under external
`research/performance-keytone-cursor-pair-20261103-1735/`. Its
`benchmark.json` SHA256 is
`cb780405ba484d980b5715559d8a67ded0c7e2cd4f1267cb0e32a268bc2fb0cc`.

| Measurement | Direct counter | Full snapshot fallback |
| --- | ---: | ---: |
| Profiled observer calls | 12,210 | 12,210 |
| Profiled SHERIF snapshot calls | 1,665 | 13,875 |
| Observer cumulative profiled seconds | 0.066 | 8.248 |
| Unprofiled run seconds, two samples | 23.511 / 20.798 | 25.428 / 24.227 |
| Median unprofiled run seconds | 22.155 | 24.828 |

Exactly 12,210 unnecessary full snapshots disappear. The local median ratio is
about 1.12 times faster in this bounded standby workload. These concurrent,
short measurements establish neither general emulator speed nor native FPS;
profiled cumulative costs overlap and must not be added.

**CONFIRMED complete-state comparison:** all six resulting archives have the
same 18,113-node model graph, CPU banks/CP15, memory descriptions, device and
input histories, NOR data and all 56 blob payloads. Only archive `created_utc`
metadata differs. Instruction clocks are194613970→196613970 and device clocks
221121969→310028860 in both alternatives, including the same native idle sleep.
All samples finish `budget_exhausted` without a trap.

Every initially present source/profile hash remained unchanged during this
comparison. A separate, unwired second-keytone module was added concurrently;
the aggregate source flag therefore remains false, as recorded rather than
rewritten. `source-amendment.json` identifies that sole addition and confirms
it is absent from the captured model graph. The Machine, state adapter and
profile used by the benchmark did not change.

The focused cursor regression file passes28 checks with zero skips. It covers
1,000 counter-only observations without snapshot construction, strict scalar
types, default/legacy fallback, disabled observation, lost/replayed writes,
spent-token rewrites and mandatory full authority checks. Compilation and
whitespace checks pass. Synthetic component fixtures are guard tests, not
native input acceptance.

## OT-756 ideas and remaining measured work

[OT-756 performance work](../alcatel-ot756/performance.md) provides a useful
pattern: remove repeated host work while retaining fresh validation and exact
complete-state comparison. Its Board routes impossible owners out by address;
its scalar/history optimizations do not turn prior successful validation into
permission. The counter callback follows that approach without adding a cache.

After this change, the same profiled two-million-admission sample spends
21.05 cumulative seconds in 38,607 `Board.write` calls and12.35 seconds in
25,169 `Board.read_value` calls. Their own Python dispatch costs are6.08 and
4.23 seconds respectively. SHERIF readiness proof costs4.20 cumulative seconds
over14,430 calls. These overlap with the Board totals.

**Candidates, not yet accepted performance claims:** prune impossible MMIO
owners by exact address/PC while preserving shared-port order and deliberate
wrong-address traps; provide narrow, freshly computed handoff-proof views
instead of unrelated full diagnostics; reuse only RGB projection for identical
validated frame bytes; and pre-slice immutable expected ROM spans while still
comparing every current live byte. Each needs its own measurement and state/
trace comparison. OT-756 instruction-skipping policies cannot be transplanted
into OT-208's current instruction-admission/device-clock contract.

## Fresh handoff views, 2026-11-03

**Implemented and measured:** the four existing DSP boot/configuration/opaque
owners now expose `readiness_snapshot()`. Only the four metadata callbacks used
by `KnownMCUSherif._ready` select these views. Other consumers and full public
snapshots retain their existing behavior.

Each view recomputes exactly the fields consumed by the existing readiness
checks from current state. This includes record and write counts, native phase,
completion predicates, opaque discard/sequence state, unknown-byte mask and
range. The post-ready table SHA256 is freshly computed on every call. The views
avoid encoding/hashing unrelated patch records, parameter values and diagnostic
fields; they do not cache successful validation, trust an earlier proof, seed
new data or change any readiness predicate. No saved field, policy identity,
native instruction, MMIO width, device event or clock is changed.

### Matched native editor workload

The external harness `research/profile_fresh_handoff_pair_20261103.py` normally
loads the genuine `native-star-one-20261103-181521/star-one.ppst` archive for
every leg. The archive SHA256 is
`18191168fe1d1dea7aa37c24ed89ae6d1b2229c51bf0bd7d7f1d6777f9003973`.
Its diagnostic's historical profile settings are captured once before all six
loads; the active TOML is not reread between trials. The reference changes only
the four host callbacks back to full snapshots. Two profiled legs are followed
by two unprofiled ordered pairs, each executing exactly2,000,000 native
instruction admissions without contacts, patches or additional input.

This is an editor-idle workload with existing text `*1`, distinct from the
earlier standby cursor-callback workload. **The two measured ratios must not be
multiplied into a combined speed claim.** Neither establishes general emulator
throughput, physical timing or native FPS.

| Measurement | Fresh views | Full snapshots |
| --- | ---: | ---: |
| Profiled readiness calls | 21,840 | 21,840 |
| Readiness cumulative profiled seconds | 2.3281 | 5.9806 |
| Four parents' full snapshot calls | 2,520 | 89,880 |
| Unprofiled wall milliseconds, two runs | 23,743.558 / 22,650.885 | 24,466.494 / 24,626.440 |
| Median unprofiled wall milliseconds | 23,197.221 | 24,546.467 |
| Median unprofiled process CPU milliseconds | 23,031.250 | 24,398.438 |

The candidate eliminates exactly87,360 unrelated full snapshots; the2,520 full
configuration snapshots used by other consumers remain. The local median wall
reduction is **5.50%**, with a5.60% median process-CPU reduction. The profiled
cumulative costs overlap, and profiler timings are not substituted for the
unprofiled result. These short measurements ran alongside ongoing development;
they support a bounded improvement rather than a universal speed estimate.

**CONFIRMED complete-state comparison:** all six runs end `budget_exhausted`
without a trap after the same1,688 native execution calls. Instruction clocks
are199019062→201019062; device clocks are365609198→499952062, including the same
native sleeps. Frames progress30→37. Contact history remains six released
edges, native key count remains4, and spent initial-audio/first-stop/first-tone/
second-stop/second-tone budgets remain1/7/2/7/2. The receive provider remains at
8208 words and all2740 captured DSP commands remain pending.

Complete live-state fingerprints agree. The resulting archives have identical
CPU banks/CP15, execution-adapter state, ordinary memory, NOR, device/ownership
histories, the18,548-node model graph and all62 blob payloads. Only archive
`created_utc` metadata is omitted from the archive comparison.

Evidence is external under
`research/performance-fresh-handoff-pair-20261103-1840d/`. Its `benchmark.json`
SHA256 is
`6f529d13b88887189db1f801913ede7d1a7422c5fa47157ef2eb640e93efc46b`.
The unchanged harness SHA256 is
`204aa82a62130e63ddb66b34a8a93cc17e3084dfcb7dc85d7ab537e68ac73373`.

The original report honestly records two concurrent disk changes: an edit to
`virtual_second_wt_stop_service.py` and addition of
`virtual_third_wt_stop_service.py`. The process retains its normal one-time
imports; no class upgrade or reload occurs. All151 recorded Machine/SHERIF/
four-parent function/code identities match at every trial start. The new
third-stop component is absent from the final model graphs. The captured
profile and measured handoff implementation remain fixed within the paired
experiment. `source-amendment.json` (SHA256
`3dcd280add17328ff14fc197f3669e376f13d163929db6bd719cb827a4afcf24`)
records this scope without rewriting the source-change result. A separate
harness amendment preserves the initial harness-only setup/identity failures;
they are not counted as successful paired samples.

Validation: the35 focused fresh-view checks and368 affected legacy boot-peer,
configuration, audio, opaque-word and SHERIF checks pass with zero skips.
Focused tests include real reset/native remap/genuine archive projections,
every consumed state category, exact active-trap parity, strict mask/range and
scalar types, detached results and freshly repeated table hashing. Guest reads
and full diagnostic calls are forbidden in the isolated view test. Firmware,
archives and benchmark artifacts remain external; the commit hold remains in
force.

## Rejected single-word metadata experiment

A later candidate replaced nine ``known_words.get`` callbacks with a direct
full-mask single-word lookup. Thirteen isolated checks passed, and four native
1,000,000-admission runs from the genuine `*1` archive produced identical full
live fingerprints, saved graph/CPU/memory/device histories and all archive blob
payloads. Source hashes remained unchanged during the paired experiment.

However, its full/scalar/scalar/full wall samples were14.560/14.575/13.462/
12.582 seconds. Median candidate14.018s versus reference13.571s was3.30%
slower in this short, concurrently loaded experiment. That does not establish
a stable regression, but it supplies no measured improvement. The candidate
and its callback wiring were removed. The preceding two optimizations remain;
no speed benefit is claimed for this rejected idea.

External evidence remains in
`research/performance-single-word-20261103-190246/benchmark.json`, with four
complete end-state archives. This negative result must not be counted as an
accepted performance optimization.

## Register-local dispatch experiment

A later candidate replaced the per-access register-cache closure/dictionary in
`OT208Board.read_value` with lazy local variables. Four matched runs from the
genuine stable Home state each admit exactly 1,000,000 instructions. All complete
live fingerprints, CPU state, ordinary memory, clocks and saved model histories
match. No guest instruction is skipped or memory patched.

The ordered baseline/candidate/candidate/baseline wall samples are
13.205/13.429/13.784/14.153 seconds; process CPU samples are
12.969/13.328/13.563/14.000 seconds. The roughly 0.53% wall and 0.29% CPU mean
differences are inconclusive during concurrent bring-up work. The candidate is
not adopted. Existing measured optimizations remain unchanged.

External source candidates, four complete end-state archives and the report
remain in `research/performance-register-locals-20261103-225507` under the local
OT-208 runtime directory. This experiment is not a new speed improvement.

## Reusing an identical RGB projection — 2026-11-04

**Implemented and measured:** following OT-756's separation of native pixels
from their host color projection, OT-208 reuses the previous immutable RGB bytes
when the newly constructed canvas and geometry match. Every descriptor/window
check, complete source read, ROI composition, hash, frame number and callback
still executes. A changed pixel is decoded normally. No guest instruction,
transfer, source validation, clock or saved field is skipped or added.

The external `performance-identical-rgb-20261104` experiment uses immutable
reference/candidate copies of7e141b2; only `src/ot208/display.py` differs.
Each leg begins with the same genuine native Home archive. A separate capture
retains its decoded native canvas and performs1000 identical validated partial
transfers using the real native register/window/source state. This is a host
projection workload, not1000 firmware-generated display events.

| Variant | Two wall samples for1000 transfers | Median |
| --- | --- | --- |
| Original conversion |30,350.440 /26,224.548ms |28,287.494ms |
| Reused immutable projection |739.144 /696.055ms |717.600ms |

The ordered reference/candidate/candidate/reference median reduction is97.46%
for this repeated-frame workload. Source hashes remain unchanged during every
leg, and the final transfer metadata/pixel hashes agree. This is not an overall
emulator speed, native FPS or physical-timing claim.

Four following1,000,000-admission Home controls emit no frames and produce
identical complete archives apart from `created_utc`. Their15.85/17.04/17.89/
20.06-second wall samples do not measure the optimized display path. A separate
native editor reference/candidate pair executes2,000,000 admissions each,
199019062→201019062, device499952062, and seven real new frames. Every CPU bank,
ordinary-memory/blob payload and serialized model history matches. Its43.71/
46.47-second wall samples during concurrent bring-up do not establish an
end-to-end speed gain. The optimization is retained for the directly measured
projection reduction with exact native-state equivalence.

Seven new preservation checks plus existing LCD/display checks pass84 cases
with zero skips. They cover unchanged transfers retaining fresh reads, hashes,
frame callbacks and metadata; source changes outside the ROI; one changed
pixel; and descriptor/window/short-read/read-error rejection after an identical
frame. Normal archive loading continues to validate RGB against native bytes.
The harness records and excludes two setup mistakes before measurement: the
LCD owner's path and an initially unseeded retained canvas for a partial ROI.
Firmware, source copies, reports and all six complete control archives remain
external under the named research directory.

## Bounded receive-job event records — 2026-11-04

**Implemented and measured:** the replacement-job event trace previously deep
copied every request, native pre-store and commit for each input word. Following
the existing first-job trace and OT-756's bounded diagnostic views, it now copies
only the latest detached records and current counters. Each event still carries
the latest input and native credit-return record. Full `snapshot()` diagnostics
and all saved histories are unchanged. No validation is cached or omitted, no
input credit is granted, and every native instruction/device event still runs.

The external `research/performance-epoch-trace-20261104` experiment uses the
frozen V38/credit source checked in `ac1c517`. The candidate differs only in the
trace method and its new projection helper. Four ordered reference/candidate/
candidate/reference legs normally load the same actual548 pre-input archive.
For each leg,250 trace constructions use that real548-record history:

| Variant | Two wall samples for250 projections | Median |
| --- | --- | --- |
| Full-history copy |22,849.780 /27,055.123ms |24,952.451ms |
| Latest detached records |95.072 /46.723ms |70.898ms |

The median reduction is99.716% for this bounded host trace-construction workload.
Seven regressions check that even2740-record histories are not traversed,
returned nested data cannot modify native receipts, each event observes fresh
progress, and a missing native credit return stays absent.

Each leg then executes250,000 unchanged native admissions,73614442→73864442,
device123078555. Each emits three actual receive-input events, reaches1644
virtual words, and ends at the same native PC. All four complete archive
payloads, CPU/banks, memory and model histories match apart from `created_utc`;
projecting the old events produces exactly the candidate event records.
All source hashes remain unchanged during each leg. The native wall samples
2.337/2.826/2.456/3.372s do not establish an overall emulator speed improvement.

The report SHA-256 is
`65a1ed0e3393fdf5b358fe331942ce37adf77344edea2f4cd18df00b8bb18055`.
Two initial candidate load failures caused by an omitted device-definition
directory are recorded and excluded before timing or guest execution. The
identical frozen definitions were supplied before all candidate measurements.

## Fixed-slot register-cache experiment — 2026-11-04

An external candidate replaced the per-MMIO lazy register-cache dictionary
with sixteen slots and a distinct unread sentinel. Each access still started
fresh, called the original CPU reader on its first use of a register and
retained its exact result, including `None`; it cached no hardware proof or
device value. This candidate was not applied to the repository.

Four immutable reference/candidate/candidate/reference controls normally load
the genuine final-AFE shutdown state and each execute exactly4,000,000 native
admissions,217028221→221028221, device541389053→545389053. Every complete
archive payload, CPU bank, memory byte and model history agrees apart from
`created_utc`, and all source hashes remain unchanged. Wall samples are
1.2770/1.0860/1.0897/1.0180s; process CPU samples are
1.265625/1.046875/1.078125/1.000000s. The reference spread exceeds the apparent
median difference during concurrent development, and the final reference is
faster than either candidate. These samples establish no stable overall gain;
the candidate is not adopted.

The external report is
`research/performance-register-cache-list-v3-20261104/benchmark.json`, SHA256
`97ef6eaba9bd8c9cef7d8bc56d54b20f34255654dad153c9ab98e154743a86bf`.
The initial harness was interrupted because it repeatedly recomputed source
manifests after timing. A separate corrected short control then revealed that
one run quantum had stopped after7299 admissions at a device boundary; its
15–31ms CPU samples are insufficient for a performance claim. Both earlier
artifacts are retained and excluded. The accepted bounded trace and RGB
projection optimizations remain unchanged.

## Fresh SIM handoff comparison profile — 2026-11-04

A detached profile normally restores the actual V47 SIM checkpoint
`test-sim-after-published-irq-20261104-080600/checkpoint-114487054.ppst`, SHA256
`b550a6c963dbcfa525c94d13041ee84e3a5f33c5e83a80c0fa07062cbdad42c0`.
Separate unprofiled/profiled clones each execute exactly30,000 native
admissions,114487054→114517054, device128469600→128499600. CPU, memory, blobs
and full serialized graph agree exactly; both source-change lists are empty.
This quiet interval changes no SIM/DMA transaction, FM or receive-input count.

The instrumented47.1ms sample attributes15.79ms to16 `VirtualSIMCard.advance`
calls, including15.28ms in the inherited whole-source `_still_active` check.
Its recursive typed comparator has2256 calls/12.65ms; snapshot construction
accounts for1.96ms. Native execution accounts for23.07ms. These cumulative
times overlap and profiling affects Python-heavy paths. The unprofiled34.1ms
sample is a control, not a speed improvement. This interval establishes no
claim that APDU or DMA-history validation dominates other workloads.

The external record is
`research/sim-frozen47-profile-20261104-081700/report.json`, with
`profile.pstats` and `profile-top.txt`. An earlier metadata lookup failed
before any CPU replay and is retained separately in081500. The useful next
candidate is a fresh comparison with less host iteration overhead, preserving
every value/type and callback/short-circuit behavior. No successful-result
cache, smaller proof, changed snapshot or skipped guest event is justified by
this profile. Candidate measurements and their disposition are separate.

## Fresh SIM comparison loops - not retained, 2026-11-04

A measured direct-loop candidate replaced the fresh typed comparator's nested
`all(generator)` walks. An initial variant had three favorable paired timings
and equal complete 97,032-node archives, but a later metadata regression showed
that retaining a truthy custom key-equality temporary delayed its destruction.
Those measurements are historical, not acceptance evidence. The correction
explicitly drops that temporary and preserves the original generator path for
container subclasses; scalar equality, every fresh field and legacy behavior
remain checked. Its 539 semantic/component cases passed, zero skipped.

The corrected candidate was tested in separate source processes with balanced
baseline/candidate, candidate/baseline, baseline/candidate order. Each trial
normally restored the same captured-profile checkpoint above and ran exactly
2,000,000 native admissions: CPU 114487054 to 116487054,
device 128469600 to 130469600. SIM/DMA 139 remain unchanged; the existing finite
receive provider advances 1185 to 1329 words. Every trial saved a coherent complete
archive with zero extra admission and `source_changes=[]`.

| Pair | Baseline seconds | Corrected candidate seconds |
| --- | ---: | ---: |
| 1 | 5.2035 | 6.8594 |
| 2, reversed order | 7.9917 | 6.7281 |
| 3 | 6.7273 | 7.1071 |

Two pairs were slower. Median times 6.7273 to 6.8594 seconds are about 1.96% slower,
with substantial concurrent-host timing variation. No stable benefit was
established, so the original comparator was restored and no production/test
change from this experiment is retained. Full graph comparisons of the final
corrected variant were not pursued after rejection; equal work counts are not
claimed as full-state equality. The primary firmware run kept its original
immutable source throughout. No cache, reduced proof, virtual input or schema
change is introduced.

The retained external records are
`research/same-loops-final-benchmark-20261104-085000/trials.json` and
`final-disposition.json`, with six coherent archives and per-trial manifests.
`research/same-loops-lifetime-correction.json` demonstrates the initial variant's
specific order mismatch against the independent original checker. The
historical favorable run remains separately under
`research/same-loops-benchmark-20261104-084000`; it is not used for a speed claim.

## Bounded T0 diagnostic traces - busy 50k replay, 2026-11-04

A separate busy-APDU profile restores the genuine response77 checkpoint
`test-sim-published-irq-native-20261104-080300/next-boundary.ppst`, SHA256
`94464e3f148c3dbce3b90500334d4f0912e63f0fa5b79ba210228007c67d2bd6`.
It executes 50,000 admissions with normal full-event JSON serialization. The
profiled/control CPU, memory, blobs and complete model graphs agree exactly;
neither source changes. The instrumented sample attributes 2.884 seconds to
just two T0 `snapshot()` calls, within 10.257 seconds total. These cumulative
figures overlap other Python costs and are not unprofiled runtime estimates.
The unprofiled control takes 3.371 seconds. Of 918 events and 17,112,688 JSON
bytes, the T0 entry/completion events alone contribute about 15.24 MB.

`OpaqueSIMT0Diagnostics.trace_snapshot()` now constructs current metadata and
the latest prior receipt directly, with a total prior-epoch count. Current
and latest source hashes remain freshly computed. Complete old proof payloads
are replaced by their hashes only in this developer trace. The full
`snapshot()`, every functional method, all guarded source data, uncertainty
maps, input budgets and complete saved histories remain unchanged. No
successful-result cache or snapshot subset is used by a functional consumer.
The fixed number of trace rows does not imply constant hash cost as current
proofs grow. Two trace-only Machine callsites select this view; full diagnostic
and state paths retain `snapshot()`.

The external candidate changes only that helper and the two trace callsites,
using independent immutable source processes. Three balanced pairs each
execute CPU 102363451 to 102413451, device 114182105 to 114234180. SIM/DMA
advance 77 to 78, existing receive inputs 105 to 117 words, and FM samples
1106 to 1115. Each endpoint is coherent with no extra admission before saving.

| Pair | Full trace seconds | Bounded trace seconds |
| --- | ---: | ---: |
| 1 | 3.3146 | 1.6072 |
| 2, reversed order | 2.7802 | 2.3444 |
| 3 | 2.7100 | 1.6502 |

Every pair has equal complete 37,247-node CPU/device/memory/blob graphs,
including aliases and all private history. All 918 events also match exactly
after applying the declared trace projection to the old events; their common
canonical event hash is
`f9ab1b0ed211472ce3cbd192f8a5c0dedf7af734ff1cbe23e1cfb9c6d62c964d`.
JSON volume falls from 17,112,688 to 1,880,742 bytes, about 89.01% less. All
three pairs are faster; median paired reduction is 39.11%, and the ratio of
median times gives 40.64%. This is a bounded busy-APDU JSON-trace workload
under concurrent host work, not a general emulator speed claim. It is not
multiplied by the earlier results or the rejected loop experiment.

The profile is
`research/sim-busy47-profile-20261104-090000/report.json` with
`profile-top.txt`. Matched trials, complete archives, projected event checks
and source manifests are under
`research/t0-trace-benchmark-20261104-091500/comparison-report.json`, SHA256
`095e2d879ee021d0346517dcb51c26efacdf40dd574a5e5f85d0ac565ac35a88`.
The primary firmware continuation keeps using its original immutable source.

Validation: 17 focused projection/detachment/freshness cases plus 33 existing
external-image T0 confinement/native/state cases pass, zero skipped. They
check old full-snapshot equivalence, exact projected metadata, absence of a
full-snapshot/history walk in the trace path, fresh proof hashes and complete
old uncertainty history. No hardware reply, physical accuracy, registration,
sound or GUI milestone is inferred from this performance check.

## Private read-only request lookup

A [measured private query](borrowed-request-performance.md) avoids making
detached copies solely to inspect accepted native requests. Public snapshots,
captured progress and every existing state alias retain their original
semantics. Custom callbacks and subclasses use their existing query path.

Four balanced reference/candidate controls execute the same25000-admission,
four-output window. Median process CPU falls31.964%, from18.2578125 to
12.421875 seconds. All complete83801-node graphs and245 ordered events match
exactly, and every normal state roundtrip passes. This scoped result is not
combined with the trace figures above or claimed as overall frame/boot speed.

## Rejected smaller SHERIF control view

A development experiment projected only the five authority fields needed by
the limiter guard. It used the actual pre-limiter state,218 known words and
four balanced reference/candidate/candidate/reference trials of10000 metadata
queries each. All projected fields and the complete controller diagnostic
remained unchanged; no firmware instruction or hardware input was executed.

Median process CPU fell only5.714%, with the first candidate trial slower than
the first reference. This metadata-only result does not establish an emulator
speed improvement. The smaller view was not implemented; existing complete
snapshots and source bindings are preserved. Evidence is external at
`research/sherif-control-view-benchmark-20261104/report.json`.

## Bounded third-stop write observation

The third WT request uses the same sparse observation strategy as the second:
install no ordinary-RAM write callback until its actual native producer is
captured, then follow only that sealed player's stop byte and the63 preceding
addresses needed to detect overlapping writes. Loading a complete state
rebuilds the hook from the captured identity. Repeated binding to the same byte
does not replace the hook.

The original fixed12749 observer missed the registered127D9 request. The
bounded replacement captures the actual store and preserves the seven-event
input history; see [third-stop evidence](third-wt-registered-initial-order.md).
This avoids a broad RAM callback and unnecessary observation before a request.
No overall speed percentage is claimed for this change.

## TEST SIM menu idle polling

An unchanged TEST SIM main-menu save ran 220 quanta of 4096 admissions under
`cProfile` with the same native helper. Profiled runtime fell from 46.0 to
36.4 seconds (21%). Both runs ended at CPU 213140393, device 408108224 and
frame 75. The completed-send observer now classifies a final cleaned DMA
row before rewalking the 139-entry ledger. The retired observer still walks
the complete history. Digest construction copies only maps whose outer keys
are changed. Neither observer supplies a new status value or advances a clock.
