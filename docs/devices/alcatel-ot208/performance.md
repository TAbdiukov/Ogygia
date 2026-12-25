# OT-208 performance evidence

Measurements below use the verified external ALNL1 firmware or a complete
archive from that firmware. The comparison units are host wall time, process
CPU time and guest work completed. They describe individual workloads under
local load. Frame throughput, physical clock calibration and real-time
emulation require separate measurements.

## Repeated scrolling without a SIM

The headless unlocked ALNL1 replay restores `OT208_NO_SIM_RAPID_UP_STATE`
without a SIM and delivers six Up contacts through the matrix API. A contact
is held for 400,000 device ticks, with 4 million device ticks between presses
and 512 admissions per quantum. The original firmware delivers all six key
callbacks and changes the selection on contacts two, four and six.
[No-SIM checkpoint](request-audio-cycles.md)

The profile at `bbf40504` spent 13.80 seconds in `deepcopy`, including the
work inside Python MMIO callbacks and native audio validation. Later key
presses repeatedly copied more of the earlier stop and programming records.
The validators now inspect live records synchronously and copy only the rows
they normalize for proof digests. Public diagnostics still take detached
snapshots. The programming validator also derives the expected MED
configuration once per proof. Profiled copy time fell to 5.86 seconds, and
the later programming history validator fell from 9.29 to 3.58 seconds.

| Median of four alternating pairs on Windows, CPython 3.14.7 | `bbf40504` | Optimized |
| --- | ---: | ---: |
| Wall time for the six-contact replay | 17.68 s | 16.71 s |
| Process CPU time for the replay | 17.53 s | 15.86 s |
| Second Up to first changed native frame | 2.09 s | 2.04 s |
| Fourth Up to first changed native frame | 2.52 s | 2.08 s |
| Sixth Up to first changed native frame | 2.95 s | 2.15 s |

Three of four pairs improved in both wall and process CPU time under variable
host load. Timings exclude loading and writing archives. Both builds used the
same native Unicorn observer DLL. Every pair matched the six native key events,
27 observed frame updates, 6,021 quanta, and the final instruction and device
clocks of 200,422,961 and 253,688,224. Each complete archive matched across
20,701 model nodes and 116 binary payloads, apart from creation time.

The targeted regression run passed 120 checks with zero skips. The sole
failure, an ILM read during WT replacement-play admission in the owned
follow-up suite, also reproduced at `bbf40504`. The no-SIM rapid-Up check
verifies that public snapshots can be edited independently of live proofs.

### Runtime MMIO writes

After the audio-history fix, the same replay on `bfbe5c2a` spent most of its
MMIO time routing 13,208 writes through the board's audio, DSP and SIM
decoders. The access census identified recurring SHERIF frame-table, LCD,
passive DMA limiter, power, interrupt, watchdog, TDMA and AFC writes. Once
SHERIF is active on the unlocked no-SIM board, the observed address, width
and writer PC combinations can enter the existing device handlers earlier.
The handlers still check the data and publish their normal observations.
Other accesses, live opaque sequences, pending machine actions and SIM-card
runs keep full dispatch.

In the matched profiles, cumulative board write time fell from 7.48 to
5.81 seconds. Time in the write method itself fell from 2.01 to 0.30
seconds, and per-write register-cache lookups fell from 2,348,424 to 479,600.
Board reads accounted for more cumulative time than writes in the patched
profile.

| Median of four alternating pairs on Windows, CPython 3.14.7 | `bfbe5c2a` | Optimized |
| --- | ---: | ---: |
| Wall time for the six-contact replay | 11.73 s | 10.25 s |
| Process CPU time for the replay | 11.69 s | 10.09 s |
| Second Up to first changed native frame | 1.32 s | 1.31 s |
| Fourth Up to first changed native frame | 1.66 s | 1.44 s |
| Sixth Up to first changed native frame | 1.65 s | 1.63 s |

Wall time improved by 7.1% to 17.5% across the four pairs. Both builds used
the same native Unicorn observer DLL. Timing excludes archive load and save.
Each pair matched six native key events, 27 observed frame updates, 6,021
quanta and the final instruction and device clocks of 200,422,961 and
253,688,224. The complete archives matched across 20,701 model nodes and
116 binary payloads, apart from creation time. An instrumented pair also
matched the ordered trace of all 22,397 MMIO accesses.

The targeted suite passed 1,327 checks, including firmware-backed no-SIM
scrolling, TEST SIM menu navigation and native idle sleep. One optional
save-state check skipped because `OT208_HOME_RETURN_RUN` was unavailable.

### Runtime MMIO reads

The six-contact replay at `e405beda` made 9,189 board reads. WT stop
handling was the most expensive part of those reads. Each of the 252
admitted WT stop inputs verifies prior stop and keytone records, checks the
live SHERIF write cursor, and compares canonical digests with the recorded
native request. The earlier path repeatedly copied keytone records,
constructed the full SHERIF map snapshot and encoded prior records as JSON.

The verifier borrows records from the standard history producers during each
proof and reads the SHERIF authority fields from the live owner. Every proof
still validates the current fields, including the write cursor. A bounded
process-local cache uses CPython's `marshal` encoding to compare the exact
typed normalized records before reusing their canonical JSON digests. Public
snapshots continue to return detached records.

The profiles recorded the same 432 WT predecessor checks. The optimized run
rebuilt their digest sets six times. Cumulative WT read-handler time fell
from 3.53 to 1.75 seconds under the profiler.

| Median of four alternating pairs, pinned to the same logical CPU on Windows, CPython 3.14.7 | `e405beda` | Optimized |
| --- | ---: | ---: |
| Wall time for the six-contact replay | 11.43 s | 10.74 s |
| Process CPU time for the replay | 11.24 s | 10.66 s |
| Second Up to first changed native frame | 1.48 s | 1.36 s |
| Fourth Up to first changed native frame | 1.75 s | 1.42 s |
| Sixth Up to first changed native frame | 1.95 s | 1.65 s |

Wall time improved in four pairs and CPU time improved in three. Each pair
matched all six key callbacks, 27 observed frame updates, 6,021 quanta and
the final instruction and device clocks of 200,422,961 and 253,688,224.
The save archives matched across 20,704 graph nodes and 116 binary payloads
apart from creation time. An instrumented pair matched all 22,397 ordered
MMIO accesses.

The targeted regression suite passed 269 tests and skipped 92 tests whose
optional historical checkpoints were unavailable. The firmware-backed rapid-Up
test checks that a changed nested playback record or stale observed write cursor
traps at the WT read before advancing its stage, then resumes the actual replay.

## Main-menu scrolling

Headless replays use the unlocked ALNL1 firmware, the normal matrix contact
API, and the `OT208_COLD_MENU_UP_STATE` and `OT208_NO_SIM_RAPID_UP_STATE`
checkpoints. With a 512-admission quantum, the TEST SIM replay presses Up and
Down, 8 million device ticks apart. The no-SIM replay delivers two Up presses,
4 million ticks apart. Each contact is held for 400,000 device ticks. Wall time
covers execution from the first contact through the final replay budget and
excludes loading and writing archives. The reference is commit `d0fd6475`.
[TEST SIM checkpoint](native-menu-settings.md) · [No-SIM checkpoint](request-audio-cycles.md)

| Median of three alternating pairs | Reference | Optimized |
| --- | ---: | ---: |
| TEST SIM, wall time for both contacts and settling | 18.55 s | 8.34 s |
| TEST SIM, process CPU time | 16.72 s | 8.31 s |
| TEST SIM, Up to first changed native frame | 2.11 s | 1.69 s |
| TEST SIM, Down to first changed native frame | 3.12 s | 1.88 s |
| No SIM, wall time for both contacts and settling | 5.06 s | 6.63 s |
| No SIM, process CPU time | 4.97 s | 6.36 s |

The no-SIM results varied substantially under host load. Two pairs got faster
and one got slower. This sample does not establish a no-SIM speedup.
All six pairs matched native frame hashes, clock positions, key callback
counts and complete save-state contents except creation time. The TEST SIM
archives compared 109,920 graph nodes and 258 blobs. The no-SIM archives
compared 19,318 nodes and 84 blobs. The runs used Windows, CPython 3.14.7
and the existing native Unicorn observer DLL.

The TEST SIM profile spent most of its time in Python MMIO callbacks and
timed device work. The retired-DMA validator took 13.89 profiled seconds
across 238 calls, much of it rebuilding digests for individual transfers and
commands. The local SIM's retired startup proof cost another 7.77 profiled
seconds across 7,692 comparisons. In the no-SIM profile, MMIO routing and
repeated audio-history snapshots accounted for much of the cost.

The SIM owners use CPython's C `marshal` encoder to compare current typed
content with a previously validated input. A changed history runs the full
proof, and the DMA observer still checks the live clock against the last
transfer's completion on every read. The cached data is process-local. Outside
confined sequences, the board directs LCD and TDMA counter reads to their
existing owners. Confined sequences use full dispatch, including the native
voice-bias timer-read check. Audio proofs reuse the history gathered at the
current boundary and copy only the MED rows they normalize for hashing.

The targeted regression run passed 380 checks and skipped 13 optional cases
with unavailable checkpoints. Two older programming checkpoints caused 20
setup errors. A wired SOS continuation reached its guarded timer read and
later trapped at the retained AM cursor check. Both checkpoint rejections and
the SOS failure also reproduced on the reference commit.

## TEST SIM Stopwatch wall time, 2026-12-03

A native Split stopwatch replay advanced the display from 0.48 to 1.45
seconds over 34,720,000 device ticks, approximately 1.002 guest seconds or
217 GSM frames. The kernel counter at `0x40005ED8` advanced 217 times.
The captured native increment and MMI counter read support the guest time
calculation. Host wall time was 89.39 seconds in the longer run under load.
The measured slowdown is host execution cost for this workload.

The implementation checks the candidate MMIO address before inspecting stop
history, projects only the BSI write-bank fields used by the native receive
proof, and reuses that read's just-computed request digest.

| Same 12,000,000-device-tick replay | Reference | Optimized |
| --- | ---: | ---: |
| Wall time | 33.10 s | 9.61 s |
| Process CPU time | 31.59 s | 9.53 s |
| Native kernel counter advance | 75 | 75 |
| Visible stopwatch | 0.48 to 0.77 s | 0.48 to 0.77 s |

Both runs use the 512-admission window budget and end at the same device
tick, instruction admission, RGB565 frame and complete saved state apart
from archive creation time.

## Cold startup to native standby, 2026-11-28

A headless cold run with empty writable NOR, no SIM and a 100,000-admission
quantum reached the native ready checkpoint in 462.36 seconds versus 616.49
seconds in its matched reference. Both stop at PC `0x0801C642`, CPU
admission 194,613,970 and device tick 221,121,969. Frame 8 has the same
RGB565 hash, `b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.

The flash startup path routes four exact native word accesses to
`0x80010050` directly to the retained EMI word after checking remap, flash
ownership, live code and pending device state. It records every access and
preserves poll accounting. The two MED programming observers check the
candidate address and caller before collecting proofs.
[Copied NOR helper evidence](unlocked-variant.md)

A separate alternating comparison of the first 18,000,000 admissions reduces
median execution time from 30.25 to 10.26 seconds with the copied-helper
route. All 143,514 ordered events and complete save-state payloads match
apart from the archive creation timestamp. These samples characterize empty
NOR startup and do not measure persisted boot.
Timing logs, trace comparisons and profiles are external under
`research/ot208-startup-speed/`.

## Shared-window responsiveness and SIM history, 2026-11-28

The unlimited shared window polls SDL between CPU requests capped at 512
admissions. It presents stopped status before serializing diagnostics. Headless
and explicitly bounded diagnostic runs use the configured quantum. Device
deadlines may shorten any run.

Native SIM status and logger checks synchronously inspect current histories
through their original owners. They preserve all required field and exact-type
checks. Public snapshots and saved proofs own detached copies. DMA configuration
digests copy only the last transfer and setup fields they project.

| Matched replay | Reference | Optimized |
| --- | ---: | ---: |
| Main-menu SDL poll gap, median / longest | 66.5 / 121.7 ms | 9.1 / 33.1 ms |
| Busy SIM execution at the same quantum, two samples | 4.54 / 6.64 s | 3.92 / 3.46 s |
| 137 retained DMA configuration digests, median | 1.943 s | 0.436 s |

The menu runs reached CPU 210,883,270, device tick 372,728,224 and frame 63.
Parsed diagnostics, traces, SRAM, remapped RAM and the comparable archive
payloads match. A single expensive operation can still delay the window.
A busy SIM replay at the shorter budget recorded a longest gap of 607 ms,
against 1,025 and 1,430 ms in two full-quantum copying controls.
Evidence is external under `research/ot208-throughput-20261128`.

## Accepted-write observer, 2026-11-03

The first-keytone accepted-write observer uses the actual SHERIF owner's
write counter. It still requires exact positive integers, continuous
increments after its idle input, and full ownership and state proofs at
request, poll and wait boundaries. The callback is rebuilt by the constructor
and excluded from state archives. Missing callbacks retain the full-snapshot
fallback.

## Matched native measurement

Both legs normally restore the same external standby state and execute
2,000,000 native instruction admissions, ending at the same CPU and device
positions, including native idle sleep. The reference selects the full-snapshot
fallback. The observed work and final complete archives agree apart from
creation time.

| Measurement | Direct counter | Full snapshot fallback |
| --- | ---: | ---: |
| Profiled observer calls | 12,210 | 12,210 |
| Profiled SHERIF snapshot calls | 1,665 | 13,875 |
| Observer cumulative profiled time | 0.066 s | 8.248 s |
| Median unprofiled run time | 22.155 s | 24.828 s |

All six results agree across the 18,113-node complete model graph, memory,
device and input histories, NOR and 56 blob payloads. Evidence is external
under `research/performance-keytone-cursor-pair-20261103-1735/`.

## OT-756 ideas and remaining measured work

[OT-756 performance work](../alcatel-ot756/performance.md) illustrates the
benefit of removing repeated host work while retaining fresh validation.
The accepted OT-208 projections below retain the original native work and
compare complete states or exact projected events in their measured workloads.
A startup profile recorded 7,060 digest calls in 20,000 admissions. Live
native request provenance, saved history and virtual-input limits remain
required in any optimization.

## Fresh handoff views, 2026-11-03

Four readiness callbacks compute exactly the fields used by the native DSP
handoff proof. They hash the current post-ready table on every call and
leave public snapshots, saved state and ownership checks intact.

### Matched native editor workload

Each leg normally loads the same genuine `*1` editor archive and executes
2,000,000 native admissions with no new contacts. Scoped views eliminate
87,360 unrelated full snapshots and retain the 2,520 full snapshots used by
other consumers. Median wall time is 23.197 seconds versus 24.546 seconds
with full snapshots. Median process CPU time is 23.031 seconds versus
24.398 seconds. CPU, device clocks, seven native frames, input budgets, the
18,548-node model graph and all 62 blob payloads match.
Evidence is external under `research/performance-fresh-handoff-pair-20261103-1840d/`.

## Rejected single-word metadata experiment

A direct single-word lookup preserved state in the tested `*1` continuation
but established no measured improvement. The existing metadata callbacks
remain in use. Evidence is external under
`research/performance-single-word-20261103-190246/`.

## Register-local dispatch experiment

Replacing the cached register-read closure with lazy local variables preserved
native and saved state but established no measurable gain. The existing
dispatch remains in use. Evidence is external under
`research/performance-register-locals-20261103-225507/`.

## Reusing an identical RGB projection — 2026-11-04

The display owner reuses immutable RGB output only when the new validated
canvas and geometry match. Descriptor and window checks, full native source
reads, ROI composition, hashes, frame numbers and callbacks still run.
A changed pixel triggers fresh conversion.

For 1,000 identical partial transfers starting from a genuine Home archive,
median host projection time falls from 28,287.494 to 717.600 milliseconds
(97.46% lower). Frame metadata and native canvas agree. Additional native
controls prove complete-state equivalence. The measured reduction applies
to host projection of repeated pixels. Evidence is external under
`performance-identical-rgb-20261104`.

## Bounded receive-job event records — 2026-11-04

Replacement receive-job event payloads hold the newest detached receipts and
live counters. Native state and full diagnostic snapshots retain the entire
history. On 250 projections of a genuine 548-record history, median
construction time falls from 24,952.451 to 70.898 milliseconds. Matched
250,000-admission replays each emit three receive events and end at the same
PC, output word count and complete archived state. Applying the projection
to the reference events reproduces the optimized events exactly.
Evidence is external under `research/performance-epoch-trace-20261104/`.

## Fixed-slot register-cache experiment — 2026-11-04

The fixed-slot register cache preserved the tested archived state, including
fresh register reads and exact results. Its timing spread established no
stable gain and the cache was not adopted. Evidence is external under
`research/performance-register-cache-list-v3-20261104/`.

## Fresh SIM handoff comparison profile — 2026-11-04

A 30,000-admission quiet SIM replay identifies the inherited whole-source
comparison as a significant cost in that interval. No SIM/DMA transaction,
FM or receive-input count changes. The profiled and unprofiled clones agree
across complete state. The observed cost depends on this workload.
Evidence is external under `research/sim-frozen47-profile-20261104-081700/`.

## Fresh SIM comparison loops - not retained, 2026-11-04

The accepted comparator preserves the original scalar and container equality
semantics, including temporary lifetime for a truthy custom equality
result. Corrected direct loops provided no stable host improvement in
balanced 2,000,000-admission SIM replays and were discarded.
Evidence is external under `research/same-loops-final-benchmark-20261104-085000/`.

## Bounded T0 diagnostic traces - busy 50k replay, 2026-11-04

The trace projection retains current metadata and the newest prior receipt
with a count of archived epochs. Source hashes are freshly computed. Full
snapshot, functional and saved-state paths retain all proof fields and
histories.

Three matched 50,000-admission busy-APDU pairs have equal complete
37,247-node state and 918 events after applying the projection to the old
events. JSON volume falls from 17,112,688 to 1,880,742 bytes, approximately
89% lower. Median paired wall-time reduction is 39.11%. This measurement
applies to the busy JSON trace, with separate native state equivalence.
Evidence is external under `research/t0-trace-benchmark-20261104-091500/`.

## Private read-only request lookup

A [private read-only query](borrowed-request-performance.md) avoids
detaching accepted request metadata solely to inspect it. Public snapshots,
saved progress, aliases and guards retain their original semantics.
Four balanced 25,000-admission controls execute the same four outputs and
compare all 83,801 graph nodes and 245 ordered events. Median process CPU
time is 12.421875 seconds versus 18.2578125 seconds, a 31.964% reduction in
that native window.

## Rejected smaller SHERIF control view

Projecting five limiter authority fields produced a small gain in an isolated
metadata benchmark that executed no native instructions. The complete SHERIF
snapshot remains in use for that guard. Evidence is external under
`research/sherif-control-view-benchmark-20261104/`.

## Bounded third-stop write observation

The third WT hook starts after the native producer is captured. It follows
the sealed player's stop byte and the 63 preceding addresses to detect
overlapping writes. Complete-state loading reconstructs that hook, and
repeat binding to the same byte reuses it. The route preserves the seven-event
input history and avoids broad ordinary-RAM write observation.
[Third-stop evidence](third-wt-registered-initial-order.md)

## TEST SIM menu idle polling

An unchanged TEST SIM main-menu archive executes 220 quanta of 4,096
admissions under profiling, with the same native helper. Profiled runtime
falls from 46.0 to 36.4 seconds. Both controls end at CPU 213,140,393, device
tick 408,108,224 and frame 75. The completed-send observer first classifies a
final cleaned DMA row. The retired observer still walks the complete
history. Digest construction copies maps whose outer keys change. Both
observers preserve guest status values and clocks.

## Window execution batching

An alternating dummy-SDL benchmark resumed the same unlocked no-SIM Home
archive and delivered the same emulator-native OK contact for 250,000
admissions. Each run completed 2,000,000 admissions and reached the same
instruction and device clocks, CPU PC, two native key callbacks and RGB565
menu frame. The loop serviced the same window, display, audio and serial
interfaces. Each candidate ran three times.

| Cap | Median wall time | Median process CPU time | Window polls | Median run p95 poll gap |
| ---: | ---: | ---: | ---: | ---: |
| 512 | 5.19 s | 5.06 s | 4,002 | 6.9 ms |
| 1,024 | 4.78 s | 4.73 s | 2,086 | 12.9 ms |
| 2,048 | 4.57 s | 4.52 s | 1,112 | 29.2 ms |
| 4,096 | 4.31 s | 4.30 s | 685 | 28.5 ms |

The 2,048 cap reduced median wall time by 12% in this workload. The 4,096
candidate saved another 0.26 seconds, with a maximum measured poll gap of
138 ms across its runs versus 97 ms at 2,048. The larger single requests
changed the saved quantum count, so the window loop groups existing 512-admission
steps between window polls. The complete state matched the baseline in the
2,000,000-admission no-SIM menu replay and a 300,000-admission TEST SIM
replay with grouped steps.

The window loop checks a 16 ms elapsed budget before each extra step and groups
at most four steps. It polls after one step while a phone key is held. A
second three-run comparison advanced 1,400,000 admissions from the same
archive with the same OK contact. Median wall time was 4.70 seconds with
batching and 6.05 seconds in the original loop. Median window polls fell
from 2,777 to 1,110. Median run p95 poll gaps were 5.7 ms and 16.3 ms,
respectively. One comparison ran more slowly with batching. Host load
and the cost of a single native step affect the poll gap. The tuning applies
to unbounded window runs in every startup optimization mode.
