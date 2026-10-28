# OT-756 virtual time allowances

**Virtual policy; physical clock rate UNKNOWN.** Normal execution retains the
profile's `counter_ticks_per_opportunity` (four raw ticks in the runtime defaults).
Requested CPU work, completed instructions, board ticks and host elapsed time
remain separate quantities.

Fresh runtime launches select `counter32768`, `instruction-budget` epochs,
`quantum=2000` and four ticks per epoch. `--legacy-clock` selects the complete
legacy defaults: `legacy1024`, `legacy-yields`, `quantum=1000` and 32 ticks. An
explicit `--quantum` remains effective. Diagnostic `OT756Profile()` and
`load_profile()` retain their historical defaults; loading a checkpoint requires
its captured profile and clock settings. No active archive is silently retimed.

The [recorded lifecycle evidence](clock-lifecycle-2026-10-27.md) distinguishes the
three separately audited stages: cold reset to visible Home, saved Home to Menu,
and Menu to normal shutdown through actual physical End contact handling.
Fresh009 has 4,473 safe Home observer samples, below its full stability criterion.
These stages do not establish an uninterrupted reset-to-off run on later revisions.
The [virtual camera](camera.md) has separate saved-route initialization,
capture/render, normal Back exit and physical reopen evidence, including 2,000
settled epochs on its recorded profile. [Video](video-camera.md) separately
records native encoding, retained-clip review, discard, exit and settled reopen.
Photo/Video album durability and general playback retain their documented
limits. See [compatibility status](OT756_STATUS.md) for validation gaps.
Physical oscillator frequency remains unknown.

The [native Home working-context verification](native-home-context.md) records
the corrected-grid saved-route Home continuation and the passive observer's
handling of legitimate lower-row selections. Its saved-route scope remains
separate from the three stages above.

The OT-756 diagnostic API accepts
`machine.run(1, quantum=1000, device_ticks=1024)`. The optional `device_ticks`
argument supplies 1–65535 raw virtual ticks for each ordinary completed run
epoch in that invocation. Its default is the unchanged profile value. An
invalid argument fails before CPU or device changes. A NOR instruction retry
retains its existing replay behavior and advances no epoch.

Every clocked device receives the same elapsed interval through the existing
ordering: counter, alarms, frame/queued timers, processor completions, NOR,
serial ports, power/startup and SIM transport. Causes, acknowledgements and
native IRQ/timer callbacks continue to run normally. Crossing several frame
periods retains the existing coalescing behavior; it does not manufacture one
native service for every crossed period. This API does not edit guest timer
records, task queues or deadlines.

The override belongs to the invocation, like `quantum`. Save states retain the
actual accumulated clocks, pending transactions and CPU state; a subsequent
ordinary run resumes the saved profile default. A diagnostic using an override
must record it and its work budget in its run manifest. It is not a CPU MHz
setting, a calibrated oscillator value, or evidence of equivalent execution
under another allowance.

**CONFIRMED — controlled native reset work and state round trip:** focused091
passes 66 selected cases: 11 new allowance/atomicity/save-load checks, 54 timer
checks and one original reset-to-relocation check, with the supported external
image configured and no skips. The new tests run short original reset work;
they do not establish an Infrared timeout. Full regression remains deferred.

## Initial instruction-budget candidate evidence, 26 October

**Historical initial opt-in policy (26 October):** `"virtual_epoch_policy": "instruction-budget"`
continues native execution across internal imported-library and IRQ-admission
yields until the requested work budget is consumed. Those internal host
boundaries no longer each charge a full device epoch. The retained
`"legacy-yields"` policy kept the earlier behavior and remained the runtime
default at that revision. The current runtime defaults are listed above. The
epoch policy is independent of the relative `virtual_frame_timebase` grid.

The allowance counts successful model instruction admissions and separately
completed scoped BX instructions. It excludes rejected pre-instruction HLE
and IRQ attempts. This deterministic work budget is not a physical cycle
model or a replacement for the diagnostic completed-instruction meter.
Requested backend allowance, instruction admissions, measured completed work,
raw board ticks and host seconds retain their separate meanings. Imported
memory operations remain model services with no invented instruction cost.

Existing instructions still arbitrate IRQ eligibility before execution.
Native vector delivery and all original interrupt instructions remain active.
NOR restoration retries advance no device time; native work preceding a retry
still consumes the work allowance. A genuine busy-status poll yield closes
the epoch early so the existing delayed ACK can complete. Active SIM and
external-link instruction fences retain their existing poll-yield exclusions.
Every positive epoch uses the unchanged ordering of counters, frame and queued
timers, processor completions, NOR, serial, power and SIM transport. This policy
does not refill the native watchdog, skip a reset decision or supply a return.

The explicit setting participates in save-state configuration identity. The
legacy setting is omitted from profile snapshots to preserve existing archive
hashes. Loading rejects mismatched epoch policies and never retimes an active
legacy archive. Partial work epochs cannot be saved or entered recursively;
ordinary completed boundaries retain no extra saved fields.

An imported zero-length operation can legally return to its own mapped entry
under the general memory ABI. The instruction-budget loop therefore bounds
consecutive internal yields without native work to32. Exceeding that bound
stops diagnostically with the exact pending operation and CPU context; it
creates no instruction completion, timer epoch or replacement return. Positive
native work resets the bound. `epoch-progress-guard-focused-006` passes all22
candidate checks, including the actual original imported entry returning to
itself, without failures/skips in11.62 seconds. This bounds host control while
preserving the unsupported guest cycle as evidence.

Controlled checks execute an original imported-memory veneer and its native
successor, actual IRQ-vector admission, the original busy poll with positive
epoch ACK, NOR backing restoration/retry and ordinary save/load under both
frame grids. These are controlled routine fixtures, not corrected-grid Home
or fresh-boot acceptance. Native continuation and latency results must be
recorded separately; the later staged validation is linked above.

Focused `epoch-candidate-retained-003` passes **213/0 FAIL/0 SKIP** with the
external OT-756 image configured, in230.72 seconds. This includes21 new policy
checks plus retained run-clock, rational-grid, poll-yield, IRQ/controller/setup,
instruction precheck and SIM transport coverage. Reports remain ignored under
`artifacts/shared/ot756-port/`. The earlier68-case and affected21-case passes
overlap this selection; they are not additional distinct coverage.

The Home-to-menu measurement tool accepts explicit
`--epoch-policy instruction-budget` or `--epoch-policy legacy-yields` after a
normal matching archive load and identical20-opportunity warmup. This selects
future work scheduling at a complete boundary, retaining the saved frame
grid, raw clocks, deadlines, CPU and RAM. It records the source profile,
override receipt and release-time work. Both trials use the same physical
Select press and release-after-native-press-receipt rule; the report records
actual timing rather than asserting that two different policies retire equal
work. `epoch-menu-tool-focused-004` passes14 checks with no failures/skips,
including both grid selections, incomplete-boundary rejection and retained
native retirement-meter/archive equivalence. This does not migrate a legacy
frame grid or establish a measured latency improvement by itself.

For an identical input schedule across execution policies, pass
`--release-after-ticks 2048`. Select is pressed at the measured start and
released at the first ordinary boundary at or beyond that raw-tick offset,
independently of instruction progress or the native press receipt. With the
shared32-tick allowance both releases occur exactly2048 ticks after the start.
The immutable relative contact schedule and actual release offset are retained
in each report. Omitting the option keeps historical receipt-based release.
`menu-fixed-input-focused-005` passes9 checks without failures/skips, including
no early release after either policy's earlier native receipt; this is tool
coverage, not a new native latency measurement.

The tool's optional `--quantum` selects a future instruction allowance only
after matching archive load and the same20-opportunity saved-profile warmup.
It records the before/after profile and verifies that selection changes no
CPU or device work. Existing raw ticks, frame grid, timer deadlines, watchdog
and RAM retain their saved values. The fixed raw-tick contact schedule remains
independent of this work allowance. `menu-quantum-override-focused-009` passes
all12 checks without failures/skips, including4000/8000 selections and partial
epoch rejection. This diagnostic override does not establish a new default
or a physical CPU frequency.

An explicit measurement `--config` is a captured profile snapshot, loaded with
the diagnostic `load_profile()` defaults. Historical omitted legacy clock
fields retain their original meaning even when fresh runtime defaults change.
Without `--config`, the tool selects current launch defaults. A normal archive
load still rejects every configuration mismatch before any measured execution.
The future epoch/quantum switches remain separate and explicit. The focused
`menu-captured-profile-focused.xml` records this compatibility check together
with the native complete-state retirement-meter and existing input checks.

## Native TX-ready busy cycles, 27 October 2026

The instruction-budget policy now permits whole original `16BEE/16BF0/16BF2`
busy cycles for ordinary Source0 **TX-ready** services. A real busy-status
receipt must match the selected demand, generation, SP, LR, status and epoch.
Current registers, flags, original code, handler/interrupted frames and the
complete existing mailbox/event/body proofs are checked again before yielding.
An empty native drain remains valid: TX-ready denotes capacity and does not
require an invented publication. The original positive epoch and later native
ready-status load still acknowledge the demand. No completed instruction,
callback return, status read or acknowledgement is supplied by the shortcut.

RX and nested Source0 geometries retain their previous execution allowance.
IRQ arbitration, interrupt gates, pending causes and external/SIM entry fences
are unchanged. The separate [partial SIM input proof](partial-sim-poll-yield.md)
distinguishes passive APDU bytes from scheduled transport work.
A separate archive proof admits only an ordinary TX busy cycle
which actually retired LDRH/LSLS/BPL and returned to `16BEE`, with its exact
three recent native sites and shifted status/flags. An unretired load still
rejects. Nested TX keeps its preceding archive boundaries. There are no new
saved fields or configuration identities.

The actual factory-repaired reset lineage at Q6430 first reaches `16BF0` with
dirty flags; that state declines. Three original instructions later, status1,
the same generation7 receipt and native zero N/Z/C flags prove the fixed
point. A pure candidate-predicate call leaves full CPU, work and represented
graph/blob hashes unchanged. `source0-yield-candidate-guard-001/report.json`
retains that evidence. The earlier general/nested-geometry hypothesis was
incorrect; the measured unsupported TX kind was the relevant exclusion.

From the normally loaded Q6416 checkpoint, 42 paired epochs preserve full
CPU/CP15, execution-adapter state, IRQs/timers, all mapped bytes and every
declared archive blob. Reference/candidate work is 585,489/570,636 completed
instructions; both advance 1,344 ticks and deliver 28 IRQs. Existing SIM
receipts/history remain raw and unchanged. New SIM transactions created after
the omitted 14,853 instructions carry naturally smaller actual-entry stamps.
The proof records each new stamp's creation offset and checks identical
payload, generation, tick/epoch, control and active-fence distances; it does
not zero or rewrite history. Every other represented field matches.

The offline full-archive closure also matches the retained original 42-epoch
reference and all 48 blobs. Its ignored artifact is
`clock-validation-20261027/source0-tx-native-complete-closure.json`, SHA-256
`79f68533b61ce73aea4a54270774efbb9cf194cefd2a03f66d4222033a645558`.
Earlier diagnostic failures remain preserved: an overly broad assertion that
SIM must stay inactive for the whole route, and an auxiliary comparison of
graph-only blobs against the complete archive blob set. The corrected closure
performs the strict checks described above without changing guest execution.
Interleaved functional process times are 121.17/100.20 seconds; these include
other active checks and are not an isolated Home-to-menu latency result.

Focused validation passes 316 distinct cases with the external OT-756 image
configured and no skips: 30 new native TX cases, 252 retained Source0, nested,
mailbox TX/RX and archive cases, and 34 existing SIM-fence cases. Reports are
`source0-tx-yield-new-003.xml`, `source0-tx-yield-nested-001.xml`,
`source0-tx-yield-retained-001.xml` and `source0-tx-yield-sim-fences-001.xml`
under the ignored `clock-validation-20261027/` directory. These focused checks
do not constitute fresh Home/menu/off acceptance or a full regression run.

## Native237: relative clock mismatch and host speed

**CONFIRMED — original instructions and native Home continuation:** the
free-counter reader `03B5E5E8` returns the 48-bit counter shifted right15.
`03B5E620` converts the same counter to elapsed milliseconds with1000 whole
units and a1024-part fraction. The original queued-timer converter at copied
`1BC14` maps unit4 to `floor(650 * delay / 3) + 1` frame counts. These are
relative firmware time units; they do not identify an ARM oscillator.

The legacy1024-tick frame grid therefore advances queued-timer units at
`48/325` of the free-counter time rate: an internal discrepancy of
`325/48`, approximately6.77. Native237 resumes the exact healthy R5 Home
checkpoint in immutable runtime235, with no contacts or injected guest calls.
Both cases request1024 ordinary opportunities of1000 instructions from that
same checkpoint; actual instruction entries differ.

| Invocation ticks/epoch | Host run seconds | Counter ticks | Native serviced frames | Counter time units | Frame-derived time units |
| --- | --- | --- | --- | --- | --- |
|32, saved default|9.5486|32768|32|1|48/325|
|64, explicit override|16.6741|65536|64|2|96/325|

All observed original seconds/millisecond return values agree with their
counter inputs. Both runs retain full banked CPU/CP15 observer invariance,
complete ordinary saves, zero coalesced frames and no errors. The canonical
case takes about64.65 host seconds per frame-derived time unit in this
instrumented Home sample. That measures this run; it is not a throughput
guarantee or a measurement of the visible RTC clock. The sealed
[measurement proof](../../../artifacts/devices/alcatel-ot756/native-timing-home-237-r3/relative-clock-proof.json)
has SHA-256 `a90b73cff7967876d1039ee5fea4fb249ab361549cd4407501160918819f30aa`.

## Corrected relative grid

**Current runtime default:** profile setting
`"virtual_frame_timebase": "counter32768"` selects exact rational boundaries:
`frame = floor((ticks - origin) * 325 / 49152)` and
`due_ticks = origin + ceil(frame * 49152 / 325)`. Calculations use integers;
there is no accumulated floating-point drift. Source1, queued/absolute timers,
timestamps and mailbox/Source0 receipts share the selected grid. Native queue
programming, IRQ delivery, acknowledgements and callbacks remain firmware.

The diagnostic class default remains `legacy1024`; legacy snapshots omit the
timebase field to retain their existing identities. Fresh runtime launches use
the corrected grid. Its saved identity remains distinct: loading cannot
reinterpret active legacy timers under another clock. Existing archives require
their complete matching profile, independently of current launch defaults.

**CONFIRMED — controlled validation:** focused102 passes36 cases, with no
failures, errors or skips, in8.68 host seconds. These cover exact rational
boundaries, unchanged legacy identities, original counter/converter execution,
native queued/absolute timer programming and expiry, and guarded state loading.
The [report](../../../artifacts/shared/ot756-port/focused-102-time-grid-20261025.json)
SHA-256 is `43e633462a9bc0c9fb15655e2a010e01163d9b73f35670c94975a4dd16b578fa`.
This controlled pass precedes native reset/Home validation and establishes no
realtime pacing claim. Full regression is deferred for this timing change.

## Historical logger and reset boundaries

**Historical native248/254 evidence:** Native248 continued the original
corrected-grid reset lineage from a healthy checkpoint, then stopped at work
quantum 85,610 on the public log timestamp read at `03B72062`, with stack pointer
`0003C290`. The existing Source1 handler was active in phase `ack-ready`; the public
logger endpoint at that revision permitted only task-origin timestamps. This was a real
unsupported interrupt context, not a completed Home boot. The last healthy
checkpoint is native248 `progress-0004`, at quantum 78,992. The later host stop
request was written after the process had already closed and caused no stop.
The [closed guard-failure proof](../../../artifacts/devices/alcatel-ot756/native248-semantic-audit/closed-guard-failure-proof.json)
has SHA-256 `3f7be204a59092c38248d22ea88381cd2e9d578dda39abbcd91edf19cd442d0e`.

Native254 reproduced the original guard failure after 6,617 additional
opportunities from that healthy checkpoint. It forwarded the original rejected
read and exception, with full CPU, work and read-transaction invariance. The
actual read occurs in Source1 phase `ack-pending`; the final outer run records
`ack-ready` after its normal device epoch. These are distinct observation points.

The captured original ancestry is Source1 `16E52 → 16ECC`, then `16ED2 → 120D0`
whose original target is `03B476B5`. That helper decrements native halfword
`00005020` and, on zero, calls the public logger at `03B476C8`. The captured
event is `0x10`, tag `0xAC20`, with caller return `03B476CD`; the log leaf stack
is exactly `0x58` bytes below the captured Source1 frame. No counter value,
readiness flag or replacement return was supplied. All four new diagnostic
archives, containing 182 declared blobs, retain their CPU and save-work joins.
The [closed interrupt/caller proof](../../../artifacts/devices/alcatel-ot756/hle-investigation/native254-semantic-audit/closed-public-irq-log-context-proof.json)
has SHA-256 `8afba9f5e0cd72ac02933929a88baf40a051aa1b79bdcb800f19d477fb3de1c1`.

The subsequent Source1 logger ABI is now supported with exact original
ancestry, live parent-generation/frame and native publication guards; its
[controlled validation and native260 closure](error-log-timestamp.md#source1-caller-and-corrected-clock-continuation)
are separate from the retained native248/254 failures. Native260 restored the
healthy native254 `progress-0003` at quantum84,992 and published both original
timestamp pairs at frame13,976. Exact relative joins held through its next
genuine stop: the flagged native error handler called the queued-timer disable
programmer at `1BD1E`, SP `3C29C`, return `03B7E175`. It did not reach the
public logger return or Home. Native266 then validated that separate
[original disable transaction](queued-error-disable.md), preserving the existing
Source0 ACK, and reached the next unsupported reset-like read
`03B39D6E → 06000814`. A separate8000-work/32-tick invocation still reached
the original countdown expiry; it supplies no basis for a new default.
No failed CPU was adopted. At those recorded revisions the fresh CLI remained
`legacy1024` and the corrected grid was explicit. Later factory/writer, logger,
queued-IRQ and Source0 cleanup repairs are recorded in the
[current staged lifecycle evidence](clock-lifecycle-2026-10-27.md). The stops
above remain historical evidence, rather than current default-clock blockers.

Correcting the relative grid does not make deterministic execution follow host
seconds. The graphical session currently advances one configured work epoch per
UI iteration; OT756 realtime mode remains unavailable. Host elapsed pacing
would require separate, causally bounded device advancement, including native
work between deadlines. Increasing a tick allowance across unfinished native
timer programming is not an equivalent realtime implementation.

## UART timer bank2

**CONFIRMED — controlled original timer routines:** the original AT transmit path
reaches timer bank2 at `06009200`. Native245 stopped on its first current-count
read at `03B41FF0`, with channel 0 and delay 258. The original UART builder
stores each character's duration as a bit count times 1,000,000 divided by baud;
the transmitter multiplies that value by its character count. This case sends
three characters at 86 microseconds each.

The original programmer converts the delay with `floor(13 * delay / 32)` and
subtracts six more counts for the buffered transmit channels. The model aligns
that conversion with the free counter using the separate exact virtual ratio
`203125/16384` bank2 counts per raw tick. Initial and previously unobservable
adopted phase zero are virtual policy; this does not measure a physical
oscillator. Bank0 retains its existing `3/32` diagnostic ratio.

Bank2 uses the original shared clock request 5: the programmer writes CONTROL
then calls `BB9034(5)`. The original IRQ23 handler clears one native channel and
enqueues its callback through the existing deferred-work producer. Status masks
`0x2` and `0x4` latch independently; reading status does not acknowledge them.
The original shared-clock release checks all three banks before calling
`BB9050(5)`. Active bank1 modes remain unsupported.

The new bank2 policy stores its gated ticks, status and compare receipts
separately from bank0. A preceding archive may acquire only an unobserved bank2
phase: no active bank2 compare, source23 owner/cause, or native callback/armed
flags may be present. Existing bank0 state is preserved. Corrected-clock
archives accept only the same corrected grid as this narrow predecessor;
loading cannot retime an active legacy grid. Current Source1 nested-frame
geometry is selected independently of which supported clock grid is used.

The [original instruction and closed-failure proof](../../../artifacts/devices/alcatel-ot756/hle-investigation/native-bank2-timer-2026-10-25/original-bank2-relative-rate-proof.json)
has SHA-256 `170b05e6e3a1d515d0a3b1db25c75c76cc2eca1e6718fd190e8c12fcddd60ac7`.
This evidence establishes the local timer contract. Separate saved-route
[native249 and253 validation](uart.md#original-wired-at-and-force-checkbox-acceptance)
reaches the original receive, parser and reply paths, including an unknown
command's `ERROR` followed by a fresh `AT`/`OK`. These runs use the retained
legacy frame grid and do not establish corrected-grid Home boot.

Focused106 passes all 39 new bank2 cases and all 37 selected clock-grid cases,
including a corrected-grid nested interrupt archive round trip. Its complete
selection records 416 passes and two historical catalog-count fixture failures.
Those fixtures now verify the one additional predecessor while preserving the
old catalog prefix; focused107 passes all 52 selected catalog cases. The
[106 report](../../../artifacts/shared/ot756-port/focused-106-bank2-serial-host-20261025.json)
has SHA-256 `bd31d2a82859b48827f883e1ef4f2642696600322f9e6a24f96eb0eb321670f5`;
the [107 report](../../../artifacts/shared/ot756-port/focused-107-legacy-catalog-20261025.json)
has SHA-256 `b80f9b2c1f688d21ed5d2818c54a81e5facc01ba886f215fd03dd7b9a4a19cc9`.
These selections overlap and do not constitute a new full regression run.
