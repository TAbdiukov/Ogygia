# OT-756 host performance

## Status and scope

The implemented changes reduce host overhead around native work, including
instruction and MMIO observation, live clock/ownership checks, NOR storage
and LCD projection. Each measured workload retains its source, configuration
and acceptance scope. Native work, raw ticks and host elapsed time are
separate. Physical clock rates, display FPS and real-time pacing require
independent evidence. [Virtual timing](virtual-time.md) · [Compatibility status](OT756_STATUS.md)

## Saved main-menu navigation, 1 January 2027

The retained release `slot3.ppst`, SHA-256
`4f9a5dabf9bb6d02f00cf41a34ad166b3bd1d24d14ed2eaf08bcc898894e58a3`,
opens the native 12-item menu with Directory selected. The external firmware
has the guide's `fd8c990a…` identity. This state uses `counter32768`,
`instruction-budget`, 2,000 instructions and four raw ticks per epoch, with
Fast NOR and the extra heaps off. The source comparison starts at `f95c9b9e`.

The headless replay presses Right through `Keypad.set_host_key`, releases
after the original key router receives code `0x14` / message `0x1680`, and
runs 400 epochs. The router sees press after 28 raw ticks and release after
40. The endpoint advances 1,600 raw ticks, admits 770,258 instruction entries
and writes 35,968 pixels, including the next complete native menu image.
These are instruction admissions and virtual counter ticks, not completed
instructions, physical cycles or a measured handset rate.

The profile identifies repeated queued25 and deadline18 scalar validation,
ordinary instruction-hook dispatch and LCD MMIO traffic as host costs.
The instruction hook now gates its longer dispatch chain on the actual sites,
active decoders and active poll witnesses. IRQ arbitration, ARM opcode-based
debug output, native instruction history and work accounting retain their
original paths. Deadline schemas and flat sibling key sets avoid repeated set
construction.

The optional clock-history companion also scans current active queued25
write/read journals, including nested scalar IRQ geometry. It checks every
record, embedded program, grid bound and cross-record relation each time.
It retains no successful-validation cache and reads no expired guest frame.
Disabled records, custom owners or methods, noncanonical types, very large
integers and every failed native proof use the original Python validation.
Completed backing, active/due state, peer acknowledgements and live hardware
ownership still run through their existing checks.

Three alternating-order pairs use CPython 3.15.2 with `PYTHON_JIT=1`, the
same rebuilt companion in both arms, and no profiler or concurrent tests.
Restore, initial projection, state export and hashing are outside the timed
400-epoch interval.

| Pair order | Before wall | After wall | Before CPU | After CPU |
| --- | ---: | ---: | ---: | ---: |
| Before, after | 5.838 s | 4.469 s | 5.750 s | 4.422 s |
| After, before | 5.076 s | 4.244 s | 5.063 s | 4.219 s |
| Before, after | 5.423 s | 4.335 s | 5.359 s | 4.344 s |
| Median | 5.423 s | 4.335 s | 5.359 s | 4.344 s |

Median host wall time falls **20.1%** and median process CPU time **19.0%**.
All six endpoints have identical complete CPU, adapter and model manifests,
excluding archive creation time, and identical contents in all **62 blobs**.
The native router events, raw ticks, instruction entries and pixel counts
match exactly. This is a fixed-work navigation replay, with no timer or
instruction-budget changes.

Build the optional companion for source runs:

```powershell
.\.venv\Scripts\python.exe scripts/build_ot756_clock_history.py
```

Use an initialized compiler environment, or the builder's `--zig` option with
an existing compiler. Packaged builds include the helper. An unavailable or
older compatible helper retains the Python path.

The optional saved-state regression uses only headless physical contacts. It
checks native press/release delivery, retained main-menu ownership and changed
LCD output after Right, Down, Left and Up. Set the exact captured profile:

```powershell
$env:OT756_FIRMWARE = 'C:\firmware\ot756-full.bin'
$env:OT756_MENU_STATE = 'C:\phone\slot3.ppst'
$env:OT756_MENU_CONFIG = 'C:\phone\slot3-profile.json'
.\.venv\Scripts\python.exe -m pytest tests/test_ot756_menu_navigation.py -p no:faulthandler
```

`OT756_MENU_CONFIG` merges with normal launch defaults; for this archive its
JSON must explicitly set `"fast_nor": false`. Other archives need their own
matching captured settings. Missing optional state input skips this test;
an explicitly configured missing or incompatible state fails it.

Ignored profiles, paired replay logs, complete endpoint archives and test
reports are under `artifacts/devices/alcatel-ot756/menu-navigation-20270101/`.
Full CPU, banked registers, adapter, model graph and every saved blob are the
equivalence boundary; only archive creation time is excluded. Rendering still
takes host seconds and this workload does not establish a general FPS rate.

## Native instruction and rendering follow-up, 1 January 2027

The subsequent user-supplied slot3 differs from the earlier archive. This
comparison freezes its SHA-256
`2d36a47ebf20b498962a27fa77032bc5084e6b01b9521e32a7fdb216ccbca1a0`
and compares the following changes against `b0e07898`. It retains the same
2,000-instruction, four-tick, `counter32768` instruction-budget profile with
Fast NOR and extra heaps off. Firmware identity remains `fd8c990a…`.

Ordinary instruction admission and the last 32 history records can now use a
native ring in the optional clock-history companion. Every original guest
instruction still executes. The ring publishes its exact count and history
before every Python engine observer, before device callbacks, and immediately
after `emu_start` returns, ahead of CPU exception/unaligned repair. Public CPU
return and archive boundaries retain the original Python fields. The same
emulation thread owns execution and observation.

IRQ-pending intervals, active assists/decoders, known special PCs, original
poll ranges and changed observer methods use the original instruction hook.
ARM instructions still read live CPSR and executable opcode bytes for the
CP14 debug recognizer. Mapping permissions refresh at Python boundaries;
code values are never cached. Direct engine entry outside the public CPU
interval retains immediate Python observation. The native ring and transport
handles are host resources rebuilt on state load.

LCD data uses the shared native MMIO fragment transport. The architectural
store still calls Board and LCD once at its exact original width, with fresh
CPU context and full original-code validation. Matching backend fragments
finish that transaction in C. Direct host writes and mismatched/foreign
transactions retain the original callbacks. Pixel stores also bypass unrelated
peripheral dispatch, and projection avoids allocating a `(sample, format)`
tuple for every pixel. Original wire writes, GRAM, cursor, source formats,
diagnostics and incomplete packed samples remain authoritative.

Three alternating-order pairs run on CPython 3.15.2 with `PYTHON_JIT=1` and
no concurrent test/build or profiler. Both arms use identical shared native
observer DLL bytes and the same current clock-history companion. Restore,
initial projection and archive export are untimed. Right press/release follows
the same original-router receipt as the earlier replay.

| Pair order | Before wall | After wall | Before CPU | After CPU |
| --- | ---: | ---: | ---: | ---: |
| Before, after | 2.864 s | 1.841 s | 2.844 s | 1.844 s |
| After, before | 3.569 s | 2.222 s | 3.578 s | 2.219 s |
| Before, after | 3.497 s | 2.207 s | 3.484 s | 2.188 s |
| Median | 3.497 s | 2.207 s | 3.484 s | 2.188 s |

Median fixed-work wall time falls **36.9%**, and process CPU time **37.2%**.
The first 20,480 new pixels arrive at epoch 126 after 235,377 instruction
admissions in every arm. Median host time to that pixel threshold falls from
**1.559 to 1.136 seconds (27.1%)**. This threshold measures new LCD traffic;
it is not an automatic screen classifier or physical display rate.

All six 400-epoch endpoints advance 1,600 raw ticks, admit 771,125 entries,
write 20,480 pixels and preserve identical native key routes. Complete CPU,
adapter and model manifests, excluding archive creation time, and all **62
saved blobs** match exactly. The native instruction/IRQ schedule and rendering
workload remain unchanged. Host timings vary; later screens and applications
need their own measurements.

The existing headless four-direction test and source-helper build command
above apply to this archive with its matching profile. Validation and package
results are in the [follow-up record](validation.md#native-instruction-and-rendering-follow-up).
Ignored inputs, profiles, timing reports, complete states and test XML are under
`artifacts/devices/alcatel-ot756/menu-instruction-render-20270101/`.

## Timer and validation follow-up, 1 January 2027

This follow-up compares against `8f6cd07b` using the same frozen slot3 as the
instruction/rendering follow-up: SHA-256
`2d36a47ebf20b498962a27fa77032bc5084e6b01b9521e32a7fdb216ccbca1a0`.
Its captured profile retains `counter32768`, instruction-budget epochs,
2,000 instructions and four raw ticks per epoch, with Fast NOR and extra heaps
off. The external firmware retains the guide's `fd8c990a…` identity.

Profiling attributes about 61% of the initial replay's host cost to device
epoch advancement. Fresh deadline18 retired-history validation is the largest
timer scalar cost, followed by Source0 history and mailbox word checks. The
optional companion now scans deadline rows, their embedded programs and
Source0 retired services under the GIL. Each call rereads every scalar, schema,
frame-grid bound, nested IRQ geometry and cross-record relation. Mailbox bank
and published-packet words also use fresh exact unsigned-16-bit tuple scans.

These paths retain no successful-result cache and read no expired guest frames.
An unavailable or older companion, custom owners/methods/accessors,
noncanonical types, out-of-range integers or any native decline retain the
original Python validation and diagnostics. Current hardware, completed
backing, active/due programs, receipts and independent ACK joins keep their
existing checks. No instruction budget, virtual timer rate or guest rendering
work is changed.

The final diagnostic profiles reduce Python calls from 5,199,638 to 4,029,560.
Device epoch advancement falls from 4.041 to 2.964 profiled seconds; its
deadline structure checks fall from 1.027 to 0.284, Source0 structure checks
from 0.553 to 0.179, and mailbox structure checks from 0.575 to 0.471.
Profiling adds overhead; the following ordinary paired runs establish latency.

Three alternating-order pairs use CPython 3.15.2 with `PYTHON_JIT=1`, no
profiler and no concurrent test/build. Both arms verify identical, nonmissing
shared native backend and current clock-companion DLL hashes. Restore,
initial projection, archive export and hashing are outside the timed interval.

| Pair order | Before wall | After wall | Before CPU | After CPU |
| --- | ---: | ---: | ---: | ---: |
| Before, after | 2.853 s | 2.228 s | 2.813 s | 2.203 s |
| After, before | 3.085 s | 2.587 s | 3.063 s | 2.594 s |
| Before, after | 3.043 s | 2.535 s | 2.984 s | 2.516 s |
| Median | 3.043 s | 2.535 s | 2.984 s | 2.516 s |

Median fixed-work wall time falls **16.7%** and process CPU time **15.7%**.
The first 20,480 new pixels still arrive at epoch 126 after 235,377 instruction
admissions. Median time to that threshold falls from **1.534 to 1.347 seconds
(12.2%)**. These measurements compare the paired arms in this session; host
conditions affect absolute timings across sessions.

All six endpoints advance 400 epochs and 1,600 raw ticks, admit 771,125
instruction entries and write 20,480 pixels. Native Right press/release routes
match, including their original 28/40-tick offsets. Complete CPU, adapter and
model manifests, excluding archive creation time, and all **62 saved blobs**
match exactly. The independent headless replay also verifies all four menu
directions. [Validation and package results](validation.md#timer-and-validation-follow-up)

Ignored inputs, profiles, paired endpoint archives, tests and build logs are
under `artifacts/devices/alcatel-ot756/menu-timer-validation-20270101/`.

## Boot checkpoint and redraw follow-up, 1 January 2027

This comparison starts at `9fe0fe4b` and uses release slot4, SHA-256
`6ea4b3c21a08502981b0806eb8c8bad54c0ba7507baf3c4f2851bac306950f92`.
It is a saved early-boot continuation at Q21,078, view6 and 102,400 cumulative
pixels. Its captured settings retain `counter32768`, instruction-budget
epochs, 2,000 instructions, four raw ticks and Fast NOR off. Firmware remains
the guide's `fd8c990a…` image. This is separate from the earlier slot3 workload.

The initial 2,000-epoch profile records 1,416 durable NOR completions and no
new frame. Of 69.3 profiled seconds, FT17 busy-poll observation consumes 15.4,
NOR persistence 15.6 and instruction-observer publication 7.1. Persistence
includes 6.5 seconds in fsync. These overlapping diagnostic costs identify
targets; ordinary runs below establish latency.

SIM journal validation also constructs its four schema sets once per scan,
instead of rebuilding all four sets and their dictionary for each retained
row. Every row, payload, chronology and mutable-owner alias check still runs.

The optional companion now preparses the immutable expected class bindings
used by FT17 ownership checks. Every actual namespace, value identity, class
and instance check still runs on each call. Strong ownership retains the
expected tuples until their native grammar is released. No successful check
or live namespace is cached. A separate fresh comparator rereads current
memory-region bounds and permissions before reusing an equal instruction-range
buffer, avoiding repeated Python signature allocation. Every decline keeps
the original Python path. Simpler primitive guards remove generator work.

Each NOR completion now writes its complete canonical JSON payload in one
buffered call. Flush, fsync, close and atomic replacement retain their original
ordering before publishing completed ARRAY bytes. Virtual program/erase
latencies and per-operation durability are unchanged. Complete durable files
remain byte-identical in the comparisons.

Two exploratory 3,461-epoch pairs resume the exact slot4 through its first
20,480 new pixels, at Q24,539. Each admits 4,205,650 instruction entries,
advances 13,844 raw ticks and completes the same 1,416 NOR operations.

| Exploratory boot interval | Before | After |
| --- | ---: | ---: |
| First pair wall time | 67.809 s | 62.634 s |
| First pair CPU time | 59.906 s | 55.828 s |
| Second pair wall time | 50.324 s | 54.010 s |
| Second pair CPU time | 44.344 s | 48.234 s |

The opposite results do **not establish a reliable boot-redraw speedup**.
These exploratory revisions precede the final SIM schema cleanup. Their
endpoint is another boot display, with view6 retained, rather than a full
cold boot. Both pairs retain exact endpoint and durable-file equality.

A separate ordinary baseline continuation from slot4 reaches the original
static Home initializer at Q52,658 and its caller return with Home active at
Q53,963. After 500 opportunities, a physical Select contact reaches its native
press/release router at Q54,466/Q54,470. The captured 12-icon Directory menu
at Q55,795 has SHA-256
`c735d2c88a64ab0aad11acfb2fac92e95ffe1cbbc7fa1555b1331c2e6320466e`.
This derived input is frozen for the navigation comparison; no guest entry,
GUI call, register edit or synthetic event creates it.

Initial three-pair navigation trials also reversed their small gain on a
repeat. The final-code retry therefore runs **six alternating-order pairs**,
with identical process-local affinity to logical CPU7, after all tests/builds
finish. Each presses Right, releases after its original router receipt and
runs 400 epochs. CPython 3.15.2 uses `PYTHON_JIT=1`, without a profiler.
Both arms verify identical nonmissing shared-backend and companion DLL hashes;
the retry also verifies unchanged source hashes across all twelve runs.
Restore, initial projection and state export are untimed.

| Pair order | Before wall | After wall | Before CPU | After CPU |
| --- | ---: | ---: | ---: | ---: |
| Before, after | 2.443 s | 2.418 s | 2.438 s | 2.375 s |
| After, before | 3.121 s | 2.403 s | 3.063 s | 2.406 s |
| Before, after | 2.965 s | 2.489 s | 2.906 s | 2.469 s |
| After, before | 2.399 s | 2.350 s | 2.359 s | 2.328 s |
| Before, after | 3.262 s | 2.058 s | 3.156 s | 2.063 s |
| After, before | 2.399 s | 2.188 s | 2.344 s | 2.156 s |
| Median | 2.704 s | 2.377 s | 2.672 s | 2.352 s |

Median navigation wall time falls **12.1%**, CPU time **12.0%**, and time to
20,480 new pixels **8.5%**, from **1.892 to 1.731 seconds**. Every arm reaches
that threshold at epoch243 after 464,667 instruction admissions. The fixed
endpoint admits 771,665 entries and advances 1,600 ticks. All six pairs favor
the candidate, but redraw reductions range from 0.1% to 40.0%, with several
slow baseline runs. This controlled retry supports the measured improvement;
its spread and the earlier reversals limit generalization to other host runs.

Within each workload, complete CPU, adapter and model manifests, excluding
archive creation time, all **62 saved blobs**, and durable NOR files match
exactly. [Checks and package results](validation.md#boot-checkpoint-and-redraw-follow-up)
Ignored lineage states, profiles, captures, paired archives and test/build logs
are under `artifacts/devices/alcatel-ot756/slot4-redraw-20270101/`.

## Home-to-main-menu latency and fast NOR

The provider and settle harnesses use the explicit `--fast-nor` switch.
The emulator exposes the same timing change through **Emulation → Hacks →
Fast NOR**. It completes an eligible pending operation at the original
FT17 writer's ready-bit poll at `0x0003C708`, using the normal durable write
path. Idle array reads in the storage volume and protected ROM view return in
the reading instruction under both settings. The model schedules busy
delays only for programs and erases. Fast NOR shortens their status wait.
Stock programs take three raw ticks and erases take twenty. Normal
emulation already accelerates a proved whole-cycle poll while retaining
those delays. [Stock poll witness](nor-busy-poll-yield.md)

Four alternating-order pairs started from the same idle Home archive
`native033-final-Home-resaved.ppst` (SHA-256
`bed0b2bb7b99e7bf5ea86928e6152c4b04266f315b1445f8f0a5bba63d4cd7f9`)
at revision `ccca2db`. The headless
[menu measurement](../../../scripts/measure_ot756_menu.py) used the
saved `counter32768` grid and normal instruction budget of 2,000
instructions and four raw ticks per epoch. It applied the same Select
contact at tick 0 and released at tick 2,048. The timing-modified legs
attached the existing provider hook after identical warmup. Host wall
time excludes restore, warmup, archive export and desktop presentation.

| Ordered pair | Stock to menu | Fast NOR to menu | Stock to complete LCD | Fast NOR to complete LCD |
| --- | ---: | ---: | ---: | ---: |
| Stock, fast | 7.51 s | 8.45 s | 12.10 s | 14.67 s |
| Fast, stock | 10.50 s | 9.77 s | 16.87 s | 18.56 s |
| Stock, fast | 8.81 s | 9.29 s | 14.66 s | 15.21 s |
| Fast, stock | 10.48 s | 9.01 s | 17.17 s | 14.94 s |
| Median | 9.64 s | 9.15 s | 15.77 s | 15.08 s |

All eight legs published the native menu at 2,240 ticks and reached
20,480 new pixels by the 3,584-tick measurement endpoint. The final
CPU, adapter, device state, all 51 saved blobs and LCD hashes matched.
Zero NOR operations completed, and zero were shortened. Time to first
menu favored each arm in two pairs. The spread in host timings supplies
no evidence of a speedup from the NOR flag on this route.

Two matched pairs from the retained `profile-host/last-0.ppst` provider
checkpoint tested a busy interval. Both legs used 2,000 instructions
and four raw ticks per epoch and kept the archive's `legacy1024` grid.
The stop condition was the first returned epoch with at least 128 new
completions. Stock (L3) reached 128 operations in 128 epochs and 512
raw ticks, taking 3.54 and 4.97 wall seconds. Timing-modified NOR
reached 135 operations in nine epochs and 36 raw ticks, taking 2.08
and 2.64 wall seconds. It shortened 128 programs in each replay.
The two modes reached different CPU positions and committed bank hashes
at their respective stop boundaries. This measures time to a storage
threshold with overshoot in the fast arm. It establishes no completed-file
or full-state equivalence.

The emulator now enables Fast NOR on ordinary launch. It cut host time
in the sampled busy writer by changing when the guest saw completion.
The sampled Home-to-menu route saw no opportunity to use it. Uncheck
**Fast NOR** for stock timing or launch with `--no-fast-nor`.
[Receive lineages and longer storage controls](speed-ledger.md)

## Stock NOR profile of the native file importer

The full replay sends the established 3,282-byte `TestPhoto.JPG` from the
initialized Home archive using the same transfer backend as **Send file to
phone**. A headless driver includes admission and GUI wake, exclusive create,
all writes, close, both queue drains, native readback through EOF, and CPU
restoration. It uses the normal 2,000-instruction, four-raw-tick
`counter32768` profile. Each program and erase keeps its modeled NOR delay,
and each completed operation writes and syncs its durable delta.
[Original transfer evidence](file-transfer.md#native-menu-import-4-november-2026)

The firmware creates the file and accepts its bytes before the storage worker
finishes. The first drain accounts for most of the transfer. It includes
metadata writes and native storage work beyond the file's payload. The
profile attributes substantial host time to ordinary instruction callbacks,
the FT17 busy-poll proof, and per-epoch clock and queued-timer validation.
Compressing modified NOR sectors and syncing the durable file add host time
once each operation finishes.

The emulator now uses the known JPEG/GIF import addresses before calling
their idle recognizers. Active decoder return gates still use the live
recognizers. The FT17 proof reuses the known instruction sequences and
successors and continues to check live ownership. A changed NOR sector is
assembled as one immutable result, and an identical program reuses its
existing compressed record. The write path creates the destination directory
when needed and cleans up the temporary file on failure. Every operation
still flushes, syncs, and atomically replaces the durable delta before it
publishes completion.

The source Home archive `native033-final-Home-resaved.ppst` has SHA-256
`bed0b2bb7b99e7bf5ea86928e6152c4b04266f315b1445f8f0a5bba63d4cd7f9`.
Both legs take 16,553 epochs and 66,212 raw ticks. All 11,358 NOR operations
finish during the first drain. The complete CPU, adapter, device graph and
51 archived blobs match apart from the archive creation timestamp.
A separate read of the durable NOR delta recovers the 3,282-byte file at
`/UD/PHO/IMA/TestPhoto.JPG`, with SHA-256
`8dee4a0ce45daa97aa3e854d50343feda48f2dcb4252c011be163d3e8ff1cddb`.
The durable delta itself is byte-identical, SHA-256
`823d1fc3764661d03eff080b3145e41143ddbeed73e908312f2d74c1c2ff5f93`.

| Full replay | Before (`b4554eb`) | After |
| --- | ---: | ---: |
| Host wall time | 858.58 s | 741.89 s |
| Process CPU time | 682.06 s | 629.27 s |
| Native flush sleep, host wall time | 737.42 s | 501.80 s |
| Sampled FT17 witness | 6.78 s | 4.83 s |
| Sampled NOR persistence | 2.87 s | 2.15 s |
| Sampled queued-timer structure validation | 2.76 s | 2.85 s |

The profiler records every 64th epoch. Sampled routine times are cumulative
and overlap their callers. Both profiles include 177 disk syncs. Compression
falls from 177 to 175 calls, and the previously idle JPEG and GIF recognizers
each go from 187,609 calls to zero in this workload. The full runs overlap
other test and build work, so their wall times reflect that host load.

Separate ordered pairs replayed a retained, stock-timing provider write
interval after the other jobs had finished. Each 512-epoch run completed
510 NOR operations and matched the guest state and durable bytes. Mean wall
time was 10.03 s before and 9.97 s after, and mean process CPU time was
8.53 s before and 8.35 s after. Four shorter pairs showed mixed results.
These controls establish a small gain at most in the retained write interval.

## Fresh class-identity scans, 4 November 2026

The NOR witness optionally compares each complete live class namespace in C,
with original Python validation on every decline. Matched native storage
runs average 7.5% lower wall time and 9.5% lower CPU time, with timing variation
and exact complete-state equality in the recorded workload.
[Native identity scan](nor-class-identity-performance.md)

## Rejected ready/array candidate, 27 October 2026

The FT17 ready/ARRAY early decline remains rejected. A bounded 250-epoch
saved Home workload preserves exact state and lowers mean CPU time by 7.27%.
The full matched Home-to-menu trial raises first-menu CPU time from 527.047
to 626.563 seconds and stable-endpoint CPU time from 623.281 to 746.078.
Final CPU, adapter, work, physical routes, all 49 blobs and original LCD
match apart from host creation time. The full route supplies no basis for
adoption. The separate protected-lane fixture repair retains original NOR
command/error-path permission and verifies unchanged NOR bytes.

Paired evidence is external at
`clock-validation-20261027/ready-decline-ordered-pairs-closure-001.json` and
`final-corrected-menu-after-guard022-v1-001/final-closure.json`.

## Main-task NOR busy cycles, 27 October 2026

The native FT17 witness accepts the verified Main TCB `0x1FFC` and
storage-worker stack geometries. Current live code, constructor/frame,
registers, flags, RAM, watchdog, IRQ state and SIM/external fences qualify
the cycle. A whole native orbit must retire in the current run before
omitting any whole-cycle remainder.

Two ordered 100-epoch pairs from the same healthy005 archive advance 400
ticks, deliver four IRQs and finish 88 NOR operations per leg. Mean wall
time falls 41.38% and mean process CPU time 42.68%. The difference from
192,965 to 35,192 actual instructions is exactly 4,781 complete
33-instruction orbits and repeated service stores. Full CPU/banks/CP15,
adapter, causal state and all 55 physical blobs match. Only declared
actual-work and diagnostic history fields differ, including the quiescent
card current-entry watermark and bounded board journal. Retained native
timer/card receipts match exactly.

The firmware-backed production Main selection passes 24 checks; the
separate retained selection passes 194. Neither has skips. The pair is
external at `clock-validation-20261027/main-ft17-prototype-equivalence-001.json`
(SHA-256 `2f091950cb4255c1a16b62bedf9a6812a21934aff94c2dc23f3d75649f35bfe8`).

## Early rejection of another native FT17 stack, 27 October 2026

An unsupported FT17 stack can decline earlier on the same guarded R10
condition required later in the full proof. Malformed-run diagnostic
precedence, foreign-reader rejection and all positive checks remain.
Other unsupported stacks use this path after the
[Main-task extension](#main-task-nor-busy-cycles-27-october-2026).

Before that extension, Main served as the rejected stack in matched
100-epoch pairs. All legs preserve 192,965 instructions, 400 ticks,
four IRQs, 88 NOR operations and all 55 archive blobs. Process CPU pairs
improve from 25.125 to 5.094 seconds and from 24.359 to 5.891 seconds for
that negative-path workload. The 24-case fallback selection verifies the
active guards. The proof is external at
`clock-validation-20261027/stack-decline-equivalence-001.json`.

## Corrected-clock menu latency, 2026-10-27

The [same-code menu comparison](clock-menu-2026-10-27.md) measures shorter
guest latency under its corrected profile, with 26.15 versus 24.11 wall
seconds to first Menu. Its result is separate from earlier q8000
workloads and different saved histories.

Use a matching archive and the same 20-opportunity warmup,
`--release-after-ticks 2048` and `--stable-ticks 16000` for a raw-time
comparison. Record the original menu initializer, publication, final
native LCD, actual completed work, board ticks and host time.

In the corrected cold q8000 workload, the Source0 complete-cycle yield
reduces first-menu wall time from 216.267 to 49.163 seconds and time
through the stable endpoint from 439.584 to 75.711 seconds. First Menu
occurs after 15,360 ticks in both legs. The 992-opportunity endpoints
match banked CPU/CP15, adapter and all 53 physical blobs, excluding
declared actual-entry and recent diagnostic journals. Native timer/SIM
receipts agree. The proof is external at
`artifacts/devices/alcatel-ot756/clock-validation-20261026/source0-full-menu-endpoint-equivalence.json`.

## Source0 POLL after a nested IRQ reuses the body stack, 2026-10-27

A nested original Source1 service can reuse the stack bytes of the
already-popped Source0 body. The Q2741 corrected lifecycle failure
and controlled real ARM exception/return reproduce this with ordinary
native frame writes. Reopening the retired body at the later POLL
incorrectly rejects that state.

POLL validates the current handler, code, event, CPU/frame progress
and actual H30/POLL scalar receipt without reading the expired body.
H30 still validates its own live frame. The external-firmware 61-case
selection includes a native nested return and normal save/load/resume
through the final `0x8000` acknowledgement. Complete CPU, adapter,
represented state and blobs match and the guard detects any prohibited
read of the retired stack. Evidence is external in
`clock-validation-20261027/source0-reused-tail-reproduction.json`.

## Source0 busy-loop checkpoint boundary, 2026-10-27

An original LDRH/LSLS16/BPL busy orbit may retire and return to
`0x16BEE` with the previous busy receipt intact. The restore guard
validates the real receipt, current caller and frame, generation,
shifted result, flags, last BPL and exact instruction history. It admits
both the ordinary caller and the verified opaque native mailbox tail.
An unretired load, ready value or forged receipt remains diagnostic.

The 155-case focused firmware selection includes all 70 completed-cycle
archive checks. The actual warm Home archive from physical Back
restores under both ordinary and sparse hooks with unchanged banked CPU,
adapter, graph, memory and all 55 blobs. No guest work runs on restore.
Its archive SHA-256 is
`ca79a0680b4c637d1dcdbae352e59386af2cf38999371a5a16c2d09e96c3d400`.
Evidence is external at `clock-validation-20261026/warm-home-opaque-restore-proof.json`.

## Source0 timer busy-loop yield, 27 October

The Source0 optimization recognizes complete original queued25 and
deadline18 LDRH/LSLS/BPL busy orbits in verified flat handlers. It
requires the accepted real busy receipt, live native register, code,
flags, stack/frame, IRQ and SIM/external proofs. The native typed
mailbox tail proof admits the verified opaque LR only when the prior
receipt agrees. Nested or outside-contract cases keep ordinary behavior.
A positive epoch and later original ready read still retire the event.

A corrected q8000 menu profile attributes 40.453 of 49.885 profiled
seconds to 6,471 Source0 status reads. Separate paired 20-epoch work
windows starting at real post-input checkpoints match CPU, device
clocks, IRQs, causal state and all 53 physical blobs across the
ordinary and opaque tail cases, with only the declared actual-work and
diagnostic normalization. Ordinary actual admissions fall from 129,442
to 123,034. Past SIM receipts remain exact. Complete menu latency is
measured in its own retained route.

External evidence includes `source0-flat-native-equivalence.json` and
`source0-opaque-native-equivalence.json`. The focused selections
cover cycle proof, phase/budget behavior, ownership mutation, exact
register/bus-PC checks and normal archive replacement.
[Native TX-ready scope](virtual-time.md#native-tx-ready-busy-cycles-27-october-2026)

## Quiescent initialized SIM and Source1 polling, 27 October

The corrected grid exposes the cost of preserving every busy-status poll
after SIM initialization. An isolated4000-instruction trial from corrected
Home reaches the original menu after960 opportunities,30,720 raw ticks and
3,840,000 completed instructions, but takes293.544 wall/282.766 process
seconds. Its stable endpoint takes437.250/420.734 seconds. The prior corrected
1000-instruction trial is also slow. Larger work allowances alone do not
provide an acceptable host-cost improvement.

The existing complete-cycle Source1 yield now also accepts an initialized,
quiescent SIM. It requires the exact typed bank/provider/backend, phase `off`
or `active`, and no pending reset/TX, event, staged/started TX, RX backlog,
partial command header/data or outstanding data count. Full `validate_live`
checks and all existing clock, code, frame, IRQ and external-link guards still
run. Any live instruction-entry fence retains its complete native work budget.
No timer, interrupt, acknowledgement or stored policy changes.

Historical SIM receipts and journals do not generate future work when the
wire is quiescent. They remain byte-for-byte intact. Skipped complete
LDRH/LSLS/BPL cycles are not counted as completed instructions; the provider's
current `last_entry` watermark follows actual work. No past receipt is rebased
and no retired work is fabricated.

An actual corrected-Home archive, SHA-256
`b1e21d28d23d1e4b46acb432e3778b531fca6bf3b5dcb1da295c9c136c567149`,
is normally restored under both immutable runtimes with the same future8000
allowance. **All20 individual epochs** match full CPU/banks/CP15, complete
canonical model state, requested work, clocks, IRQs and all55 physical blob
hashes. Normalization is limited to the actual instruction counter and current
SIM watermark, last-instruction/history diagnostics and the MMIO diagnostic
deque. The full past SIM receipt/journal hash remains
`84d6c0505eb6db4735c2429215801e7c88b39fc29229166969dd403cc3f71a40`
at every boundary in both trials. Actual admissions fall160,000→121,915;
the38,085 omitted instructions are12,695 complete busy-loop cycles. This is
state-equivalence evidence, not a latency or physical-frequency claim.

Focused010 initially passes65/77 cases;12 corrected-grid fixture initializers
exhaust their retained20-instruction helper allowance after unrelated Source1
admission. The fixture now masks that source before native SIM initialization,
then uses its separately declared handler as before. No runtime change is made
for this repair. Focused011 passes all34 new cases, closing those12 failures
and retaining the22 earlier new passes. All77 selected distinct cases have
therefore passed across the two runs, including43 retained poll checks, with
no skips. New coverage includes initialized present/absent cards, both grids,
budgets1–8000, native staged/started/pending TX, pending reset, RX/replay fences,
partial owners, ordinary archives and unchanged historical receipt bytes.

Ignored evidence is under `clock-validation-20261026/`, including the full
per-epoch archives and `quiescent-sim-native-equivalence.json`. Corrected-clock
menu latency, native watchdog refresh and cold-start→menu→power-off acceptance
remain separate gates before default adoption.

## Fresh Source1 RAM proof, 26 October

A200-opportunity profile normally restores corrected-clock checkpoint
`clock-validation-20261026/reset-corrected-q1000/progress-015000.ppst`.
It executes200,000 model instruction admissions,59 IRQ entries and6,400 raw
ticks, retaining the1000-instruction/32-tick instruction-budget profile.
Profiling records10,385,928 calls in20.998 seconds:8,539 Source1 status reads
take8.751 cumulative seconds;143,800 live `_ram` extent proofs take2.837
cumulative/1.782 exclusive seconds. Profiling and concurrent diagnostics mean
these values identify costs, not ordinary throughput.

The actual loaded native backend is SHA-256
`4b67c1ef430b912c24ab0daceb5ad7435f6bcdcca3478704aab49cf2871b38ce`.
The separate clock-history companion is
`6fa789c756cd3d279eb809f9157336b478e6d001d7d168fccafb3ea93c384a1e`;
it accepts9,536 fresh scans with zero declines. Retired-history validation was
already native in this sample; its counters are host diagnostics.

`Source1PeriodicClock._ram` now calculates the exact integer end once and
uses direct loops for ordinary frozen descriptors. Every invocation reads
the current machine-module bounds/copy ranges, descriptor list and permission
fields. It retains no successful permission, mapping lifetime or guest value.
Custom descriptors, noncanonical fields and replaced descriptor accessors use
the original lazy callback/exception path. Module or descriptor mutations are
observed on the next call. No timer, instruction, IRQ, policy identity or saved
field changes.

Separate pure100,000-call samples accept the same100,000 extents each:

| Process seconds per scalar sample | Original | Candidate |
| --- | ---: | ---: |
|1|0.9375|0.5|
|2|1.015625|0.53125|
|3|1.078125|0.59375|

These calls execute no guest work and demonstrate a method-cost reduction.
The original/candidate200-opportunity continuations match full CPU/banks/CP15,
all work/clocks, the complete canonical save manifest and every one of53
physical blob hashes. Both finish **BUDGET_EXHAUSTED**, without a Trap; this
is checkpoint equivalence, not native Home or fresh-boot acceptance.

The corresponding concurrent native timing pair is **inconclusive**:
15.3638→17.0049 wall seconds and13.375→13.8125 process seconds. No whole-route
speed improvement is claimed from that pair. The ignored
`clock-validation-20261026/ram-native-equivalence.json` records the complete
equality roster and both timings; the profile and microbenchmark reports stay
beside it under ignored device artifacts.

Focused `frame-ram-proof-focused-007` passes248 cases with the external image
configured and no failures/skips, covering the new scalar proof and retained
frame clock, native history, rational grid and busy-poll paths. The later
`frame-ram-proof-host-008` passes33 host cases, including an additional
replaced-`__getattribute__` callback check. The selections overlap.

## Protected NOR owner checks, sample192

The later game-redraw sample192 executes 100 ordinary opportunities and ends
with native budget status2 and no finalization errors. Its profile records
351,027 protected instruction-fetch callbacks and 398,307 `_image` calls;
their cumulative host times are 39.98 and 19.41 seconds within 138.45 seconds
of `Machine.run`. These overlapping profiler costs describe this phase, which
differs from sample179 below. They establish neither FPS nor guest clock rates.
The profile is `native-game-redraw-profile-192/profile.txt` under the model
artifact directory; its runtime predates the existing strict sector-key
iterator optimization.

`FlashExecute._image` now compares the same six cached identities directly,
in the same order, instead of allocating a tuple and generator on every call.
It creates the tuple only when the existing full-validation branch publishes
it. Canonical backing, exact types, mapped ownership and every live sector key
are still checked on each call. Mutable image bytes still require the full
hash proof each time. There is no additional cache, saved field, instruction
skip or timing-policy change.

A host-only comparison preserves all 23 valid/malformed outcomes. In seven
interleaved rounds of 50,000 calls using sample192's 15 actual sector keys,
median process CPU time changes from 0.6094 to 0.4531 seconds, about 25.6% less
for this method. The full 54-key case changes by only about 3%, within the
noise of this concurrent host workload. Wall samples are retained separately;
these component measurements are not an end-to-end speed claim. The report is
`hle-investigation/flash-image-owner-fastpath-2026-10-24/host-method-comparison.json`,
SHA-256 `a3177d1a0015e93028531618efbf629ccb97eca3c8eb7c662ba623bd462dc21d`.

A normal public load of sample192's initial checkpoint then compares 10,000
calls to the preceding method and 10,000 calls to the current method, with
`Machine.run` forbidden. CPU banks and CP15, work, NOR bytes, native-helper
state and Trace remain unchanged. All three public saves have identical
complete manifests after excluding only `created_utc`, including the graph,
memory descriptors and all 49 blob inventories and bytes. Every ZIP CRC,
blob size and SHA-256 is verified. The actual loaded helper hash is
`2e6b5884ba23a1ce7523e983a0b0f83862439319e4e5ebedefbdcd0a35e35fd0`.
The proof is
`hle-investigation/flash-image-owner-fastpath-2026-10-24/loaded-state-passive-output/proof.json`,
SHA-256 `0e849ba963e197ea56faea21d8664ba7429f534920329bb948de8cd0fecdc2f8`.

Focused086 records 97 passes and one new fixture setup failure: a path was
mistaken for an image object before the mutable-image guard ran. Repair087
changes that setup to read the external file and passes the exact failed
case, retaining its hash, tamper and atomicity assertions. All 98 distinct
selected owner/key, native fetch/store, bank-owner and ARM archive checks have
passed. Both original and repair reports
remain in `artifacts/shared/ot756-port/` as
`ot756-nor-image-focused-20261024-086.json` and
`ot756-nor-image-repair-20261024-087.json`. The final check fingerprint is
`c57feba7cb395f37178e0e1510871832eb6942f5147af2d5fa0ad93143266c1c`.

## Native game image-loading sample179

**CONFIRMED — bounded native continuation with profiling:** 100 ordinary
opportunities from176's final image-loading checkpoint retire79,163 instruction
entries. Both checkpoint archives pass their CRCs, all47 backing hashes,
CPU/metadata and unchanged-save-work checks. Native execution ends with budget
status2 and no finalization errors. The profiling process exits0; that wrapper
status does not change the native budget result.

The sampled frozen runtime has fingerprint
`cfba7a91a3a94663c8e7cd4fde0de4fb88b5bb66150dd5da4c6f852fb5e38519`.
At the time of that audit, its relevant flash, machine and frame-clock files
matched the then-current implementation. The generic runner does not capture a separate loaded-DLL
snapshot in this run. Timings include profiler overhead and establish neither
FPS nor physical clock rates.

| Profiled operation | Calls | Cumulative host seconds |
| --- | ---: | ---: |
| `Machine.run` | 100 | 4.2454 |
| `FlashExecute._fetch` | 0 | 0 |
| `FlashExecute._read` | 525 | 0.0502 |
| `Machine._instruction` | 79163 | 0.6909 |
| State replacement load | 1 | 2.7029 |
| Checkpoint helper | 2 | 0.8483 |

These cumulative timings overlap. Protected NOR data reads account for about
1.18% of the sampled execution interval; the earlier static fetch-cost
hypothesis is unobserved here. Instruction callbacks and repeated timer-state
validation deserve measurement before a further optimization. Current fetch,
transaction, timer and durability guards remain in force. The complete analysis
is `hle-investigation/gulos-image-performance-2026-10-24/closed-profile-analysis.json`
under the model artifact directory, SHA-256
`88b46c1801912f0fc654be7a52e1f0ee3b5fad4b1b34876b5e2da2ae6a04d9a2`.

## Implemented changes

The OT-756 machine now selects the shared native-hook provider with
`native_hooks='auto'`. When the existing compatible helper is available, it
filters ordinary aligned reads and inactive instruction-boundary work before
entering Python, and records block history natively. Otherwise it retains the
Python fallback. The model's original instruction hook, protected-NOR guards
and command repair/retry rules remain active. This does not enable OT-715's
exact-PC polling, odd-load or repeated-store permissions, nor its elapsed-time
pacing; those require their own device contracts.

IRQ arbitration still occurs at every original instruction boundary. A cheap
check for an open inhibit gate and an unmasked pending cause now precedes the
CPSR read. When no eligible source can exist, this avoids an unnecessary
backend register read. Pending sources still use the original CPSR.I test;
CPSR.F does not mask IRQ. Instruction histories and work counters retain the
same entries.

History labels now use the ARMv4T instruction-size contract: a two-byte
instruction is Thumb. Four-byte Thumb BL and unknown widths still read live
CPSR, as do eligible IRQ and device guards. This avoids one unused backend
query per admitted two-byte history entry. Fifteen focused cases pass on
fingerprint `33f6e8f3a425ddd3ce8efe638adeeef57e94617f3a93dc4458a3f178f372e41a`.
They include an independent backend-state oracle across original ARM BX/Thumb
BL, actual source1 vector entry and full source19 exception return, including
banked frames and CPSR.F-masked IRQ delivery.

The separate synthetic Thumb-loop benchmark runs300,000 instructions per
trial in previous/current/current/previous order. Median host time falls from
1.303 to0.5804 seconds, about2.24×, with equal complete architectural, memory,
device, history, work and time state. This deliberately synthetic loop is
neither original boot nor native FPS; it isolates history-query cost. The
model-owned report is
`artifacts/devices/alcatel-ot756/thumb-history-host-ab-001/result.json`.

The OT-756 LCD controller avoids assigning a raw cell again when both its
sample and source-format tag are unchanged. Every native wire write still
advances the cursor and updates its pixel, wire and diagnostic counts.
Previously unknown zero remains new coverage. A complete validated plane can
reuse immutable normalized RGB bytes; changed samples/formats or projection
invalidation clear that host cache. An incomplete packed pair still withholds
the image. The model state adapter excludes the cache and rebuilds it after
loading the returned replacement machine; native GRAM data remain authoritative.

## Measurements

The clean early-boot benchmark uses four independent original resets, the same
profile, work budget and board-time policy, no Trace or detailed observer, and
the existing native `KERNEL_ENTRY` stop. Construction and state hashing are
outside the measured run interval.

| Hook provider / IRQ check | Host run seconds |
| --- | ---: |
| Python / original | 3.1416763 |
| Python / quiet-source precheck | 2.3361020 |
| Auto-native / original | 2.6874088 |
| Auto-native / quiet-source precheck | 1.8680034 |

All four results have semantic hash
`6f38629d8b72ef5057900f3ec9de4c4f8df5a173c2cdc0239a9812d6cb2d0d23`.
The comparison covers all ARM register banks and CP15, CPU compatibility data,
the typed device graph and data blobs, every backed memory region, histories,
milestones, work counters and board time. No MMIO aperture is bulk-read. The
combined change is about **1.68× faster on this early path**, from one ordered
trial. Repeated trials and later IRQ/rendering intervals are needed for broader
speed estimates. The result is retained at
`artifacts/shared/ot756-port/hotpath-kernel-ab-001/result.json`.

The separate LCD benchmark uses synthetic host metadata and no guest CPU. Its
three alternating samples compare equal complete logical/wire state and RGB
output. Duplicate wire processing changes from a 0.1202-second median to
0.1145 seconds, about 5%; that small difference is noisy. Twenty repeated
normalizations of the same complete plane change from 0.2903 seconds to
18.5 microseconds using the cache. Duplicate writes plus projection are about
1.265× faster in that workload. These are component costs, not native FPS.
The model-owned result is
`artifacts/devices/alcatel-ot756/hle-investigation/lcd-host-performance/host-benchmark-001.json`.

Native M4 observation001 wrote 20,480 pixels into 20,480 previously unknown
cells, with no projection invalidation, before its strict property-read stop.
Each cell was written exactly once: an unchanged-pixel skip could not have
helped that run. The normal headless capture requests one final projection.
Repeated host snapshots or a later live display have a different workload.

## Validation and limits

The subsequent NOR changes retain the existing bus and storage policies.
An already guarded, paused memory import assembles committed idle-ARRAY bytes
in sector slices instead of calling the byte reader repeatedly. It still
rejects command phases, status mode, pending work, changed ownership and foreign
transactions before publishing any destination bytes. Native physical accesses
keep their original widths. Protected instruction fetches still check actual
opcode bytes and idle backing; their successful checks now read only CPSR,
avoiding unused PC/LR/SP queries and a context dictionary. Failure diagnostics
still obtain the complete context. Command-write restoration and retry paths
are unchanged.

`m4-nor-performance-focused-001` passes **120 checks, zero failures/skips** on
fingerprint `fcb1e6564bc75e49772a12033fdf411316ce2f40fc8710d5e3aa440b71a43ad9`.
It includes56 new batching/fetch checks,20 retained import cases,18 protected
store/fetch/state cases and26 unchanged OT-715 FlashBus supporting cases.
Two existing spies target the new helper boundary; their byte, CPU, history,
storage and failure assertions remain, with two additional tests for failure
after an earlier valid sector slice. This is focused verification, not G1.

A separate host-only benchmark loads completed NOR deltas from native004 and
compares three alternating trials with the previous byte-reader oracle:

| Paused ARRAY workload | Byte-loop median | Sector-span median |
| --- | ---: | ---: |
| Native factory record,1,523 bytes | 0.974 ms | 0.0065 ms |
| Crossing committed sectors,262,163 bytes | 199.5 ms | 0.0796 ms |
| One MiB | 814.9 ms | 0.6177 ms |

Every byte digest and complete NOR state agrees; storage remains unchanged.
No CPU, guest instructions, time or persistence operations run in this
benchmark. Its large helper speedup does not quantify native FPS or explain
the entire boot delay. The result is
`artifacts/devices/alcatel-ot756/nor-array-host-benchmark-001.json`.

OT-715's native ARRAY-read filter was inspected. Applying it directly would
skip OT-756 transaction records and backing-tamper checks, so that larger
optimization remains deferred. Ordinary exact-PC observer hooks are retained:
the separate early-kernel experiment measured2.2379 seconds with63 ordinary
hooks versus3.3964 seconds with the shared sparse filter, with equal complete
state. One ordered trial establishes no whole-boot attribution. Its result is
`artifacts/devices/alcatel-ot756/sparse-observer-kernel-ab-001/result.json`.

`m4-host-performance-focused-001` records **73 passed, zero failed, zero skipped**
on unchanged executable/test fingerprint
`851e4c30362fa34e27e16e2b59cbc1dec61b040394b495fdc2fed2fb03a18cc1`.
The selection includes eight LCD/cache checks, seven counted-CPSR host mocks,
30 existing property-input checks, original LCD fixtures, partial/packed GRAM
archive continuations, native source19/FIQ-masked IRQ cases, source0 input
archives, protected-NOR repair/finally cases and shared native-hook/exception
contracts. The mocks construct no CPU; the native and archive fixtures supply
separate evidence. The exact command, roster and source hashes are retained in
`artifacts/shared/ot756-port/m4-host-performance-focused-001.json` and its XML/log.
The selection verifies the measured host behavior and the retained native and
archive boundaries. Repository-level checks are recorded separately.
[Validation record](validation.md)

Source1's [virtual periodic clock](frame-clock.md) counts periods of 1,024 raw
board ticks. At the diagnostic profile's 32 ticks per normal run opportunity,
that is 32 opportunities per period. HLE/IRQ boundaries can shorten the number
of guest instructions in an opportunity. Source1 frames therefore do not mean
LCD updates or host seconds. No quantum, tick increment, period, IRQ deadline
or host catch-up policy was changed for performance.

Native property continuation002 took 267.6 host seconds, but overlapped GPU
work and used a different, narrow observer. It is not a clean performance
baseline. The older investigation observer's per-instruction dispatch and
trace bookkeeping are also separate from the model's runtime cost. A later
matched, quiet continuation can measure remaining host costs without changing
guest timing. A first-boot save-state continuation must be labelled as such;
native No-SIM rendering or Home requires its own original-firmware evidence.

## Evidence and ownership

The later200-opportunity restored comparison015/016 measures host function
costs inside ordinary `Machine.run` only. The unprofiled and cProfile runs have
exactly equal full saved graphs, banked CPU/CP15, all11 blob members and work/
time at53286Q/14878256entries/1705152ticks. Only archive creation time differs.
The ignored equivalence report SHA-256 is
`b1f9943ead1dd5f18b825df11cb5719ff441df3289657d1a3309776ea8d31887`.
This is instrumentation equivalence, not a benchmark or a boot pass.

In that profiled sample, repeated source1 structure validation accounts for
2.337 cumulative seconds of the5.057-second ordinary run; its RAM extent
predicate executes103082 times. Queued-timer structure validation also costs
0.751 cumulative seconds. These overlapping costs must not be summed as
independent percentages. Guard validation is a measured host hotspot;
physical timer misconfiguration and LCD FPS do not follow. The LCD equality
and RGB projection caches and NOR bulk ARRAY copy path already exist.
No timing policy or guest work was changed for this measurement. Native013/
014's advancing voice-reference searches explain repeated copy imports;
neither the mailbox summary's zero reply count nor the unchanged logo proves
an external-device wait.

The implementation now reuses positive stack-extent checks only within one
synchronous source1 history scan. Every new validation starts empty. Only exact
frozen memory descriptors with plain integer extents and string permissions
qualify; custom descriptors retain every original check. Scalar schemas are
immutable constants, while record types, values, chronology and bounds are
still checked on every call. No saved fields, live code checks, guest reads,
timing settings or IRQ deadlines change.

Optimized019 saves exactly the same full graph, CPU and11 blobs as015/016.
The independent comparison report SHA-256 is
`47c88b4af88f2469d11682334784265b077f5d99f8e99a7f474f8c414fd9be0b`.
In this single profiled200-opportunity sample, source1 structure calls remain
2354, extent checks fall103082→30108, and native memory reads remain47775.
Run cost is5.0568→4.2226 seconds; source1 structure cost2.3370→1.3123 seconds.
This bounded instrumentation result is not an LCD FPS or general benchmark.
Thirteen host-only scalar cases plus the custom-permissions callback case
check memo lifetime and unchanged rejection behavior. Native IRQ/archive
coverage is separately recorded with the focused selections, not inferred
from those synthetic scalar journals.

The implementations are [the model instruction hook](../../../src/ot756/machine.py),
[LCD controller](../../../src/ot756/lcd.py) and
[state adapter](../../../src/ot756/state.py). The performance-specific checks are
[IRQ precheck mocks](../../../tests/test_ot756_instruction_irq_precheck.py) and
[LCD projection-cache checks](../../../tests/test_ot756_lcd_projection_cache.py).
Phone-specific constants, source formats and unchanged-pixel rules remain
OT-756-owned. The shared native helper supplies execution infrastructure only.

## Storage-initialization diagnostics

Closed native037 writes13,488,899 trace bytes/59,423 rows;59,383 rows are MMIO
(13,420,208 bytes). Sampling keys include exact addresses, so each new NOR
halfword receives another first100 allowance. The recent transaction buffer
is bounded64, but the file and per-key maps are not globally bounded.
This establishes trace volume, not CPU-time attribution or measured FPS.

Native039 uses the existing launcher option
`--trace bootstrap,assertion,cpu,rom_hle,serial_fifo`, omitting routine MMIO
file output. Recent transactions and trace bookkeeping remain available;
guest work, device clocks and IRQ policy are unchanged. The run still reaches
the next actual channel read. No matched speedup claim follows.

The thousands of completed NOR operations in037-039 are productive native
programming, not thousands of fresh requests. OT-715's cooperative NOR-wait
yield is not enabled here: skipping polling instructions would require separate
CPU/IRQ/clock and work-accounting proof. LCD unchanged-pixel/projection caching
is already implemented; no further LCD frame has been emitted in these runs.

## Reusing compressed committed NOR sectors

A bounded200-opportunity profile042 attributes930 compression calls to186
NOR commits. Each commit re-encoded all five stored sectors. The OT-756 flash
model now reuses encoded bytes only for the exact same immutable sector object.
Each changed sector is recompressed; removed/replaced cache entries are pruned.
Every completed operation still writes the complete same JSON, flushes,
fsyncs and atomically replaces the file before publishing committed bytes.
Failed persistence does not publish the new cache or array. There is no write
batching, changed guest timing, NOR status shortcut or bus-read cache.

The host cache is omitted from save states and rebuilt after restoration.
`nor-compression-cache-retained-001` passes **36/0 FAIL/0 ERROR/0 SKIP**,
10.99 console/12.7036087 host seconds:12 new cache,20 retained flash, two A800
archive and two record-C archive checks. Fingerprint is
6ac711c2e80a8b5482cba7e006c6f04fdec09c5cd4aede0651dee4006fc38bd8.
Checks include an independent old-format disk oracle, every durable sync,
four failure/retry stages, reset/restore, a separate host-process delta reopen
and host-cache exclusion. The last is not a native settings/M7 proof.

Matched native044/045 each execute200 opportunities from the same checkpoint:
CPU/banked/CP15 state, CPU adapter, every memory/blob, saved NOR bytes and work
counts agree exactly. The component graphs differ only in insertion order of
one scalar NOR-history dictionary; typed keys/values and all other nodes
agree. The initial literal-graph comparison failure is retained in the report.
NOR compression calls fall930 -> 190; both still perform186 fsyncs. Including
the13 checkpoint compression calls gives total943 -> 203. Both guest runs end
**BUDGET_EXHAUSTED2**, irrespective of the profiler wrapper's exit0.

There is **no demonstrated total elapsed speedup**: profiled host time is
20.109 -> 40.342 seconds. Source-fingerprint file reads rise0.377 -> 13.106
seconds for the same call count; their cause is unmeasured. NOR document time
falls2.959 -> 0.918 seconds. These are elapsed profiler measurements, not CPU
time or FPS. Future ordinary progress runs use fewer checkpoint audits through
the existing `--progress-every` option. No source-identity checks are removed.
Profile041 completed its guest budget but failed to save statistics to a
missing output directory; it supplies no profile evidence.

Bounded reports and profiles are under ignored model-owned
`hle-investigation/host-performance/`;044/045 have distinct source fingerprints
recorded there. Overall UI FPS is unmeasured.

### Compression level for durable commits

The paired L3 Melody replay profiles 128 operations with both FT17 owner
check paths. Before the change, median `fsync` time was 0.415 s in the
Python leg and 0.414 s in the C leg. Sector compression took 0.355 and
0.334 s respectively, the largest tunable cost in the commit path.
Buffered writes took 0.113 and 0.105 s, and atomic replacement took
0.095 and 0.089 s.

The writer uses zlib level 2 for each newly encoded sector. On the 128
captured sector inputs, median compression time across six alternating
trials fell from 0.278 to 0.151 s. The complete delta for this window
grew by 4,756 bytes (0.69%). Both encoders use the version-2 container
and the zlib stream format. The compatibility checks exercise
reopening and updating version-1 and version-2 files from the earlier
encoder.

Two interleaved profiled comparisons per backend measured the following
median stage times over 128 operations.

| Profiled stage | Python owner checks, default → level 2 | C owner batch, default → level 2 |
| --- | ---: | ---: |
| Sector compression | 0.326 → 0.193 s | 0.357 → 0.178 s |
| Full durable commit path | 1.548 → 1.560 s | 1.195 → 0.962 s |
| File sync | 0.833 → 0.888 s | 0.433 → 0.411 s |

Both encoder settings performed 128 file syncs and 128 atomic
replacements in every profiled leg. All replays used stock NOR timing,
2,000 instructions and four raw ticks per epoch, and the same Melody
checkpoint. Every NOR completion tick, per-epoch IRQ and queue snapshot,
final CPU state, and archive blob hash matched. Independent reloads
returned identical 8 MiB NOR images. The durable delta files matched
byte for byte between the two backends at each compression level.
In three alternating comparisons without profiling, median wall time
fell from 2.91 to 2.64 s for the Python leg and from 3.51 to 2.88 s
for the C leg. These timings cover the bounded replay and vary with
the cost of the file syncs.

## Native available-link continuation profile (2026-10-21)

**CONFIRMED — bounded host profile of native continuation061:** normally restore
057p20 and execute500 ordinary opportunities, with cProfile enabled only inside
the delegated machine `run` calls. All500 return normally; whole result remains
**BUDGET_EXHAUSTED2**. Work advances42992→43492Q,484000 instruction entries,
16 IRQs and16000 virtual ticks. Code/test fingerprint
`e290a2216d3b6592fb7a0c2017ddf7a60d3f1e0160ee7417d4b7962dc68eb9e4`,
input hashes, CPU runner and profiled wrapper stay unchanged. No guest input,
state patch, clock change or extra guest stop is introduced.

Profiled `run` cumulative host time is22.5786324s (whole25.3457477s). The
dominant recorded paths are source1 sample reads (2648 calls/9.588s cumulative),
their source proof (2696/6.108s), frame-clock validation (4196/5.631s), clock
structure validation (4760/3.469s), and the instruction callback
(484016/5.080s cumulative,2.236s own). These rows overlap and must not be summed.
Trace calls consume0.0581s cumulative. NOR remains144 completed operations,
pendingNone, with zero in-run compression, persistence or fsync calls. NOR I/O
and diagnostic output therefore do not dominate this particular window.

The ignored `native-external-link-host-profile-061/host-profile-review.json`
has SHA256 `226a2f225c5890607fadfe23547bd444f2850d14eeae33019c6fcc8602e8d18f`;
raw `.prof` SHA256 is
`eea688156c1fd17e8309c663b84e111a3464161cb2111102543c5018044e3f31`.
The native mode-change notification was missing from this historical service
version, so much of this lineage is an unresolved native wait. A bounded wait
optimization is being assessed separately. This is hotspot evidence, not an
FPS measurement, measured improvement or timer calibration.

## Final-status polling trial (2026-10-21)

The production Source1 final-status yield recognizes the exact original
three-instruction LDRH/LSLS/BPL busy cycles. It requires the original
busy word, phase registers/flags, live code, handler/frame ownership and
remaining budget. Pending IRQ/FIQ or indexed-link completion retains
ordinary execution. Its run-scoped witness cannot be saved.

On saved062p12, 500 matched opportunities advance 16,000 ticks and
16 IRQs. Final-status reads fall from 3,480 to 32 and actual instructions
from 69,774 to 59,430, exactly 3,448 omitted native orbits. CPU/banks/CP15,
adapter, memory/blobs and functional timer receipts match. Only named
actual-work counters, 58 recent board rows and archive creation metadata
are excluded. The integrated selection passes 88 cases including all
42 strict polling guards, with no skips. The focused reports and original
archive comparison are external under `artifacts/shared/ot756-port/` and
`artifacts/shared/ot756-poll-yield-trial/`.

## Current timer-validation work (2026-10-23)

The 096p2 saved continuation identifies repeated scalar-history, queued,
frame and Source0 epoch validation among significant Python costs, with
368 board reads and no LCD writes. The retained queued predicate performs
the same eleven ordered exact nonnegative integer checks without the
generator. Every live history remains checked.

Both profiled 500-opportunity legs retain 50,556 scalar validations,
500,000 requested instructions, 65,376 actual entries, 16 IRQs and
16,000 ticks. All 576 graph nodes, CPU/CP15, 13 memory/blob members,
NOR and journals agree. The direct predicate eliminates 606,672 generator
entries. Concurrent profiled timings establish no elapsed gain. The
firmware-backed 100-case selection passes; the pair is external under
`host-performance-2026-10-23/queued-scalar-pair-096p2-001`.

## NOR-heavy native110 continuation

A bounded ordinary100Q profile from native110p13 retains93710 new instruction
entries, three native IRQ entries,3200 board ticks and90 real NOR completions.
Its normal outcome is **BUDGET_EXHAUSTED2**, with no finalization/profile errors;
the enclosing PowerShell tool reports1 for a native nonzero2 unless explicitly
propagated. Input archives, OT-756 source and the loaded native DLL stay
unchanged. This is a cost sample, not a boot pass or elapsed-speed comparison.

Within4.1593 profiled host seconds,5848 `NorFlash.read` calls account for only
0.0162 cumulative seconds;185 ARRAY projections take0.0051. A static ARRAY
micro-cache is therefore not the useful first target in this window. Existing
immutable encoded-sector reuse is active. Persistence takes0.8555 seconds,
including90 fsyncs, while5751 Board reads take0.6494;5500 of those are passive
pending-IRQ reads at060028A8/AC. Transaction recording and Source0/queued/frame
validation also contribute. These cumulative figures overlap and cannot be
summed. No LCD traffic occurs in the sample.

The available shared native library exposes live scalar/transport primitives,
but OT-756 has no proved binding for these reads. The next bounded candidate is
an early model-owned route for the two pending-IRQ registers, preserving the
existing transaction journal and exact `InterruptController.read` behavior;
full state/work/trace equivalence is required before a performance claim.
Per-operation durability, device clocks and native polling remain unchanged.
OT-715's DQ6/DQ7 polling scheduler does not establish this status-register
family's contract. No further optimization is implemented from this profile.

The ignored review is
`hle-investigation/performance-2026-10-23/nor-110-111/nor-profile-review-111.json`,
SHA256 `41c35b4f7fb19b11d0e739c00f1dd4f425bdc0e6c0ccf2f5c413c9f30788c7e3`.
Concurrent workload and profiling overhead prevent FPS or elapsed-time claims.

## Pending-IRQ read route after native120

The two-address candidate above is now implemented in OT-756's `Board.read`.
After the existing single transaction-recording call, exact addresses
`060028A8/AC` delegate to the same exact `InterruptController` implementation.
Width/error handling, masks, cause retention, native instructions and device
clocks are unchanged. Other addresses and nonexact controller types retain the
existing dispatch path. There is no cache, native helper, policy/state change,
NOR polling shortcut or reduced diagnostic journal.

Two ordinary100Q continuations normally load the same immutable120p20 archive,
with the Board route as the sole source difference. Both end
**BUDGET_EXHAUSTED2** without finalization errors. Each executes100000 requested
instructions,23320 actual instruction entries, three IRQ entries and3200 board
ticks. The comparison passes all22 checks: complete initial/final typed graphs,
all46 verified blobs,896 nodes, every banked register/CP15 value, CPU adapter,
memory, NOR, work, trace rows/counts/recent/suppression and loaded backend.
Only archive creation time and isolated host output prefixes are normalized.

The ignored proof under
`hle-investigation/performance-2026-10-23/irq-status-route-120/` is
`matched-comparison.json`, SHA256
`4b02c389ea668b8b3619b29eb0f76cf135ead713b2b6774c418a7807ba044bba`.
Its leg metadata records exact commands, source input hashes and the actual
loaded native DLL `09c90721…`. Runtime source pins remain unchanged within each
leg; only `src/ot756/board.py` differs between them.

Focused046 runs `tests/test_ot756_interrupts.py` and
`tests/test_ot756_board_identity.py` using
`.venv/Scripts/python.exe -m pytest -p no:faulthandler`, the recorded JUnit
output and `-q`: **33PASS/0FAIL/0ERROR/0SKIP**. Report
`artifacts/shared/ot756-port/irq-status-route-focused-20261023-046.json` has
SHA256 `d5daf52e246ad8f3b7bb87d98d850be5af05321ec63ebb1a57873c0cbf6dee36`.
Its unchanged candidate fingerprint is
`d92dd122acb9932f40bd6fc91d0fed31f74285d1641322401d54c88a32136d4c`.

This later100Q workload exercises the route only16 times, compared with5500
reads in the older profile. Host elapsed values6.0726/6.2609 seconds include
setup and state captures and establish **no speed or FPS improvement**.
The mechanism removes unrelated dispatch checks while preserving complete
observed results.

## Native128 measured validation cost

The completed native128 physical Up/Left/Select run admits the Games request
and enters its native initializer; its final LCD is not game execution proof.
It executes 5000 ordinary opportunities with the same unchanged
`9adbf9d38dba5eb554411f61405195d0f5a6a306dfc9284c388e42785484de85`
source/test fingerprint as the menu checks. The recorded budget result is 2,
with no device trap or finalization error. Profiling changes host observation
cost, not guest inputs, clocks, callbacks or work scheduling.

Python cProfile records 194918021 calls (177783978 primitive), taking
195.775342 profiled seconds. This includes imports, construction, replacement
load, 21 checkpoints and finalization. The 5000 `Machine.run` calls account for
169.765053 cumulative seconds. These measurements include profiler overhead;
they establish neither emulator FPS nor an unprofiled elapsed-time comparison.
Cumulative rows below overlap and must not be summed.

| Function | Calls | Self seconds | Cumulative seconds |
| --- | ---: | ---: | ---: |
| `frame_clock._structure` | 59385 | 16.390100 | 32.565900 |
| `frame_clock.read` | 33694 | 0.319400 | 36.036000 |
| `source0_timer._hardware` | 5463 | 0.112000 | 28.827800 |
| `queued_timer._scalar_record` | 355806 | 4.374440 | 19.509700 |
| `deadline_timer._structure` | 10788 | 4.466940 | 18.140830 |
| `machine._instruction` | 3753875 | 13.672400 | 30.219470 |
| `Board.write` | 21829 | 0.410438 | 4.913066 |
| `LCD.write` | 20498 | 0.175960 | 1.282558 |
| `Trace.__call__` | 69167 | 0.666392 | 0.787247 |
| `NorFlash.advance` | 5000 | 0.006703 | 0.006703 |

Repeated scalar/history validation is the largest measured Python category.
The frame-clock nonnegative-integer history generator alone records 24704160
calls and 9.322483 self seconds. cProfile counts generator resumptions and can
magnify their relative overhead. Across exclusive module self times,
`frame_clock` accounts for 45.976985 seconds (23.48%); deadline and queued
modules account for 15.147030 and 15.057833 seconds. LCD self time is 0.706650
seconds (0.36%), and NOR is 0.046100. An LCD dispatch-route micro-change is
therefore lower priority in this window than equivalent validation work.

The first candidate replaces one schema-proved exact-dict history predicate
with an explicit integer-field loop. It performs every check, in the same
order, with exact `int` typing and nonnegative values; it introduces no cache,
mutable-history trust, clock change, native polling substitution or state/policy
change. It was ignored and unimplemented at the native128 profile boundary.
It is now promoted and validated separately below; the earlier profile remains
a measurement of the original generator-based implementation.

Ignored evidence under
`hle-investigation/navigation-128-plan-2026-10-23/`:

| Artifact | SHA-256 |
| --- | --- |
| `native128.pstats` | `c783bfa1345ee8d38f67bc147e2d9eb4c636fca86af66b72f38cd71faaa27d2d` |
| `native128-profile-analysis.json` | `d917653c0fd416778f26fc7f4dede48c5e452bae28d7c81b9c6a1b778af688b2` |
| `performance-plan.md` | `cf84b8eb58949423f912b153f186e896e4071e8158c563623b19a206bc97f930` |

The run manifest is
`native-games-entry-input-128/run-manifest.json`, SHA-256
`079cf7508ae67eb697b65f442063fe26b658c95f403925373ef653905d6ff729`.
The later no-input native129 continuation completes another 10000 ordinary
opportunities without a trap while initialization remains unfinished; it is
not a performance comparison or game-acceptance result.

## Explicit history loop: focused checks and exact continuation

`src/ot756/scalar_checks.py` now owns `nonnegative_integer_fields`, used only
for the existing frame-clock history predicate. Schema validation still runs
first, and every required field retains its exact `int`/nonnegative check and
short-circuit order. Boolean values, integer subclasses and foreign comparison
operators remain rejected; no history is cached or trusted across calls.
The current policy remains
`ot756-source1-fixed1024-native-pair-periodic-delayed-ack-v2`; configuration,
saved fields, owner/frame proofs, native polling, timing and ACK behavior are
unchanged.

Focused055 executes all 26 new scalar/native/archive cases plus the existing
81 frame-clock cases: **107 PASS, 0 failures, 0 errors, 0 skips**, on the first
attempt. New checks include current history mutation rejection before effects,
schema-before-helper ordering, original two-generation FIRST/POLL/POP fragments
and three adjacent normal replacement/resave/continuation boundaries. These
are controlled native fragments with declared task/IRQ prerequisites, not a
fresh-reset boot claim. The report under `artifacts/shared/ot756-port/` is
`scalar-history-focused-20261023-055.json`, SHA-256
`327a75a8a5ff5d13b3e8945c8acf52edd2824149ec629b0d23463fb7e6ca87d7`.
The executable/test fingerprint is unchanged before/after this check:
`524ec7496130265a9f24ee5a7f006507cf9c904d1621362c7fe1bd4b31d14ec9`.

Native130 baseline and native132 candidate each normally load the exact same
native128p20 and execute 100 ordinary opportunities, without input or observers.
Each records budget exit 2, no errors, 100000 additional requested instructions,
62911 actual instruction entries, three IRQ entries and 3200 raw board ticks.
The complete endpoint archive manifests match after excluding only
`created_utc`. All 46 blobs (15665281 uncompressed bytes per archive) are
independently verified and identical. CPU/CP15/banked registers, work, complete
graph and device state, memory, NOR, LCD, actual loaded native DLL/block counts
and full stored trace rows/counts also match. The 14 comparison checks pass.
Capture-report provenance exclusions are source/test identity, host output
paths, ZIP creation/compression bytes and elapsed host time; no guest fields
are normalized.

The ignored report is
`hle-investigation/scalar-helper-ab-2026-10-23/equality-130-132.json`, SHA-256
`4b7a108909eacced1f2cbeb7aafafe7697246a55e48fc4f7290e5a697c7324ee`.
The baseline uses `9adbf9d3...`, the candidate `524ec749...`; each remains frozen
within its leg. This is bounded correctness equivalence, **not a speed or FPS
claim**. Host setup/load costs differ between the captures. An isolated scalar
microbenchmark does not establish overall emulator throughput.

The unchanged tested code also completes native131's10000-opportunity Games
continuation without a trap or finalization error. It advances native storage
compaction and renders JBlend loading output; [menu progress](menu-leaf-type.md)
records the exact scope. No control with the old predicate is claimed for this
longer run. The isolated predicate benchmark alternates four old/new pairs
over32 declared valid rows and5000 passes per trial. Median predicate times
are0.262660/0.136666 seconds, with no timing assertion. Its ignored report is
`hle-investigation/performance-2026-10-23/integer-history-loop/`
`pure-scalar-microbenchmark.json`, SHA256
`34e5d8038f18ceff424dfc7c239df565ed411c93316271a0fcdbde138a8c3052`.

## Native134 NOR persistence profile: rejected serialization change

A native compaction profile measures 94 real completed NOR operations
and 94 durable commits over 100 opportunities. Serialization and
fsync contribute to the measured cost. Replacing `json.dump` with
one `json.dumps` plus write preserves exact bytes but changes median
complete durability-loop time only from 0.265572 to 0.262891 seconds
in a host-only benchmark. Pure encoding and buffered-output times are
worse. The candidate remains rejected. The accepted immutable-sector
cache, flush/fsync and per-operation atomic replacement remain.
External evidence is
`hle-investigation/nor-json-serialization-2026-10-23/profile-and-proposal-decision.json`
(SHA-256 `5d283336554d4a0f4a843b10d6c50b801630a7396c99e8405787efdfdedfc8d8`).

## Native148 VM/property cost sample

The later100-opportunity sample normally loads145p20 and executes95442 native
instruction entries and three IRQ entries, with no input or additional observer.
Its result is **BUDGET_EXHAUSTED2**, with no capture error and unchanged
`2d19f3d8...`/native-DLL identity. The run interval takes5.232 profiled host
seconds under concurrent workload; whole-tool30.966 seconds also includes
21.19 seconds of normal archive loading/validation. These are phase-specific
cost observations, not an FPS result or a before/after speed comparison.

CPU execution takes3.110 cumulative seconds, including2.893 seconds in Python
callback wrappers:712 MMIO reads take1.167 seconds,98538 code callbacks1.076
and3499 memory callbacks0.528. Ordinary device-epoch validation accounts for
another roughly2.12 seconds. Source1 STATUS is read635 times across the three
IRQs; its read path takes0.857 seconds. The clock's structural validation takes
0.662 seconds globally, including calls from both reads and epoch observation.
These inclusive costs overlap. NOR reads take0.088 seconds and there is no
durable NOR write in this interval. The LCD is not redrawing in this sample.

In the sampled revision, instruction callbacks and repeated epoch/read
validation account for most of the measured cost. Its Source1 yield covers
only the pristine dormant-card case. The accepted
[quiescent initialized-SIM path](#quiescent-initialized-sim-and-source1-polling-27-october)
has a separate native retirement-fence and state-equivalence proof.

Ignored `hle-investigation/vm-property-profile-148-2026-10-23/cost-analysis.json`
has SHA-256 `62e711476fb704d00996d6d2045a69457ce621cc4ffa26b847d2d873fea402f8`.
It pins capture `52901f5013f953a0eef866cbbd996f89152bd5e5439a63af282feadb09b2188f`
and pstats `9d75d0d3f6e8f27dc7e5275f6f0c7d1d6c81d9fc4710473a2b414cd3415da237`,
and separates the run call tree from archive load/save costs.

## Archive and NOR validation: 2026-10-24

The state adapter now counts encoded incoming references once per ADC, SIM,
NOR-lane and GIF validator invocation. It retains the exact dictionary/list
and integer-reference grammar, alias multiplicity and all ownership checks.
The result is local to one validation; no cache or new field enters the saved
phone graph. Encoded nodes remain unchanged. This removes repeated whole-graph
scans during replacement loading without changing archive policies or identities.

Protected NOR image checks bind the current flash owner once and validate every
sector key on every access. Exact integer identity is checked before bounded
membership, so booleans, floats, subclasses and foreign metaclass equality/hash
methods cannot pass. There is no successful-fetch cache or skipped guard.
Rejected stores now restore from the constructor's immutable validated protected
ARRAY projection, including the factory overlay, even if the live flash owner
was replaced. Header rollback keeps its existing original-backing rule.

### Exact100-opportunity comparison

Native152 and164 load the same153p5 archive/profile/card/NOR state and execute
100 ordinary `Machine.run(1)` opportunities without added observers or input.
Both guest captures end **budget-exhausted2**, with no Trap/finalization errors.
The profiled capture command exits0 after recording that guest result; the
separate closed-artifact comparator also exits0 with every check equal:
complete banked CPU/CP15, work/time, device graph, memory descriptors, all46
blob members (15,665,281 bytes), NOR, LCD, loaded DLL/block counts and exact
Trace file/stored counters. Only archive `created_utc` is removed from endpoint
comparison. ZIP CRCs and each physical blob/trace hash are independently verified.

The baseline fingerprint is `8aa862fc...`;164 is `cfba7a91...`, both using the
actual `2e6b5884...` native helper. No hardware clock, instruction or event policy
changes. These are a saved-state continuation and focused equivalence result,
not a full regression, title/gameplay acceptance or display-FPS measurement.

| Profiled cumulative host cost |152 seconds |164 seconds |
| --- | ---: | ---: |
| Whole capture tool |30.1604 |18.2104 |
| Normal replacement load |21.0118 |3.0744 |
| Public save |0.3780 |0.5067 |
|100 ordinary opportunities |4.9984 |7.5649 |

The four repeated reference scanners account for18.0435 cumulative profiled
seconds in152;164 builds four local counters in0.2513 seconds. Capture164
separately records wall/process-CPU seconds: load3.0745/3.0469, run7.5653/7.0938,
save0.5067/0.5000. Historical152 lacks separated process-CPU phase samples and
had different concurrent host conditions. The captures support the archive
scan reduction; they do **not** establish a native run-speed improvement or
regression. In particular the later ordinary-run interval is longer. No speed
threshold, physical calibration or FPS claim is applied.

The reproduction commands and exact source/runtime/tool pins are in
`hle-investigation/archive-performance-equivalence-164-2026-10-24/final-tool-pins.json`
under the ignored device artifacts. The guest run reports2; its successful
profiled capture command exits0. Run the separate `compare_152_164.py` afterward
to obtain the equivalence result (0 when equal).

### Focused validation and preserved failures

| Report under `artifacts/shared/ot756-port/` | Recorded result |
| --- | --- |
| `numeric-performance-focused-20261024-060.json` |112 PASS, including10 pure reference-grammar and20 protected-sector-key cases |
| `archive-nor-focused-20261024-061.json` |186 PASS/2 FAIL; both original failures retained |
| `archive-nor-repair-20261024-061-r2.json` |3 PASS: legacy nested-retired archive plus foreign-owner rollback with original code/factory overlay |
| `numeric-nor-repair-20261024-063.json` |107 PASS:87 protected-NOR cases,19 host-input cases and1 registry check |
| `host-controls-risk-20261024-064.json` |4 PASS: existing shared/OT-715 host-control contracts |

All reports have zero errors/skips and preserve their own unchanged source
fingerprints. They are overlapping selections, not one combined distinct-case
or full-suite count. The host-input checks record the earlier numeric approach;
they do not establish the subsequently requested general native text bridge.

The first061 failure exposed foreign-owner restoration through an untrusted
live flash object. Its production repair uses the pinned protected projection.
The second was a legacy fixture boundary: a CPU-only final POLL advanced the
entry count after the last dormant SIM observation. Legacy omission correctly
adopts the actual restored clock origin. The fixture now performs one existing
positive device-observer opportunity before capture; no extra CPU instruction,
manual watermark, synthetic ACK or equality assertion was supplied or removed.

| Closed ignored evidence | SHA-256 |
| --- | --- |
| `equivalence-152-164.json` |`f7da513e692facfe6657da58e355f6e48da4af0c7ad39c4c27700463e843f8e1` |
| `independent-closed-audit.json` |`cf631568ce95011eff6ed771ecfeeea466c04773a9389ca4750e80a76f8ba41e` |
|152 `capture.json` |`161e8fa019ca92df24b096faa06b599a2416d2164b426da04aae8e2d72b5c184` |
|164 `capture.json` |`8d2da4099774ef4bd430ea63320fd98755f4ca19c23a7fb6ac9f47405a39147d` |

The first two proofs live in the164 investigation folder above. Captures are
`native-gulos-frame-profile-152/` and `native-gulos-frame-equivalence-164/` under
ignored device artifacts. Existing firmware inputs and captures remain external
to commits.

## Deadline scalar validation: 2026-10-24

The image-loading profile179 measured repeated deadline18 validation among the
host costs. Its retired records now use the existing exact-integer scalar
predicate after exact dictionary/schema admission. Every record is checked on
every call. Native time, geometry, program, peer, code and transaction checks
remain in place; there is no retained validation cache or new device state.

**CONFIRMED — controlled native fixtures and passive archive measurement:**
five alternating 500-validation samples of the same native179p1 records give
median process CPU time0.546875s for the original deadline validator and
0.4375s for the candidate. Complete banked CPU/CP15, work and the two public
save manifests (including every blob identity, excluding only creation time)
remain equal. This measurement executes no guest instructions and does not
establish display FPS or an overall execution-speed change. An equivalent
queued-timer experiment shows no median improvement and was removed.

Run the explicit focused selection with external `OT756_FIRMWARE`:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_active_scalar_checks.py tests/test_ot756_scalar_checks.py tests/test_ot756_queued_timer_active.py tests/test_ot756_deadline18_active.py
```

The original candidate selection074 passes85 cases, zero failures/errors/skips,
92.97 pytest seconds. After removing the unhelpful queued candidate and its new
duplicate coverage, affected selection075 passes all8 deadline guard cases,
11.34 seconds, at executable/test fingerprint
`f3011a8184fbbda8f0733ac07914bd57bcdb3cf031402b935caa8e91a4e4185d`.
Reports retain separate commands and fingerprints under
`artifacts/shared/ot756-port/`; these are overlapping focused checks.

The new cases reject every typed program scalar when replaced by a boolean,
negative, float or integer subclass, reject foreign schemas before the helper,
and preserve live chronology checks without reopening retired guest memory.
Existing native program, readback, expiry and save/load cases pass in074.
The retained deadline source hash is
`27f4df8c1a3262e75c6ed719f921ff374e89d37ebdcc7b92e1f7efccfa6bb872`.
Ignored measurement proof
`hle-investigation/active-scalar-performance-2026-10-24/measurement/report.json`
has SHA-256 `71a5115330ed161e256b4dd93cc08effa3ec5a1cb6711e7252797f181b69ccff`.

## PyPy and clock-domain investigation

The [2026-10-25 runtime measurements](pypy-and-performance.md) compare identical
native Home work under CPython and PyPy, profile repeated validation overhead,
and separate that cost from the independently observed6.7708× internal timer
rate mismatch. Earlier timings above retain their own source/workload scope.

## Shared RAM and live-code comparison, 2026-10-25

**State equivalence passes; no consistent end-to-end speedup is established.** This change
changes three OT-756 RAM allocations to the existing shared-storage API.
Their ranges, permissions, fills and independent backing remain the same.
The extra diagnostic memory-summary annotations are not archive fields:
save/load still uses the unchanged `MemoryRegion.snapshot()` geometry.
No state policy, compatibility catalogue or guest address alias is added.

FrameClock uses the existing native byte comparator for canonical immutable
images and readers. Every current code byte is compared on every invocation,
including optional bootstrap/scheduler spans. A weak host memo retains only
immutable expected bytes, never a successful validation or guest value.
Mutable images, synthetic memory and overridden readers retain the original
fallback. Remapping invalidates pointer proofs. Frame/TCB/IRQ checks, full
history validation, ordinary instruction execution, SIM fences and device
time are unchanged.

Focused109 passes **197 cases / 0 failures / 0 errors / 0 skips**, including
29 new cases. They cover real guest stores, all nine normal and five optional
code-span mutations after warming a proof, remap/unmap lifetime, custom/mutable
fallbacks, guest padding rejection and an old ordinary-storage archive's exact
public replacement/resave. The source/test fingerprint stays
`9ddb1eed84be641469b89bf07e51bea1d858ab36e1c8ab7cb5a52cfb331416ee`.
These are focused guard checks, not a new full regression or boot acceptance.

Baseline251 uses immutable runtime250; candidate252 uses runtime252. Each
normally loads the same R5 Home or corrected-clock248p1 checkpoint, warms20
opportunities and measures100 canonical1000-instruction/32-tick opportunities,
twice per scenario. Setup/load/save/hashing are outside the timed interval.
The runtime snapshots pin the same `2e6b5884…` native helper. All four final
CPU/banked/CP15 states, complete canonical save manifests (excluding only
creation time) and physical blobs match exactly:44 Home blobs and45 corrected
boot blobs. Baseline's originally narrower blob list is supplemented by a
separate offline all-blob proof; no guest rerun is implied.

| Scenario |251 process-CPU seconds, two trials |252 process-CPU seconds, two trials |
| --- | --- | --- |
| Saved Home |2.203125 /2.296875 |2.375 /3.21875 |
| Corrected-clock boot continuation |5.140625 /5.34375 |8.09375 /7.15625 |

The candidate's initial wall and process-CPU samples are longer. Subsequent
adjacent controls after the focused tests became quiet give mixed results:

| Scenario |Adjacent R2 control → candidate CPU seconds |Adjacent R3 control → candidate CPU seconds |
| --- | --- | --- |
| Saved Home |2.125 →2.125 |2.4375 →2.453125 |
| Corrected-clock boot continuation |5.234375 →4.09375 |5.640625 →5.828125 |

R2's corrected-clock improvement does not repeat in R3, whose candidate is
slightly slower. The eight adjacent-run trials retain exact corresponding
banked CPU/CP15, canonical manifests and all44/45 blob hashes. This confirms
the endpoint behavior while establishing **no consistent whole-workload gain**.
The earlier adverse samples remain part of the record.

Separate passive method measurements use the same loaded Home controller,
20 warmup calls and three measured samples per method. They execute no guest
opportunities and assert unchanged full CPU/banks/CP15 afterward:

| Method |Calls per sample |Control median CPU seconds |Candidate median CPU seconds |
| --- | ---: | ---: | ---: |
| Four-byte ordinary RAM inspection |100000 |0.5 |0.25 |
| Complete live-code guard |10000 |0.375 |0.15625 |
| Full scalar structure/history validation |1000 |0.484375 |0.515625 |

These medians support approximately2× lower RAM-read cost and2.4× lower
code-guard cost in that passive workload. Structure validation is unchanged
and shows no improvement. The storage/read contract is retained for those
bounded benefits and its verified semantics; it is not a finished emulator
performance fix. Neither method timing nor endpoint equivalence establishes
GUI FPS, real-time pacing or physical MHz.

Ignored evidence under `artifacts/`:

- `shared/ot756-port/focused-109-shared-ram-live-code-20261025.json`:
  `7a20d90a47397c8e91d8e820523e07e589daa34846190cd588e56e69ef8c3a2c`.
- `devices/alcatel-ot756/native-shared-ram-control-251/report.json`:
  `a48b0dcee13ccb4a4d846d162afdd118f776e427d9665965617277a652312cb5`.
- The same folder's `all-blobs-proof.json`:
  `e5d6d790257c6108cdb06c2e066c3b6888f86c494d42184ebe0f2e5b992e9675`.
- `devices/alcatel-ot756/native-shared-ram-candidate-252/report.json`:
  `599e381e01d101da7d0331d5cc2a1890d61cb6de2eac1ed4bb1eef62ecc95e55`.
- `devices/alcatel-ot756/hle-investigation/shared-ram-performance-2026-10-25/adjacent-equivalence-and-timing.json`:
  `a2ccbd0c8db47e91936018f277c8c18991a715fded1133f19fdd8a70dc534738`.
- `shared/ot756-profile-tool/micro-control-251.json`:
  `39b6c1cf3c99eedff56bd83701542ece84b4d5b36d34fb84c10cbf8cee28bef7`.
- `shared/ot756-profile-tool/micro-candidate-252.json`:
  `a9cd5a4b0f43199e3bd1b8362945dca20b132d95d721f55c3afaf253112fd2ba`.

## Short native Home-to-menu comparison

Use [measure_ot756_menu.py](../../../scripts/measure_ot756_menu.py) with a
normally saved, interactive Home state. It loads the state through the public
adapter, presses Select through the physical-contact API and releases after
the native press-router witness. Three address-specific observers record the
router, original menu initializer and grid publication. File tracing is disabled
for this measurement; device journals and original instructions still run.
Image loading, warmup, saving and hashing are outside the measured interval.

```powershell
.\.venv\Scripts\python.exe scripts/measure_ot756_menu.py C:\firmware\ot756.bin --archive C:\states\ot756-home.ppst --output artifacts/devices/alcatel-ot756/menu-measurement
```

`--runtime-root` selects an immutable source checkout for before/after work.
Use identical firmware, state, profile and tool for both runs. The tool retains
the complete CPU state, canonical final save manifest and every blob hash,
including mapped RAM. It records wall and process CPU time without asserting
a timing threshold that could fail under concurrent host work.

The endpoint requires actual native press/release routing, active menu header264,
original initializer/publication execution, at least20480 new native pixel writes
and500 further ordinary opportunities after the first observed menu header.
It is a bounded observation criterion, not an automatic visual classifier or
a completed boot. The PNG must be inspected. Budget exhaustion keeps exit2.

Baseline255-r2 normally loads the already menu-tested fresh144p14 Home archive.
The native header appears after1392 opportunities; all endpoint conditions hold
after2384, with57.6875 process CPU seconds and59.8338 wall seconds. The inspected
capture shows the original Phonebook icon menu. The report SHA-256 is
`d49575b920f31f8892b079d1d19610eb5b981483295aec2e9a75ed7186b3345c`;
PNG SHA-256 is `c9fa483fef19c10ce27e3800cf4e4a8e357cab1dc8691eb0e76604cef62d93ac`.
This is the reference workload for the separate timer-history optimization.

The first255 attempt used independent cold187R5 Home. Its press/release routes
execute, but after3000 opportunities the newly allocated top header is still4095,
with no menu initializer or new LCD traffic. That result remains
BUDGET_EXHAUSTED, with the unchanged Home capture. An active Home header and
admitted contact alone do not establish completed menu construction. The later
reference uses the previously accepted interactive route; neither result is
silently substituted for the other.

## Native timer-history validator, 2026-10-25

The optional OT-756 companion moves only the retired Source1 history scan from
Python into a synchronous C validator. Every invocation checks the current
rows, exact schemas/types, IRQ geometry, TCB and mapped-stack bounds, bootstrap
grammar, statuses and chronology. Descriptor values are read afresh for that
scan; no successful history result or mapping authorization survives it.
The ordinary MMIO callback, phase/arm/ACK checks and every live original-code,
task/frame, CPU-context and clock guard remain active. Original LDRH/LSLS/BPL
iterations, journals, instruction-entry fences, SIM yield restrictions and
device epochs are unchanged. There are no new saved fields or state policies.

The companion requires compatible Windows x64 CPython3.11+ with the GIL enabled.
PyPy, free-threaded Python, an absent/unverified library, custom ownership or
timebase accessors and integers outside the native unsigned range retain the
Python validator. Native rejection also falls through to the original loop,
which supplies the existing diagnostic and arbitrary-integer semantics.
Library metadata/hash are checked before loading and the loaded ABI must be1;
source checkouts also verify the C-source hash. `PyDLL` retains the GIL throughout
the scan. Host-only `clock_history.status()` reports the loaded
library and actual C scan counters, not a cached validation permission.

The required local build succeeds with the existing Zig0.14.1 and Python stable
ABI import library:

```powershell
.\.venv\Scripts\python.exe scripts/build_ot756_clock_history.py --zig .\.venv\Lib\site-packages\ziglang\zig.exe
```

The C source hash is
`e405859e9073a443ed7ec11a4ffd117aa7af34e7a6d3736287b2e7102e640eed`;
the loaded companion DLL hash is
`6fa789c756cd3d279eb809f9157336b478e6d001d7d168fccafb3ea93c384a1e`.
The shared native-hook DLL remains `2e6b5884…`; its source/API is unchanged.

Focused111 records **203 passes / 1 fixture failure / 0 errors / 0 skips**.
The busy-loop fixture had declared component housekeeping without the original
dispatcher's in-service mask. The real arbiter therefore stopped before any
instruction: both captured CPU states match, entry count stays0 and pending
becomes `irq`. The fixture repair declares only that Source1 mask prerequisite,
retaining the pending cause and CPSR.I clear. Exact affected rerun112 passes.
All **204 distinct selected cases** have consequently passed:55 new and149
retained. The repaired comparison executes all300 original poll instructions
and100 actual reads, with equal full CPU/banked/CP15 state, complete canonical
save manifests and every blob. Mutation, custom-callback, overflow, archive and
live-owner/code rejection checks remain. The original111 failure is preserved;
no production code or DLL changed for the fixture repair.

Native256 uses that companion with the same tool, interactive144p14 archive,
firmware and canonical1000-instruction/32-tick profile as baseline255-r2 above.
Both reach the actual native menu endpoint after2384 opportunities. Full CPU,
banks/CP15, work, contact routes, initializer/publication, GUI/LCD state,
canonical save manifests and all39 physical blobs match exactly.

| Measured Home-to-menu interval |255-r2 Python history |256 native history |
| --- | ---: | ---: |
| Wall seconds |59.8337732 |47.3178857 |
| Process CPU seconds |57.6875 |45.890625 |

This ordered pair measures **20.92% less wall time and20.45% less process CPU
time for this route**. The helper accepts28,441 fresh scans during the measured
interval,28,546 overall, with zero native declines. These counters include
structure-validation calls, not merely MMIO reads. This result is separate
from the earlier shared-RAM trials, which showed no consistent overall gain.
It establishes neither repeated-trial confidence, whole-boot/game performance,
GUI FPS, physical MHz nor real-time pacing.

Ignored evidence under the device `hle-investigation/native-clock-history-2026-10-25/`
directory:

- `focused-closure.json`, SHA-256
  `4365208866667c348053bdb7d12b0908cc469ef4ef6a692b8da053cbf869e15a`,
  pins111/112, all implementation files and unchanged companion DLL/metadata.
- `native-menu-equivalence-255-256.json`, SHA-256
  `6c4583ab673b06cc9f9f90a85181b4e83f4edef13c69b79d1d841e92fc04cd4b`,
  pins both measured reports and complete endpoint equality. Candidate report
  SHA-256 is `21e39bc1c3ae145d01d8eb8378a800c666a51d0d8879689ada181a6202cc2865`.

## Home-to-menu follow-up, 2026-10-25

Profile257 repeats the accepted interactive144p14 route. Its endpoint, full CPU,
work, complete canonical save manifest and all39 blobs equal256. Instrumented
times identify remaining costs, rather than measuring ordinary performance:
1,738,994 instruction callbacks,171,039 queued-timer scalar checks and523,028
sibling geometry calls. Timer histories remain expensive even with the native
Source1 history scan. A call-local program-proof cache was measured in isolation
and discarded because it increased that scan's cost; it is absent from runtime.

The smaller `source1_geometry.frame_sp` cleanup removes its repeated module
import and intermediate dictionary. Every call still delegates bounds/depth
validation to the current clock method. Replaced `fields` helpers retain the
original callback path. No guest instructions, clock epochs, history checks or
saved fields change. In two ordered200,000-call microbenchmark pairs, baseline
process times are0.4375/0.5625 seconds and candidate times0.21875/0.25 seconds.
CPU, work and model state remain unchanged during these pure scalar calls.

Native259,259b and259c each reach the original menu after2384 opportunities,
with the same CPU/banks/CP15, routes, initializer/publication, native pixels,
complete canonical manifest and all39 blob bytes as256. The fresh ordered
259b/259c pair measures40.1973/41.3923 wall seconds and39.96875/40.625 process
seconds. Whole-route timing remains inconclusive under variable host workload;
the measured improvement is confined to the geometry helper. The per-instruction
callbacks and the other timer proofs remain substantial optimization targets.

Focused116 passes235 cases, including two custom-callback cases and retained
queued/deadline, nested Source1/Source0, frame-snapshot, time-grid and archive
coverage. Its executable-tree fingerprint is
`4a83821dfb3f07058975339b1ce3752e105920e92452b8a0b38349a2f4ff3903`. The ignored
`hle-investigation/timer-proof-reuse-20261025/final-geometry-native-closure.json`
pins the focused result, exact implementation, microbenchmark and all endpoint
comparisons; SHA-256:
`2ca8832809b87ddec1b53c51cf0c46c135dc5c866848261a627c0d78ccffd454`.

## Live CP14 recognition scan, 2026-10-27

The opcode recognizer scans current executable/readable mappings directly,
avoiding a generator allocation on every ARM instruction. It retains the same
live CPSR check, mapping/permission order and current four-byte read. It caches
neither permissions nor code, and performs no speculative device reads.

Seven alternating pairs of200,000 actual-machine calls give median process
times1.265625→1.046875 seconds for an ordinary ARM instruction and
1.640625→1.296875 seconds for the supported CP14 instruction. These are method
measurements under concurrent functional testing, not whole-route speed claims.
A same-source100-epoch native continuation completes599,927 instructions and
advances3,200 board ticks in both versions. Full CPU/CP15, execution-adapter
counters, canonical represented state and all55 saved blobs are identical;
only creation time and graph node numbering are normalized.

The retained debug-channel, stream, receive, work-meter and pending-hook checks
pass102/0FAIL/0SKIP with external firmware configured. Ignored evidence is under
`clock-validation-20261027/debug-scan-candidate-001/` (focused XML and complete
state comparison), `debug-scan-candidate-002/report.json` (alternating method
measurements), and `idle-debug-scan-candidate-001/` (native continuation).

## Private class-shape scan prototype, 2026-10-27

The private class-shape prototype preserves the saved q40000 continuation
but establishes no robust speed gain. Six interleaved 200-epoch legs
each advance 800 ticks, 46,002 instructions, six IRQs and 191 NOR
operations. Full CPU, adapter, graph, clocks and all 46 physical blobs
match apart from host creation metadata.

Mean wall time changes from 8.209855 to 7.968799 seconds and CPU time
from 7.453125 to 7.307292 seconds. Two of three candidate CPU pairs
are slower. The private prototype remains unadopted. The separate
production storage workload supports the later
[fresh identity scan](nor-class-identity-performance.md).
The proof is external at
`clock-validation-20261027/class-shape-unprofiled-six-leg-equivalence-001.json`.
