# Bounded native DSP runtime request capture

`DSPRuntimeRequestCapture` records MCU-authored command3 requests without
answering them. Its intrinsic default is disabled. It neither executes a DSP
algorithm nor supplies completion, readiness, radio measurements or an IRQ.
The algorithm, acknowledgement contract and result layout remain **UNKNOWN**.

## First real request

**CONFIRMED runtime:** after the native BSI/BPI receive-associated parameter
batch, the unlocked image writes exact H16 `0003` to `5000008A` at
`080EE04E`, admission96,584,242 / device tick108,109,324. The previous
boot-only peer rejects this as a patch command, although its boot exchange and
129-record post-ready table are already complete. The separate external
`runtime-dsp-command-checkpoint/diagnostic.json` has SHA256
`dcd1df6ad20d62fbd9a5ddde24c7cc4c58994bc1cf4100bf936a35cda48a151a`.
This is an ownership boundary, not evidence for a DSP response.

**CONFIRMED raw:** `080EE046` loads base `50000080`; `080EE048` constructs3;
`080EE04A/4C` form base+4*slot; `080EE04E` performs `STRH` at+0A. The
captured request registers are R0=3, R1=R2=`50000080`, R4=R5=R6=0,
R7=`BB544`, R12=`080EDE11`, SP=`40005BAC`, LR=`080EE047`. The slot comes
from the same bounded native row used for the preceding parameter batch.

The selected external row `0826E924` contains slot indices0,1,2,3 and timing
indices0,2,4,6,9, with9 terminating the loop. Queue-empty and special-mode
checks may end it sooner. This establishes a prefix of at most four request
slots `5000008A/8E/92/96`; it does not establish arbitrary slot reuse.
There is no adjacent+2 argument store in this caller.

The preceding helpers program BSI and BPI parameters. In particular,
`081985E4` is the BPI parameter writer, with the current group reaching
`80230004/08/0C/10/90`; an earlier informal AFC label was incorrect.
They do not write a DSP result or complete command3.

## Actual MCU queue provenance

**CONFIRMED raw/runtime:** the caller loads producer `BB620` and consumer
`BB624`, compares them, indexes the four-entry12-byte ring at `BB628` using
consumer&3, copies three words into SP+18..23, then advances the consumer.
At the first command capture, producer=4 and consumer=1; four actual ordinary
MCU records are present. The current frame matches the consumed ring record.
The remaining three records are input already produced by native MCU code,
not data invented by the request owner.

The supplied original C and analysis were searched before implementation.
Original `sub_EDC4C`, line256838, corroborates H16 command3 at
`5000008A+4*slot`, after the parameter helpers at lines256834–256837. Its
queue code around line256787 loses the producer load and folds one comparison
to an apparent constant536936466. **DISPROVED:** that decompiler constant is
the live queue-empty operand; the raw instructions load the producer from RAM.
The generated supplied analysis indexes boot/calibration/debug aliases but
adds no command3 dispatcher or result semantics. Inspected family `l1d_reg.h`
defines SHERIF/DPRAM addressing, not an applicable named command3 protocol.
The C remains supporting evidence and is never compiled.

## Capture and uncertainty boundaries

Admission requires the exact external unlocked image identity, unchanged live
caller and row, the native request registers and index prefix, a bounded SRAM
frame with unchanged row pointers and saved caller, the actual producer4 /
consumer(index+1), and the ring record matching the frame. Later slots must
use the same caller frame and fresh native consumed records. Repeated slots,
another frame, another row, a fifth request, another command or wrong access
width stop before recording a new request.

Metadata must establish the completed boot exchange/post-ready configuration,
the complete known44-control BSI write bank, PAIR_NUM44, CON `A7`, the current
five exact BSI control/data pairs, the current five native BPI write-bank
words, and exact known-zero TDMA BSI enable banks `80200158/15C`. Callback
data is captured as MCU output, with hashes of the real queue record and
frame; no DSP producer or algorithm outcome is inferred from it.

Accepted requests remain pending and unserviced in the emulator. The owner
does not change guest RAM, registers, PC, tasks, queues, code or peripheral
data. `sequence_pending` stays false because no unknown CPU register is
introduced. There is no automatic acknowledgement, timeout or completion.

The existing command7 retirement of `[5000008A,500000FE)` persists after the
new request. **This is preservation of an established conservative staging
boundary, not a recovered command3 result layout.** Reads overlapping it stop,
including the old patch words, command aliases, A2 and calibration measurement
aliases. Old boot status/core-command ranges `[50000000,50000004)` and
`[58000002,58000004)` are also retired before a historical boot owner can
replay its response. Invalidation persists if the optional enable is turned
off later. Unowned addresses delegate; no default zero is returned.

Machine read routing must run this invalidator before the command7 virtual
failure inputs, the calibration fresh-A2 exception, generic SHERIF and boot
peer. Those older scoped values cannot become command3 replies. Write routing
must capture the new exact runtime request before the boot-only patch peer.
The peer itself needs no permissive command extension. A later fresh writer
or result consumer requires separate evidence; this owner implements neither.

External-image SHA256 evidence:

| Range | SHA256 |
| --- | --- |
| `080EDE10+274h` | `92565ca0b7b88d3d1d8a8142e047276941891b9a0211287e55bae4637fc63198` |
| `080EE046+0Ah` | `c6b747bbb632c6a2ab5383796c02472012c52b6672154bf453d24d343c8efff9` |
| `0826E924+0Ah` | `752979f58aca4381ae6b89f13c4de67d4cd447d552ee6e448952108b23dc56c6` |

Validation:309 configured runtime-request, boot-peer, calibration and SHERIF
checks pass with no skips. The new76 checks include four unchanged native
command stores, zero DSP reads, unchanged ROM, strict queue/frame/parameter
provenance, bounded pending requests, rejected reuse and persistent retirement
of old staging/status aliases. Component prefix fixtures do not claim that
the continuing real run has already issued the later three requests or reached
a new GUI/key acceptance milestone.

The separate17 configured Machine integration checks also pass without skips.
They execute the native command store through real Board routing, check that
pending-read retirement runs before historical virtual/boot owners, preserve
unowned-port width checking, and reject unfinished-boot and strict-profile
fallbacks. Compilation and whitespace checks pass.

## Continuing real-image run

The controlled continuation accepts the first native request without changing
guest code, RAM, registers or the instruction/device clocks. It then executes
77 further native instructions and stops at `080EDF72`: H16 `FF1E` to TDMA
`802000B8`, admission96,584,319 / device tick108,109,401. The first request
remains pending; no DSP read or response occurs between these boundaries.
The native logo remains the only frame and the UI key callback count remains0.
The external `runtime-dsp-request-first-checkpoint/diagnostic.json` SHA256 is
`3644da86855bc9b8d08a5956a81036c577421cfdee01a4bf17b458436c301cf3`.
This verifies first-slot Machine routing, not the later slots or a cold run
through the entire accumulated model.

## Fresh MCU-authored A2 after the first runtime request

**CONFIRMED controlled runtime:** the complete bounded parameter batch now
issues all four native command3 requests. The next stopped read is exact H16
`500000A2` at native getter `080ED3DA`, admission96,586,257. The immutable
pre-first-command checkpoint has one complete native zero-mode call and four
validated stores. At this read, the configuration owner has two complete calls,
eight validated stores and pending index0. Thus another complete MCU producer
ran after the first runtime request. This establishes fresh MCU-authored mode
data, not a command3 acknowledgement, DSP completion or radio measurement.

The [existing calibration-mode evidence](dsp-calibration-evidence.md#narrow-fresh-mcu-mode-word-readback)
and `DSPConfiguration.runtime_zero_mode_preflight` establish the producer:
native `40002B7E` writes A2=0, and only the fourth ordered store completes the
call. The existing `DSPCalibrationRequestCapture` getter guard validates the
current retained zero word, the native getter ROM, copied caller and veneer,
native registers and saved callback return. Original reference C around
line256088 supports observing and caching this mode word rather than polling
for DSP readiness. Its physical field meaning remains **UNKNOWN**.

The runtime-request owner now accepts optional paired constructor callbacks
`configuration_snapshot` and `fresh_mode_readback`. Both default toNone.
The latter must directly invoke the existing calibration owner's guarded
`read_override`, rather than re-enter Board routing or an old boot fallback.
The new owner adds freshness relative to the runtime epoch; it does not replace
or weaken the existing full native getter guard.

Only the **first successfully admitted runtime request** captures the complete
zero-mode `(calls,writes)` baseline and original callback binding. Failed
request/provenance checks arm neither. Later slots and reads never refresh that
baseline. Typed metadata must establish the same image,12/12 initial stores,
18/18 parent stores, complete configuration, an installed zero-mode producer,
pending index0 and exact nonnegative integer counters with writes=4*calls.
Missing data, booleans, partial calls and inconsistent counters stop.

Only exact halfword A2 at `080ED3DA` can use the exception. Calls must have
increased beyond the first baseline and write growth must equal four stores
per new call. The delegate must return exact integer0, and the producer proof
must remain unchanged across that delegation. None, a boolean, another value,
a different PC/width/address or a failed existing getter guard remains
diagnostic. Repeated valid native getters may read the established fresh MCU
word without consuming it or acknowledging any command.

There is no public late-attachment/backfill API. A model already holding
requests without its first baseline cannot reconstruct that baseline from the
current two calls/eight writes. Replacing its original callback binding is
also rejected. Controlled replay must admit the first request against the
actual earlier producer evidence; attaching callbacks after it does not
establish freshness.

This one-word exception leaves all four requests pending, preserves the full
retired command/staging and old boot-control ranges, supplies no DSP output
and arms no opaque-register sequence. Disabling new request admission cannot
restore retired aliases; the same established fresh-MCU-word proof remains
required for A2. Other measurement/status/boot words stay diagnostic.

Validation:194 configured runtime-request and calibration checks pass with no
skips. Cases include the first1/4 baseline versus later2/8 producer, four
pending requests retained, no baseline refresh on subsequent slots or repeated
reads, rejected old/partial/inconsistent/missing counters, strict default and
late/replaced callbacks, exact getter address/width, rejected delegate values,
propagated native guard failure, producer mutation during delegation and
persistent retirement after capture is disabled. Machine wiring and the
continuing real getter execution are separately verified by their owner.

Machine integration passes18 configured checks without skips. The selected
constructor binds the real configuration owner and direct calibration getter;
Board read routing rejects the first-request baseline and permits the later
complete MCU-writer proof without completing a request. The independent20
runtime debug-routing checks execute both native nonessential A4/8A tails with
four pending requests, preserving unknown cache bytes and all discard gates.
These are isolated native regressions; the newly started full reset run is
recorded separately once it reaches this boundary.

## Retirement of every native receive-result slot

**CONFIRMED controlled runtime:** the unlocked image reaches essential H16
`500000B0` at `081835CE`, admission96,743,559/device108,268,641. The external
`cold-unlocked-runtime-requests-20261103/runtime-b0-consumer-checkpoint/diagnostic.json`
has SHA256 `438abe1af69cd3be43d47e621aaef6d7c551f94b26d6fba29063aeed45e5c9da`.
Four command3 requests remain pending. This consumer has three selected
entries, with slot indices from native ordinary RAM `BB5FC`; the fourth is
deferred by the caller's existing argument6 branch. No DSP result is supplied.

**CONFIRMED raw:** `081835BE..35CA` loads the signed slot byte, shifts it5
bits and adds base `500000A0`. The following signed halfword loads use offsets
`10/16/18`, establishing exact result-word aliases `B0/B6/B8+32*slot`:

| Slot | Native halfword result addresses |
| --- | --- |
| 0 | `500000B0`, `500000B6`, `500000B8` |
| 1 | `500000D0`, `500000D6`, `500000D8` |
| 2 | `500000F0`, `500000F6`, `500000F8` |
| 3 | `50000110`, `50000116`, `50000118` |

The supplied original C `sub_1837E4`, lines415285 onward, corroborates the
32-byte stride and three words. **DISPROVED:** its displayed ordering of
B6/B8 before B0 is the native read order; raw code reads B0 first. Original
`sub_1838BA` is another consumer of the same layout. Current code proves
addresses and numeric consumers; field meanings and the DSP producer remain
**UNKNOWN**, as do a physical no-signal sample or authenticated error sentinel.

The first runtime request now retires all12 halfwords, including deferred
slot3. The earlier `[5000008A,500000FE)` boundary did not cover slot3, and the
generic MCU-authored SHERIF owner can legitimately retain historical words
there. Those words cannot become new receive results merely because their
bytes remain known. Overlapping reads, including byte lanes, larger widths
and cross-boundary accesses, stop before that owner or the boot peer. Exact
12-word extents avoid invalidating nearby unrelated data. Retirement persists
if admission is later disabled; before the first request this owner delegates.

The fresh MCU A2 getter retains its independent producer proof. The separate
nonessential A4/8A observers retain their opaque cache/discard proofs. This
change neither weakens those exceptions nor supplies a DSP result. Snapshot
metadata lists both the established consumer addresses and currently retired
addresses, with producer, field meanings and validity/error sentinels labelled
UNKNOWN. Requests remain pending and no interrupt or completion is invented.

The unchanged native consumer `08183580+B8h` has SHA256
`e0594a1662d48ac99a7b75e4f2a649dad0be8ae46d995aee65ccbaccb9d3500c`.
The numeric callback and six-byte ordinary software queue show that these
values escape into persistent firmware processing. There is no local
discard or ready/error test that would make them nonessential. The family
AGC definitions' numerical underflow/overflow ranges describe measurements,
not an applicable DSP failure sentinel. No virtual input is enabled here.

Validation:411 configured runtime-request, result-retirement and SHERIF checks
pass with no skips. The168 new cases exercise all12 words, exact and crossing
accesses, rejected invalid widths, persistent retirement after disable, strict
pre-request delegation, nearby unowned data, immutable diagnostic lists,
preserved fresh A2 proof and a historical MCU-authored `50000110=BEEF` fixture
that cannot serve as a new result. Compile and whitespace checks pass. Machine
routing and the continuing real firmware stop are verified separately.

Machine request/routing checks pass22 configured cases without skips, now
including all three slot3 words and a crossing read before a historical
MCU-alias fallback. An independent reset run with the complete current
constructor wiring reproduces the essential first-slot B0 stop without model,
register, RAM or scheduler changes. It reaches CPU96,743,559/device108,268,641,
four pending requests, a fresh1/4-to2/8 MCU mode proof,724 FM failures and
127,176 NOR programs. The only frame is the startup logo; UI key callbacks0.
Its external `cold-unlocked-runtime-debug-20261103/source-full-b0-checkpoint/diagnostic.json`
SHA256 is `09c4b505217526a82c0909a02f28a979a633246b4dfd0d0873f175b7e18f03df`.
The reset run predates the additional slot3 retirement code, whose effect
remains covered by isolated configured regression checks; it never reaches
slot3 or supplies a receive result.

## One further native MCU request batch

**CONFIRMED controlled runtime, 2026-11-03:** after the separately approved
initial receive-underflow test pass and a verified new frame-marker input,
the CPU returns to the unchanged command3 producer. At admission96,744,963 /
device108,270,045, `080EE04E` attempts H16 value3 to`5000008A` again. The
first four requests are still pending. The existing four-request cap stops
this fifth MCU store; no command3 completion is inferred from reaching it.

The immutable external checkpoint is
`cold-unlocked-runtime-debug-20261103/fresh-frame-reuse-next-request-checkpoint`.
Its diagnostic SHA256 is
`2640426add914766b215fe0bf32fdb9549276ba293567c0d8b9090f7c4272b0f`;
low-RAM SHA256 is
`2de0957d072701c662cbe416cf143dd514f7d5c68c8a0621b891ace370422319`;
SRAM SHA256 is
`b8dc486ffd070f6c44cf0bb9f3c30ba55e2fd6ad3118878837cb4cd259cedcc4`.

**CONFIRMED raw/runtime:** this is a new logical queue epoch, reusing the
physical four-entry ring. The producer is8 and consumer5; the dequeued12-byte
record at`BB628` matches SP+18..23. It is not the original first record.
The frame remains`40005BAC`, saved caller remains`40003575`, and the selected
row is still`0826E924`. R0=3, R1=R2=`50000080`, R4=R5=R6=0,
R7=`BB544`, R12=`080EDE11`, LR=`080EE047` and PC=`080EE04E` establish
physical slot0 for logical request5. BSI has25 accepted control stores;
both TDMA BSI enable banks remain known0. BPI has30 accepted data stores.
The captured prior checkpoints establish BPI counts10 at request1 and25
after request4: five earlier stores plus five stores per captured request.

The bounded capture now has an optional constructor selection
`allow_second_batch=False`. With it explicitly true, the existing first-four
admission guards still run normally before a fifth request can be considered.
A held component can instead call`configure_second_batch(enabled=True)` only
after its actual first four admissions. Reconfiguration creates no record,
does not reconstruct historical hashes, and does not reset a queue counter,
pending request, code proof or mode baseline. Intrinsic/default scope remains
four requests. No Machine/profile selection is changed by this component.

The second batch admits only the same unchanged native producer/caller/row and
same bounded frame. Its logical consumer must progress5,6,7,8 with producer8,
while registers, row pointers, published native indices and ring-record address
progress through physical slots0,1,2,3. The record in the current frame must
match the newly dequeued ring entry. The earlier saved record/frame digests
remain historical evidence; the now-overwritten ring cannot re-create them.
BSI control-store counts must be25,30,35,40, and BPI data-store counts must
be30,35,40,45. All five current BSI and BPI control/data pairs must still be
known and the relevant TDMA enable banks must remain0.

New records distinguish logical sequence/serial, one-based batch and physical
slot/ring index. They capture the actual current record/frame digests and
parameter words. Every accepted request remains pending: request5 does not
complete request1 merely because their command addresses are equal. This is
MCU-authored programming only, with no DSP output, acknowledgement, readiness,
IRQ or algorithm execution. A ninth request, a third batch, replayed logical
consumer, changed producer/slot/frame, stale parameter counters or another
native contract stays diagnostic.

Fresh mode readback retains the original first-request `(calls,writes)`
baseline and callback binding. Logical request5's physical slot0 never refreshes
that baseline. Old boot/staging/result aliases, including all deferred slot3
halfwords, retain their existing retirement even if capture or the second-batch
selection is later disabled. Separately approved input adapters retain their
own finite scopes and do not gain a new response credit from this capture.

`snapshot()` retains the complete finite history. The new`trace_snapshot()`
copies only constant-size common metadata and the latest captured request,
including its five BSI/five BPI words. It reports total pending/record counts
without copying all historical records for every command event. Diagnostic
copies cannot mutate the underlying captured parameter dictionaries.

The new regression includes an external-checkpoint case. It restores the
first four saved component records directly from diagnostic metadata, preserving
their hashes while the actual captured ring holds the next four native records.
It executes four unchanged native command stores with zero DSP reads and
unchanged ROM. Later dequeue/parameter states are explicitly labelled MCU
fixtures; the BSI/BPI parameter helpers have separate native regressions. This
proves store admission and preserved history, not a whole-phone eight-request
milestone or successful DSP processing. Configure the external checkpoint via
`OT208_RUNTIME_SECOND_BATCH_CHECKPOINT`, alongside`OT208_UNLOCKED_FIRMWARE`.

Validation:36 new second-batch checks pass with the external fifth-request
checkpoint, including all four unchanged new command stores and no DSP reads.
The existing request, retirement, Machine-routing, fresh-mode and underflow
suites report384 passes and one missing-checkpoint skip; that exact skipped
nine-read native case subsequently passes with`OT208_RECEIVE_CHECKPOINT` set.
Thus421 distinct configured checks pass after completing that omitted case.
Compilation and whitespace checks pass. No whole-phone second-batch admission,
DSP completion or new GUI/key milestone is claimed by these component checks.

## Bounded capture for the identified native job

**CONFIRMED controlled runtime:** all eight command stores from the first two
batches have executed. The continuing run subsequently stops at deferred
slot 3's essential read `0818365E`, CPU 96,903,505/device 108,428,587. The external
`cold-unlocked-runtime-debug-20261103/deferred-receive-first-read-checkpoint/diagnostic.json`
has SHA256
`5eee0873444c9a8a00e77f931e8818f178acf15c69c67e027d103760d2f95ad9`.
At this point the native MCU queue already has producer 12/consumer 8. Its next
four 12-byte records are real native outputs, although command stores 9–12 have
not yet executed. The third batch is not a new DSP reply or a completed
earlier request.

**CONFIRMED raw and captured RAM:** the active native job is ordinary object
`444CC`. Its producer/parser/completion callbacks are respectively
`080E3845`, `081A63A5`, `080F8289`; its wrap length is 548 and finite target 2740.
Captured issued count is 12, consumed count 3, native issue limit 548, issue
index 12 and consume index 3. The active-job array has only its fifth slot
`45860=444CC` populated. The pending-job FIFO at `45850` has producer 12,
consumer 3, and each unread pointer identifies this same job. The independent
six-byte result FIFO has producer 3/consumer 3.

Native filler `081834E8` obtains each record through `0819A760`, appends it to
the four-entry ring at `BB628`, and advances `BB620`. The callback selects an
active job, checks its issued count against the native issue limit, increments
issued, calls the job's producer, advances/wraps its issue index, appends the
job pointer to the 16-entry pending FIFO, and advances that FIFO's producer.
The command caller later advances `BB624`, matches the dequeued record to its
own frame, programs native BSI/BPI parameters and stores command 3 normally.
The original C's `sub_18374C` supports this shape but incorrectly folds the
producer operand into a constant; unchanged raw instructions control the
counter and ring interpretation.

Native result consumer `0819A7F4` advances the pending/result FIFO consumers,
dispatches the saved job parser, wraps the result index and increments job
consumed count. It calls the job's completion callback only when consumed
reaches the target. Its corresponding original C is `sub_19A9F0`. Capturing
these ordinary counters does not establish how a DSP result was produced.

The native issue limit is distinct from the total target. Setter `0819A740`
adds credit and clamps it to the target. For this job, callback `0819BA3C`
uses the job pointer at `6AE5C=444CC`, grants its wrap-sized 548 credit, and
reschedules using the retained native interval `6AE60=1583D0`. The callback and
setter code, those ordinary source globals and the fixed job are pinned by
the optional capture contract. The accepted issue limits are therefore the
conservative finite sequence 548, 1096, 1644, 2192, 2740, with plateaus allowed.
This is a specific native-source guard, not universal credit semantics or a
physical timing claim. The captured first/current epochs establish the initial
548 plateau; later increments remain static and isolated-test evidence until
the continuing run executes them.

**CONFIRMED raw terminal distinction:** when issued becomes 2740,
`0819A788/78A` clears the active scheduling slot before the last record is
appended. That scheduling retirement occurs before the remaining results
are consumed. It is not job completion. The final command batch can therefore
retain the identified job in its unread pending FIFO while its active slot
is 0. Clearing that slot earlier, another active job, changed callbacks, a
different target or a restarted/wrong wrap stays diagnostic.

The new constructor option `allow_job_batches=False` preserves the existing
four-request default and separately selected eight-request scope. A selected
constructor records intent before startup but must validate every native
admission and the identified job. A held component can instead call
`configure_job_batches(enabled=True)` after its actual first eight captures.
This creates no request, resets no counter, reconstructs no old ring hash and
changes no guest state. Machine/profile/input-policy wiring is separate.

Each selected admission still requires the existing unchanged caller, row,
global mode checks, bounded SP/frame, exact command/width/registers, physical
slot and frame-to-record match. Logical consumer must be the next captured
serial; ring index is that serial modulo 4; producer must equal the end of
the current four-entry batch. The native job issued count and pending-FIFO
producer must equal this producer. Its consumed count must equal both native
pending/result FIFO consumers, remain monotonic and not exceed already
captured commands. Result producer must lie between consumed and the prior
capture count, with depth at most 4. Pending-job depth is at most 16, and every
unread pointer must still name `444CC`. Both job wrap indices must equal their
respective counters modulo 548. Stable-point credit/job/FIFO history may not
regress; an interrupted partial update is diagnostic rather than normalized.

Fresh BSI control count is five times the logical request serial. BPI data
count is five times (serial + 1), including its five initial stores. The five
current BSI and BPI pairs and known-disabled TDMA enable banks retain their
existing checks. Partial/malformed queues, stale parameter counts, different
jobs and any request beyond the fixed 2740 target stop before capture.

All accepted outputs remain pending historical captures, including those whose
ordinary MCU result counters later advance. No admission supplies a DSP read,
result, acknowledgement, ready bit, interrupt or completion. Original mode
baseline/callback binding and all retired read aliases remain unchanged.
Full diagnostic history is finite at 2740 records; per-event `trace_snapshot()`
continues to copy only the latest record and constant-size counters/job proof.
This target is the native job's output limit, not an established Home-screen
prerequisite or a completion percentage for the emulator.

`tests/test_ot208_dsp_runtime_request_job_batches.py` exercises constructor and
held selection, unchanged historical records, malformed/partial queues,
foreign jobs, credit sources/limits, stale BSI/BPI, monotonicity, wrap checks,
terminal scheduling retirement, strict aliases and the finite target. The
external fixture executes the unchanged native queue filler twice and twelve
unchanged command stores across further batches, with zero device reads and
unchanged ROM. It explicitly declares prior MCU result-consumption and
parameter-programming prefixes; it supplies no device samples or input adapter.
Configure this external capture through `OT208_RUNTIME_JOB_CHECKPOINT`.

Validation: 45 new identified-job checks pass with the external deferred-read
checkpoint configured, including all 2740 guarded synthetic admissions and
the unchanged native filler/command-store experiment. The 421 existing
runtime-request, second-batch, retirement, Machine, fresh-mode and underflow
checks also pass with their external checkpoints configured, for 466 distinct
configured checks and no skips. Compilation and whitespace checks pass.
No whole-phone third-batch admission or further GUI/key milestone is claimed
by these component checks.

### Earlier controlled acceptance of the eight-request scope

The earlier controlled whole-phone continuation accepts all four new MCU
stores. Its first four captured request records remain unchanged, all eight
requests remain pending, and the original mode baseline is preserved. Machine
construction selects that finite eight-output capability with the explicit unlocked
verified-request profile; Board trace events use the bounded snapshot. The
separate Machine-routing suite passes22 configured checks with no skips.

The new first real stop is the deferred slot3 read at `0818365E`, H16
`50000110`, CPU96,903,505/device108,428,587. TDMA validation678/frame677 has
observed three timing request/withdrawal pairs. The existing receive test pass
has delivered only its approved nine words and does not handle this address.
Native FM address failures reach756, NOR programs127,176; frames1/startup
logo, native UI key callbacks0. The external
`deferred-receive-first-read-checkpoint/diagnostic.json` SHA256 is
`5eee0873444c9a8a00e77f931e8818f178acf15c69c67e027d103760d2f95ad9`.
The earlier extra retirement for slot3 therefore blocks an actual essential
consumer rather than exposing historical data as a fresh result.

### Identified-job wiring scope

The selected unlocked verified-request configuration now enables the identified
job capability at construction. Intrinsic capture defaults retain4, and the
separate second-batch option retains8. The live held model enables the new
capability after its actual eight records, preserving their exact dictionaries
and the original mode baseline. This metadata change supplies no result or
completion. No ninth whole-phone command has yet been admitted at this point;
the firmware reaches the next receive-input limit first. Source-native
queue-filler experiments cover requests9..20, and finite synthetic checks cover
the complete2740 bound. The Machine routing checks pass22 cases after wiring;
an incomplete native predecessor remains diagnostic before any request.

### Constant-size historical request query

`request_snapshot_for(logical_serial)` accepts a positive one-based integer;
booleans, non-integers, zero and negative values raise `ValueError`. It returns
the ordinary constant-size capture metadata, `record_count`,
`requested_logical_serial`, `first_four_request_digest`, and `request`. The last
field is a detached copy of that one historical MCU record, or `None` if the
serial has not been captured. A missing record does not imply a reply, failed
request, completion or permission to supply input. The query returns no full
`requests` list and reads no guest memory, provider callback, device or clock.
It preserves the existing full `snapshot()` and bounded `trace_snapshot()` APIs.

The digest is SHA256 over the actual first four stored records serialized as
canonical JSON (`sort_keys=True`, separators `(',', ':')`). New objects cache
it after admitting the fourth request. A held older object without this cache
computes it once from its actual historical records; it never reconstructs a
record from the reused ring, adds job fields to an older schema, resets history
or substitutes a current record. Before four records exist the digest is
`None`. This is historical provenance, separate from any input policy's own
live job, queue, caller and timing guards.

Each query copies at most one record's BSI/BPI dictionaries and, when present,
its native-job dictionary. Common job metadata is independently detached.
Tests query first, middle, last and future serials with 2740 stored outputs and
count exactly one record copy per existing serial, zero for missing serials,
and no further JSON serialization after the cached fourth-record digest. They
also cover invalid serials, unchanged memory/providers, detached mutation and
held pre-helper eight-record history. Querying this metadata never enables an
input policy or produces a DSP value.

Validation: all 58 identified-job/query checks and 421 existing request,
second-batch, retirement, Machine, fresh-mode and underflow checks pass with
the external checkpoints configured: 479 distinct checks, no skips.
Compilation and whitespace checks pass. These query checks establish bounded
historical access, not acceptance of a further input policy or GUI/key milestone.
