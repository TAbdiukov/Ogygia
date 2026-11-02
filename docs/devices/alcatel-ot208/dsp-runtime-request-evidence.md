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
