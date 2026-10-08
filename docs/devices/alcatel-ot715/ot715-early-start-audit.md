# OT-715 asynchronous producer/consumer and early-start audit

Expanded investigation, October 5, 2026, of the original KK188451 image,
SHA256 `00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`,
device implementations, retained state and native captures. The external C
reference supplied cross-references; raw ARM/Thumb instructions establish the
paths below. Firmware and captures remain external or ignored. High executed
PCs map to raw `PC-03A00000`; copied low code maps to raw `507188+PC`, except
the separately relocated flash helper identified below. Abbreviated high PCs
retain their `03` prefix: `C1B5AA` means `03C1B5AA`. NOR direct-driver
routines use canonical `035FD...` names, whose executed aliases are `03FFD...`.
Addresses, command/register values and masks are hexadecimal; phase counts,
delays and bit indices are decimal unless a prefix/formula says otherwise.

The previous audit established several explicit command starts, but its
statement that all remaining devices already completed correctly was too
broad. This investigation also follows initialization buffers, enable/reset
transitions, global masks, native queues, deferred callbacks, cached results,
interrupt causes and device-local state. Software request, peripheral
publication, hardware completion, IRQ delivery and result consumption are
separate events. Earlier RAM initialization or queue publication does not
necessarily constitute a physical device command.

Two adopted corrections preserve original producer points: a second source 0
acknowledgment could discard a newly expired native software timer without
dispatching it, and a compatibility guard incorrectly required unrelated audio
configuration to finish before original radio activation. A separate NOR
deadline experiment removes status-read completion, but remains **off by
default**: elapsed fresh boots reached Home without starting the tune. Its
two-phase latency is uncalibrated, so that experiment is not a validated
replacement for the existing bounded NOR compatibility fallback.
SIM receive progression and audio stream startup contain
concrete concurrency leads, but missing FIFO/ack and sequencer-launch contracts
prevent selecting new physical lifecycles from startup speed alone. Each
classification below states that boundary. Abstract board phases are not
measured silicon rates; the handset's approximately 5–6-second startup is an
external sanity check only.

The historical [V3 virtual battery policy](ot715-virtual-battery.md#v3-proved-missing-calibration-notification-boundary)
addresses a separate proved native missing-calibration notification. It preserves
the original analog failure and queued5517 packet, and substitutes one authorized
5505 report at the typed battery consumer. This is explicit virtual input/reporting
policy, not an additional early start. The later guarded display130C byte also
preserves its original producer/load/timer lifecycle. Final-source906 targeted
checks and fresh native Home/LCD, physical/held-key, game, persistence and archive
continuation pass; current Debug/Release builds, runtime self-tests and eight
bounded OT/LG package checks also pass. The V1/V2
timing/full-suite/package measurements below remain historical. The later
[V4 coherent factory calibration](ot715-virtual-battery.md) supersedes the V3
report substitution: native checksum, ADC filtering, gauge and notifications
now execute with valid virtual data. V3 validation and reported flags below
are historical, not the current board policy.

## Timers and independent counter domains

### Timer0: original early enable, corrected time domain

**Already starts at the correct original firmware point.** Change `e66ba16`
selected independent board time; it did not move the start. Copied initializer
`8930` writes control `83` to `06009000` at `8936`, enabling the counter well
before the SIM continuation. No higher clock prerequisite for this block is
decoded. Low control bits `03`, physical source/prescaler and the model's
reset reload `FFFF` remain provisional.

The later `8AEA` produces a comparator operation: `8AF6` reads counter
`0900C`, `8AF8/FA` computes `3*delay`, `8AFC` subtracts it, `8AFE` writes
comparator B at `09014`, and `8B00..16` enables fields `4000/3000`.
Initializer `8930` also installs/unmasks IRQ 21. Handler `C25B48` reads status
at `25B4C`; bit 2 reaches `25C0A..14`, acknowledges through the original
control write, then `25C1A -> C21EF2` sends the retained native SIM packet.
The emulator counts from `8936`, arms the comparator on its original writes,
and latches completion independently of IRQ masks, counted gates and CPSR.
No consumer HLE starts it.

The causal capture has native enable at phase 153, first comparator at 3394
and IRQ 3439, a 45-phase delay. Further comparator/IRQ pairs are 3441/3486,
3489/3534 and 3562/3607. The counter ran3241 phases before first arming.
Because each target is sampled-current minus a relative delay, moving reset
or start earlier would not shorten that delay. The supported architectural
rule is independent peripheral progress after its demonstrated trigger;
Timer0 does not justify prearming comparisons or equating all timer clocks.

### Timer1 and Timer2

**Timer1 already starts at its original bounded measurement.** Initialization
`8938..48` writes stopped control 8, reload FFFF, compare A1/B0 at
`09100/08/10/14`. `C1C174`, specifically `1C19E..1C1B8`, computes
`(old & FF30)|80` and enables it. The caller masks source 5, performs native
free-counter delay1, enters copied `60C8`, and reads `0910C` at `60D2/60E2`
around 500 actual loop iterations. `1C1D4` stops counting before checking the
result. Mode 1 caches baseline `030808E4`; mode 0 compares six times a new
count with baseline±8. Starting before this bounded interval changes the
measurement. Other helpers `5020..536E` and `C05CC2/5CFE/631E/636A` use the
same explicit block; source 22 FIQ routing is separate. Current CPU-work time
is a compatibility calibration choice, not physical frequency evidence.

**Timer2 already enables counting early; its physical time domain is
unresolved.** `894A..56` writes control 83, reload FFFF and compare A/B0 at
`09200/08/10/14`. Later `8B78` retains a packet; `8B90..9A` programs
`B=current-floor(13*delay/32)`, enabling control at `8BB2`. `8BDA` programs
A/B; the A path stores `09210` at `8C20` after sampling current and subtracting
six additional counts. `C25C54` consumes status and executes native
acknowledgment/callbacks. Counting and later comparator arming are already
separate, but Timer2 still uses CPU-work time. Existing boot endpoints have
both comparator enables clear and targets 0; that does not prove an absent
transient boot arm. Control83 alone cannot identify its oscillator or justify
a Timer0-style domain change.

### Free counter, absolute alarm and refresh-like control

**Free counter already progresses before its native consumers; reset/source
details are unresolved.** `C37994/79B0`, `C37A5A` and `CF1048` repeatedly
read stable low/mid/high limbs at `0600D000/4/8`. Early native delays need
progress before the later D01C setter. The model advances it from reset on
board time with ratio `6144/325` per phase and retains fractional remainder.
Reads observe rather than start it; no recovered enable write precedes those
early consumers. Physical oscillator and reset epoch are missing evidence.

**Absolute alarm is unresolved.** `C376EC` samples converted current time,
adds delay, writes 1 to D018 at `37702`, target limbs D00C/10/14 at
`37706/0C/12`, then 0 to D018 at `37716` and RAM `0300077E=1` at `3771A`.
If this is a hardware alarm, final commit is the first complete producer.
Later `C37842` checks RAM state, reconstructs target through `3782E`, reads
current and compares remaining time; `37724/377F4` drive notification and
state 2→3. Date/alarm UI cross-references exist, but boot use, IRQ source,
match/wrap, enable and acknowledgment are not recovered. The model retains
these words without fabricating an alarm result.

**D01C identity is unresolved.** `C38FBC` writes A814 at `38FC6` around
allocation/flash maintenance; `C16428` refreshes it while walking records;
`C28188` writes `A800|(argument&07FF)`. These resemble watchdog/refresh
service, but establish neither identity nor an initial free-counter start.
No later hardware status/completion consumer is identified.

## DSP, frame machinery and audio

### Running phase counter and requested snapshot

**Already starts at the correct original point.** Revision path
`C2590E..20` calls `C41550` before `C258BC` powers DSP. Copied `5446`
writes 1 to `06006048`, `544A` polls `06006028.bit15`, `5452` releases0,
and `5454..5E` extracts/stores phase and low 12 counter. This requests a latch
over an already running domain. The model arms a one-phase snapshot on the
write and retains its sample; reads never create or advance it. Historical
request 585/completion 586 precedes power592/completion 594. Source, reset
phase and latch latency remain provisional; ready before request contradicts
the native validity protocol.

### Frame IRQ, countdowns and native command publication

**Already starts at the original configured/commit points; newly demonstrated
acknowledgment loss corrected.** Copied `6414` installs handlers/masks,
`646E` writes 60 to `06006010`, and `6476` writes 1 to `06004008`. Frame IRQs
start after both native writes; phase time already runs. `BA6E` low/high
writes `0600601C/20` commit software timer; `877A/7C` commits action timer
`06006014/18`. `400C/4010` causes drive original task/queue/callback work.
Countdown N+1 matches native predecrement. Masked causes do not justify early
callbacks or prearmed timers.

Command producer `5A1C` copies a request into ARM queue, `5AC8` clears
`4008.bit0`, and `5AD2` sets `0308090C.bit2` before returning. Service IRQ 0
handler `6364 -> 5E50` later runs the CPU worker. `C39136` copies words to
sparse window `3804+4*n`; `6022` stages header 3800; `63C2` writes
`4000=(0100|command_count)`, publishing to DSP. The model already schedules
service from the earlier transition, then starts DSP transport at publication.
ARM ring publication is not proof of DMA/DSP processing before the worker.
Ownership, unread service cause and native handler consumption remain
separate; service latency/coalescing are provisional.

Raw handler `63F8` reads 400C and `6408` dispatches the captured cause through
`61FA` once. `61FA` tests bit 3 at `6390..98`, then `63A4 -> BA4A` advances
native software timers, including flag 0309330C and queued events. The final
`640C..10` reads newly visible causes without dispatching them. In the causal
capture, producer BAAA at 5720 commits remaining 3; expiry 5752 arrives while an
action-cause worker executes; final 640C at 5753 consumes value 8 without calling
BA4A. Of 23 software expiries, 22 are dispatched at 63F8 and one is discarded
at 640C. Native timer rearming stops after 5720. All 168 action expiries were
handled and 14,339 frame causes were initial-read causes; no final-drain frame
loss or prestart opportunity is demonstrated. The lost timer descriptor's
identity still needs a RAM-head/callback capture at BAAA; MMIO alone does not
prove that this particular descriptor is the animation timer.

The corrected model binds the exact supported Thumb/SVC handler and literal
bytes. Initial 63F8 opens a cause snapshot; final 640C terminates that snapshot
with idle `8000` and retains later hardware causes/IRQ for the next native entry.
It changes neither countdown production nor original dispatch. Snapshot-open
state is serialized, and incompatible prior acknowledgment-policy archives
are rejected rather than silently reinterpreted. This is a strong inference
from native control flow plus the captured lost expiry; exact silicon FIFO/
read-ack circuitry remains unknown. Unrecognized handler forms retain strict
guards. Validation and startup effect belong to the measured comparison below.

Board pacing can clip progression at a retained frame edge; constructed
masked-frame states deserve separate fidelity review. However, all 214
zero-board-time slices in the native causal capture have `frame_pending=false`.
A retained-frame barrier is not demonstrated as this boot's stall and is not
corrected on that hypothesis.

### Power, auxiliary domain, self-test and activation

**Power/auxiliary work already starts at original writes.** `C258C8` writes 80
to `06000800`; `258CA` immediately polls `06000804.bit0`. Disable writes 40
and waits for clear. The model arms independent delayed transitions on these
stores. `C0B400/0B42C` write 10/20, execute `CF107E(64,0)` free-counter delay,
cache 0/1 at `03080157`, and return. Shutdown `C0B27E` writes 10, `C0B28A`
polls bit 1 clear, then sends terminal command 1. Historical wake 7440→7442
overlaps native delay before DSP publication7442. Command10 is not ARM halt:
its helper returns. Physical domain identity and two-phase electrical latency
remain unknown. Early 14 and serial100/200 strobes have retained values but
no guessed additive effects.

**DSP self-test already starts at publication.** `C1C21A` queues
`0437,1,3024,1`; `1C232` arms native five-unit callback and `1C236` waits
`03084DEC`. `1C24E` later queues `0336,1,3023`; `1C266` waits native
callback/RX, then `1C294..2A8` consumes E0. START publication arms transport+2;
completion arms diagnostic+2. RESULT observes the prior diagnostic and incurs
its own transport, with strict packet/context/order guards. Historical
START 3096→3098, diagnostic 3100, RESULT 3144→3146 leaves 44 phases for unrelated
ARM execution. RESULT HLE does not start the test. Duration and virtual result
fields remain compatibility policy.

**Setup/radio activation publishes at native transport; physical readiness
is unresolved.** Resources 045D,027C,035E,0243 and activation013A/factory
suffix/0115 use those native queues. Wake14122 queues013A before
`16C72 -> C0B422` auxiliary enable. References `03094FA4/0307EB6C` retain
radio/audio ownership. Inspected immediate continuations do not consume a
response; HLE retires bounded transport while original flags, frame callbacks
and state-machine work continue. Missing DSP firmware prevents claiming a
recovered radio-ready latency or silicon success. `OfflineDspSleep` omits
only two null-resource enqueues; it starts no engine and supplies no hardware
completion.

### Radio activation before audio configuration

**Already starts at native publication; newly demonstrated false cross-domain
prerequisite corrected.** The first candidate with device-time NOR completion
and corrected source 0 acknowledgment stopped at original header store `6022`,
phase 10690/quantum 3769, before first nonblank frame or startup audio. Its
exact thirteen-word activation packet was produced natively, with no active
preceding TX or unread RX. Resource setup `(4,03FE,A000)` and selector 6 had
completed, but `audio_setup` and `sound_parameter` were both absent. Captured
native state was audio `0307EB97..98=04 1A`, configuration `0307EBF8..FB=0`,
clock owners `03094FA4..5=00 01`, reference count `0307EB6C=1`, auxiliary
state `03080157=1`, activation state `03093965=2`, DSP mode `03093996=1`,
awake `03094F9A=1` and startup stream state `03098714..15=0`.

Raw copied `CCBA` tests native mode `03093996`. Mode 1 enters `CD22`, tests
radio flag `03094F9E` and calls wake producer `14122` at `CD28`. Then
`CD2E..34` tests `0309861E` and calls `1379C`; both flags are cleared after
their producer returns. This branch contains no `035E`/`0243` audio-result
dependency, configuration read or wait for the independent audio task.
The original sender later publishes `013A`, the eleven-word original factory
default packet, and `0115`. The previous mailbox guard had required completed
audio configuration `8300,0000` plus signed parameter `E100`, imposing a
serial dependency inferred from a historical execution order. Independent
hardware timing exposed the original radio-first ordering.

The additional guarded form requires completed resource setup/selector and
**both** audio-history fields absent, with the exact captured audio state and
zero configuration, radio-only clock ownership/reference count, native awake
flag/mode, no prior activation or startup stream/CONTROL/data history, and an
unstarted endpoint. Original audio code and the complete `CCBA..CD3C` radio
branch are verified. Existing exact packet, sparse source addresses, native
factory generation, activation/clock context and one-use authorization remain
required. Partial audio histories and other unproved states still stop; a
generic component command guard cannot grant this form. The historical
completed `8300/E100` ordering remains supported.

This correction changes acceptance of a demonstrated native ordering; it
does not create a new hardware start, audio setup, RX result, callback or
radio-ready status. The same publication strobe and two-phase transport
deadline remain. Once copied and reserved, the operation can complete while
the ARM advances independent audio state. Physical DSP processing/readiness
still lacks a recovered contract.

The focused radio-first and existing activation selection passed **38 tests
in 10.18 seconds, zero skips**, using the external firmware. Cases execute
the unchanged original radio branch for zero and `8300` audio configuration,
observe its two producer entries, reject changed code, incomplete prerequisites,
partial/mutated audio and clock state, and duplicate authorization, and restore
a halfway-deadline transaction after independent audio RAM progression. These
are native-boundary/device/archive checks; whole-phone startup timing and
regressions are reported separately after validation.

### Streamed melody: unsupported earlier playback boundary

**Plausible but unsupported earlier start.** `CD8D0C` queues memory write
`0437,1,1CBA,0`; `8D36` queues04F5 timebase/ID; `8D4E..5E` schedules
action6 at current frame+3 and returns. `8D64` later sets state 3, `8D76`
queues `0225,3`, and `8D8C..A2` schedules independent action7. Action7
`CD8B10..3A` moves 14 bytes repeatedly from the live ARM ring into 093C
commands. B5 `CD8BA2` pauses/resumes/cancels/feeds; B7 `CD8C28` validates
request ID and drives native state 8/action6 cleanup. The architecture is
demonstrably streamed and asynchronous.

The emulator accepts START at transport completion but waits all eight DATA
packets and strict EOF before rendering or starting the entire5290-phase
musical clock. The first packet already contains instrument, volume, first
note and wait 24; a later note parameter straddles packets. Historical first
DATA 7594→last7834 spans 240 phases (138.46ms at 5200/3); START 7444→last7834
spans 390 phases (225ms); completion 13124 is `7834+5290`. New causal DATA
completions5858,5890,5930,5962,5994,6033,6066,6098 also span240. This is a
conservative compatibility serialization, not established physical playback
start, and alone cannot explain a multi-second gap.

Alcatel's [sequencer patent US6525256B2](https://patents.google.com/patent/US6525256B2/en)
supports reading instructions while invoking instruments. It does not identify
OT-715's0225/093C launch threshold, prebuffer, underflow or restart offset.
Missing evidence is the DSP launch/underflow contract or a handset command/
audio trace. Selecting START, first DATA or an arbitrary prebuffer epoch would
guess it. Native B5/B7/STOP/RELEASE and strict EOF authorization remain intact;
states retain accepted bytes/playback deadline and rebuild remaining host audio.

**Experimental sound initialization queue remains unresolved.** Deadline-only
elapsed trials reached Home with no audio setup or stream. The native startup
request was allowed, and a sparse probe observed file readiness at `030803AC=1`
before later file-open tests; a missing file-ready flag is not the explanation.
No sound consumer `C041E6`, timer handler `C0531C` or completion `C043B2` fired
in that probe. The actual software kick is `C25356 -> C254EC -> C02D26`: it
clears `0307EB9B`, queues timer `1922` against slot `0307EB9C` with magnitude3/
unit1, and returns. Its later handler requests a selector with callback
`C02E79`; that callback publishes `1916`, which can restore event-set `1005`
when the native saved selector is6. The earlier startup selector callback
`C2569D` is a distinct operation and cannot stand in for this prerequisite.
The probe did not observe the kick/queue, so absence, timer validity and
event restriction cannot yet be distinguished. Required next evidence is
native `C254EC/C02D26/C02D3E/C05338/C043CA` plus slot/callback and queue-node
state. Resolve the component through handle `u8(0307EC1C)`, entity table
`030E2240`, then entity+8; `0307EBA0` is a cached state byte, not a pointer.
Neither a synthetic completion nor an earlier hardware start is justified.

### Direct audio/PWM

**Definitely synchronous configuration; no earlier completion justified on
the inspected boot path.** `C027D6` initializes `0600B004` low nibble8,
PWM880C/8808 and 68C0/C4/C8/CC/D0; boot disables signal paths. `C0291C/293E`
set/clear B000.bit 15; `C02784/0296A` clear/set 68C0.bit 8. The model retains
writes and records enables without invented waveform/IRQ or busy result.
Inspected helpers perform configuration read-modify-write without a later
readiness/result consumer. Oscillator/PWM frequency and analog settling are
missing; these unrelated enables cannot start the startup score.

## Board serial, ADC and SIM

### Synchronous board FIFO09800

**Already starts at the correct original point.** `C1B87C` initializes with
`EFA60(4)`, control 0200 at `C1B89C`, `EFA7C(4)` and descriptor clear.
Chip-selection callbacks `CF077C/CF0792` use06008040 after reading06008044.
`C1AEEA` initializes C0/82/C4/C6/CC/DE/CE command bytes at `0307DF98..A5`
and creates the client, but transmits no packet.

Actual start is `C1BAC0` halfword1 to 06009800, after control 0, drained RX
and halfword-byte stores to 06009808. `C1BAE0..EE` polls06009804 bit 0800 or
received count equal to queued count. `C1BB24` clocks dummy bytes, discards
command-phase samples and copies byte-wide06009814 RX; native code writes 0
before drain and 0200 when idle. The model starts on control 1, autonomously
completes at deadline and applies the endpoint command. No read/HLE creates
progress. The caller waits synchronously for transfer, while attached work
can continue afterward. One-phase whole-packet transfer, shift acceptance,
size-dependent duration, prescaler, FIFO depth and source 4 IRQ/ack remain
unresolved. RAM initialization or stopped TX staging is not an earlier producer.

### ADC command, queued request and cached consumer

**Already starts at the correct original point, including asynchronous queue
and cached callback/results.** `C1B5AA` preserves CE upper E0, adds channel
and start mask `0x10` (bit 4), stores `0307DFA4` at `1B5C0`, transmits through
`C1AF40 -> C1BAC0`, then clears only the cached start bit at `1B5DA..E0`.
The model applies CE/starts conversion when serial completes. RAM alone is
invisible to hardware; later EA/A8 reads do not start conversion.

`C1B64A` queues twenty callback/channel records at 030807C4, with indices
03080864/68, full 0308086C and busy 0308086D. When idle it starts `C1B5AA`,
marks busy only after success and returns. A second queued request cannot
start a second single-engine conversion. Synchronous `C1B6F6` polls EA via
`C1B556`, tests bit 0 at `1B70E/710` with a 2047-attempt limit, then reads two
big-endian A8 bytes through `C1B5E6 -> C1AFC0`.

Async source 3 handler low 612C reads 06004018 bits 0/1 excludingbit15;
`C1B850` reads EA and publishes deferred worker `C1B758`. It requires busy,
clears it, reads A8, invokes callback via `C3A710`, then starts the next request.
Callback `C08BCE` sends event 1985. Completion, CC mask, PIC/gates, SoC
status-read acknowledgment and A8 consumption are separate. Pending completion
survives masking; later unmask may assert.

Implicit modes were checked: `CF0634` seeds CE cache A0, `C1B05C` merges
configuration and `C1B4BC` changes upper control bits preserving low six.
Observed CE20 has start clear. C604/C684, word 82 and CC do not establish
continuous conversion. Missing CE upper-bit/C6/82 scan/power semantics,
sample clock/prescaler, settling, DMA and exact IRQ ack prevent a new implicit
start. Two-phase conversion is provisional. Historical channel6 conversions
already finish 4/6 phases before A8. Initial 825044/CCFF/C00D and later
CC00/CE20/C684 precede them without a new demonstrated start command.

### SIM reset, native continuation and byte transport

**Reset/TX already starts at the original producer; byte progression and
coincident causes remain unresolved.** Guarded `CF081C` brackets setup with
06000800=0200/0100 and `CF107E(64,0)` delays. It reads old C300/C31C/
C30C/C310, writes C310=`0100`, sets 06000008.bit 15, writes masked C30C=`A000`,
performs masked C300 transitions ending A150, sets 0600081C low field 8, writes
C31C=`0300` and caches readbacks 03000664/66/68/6A. `C22CB2` installs callbacks
03084D58..67 and drainsC314 under those strobes/delays. Low C300 bits remain0:
configuration does not release reset or authorize ATR.

`C21FF6` initializes parser `C219CA`, descriptors/callbacks, then
`C24C6E -> CF09A8 -> CF0D74 -> CF091C`. It clears low control bits at
`CF092E/34/3E`, waits 300, setsbit7 at `CF0954`, waits 300, releases low bits 3
at `CF0968`, clears global06000008 low bits and writes C31C at CF098C.
The model arms delayed ATR at CF0968 after required configuration. Native
parser sets first-byte flag 03084694/count 030848A4/data 0308469C. Historical
configuration 937/drain 947→release 5650 has4703 phases of unrelated CPU work
while reset stays asserted; pre-reset ATR would be too early.

TX `C24BEA` marks descriptor busy/length; `C24BAC` limits chunks to 16;
`CF0B98/9A` stages C308 bytes; `CF0BB0` setscontrolbit8 then `CF0BBC` bit 10.
The model starts on bit 10 edge. IRQ 8 `C22D48 -> C24E4C` advances native
counts/calls `C24C3C/C3A714`. ATR/replies arm RX deadlines; C318 consumes
data, C320 reports count. `CF0F40/64` clear/restore C31C bits 0/1 without
canceling transport. `C21EF2` sends the saved message through `C3A70C`;
earlier Timer0 scheduling is not UART production. No later HLE starts an
APDU or patches native cached readiness.

The old correctness claim does not cover RX gating: C314 prioritizes TX 2
overRX1; `advance` withholds RX while TX 2 is pending or an earlier byte unread,
exposes at most one RX byte per advance, and finishes each whole TX batch in
one phase irrespective of length. Raw ISR `C22D5C/5E` instead tests RXbit0
first, then `C22D66/68` TXbit1, returning after one cause. `CF0BC0` combines
C320 high-nibble count with bit 1; `C24D8A` distinguishes single-byte ATR from
procedure/data FIFO draining. This establishes a concurrency lead and
provisional consumer-dependent cadence. Missing receiver-enable/turnaround,
baud/prescaler, FIFO depth/overflow, C320.bit 1 and combined-cause/read-ack
retention semantics prevent safely removing gating: combined3 followed by
clearing TX on read could lose TX when the RX-first handler returns. No
pre-reset response, guessed UART cadence or universal success is introduced.

### A000/A800 asynchronous UART

**Starts at original DATA/enable transitions; no additional boot prestart
justified.** The serial investigation on2026-10-06 resolves the preceding
idle-only boundary. Original registration03F0DB16 supplies TX/RX IRQ25/24 for
UART0 and27/26 forUART1. Both banks now have timed shifters/FIFOs, RX timeout,
modem change latches and original interrupt masking/acknowledgment.

Low766C selects the banks;7700 waits FLAGS+18.bit3 before disable770E.
The native configuration stages divisor and commits it on LCRH, then enables
CR79. DATA write792A starts TX shifting immediately; decoded host arrival
progresses while ARM executes unrelated work, then RX/timeout IRQ schedules
the original7B34 ISR. Later reads consume data rather than initiate a transfer.
The nominal19200/divisor29 anchor remains provisional; CPU work never sets
baud. No external byte is created by boot initialization alone.

Tools109 performs native UART1 open03C1F208, ILPR6 and SIREN at03C1F264.
Original IrDA/IrCOMM remains separate from wired AT. The explicit virtual cable
begins at original PMIC E0 input→logicalADC9/hardwareADC7, not a later AT HLE:
completed1988→factory classifier→native accessory notification→UART0 open.
Completed ADC provenance survives another conversion starting before reply
consumption. This preserves the original asynchronous producer/consumer
overlap without prestarting either operation.

The native AT callback registration deliberately discards earlier received
bytes, so UARTEN is not interpreter readiness. Read-only observation03C64888
establishes completed callback/fixed-baud setup. No-SIM commands sent before it
were consumed/discarded by native initialization; later commands reach the
original parser. This is a legitimate sequencing constraint, not a reason to
fabricate a received command or cache a response.

Infrared activation arms settings60E1/event3E timer separately from the serial
open. The original timer service later dispatches03DB0F76→03DF1944 and closes
the port. Tests may shorten that specific armed timer while preserving other
deadlines, but production never starts it late or substitutes an expiry event.
See [UART](ot715-async-serial.md), [accessory](ot715-serial-accessory.md) and
[native AT/Infrared validation](ot715-infrared-at.md). Electrical gates, absolute
UART clock, physical IrDA and hotplug remain unresolved.

## NOR, display and input

### NOR program/erase: original start, completion latency unresolved

**Already starts at the correct original point; deadline-only completion is
an unverified, non-default experiment.** Direct-driver `035FD024` resets F0 and completes erase unlock
`AA/55/80/AA/55/30`; final STRH 30 at `035FD056` is the first complete erase
producer. Twelve intervening instructions save 06002018/1C to 0300063C/+2
and set memory timing 0108 before first DQ7/DQ5 read `035FD070`. Busy retries
return 035FD060; native success/failure 80/81 follows F0. These are memory
timings, not IRQ masks (`035FD1CC=06002000`).

Direct program `035FD0AE` uses target 03000018/source 0300001C; AA/55/A0
at 035FD116/11E/122 precedes actual data store 035FD12A. After sixteen
intervening timing-save/setup instructions,035FD14C/14E reads DQ6 pairs;
DQ5/error/recheck runs through 035FD172; busy returns 035FD130. Each later
halfword needs its own command/data sequence. The boot's separately relocated
helper has final data 041CFE (raw 5FC2E6/physical 03FFC2E6), poll pair 041E18/1A
(raw 5FC400/402) and erase poll 041DBE (raw 5FC3A6). It is not the separate
direct-driver store 035FD12A.

The model already starts `_program/_erase` at data/30. Prefixes contain
neither complete command nor program data; hardware can progress during CPU
bus-timing preparation, but original wrappers promptly poll. No NOR IRQ or
later start-and-return HLE is evidenced. The retained default machine policy
`busy_ticks=2,busy_reads=4` let a fifth status read complete/persist staged
data at `time=0,ready_at=2`, bypassing the provisional board-time deadline.
The explicit `nor_deadline_clock=true` profile experiment selects
`busy_reads=None`: reads observe DQ6/DQ7 and `flash.advance(board_ticks)`
completes work. Commands, staged data, DQ5 failures/reset, polling and
in-flight state remain. This demonstrates the inverse lifecycle problem but
does not establish a physical program/erase duration. Deadline candidates
failed native startup audio validation, so the default remains the existing
four-read fallback (`nor_deadline_clock=false`). Two phases are uncalibrated,
not recovered chip timing. Save-state identity distinguishes both policies
and preserves either the remaining read budget or the in-flight deadline.

In that experiment, the supported image's original busy loads also provide a
cooperative wait boundary. A strictly guarded observer allows the original status load to
commit its actual busy value, destination register and PC before yielding.
It verifies the complete original poll bytes, Thumb mode, operation/address,
remaining deadline, base/register predicates, and unchanged successor state.
Direct sites are 035FD14E/03FFD14E (program) and 035FD070/03FFD070 (erase).
Copied first-pass sites are 041E1A/03FFC402 and 041DBE/03FFC3A6; original
recheck sites are 041F2A/03FFC512 and 041ECA/03FFC4B2, with their canonical
aliases. The normal IRQ-pending program completion pair at raw 5FC67E/680
maps to 42096/42098, 035FC680 and 03FFC680: r2/r3 read through r5, with
r6=1 and r7=40. Original 5FC560 reads eligible pending IRQ bits at
060028A8/AC through literal 5FC5E4=060028A0, then reaches this blocking
pair through 570/57C/580/582/65C/65E. It is a normal successful route,
not merely recovery. The observer guards the whole branch/poll range and
external-memory/saved-timing literals in live and original copies, giving
nineteen strict sites. Arbitrary flash reads, mode2 or unsupported consumer
forms do not gain this wait boundary. The subsequent
native DQ6/DQ7/DQ5 branches, rechecks and retries still execute.

At this proved wait, independent board progress continues in both modes.
Deterministic pacing takes a bounded one-phase device event step; elapsed
pacing spends actual accumulated board-time debt, clipped to the nearest
deadline. Neither grants CPU/calibration work nor changes their fractional
remainders; Timer1/2 retain their existing CPU-work domain. A pending frame
cannot freeze this particular NOR deadline, but its cause remains coalesced
and firmware alone unmasks/acknowledges it. This is an exact pending-operation
exception, not a general frame-barrier change or an instantaneous success.
This is a host wait optimization: the original CPU would continue polling.
The suppressed modeled CPU-work ticks and uncalibrated NOR duration need full
native startup verification before promotion. Isolated status/register,
protection and save tests establish lifecycle preservation, not physical
latency or startup fidelity. A faster or slower boot alone proves neither.

There is no recovered CPU poll-count timeout in these loops. Direct r2/r3
hold saved memory timings; 80/81 are return codes, and 5FD190..198 decrements
completed halfwords rather than busy iterations. Main first/recheck/final
polls retry on status0 and branch on DQ6/DQ7/DQ5. Separately, erase writes
2710 to 03000020 at 5FC356 and rechecks write FFFF at 5FC48E. The native
frame worker 6186 calls 8CA4 at 618C to decrement that halfword once per
serviced frame; zero invokes resource API C5C0, rather than exiting the NOR
poll. Its resource endpoint semantics remain unresolved.

Original elapsed measurements also have cached consumers: flag03000022
enables free-counter snapshots through 5FC1D8. Completed program updates the
maximum at 03000028; erase accumulates interrupted segments and updates
03000024. Physical 03C12A64/72 initializes those caches from selected
descriptor +A/+8, scaling by 32768/1000 and 32768/1000000 respectively.
Physical 03C2558E/59C converts maxima back with 1000/1000000 and >>15.
These support erase milliseconds/program microseconds as metadata units.
The selected descriptor values and their physical provenance are still
missing; they cannot yet justify the experiment's two-phase deadline.
Raw `C12A40` loads its RAM address from literal `C12B04=03000734` and asks
`C0B862` for a twelve-byte item (request id `1F`). The successful request's
RAM contents/provenance need capture. Constants inferred from raw-file offsets
`73C/73E` do not establish what this separately initialized RAM contains.

**Erase suspend/resume and nonempty block unlocking remain unresolved.**
Original erase-suspend B0 is raw 5FC586/copied 041F9E; resume 30 is
raw 5FC332/copied 041D4A. Their remaining-duration/access/F0-reset contract is
not recovered, so unsupported forms still trap. Block-unlock raw 5FC774 writes
D0 then F0 without status polling. An empty lock-set change has no array
operation; physical latency for a nonempty change remains unknown. Neither
path is converted into universally successful completion.

### LCD transfer, panel enable and CPU RAM surfaces

**Definitely synchronous bus copies; optical power/scanout unresolved.**
`CEFD7C` selects descriptor CF13A8, sends four command 0 words then register
3/1/2/4/5/7 pairs from cached 0307DF50..5A. Register5=4; register 3 includes
0100 in current configuration. `CF0120` writes register 7 cached on/off;
CEFF68 sends 7=0 then 3=2. No selected-driver ready/status read or completion
IRQ establishes oscillator/power latency; electrical meanings are missing.

Descriptor+54 selects 02800000/02880000 via CF13A0; +44 selects CF1268. It
loads each halfword, writes high byte CF1272/low byte CF127A, repeats and returns;
CF03BC alternatively uses STRH. CF01A4 sets GRAM cursor 11/mask 10;CF040E
selects 12; CPU loops supply each word. There is no DMA start/wait. The model
commits complete words to GRAM/advances cursor without fabricated ready/ID.
Bus wait states and optical refresh are unknown. GUI/application RAM surfaces
are likewise allocated, drawn and submitted by CPU; observer/capture attachment
is neither guest producer nor later device-start HLE. Uniform allocated RAM
is not yet a completed image.

### Keypad contacts, scan and IRQ machinery

**Keypad already starts at original contact; debounce/settling unresolved.**
`C0A730` initializes state, masks source 2 (mask 4), installs C0A6E5 at 041934
and unmasks. Handler C0A6E8 reads 06004014, caches 03080028 and queues scan/
release work. `Keypad._update_contacts` latches before asserting source 2,
independent of masking; status-read consumes cause, matrix drive/read does
not. A single native status read supports read-to-clear as an inference,
not decoded electrical debounce.

Scan C0A664 drives an active-low row, calls C37A5A delay1, then C0A66C reads
senses; joystickC0A69C repeats delay1 before C0A6A4. Immediate modeled
contacts preserve original delays. No autonomous scanner/DMA/scan-complete
flag is shown. Startup power contact is asserted from reset, eventbit10
retained, then released at native held-key acceptanceDB4C92 to produce
release IRQ; a later scan does not begin that contact.

**IRQ/deferred queue starts at original assertion/publication.** Peripheral
pending latches before masks/CPSR permit delivery. C8 gate-acquire/C0 release
implement the counted inhibit protocol without creating hardware progress or
results. Low 666C publishes records thenSTRH2 to 060028B8;6670 installs
source 19 handler64E9;64EE acknowledges0 then consumes queue/callbacks.
The trigger already occurs on the write rather than a later queue HLE.
CPU idle 2 pauses at its original STRH successor; independent domains wake
eligible causes and native 4 restores control. Electrical idle clock/power
effects remain unknown.

## Shared controls and other device-local state machines

### Global selectors and paired enable masks

**Plausible but unsupported additional clock/engine triggers.** `C02604`
packs06000000 selectors, writes eight memory timings06002000..1C, then
06000004 preserving0100. CPU field 0070 is independently established;
0007/0700 and physical mode effects are not. HLE supplies bounded missing
factory rows; original writes/reference counts execute and CPU allowance
changes at its native selector store. No PLL-lock poll or hidden hardware
completion consumer is recovered.

Early C0AD28 writes 14 to 06000800,AD38 resource 100F to 0808,AD46 resource 1010
to 604C, then initializes flags. CF086E sets 06000008.bit 15/caches CF0900;
CF08B6..C2 sets 0600081C.bit 3. C1FBFA..FC02 changes06000810.bit 0 before
board serial setup. None has a readiness poll. Electrical bit meanings and
downstream dependency, rather than numeric similarity to 10/20 or resource
initialization, are missing.

Raw CEFA60 ORs `1<<selector` into 0307DE40 at FA6E/70 then writes that mask
to 06000010 at FA76. CEFA7C clears RAM at FA8A/8C/writes 06000014 at FA92;
the C decompiler's zero/clear-all rendering is incorrect. Known users include
A000 selector2, A800 selector3, FIFO09800 selector4, another user5,
PWM8800 selector6, D800 selector7, and another user11. Canonical035E8D08
also writes 1<<selector to 0010. Counted gates bracket these helpers. They
establish paired set/clear bookkeeping; neither bit index nor name proves PIC
source or clock identity. Retained masks cannot start arbitrary devices or
serve as universal ready flags.

### D800, E2 comparators and four-range configuration

**D800 unresolved; separate from board ADC.** CEF982 clearsbit15 at
CEF98E..996, calls CF128C, waits 32 via CF107E three times, calls CF12A0 and
EFA7C(11). CEF9C4 composesbit15/mode from descriptor/calls EFA60(11), using
state 0307DE38. Operation, request/result consumer, handler, mode and chip
identity are unrecovered. ADC uses 030807C4/09800; configuration resemblance
cannot merge them. Separate CEF7B4 stages 0600E040 halfwords after E010
availability/E014.bit 8;CEF8FC writes 0600E30C. Their DSP/endpoint contract
and boot consumers are also unresolved; no new engine/deadline is fabricated.

**E2 inactive at boot; active matching unresolved.** CEF51E writes 0 to
0600E298/29C, clears sixteen halfwordsE258..294, then CEF53C reads E210.
ActiveCEF4DA would program pairs via CEF4B8/packed three-bit controls;
unsupported nonzero controls stay rejected. Source11 handlerC017AE reads E210
into 0307EABC/queues work. F3566C counts events/snapshots memory, disabling
E298 at F35698/restoringF356B0. This is consistent with address/debug
comparison, but match/bus conditions, status, acknowledgment and IRQ latency
are missing. Single read does not prove read-to-clear; cleared boot controls
cannot start comparison.

**Four-range configuration unresolved.** CEFADC writes four split addresses
via CF12F8..334,CEFB74 sets 06004844 mask,CEFB92 packs06004800 separately.
`C1E0AE -> C1A048` registers 03FEA000..03FF8FB8,index1 and returns.
Software 030806E3 starts 0/2;C1A108 sets 1 after configuration/native callback,
and registration tests that software state. Cross-references show configuration,
readback/software readiness without hardware result port, transfer progress,
completion flag or IRQ consumer. Range masks could authorize a local engine,
but identity/result relationship is missing; DMA or instant success is not
established.

## Wait attribution, state and measurement boundaries

Native waits have explicit producer relationships:

| Wait or later consumer | Awaited result and preceding producer | Fidelity boundary |
| --- | --- | --- |
| 544A snapshot-valid | 5446 latch over running DSP phase | Autonomous; one-phase latency provisional. |
| C258CA / C0B28A | DSP/aux status after 80/10/20 stores | Starts on writes; electrical rate unknown. |
| Timer1 reads 60D2/60E2 | EnableC1C1B8 around measured loop | Earlier enable changes measurement. |
| Timer0 callbackC21EF2 | Comparator8AFE/enable8B16 | Counter already enabled;45-phase continuation differs from UART. |
| C1BAE0..EE | FIFOC1BAC0 transfer | Synchronous caller; endpoint work can outlive transfer. |
| C1B70E/710 / C1B758 | Accepted ADC CE, then EA/A8 | Queue/IRQ overlaps CPU; rate/mode unknown. |
| C22D48/C24D8A/parser | Reset release/TXbit10/card reply | RX consumer gating/cause contract unresolved. |
| 7700 flags-busy | Existing A000/A800 work before disable | Inspected boot idle; empty IRQ unsupported. |
| Direct035FD070/14C..172, copied 041DBE/041E18 | Complete NOR30/data | Default bounded read/deadline fallback; opt-in deadline model observes independent completion. |
| C1C236/C1C266/E0 | PublishedSTART/native callback/RX | Diagnostic completes before laterRESULT. |
| Native0309330C/software timerqueue | Countdown commitBAAA, expiry 5752 | Lost final acknowledgment retained for next native dispatch. |
| Audio B5/B7/STOP/RELEASE | START/streamed093C | EOF-start conservative; launch contract missing. |

Interval lengths cannot be summed as exclusive boot cost: CPU, task/timer
queues, IRQ eligibility and device work overlap. Historical phases establish
ordering; broad tracing affects host pacing. A blocked callback cannot be
assigned to unfinished hardware solely because software retains a request.

Serializers retain ticks/remainders, controls/counters, comparator/pending
causes, source 0 snapshot ownership, transfer/staged data, reset/RX/TX queues,
conversion/power/snapshot/diagnostic/audio deadlines and native lifecycle
authorization. Host-ready callbacks are rebound after load. NOR restoration guards
the selected read/deadline or deadline-only policy; source 0 snapshot archives guard acknowledgment
policy. Unresolved inverse candidates include reset epochs, provisional
packet/phase latencies, coalescing, analog/optical settling and write-only
radio effects; retained configuration is not physical instantaneous completion.

### Historical and current capture provenance

Historical `no-sim-dsp-20261004/no-sim-key-acceptance/trace.jsonl` has
snapshot585/586, power592/594, self-test3096/3098/3100→RESULT 3144/3146,
audio7594..7834/13124. `ot715-board-irq-reset/trace.jsonl` has ADC channel2
629/631/632, channel0 633/635/636, channel6 8891/8893/8897 and 8898/8900/8906.
`ot715-sim-reset-probe/trace.jsonl` has reset 5650/ATR3B ready5651/read 5652;
it predates SLEEP support. All are ignored under `artifacts/devices/alcatel-ot715/`
and do not establish current wall time.

Expanded `early-start-20261005/baseline-causal/` is rejected for performance:
tracing perturbed pacing, wall180s reached about guest123s, and native startup
descriptor 06000501 remained. Ordering still shows ADC2 start577/ready579/
result580 and ADC0 581/583/584; SIM reset 3392/ATR3393/3394. SIM completed 103
APDUs including five SMS and five phonebook reads; finalSLEEP SW2 consumed 16446
(guest9.488s/host29.705s). Final buffers/deadlines/causes are empty/IRQfalse;
the remaining stall is not an in-flight card operation.

SIM reset→lastRX spans 13054 phases (7.531s guest), including CPU/timer work.
Its 135 TX batches take 1 phase each (aggregate0.0779s); TXcomplete→firstRX
takes 1..7 (aggregate0.110s);1488 ready→consumed RX intervals take 0..8
(aggregate0.613s). Those sums overlap and are not exclusive wait attribution.
A800 was not reached. Audio started 6098 (3.518s), first nonblank 6281 (3.624s),
audio ended 11388 (6.570s); animation/main screen absent.

Prior accepted readiness/no-SIM diagnostic results remain in
[startup readiness](ot715-startup-readiness.md#final-diagnostic-configuration-october5).
The historical native no-SIM view uses descriptor 08000604,
030989EE=02/030989E4=0102; inserted-SIM Home uses 19000c1c. No-SIM cannot
receive a Home milestone. Historical/causal captures cannot substitute for the
final quiet comparison below.

### Prior audit source, before full-battery reporting

Every trial starts at PC/time zero with the same image, its original writable
NOR baseline, local SIM policy and no host keys. Timer0 board time and sound
diagnostics are on; NOR deadline-only is off; work scale/divisor are1/1 and
quantum1000. Release source uses Python `-O`, the native sparse dispatcher,
IRQ filtering and poll cache. Quiet runs have no full trace, meter, profiler or
frame dumping. Windowed elapsed runs use the actual host UI; deterministic
runs are headless. Loading is outside guest reset (0.463–0.750s for this batch).

All six prior audit source fingerprints are
`d2dfbff9b3b18dc106fe734c5db98fba7814d977a80c72cbaeee9b95c18e1f84`,
on parent revision `e66ba165819dc16a448785d03f7f34b49af23cf2` plus this change.
The unchanged selected DLL hash is
`120d6b81cfc0dc2db9093110058993d484b5561b0986e30becfa281770539889`.
The before tree is
`5a84c5cb68d76bf745be71c7843ab42284d121d6cd89f67415fff76c6d06f7c9`.
Host: Windows11, i5-8250U, eight logical CPUs, 8GB RAM, Python3.14.7.

Times below are **guest seconds / host seconds from guest reset**. Stages
overlap: audio begins before the first captured nonuniform frame in elapsed
runs. Native DSP completion differs from the host PCM's fixed playback length.

| Stage | Before, elapsed window | Prior audit elapsed1 | Prior audit elapsed2 | Before, deterministic | Prior audit deterministic1 | Prior audit deterministic2 |
| --- | --- | --- | --- | --- | --- | --- |
| First nonblank | 3.659 / 10.194 | 2.897 / 6.273 | 3.146 / 6.900 | 1.403 / 12.792 | 1.403 / 7.902 | 1.403 / 9.195 |
| Startup audio begins | 3.560 / 9.945 | 2.757 / 5.976 | 3.080 / 6.791 | 1.580 / 15.888 | 1.580 / 10.267 | 1.580 / 11.562 |
| Native audio completion | 6.612 / 14.926 | 5.808 / 12.158 | 6.132 / 12.008 | 4.632 / 63.851 | 4.632 / 32.508 | 4.632 / 33.794 |
| Animation completes | absent | 5.797 / 12.148 | 6.120 / 12.002 | 4.426 / 57.644 | 4.426 / 29.509 | 4.426 / 30.690 |
| Visible Home after committed native return | absent at wall120.463 | 7.600 / 20.384 | 7.957 / 19.758 | 5.502 / 84.669 | 5.502 / 43.800 | 5.502 / 45.095 |

Prior audit Home CPU times are20.016/19.531s elapsed and42.250/43.906s deterministic.
The deterministic repeats have identical complete CPU-bank, mapped-memory and
NOR identities; those identities also equal the before deterministic run.
The source-zero correction removes a timing-dependent lost wakeup, rather than
skipping deterministic guest work. Before elapsed boot continued to guest83.925s
without animation/Home; the diagnostic capture demonstrated the lost timer.
Do not turn this before/after wall difference into a newly proved host speedup:
the baseline had heavy paging/ambient variation, and no host-core optimization
was introduced here. Earlier whole-phone observer gains are documented
separately in [host performance](ot715-host-performance.md).

The prior audit deterministic causal/meter run has the same guest stages and
complete CPU/RAM/NOR identity. It requests55,737,206 instructions, admits
54,508,896 and commits54,508,689, with207 aborted attempts and9,743 CPU calls.
9536 device slices are CPU slices, zero blocked-board slices, and no cooperative
NOR yields under the default policy. Slice-start selector0 accounts for296
board ticks,297,000 requested/296,199 committed instructions; selector10 for
9240 ticks,55,440,206 requested/54,212,490 committed. A selector can change
inside a slice; these totals and recorded transitions are not cycle attribution
or MHz. Instrumented wall/CPU is48.606/47.656s, excluded from quiet benchmarks.
Its 30,869 sampled records occupy9.91MB. Counts cover emitted callbacks, not
filtered native gate reads or every sampled status-value/IRQ delivery ordering.

At deterministic visible Home there are6974 successful NOR operations, zero failed and none
in flight;1119 frame events/1118 status consumes;67 software timer arms/32
expiries;168 action arms/167 expiries. Pending-edge/clear counts are source0
221/221, source1 1119/1118, source19 217/217, source21 119/119, source3 2/2,
source8 567/567 and keypad source2 2/2. The remaining frame cause is retained.
The deterministic route has no newly arriving cause at the native final drain;
the guarded native test separately forces and verifies that race.

The animation-end→Home interval still costs0.875 guest seconds and14.291/
14.405 host seconds in deterministic runs. The instrumented equivalent commits
10,719,618 instructions; those include NOR/IRQ/native work, not exclusively
polling. Existing late-stage profiles identify MMIO/context callbacks and NOR
mapping restoration as leading host costs. Serial fixed deadlines (aggregate
0.078s TX and0.110s TX→firstRX in the baseline capture), ADC conversion pairs
and the~0.139s stream packet span do not account for50 exclusive seconds. Their
overlapping intervals cannot be summed into percentages of boot. The observed
lost timer can stall indefinitely; it is not a calibrated50-second wait.

Prior audit no-SIM elapsed boot runs24,000 quanta without trap, completes the same
score/STOP/RELEASE, and retains original warning descriptor08000604. Audio
begin/end is3.260/6.312 guest seconds (6.234/10.363 host); animation ends6.489
guest/10.617 host. It is a bounded warning-screen check, not a Home milestone.
All six prior audit trials have identical startup WAV
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`,
67,294 frames, eight DATA packets and one each of ACK/STOP/RELEASE/cleanup.
Score duration3.051888s and124.992ms spacing are unchanged.

The NOR deadline experiment's accepted deterministic run produced the same
score, but a quiet unchanged-source elapsed trial reached Home at10.865 guest/
32.199 host seconds with no tune through its180s limit. It is not a finalist
or an improvement claim. An isolation trial restoring only bounded NOR reads
completed audio/Home at8.196 guest/22.334 host seconds. Source-changing trials
are retained as rejected diagnostics. Original timer1922/selector/event-set
progression remains the precise missing causal evidence for that experiment.

### Prior percentage-only V1 battery measurements

The subsequent six-trial batch retains the same fresh-reset measurement
settings and default bounded NOR policy, with the percentage-only V1 virtual
battery report enabled. Every report in ignored
`early-start-20261005/battery-verified-measurements.json` and its individual
trial directory has source fingerprint
`89724d4fddfe008c2bf2a9ba97ff330c2f913865f28981b1c97095194c0a4d77`,
parent revision `e66ba165819dc16a448785d03f7f34b49af23cf2`, the same selected
DLL hash `120d6b81cfc0dc2db9093110058993d484b5561b0986e30becfa281770539889`,
and no source changes during execution. Construction/loading is separate,
0.461–0.712 host seconds. Quiet elapsed trials use the actual window; quiet
deterministic trials are headless. These measurements do not replace the
historical `d2dfbff...` table above.

Times are **guest seconds / host seconds from guest reset**:

| Stage | V1 elapsed1 | V1 elapsed2 | V1 deterministic1 | V1 deterministic2 |
| --- | --- | --- | --- | --- |
| First nonblank | 2.894 / 6.555 | 4.117 / 19.175 | 1.403 / 15.439 | 1.403 / 13.277 |
| Startup audio begins | 2.821 / 6.281 | 3.980 / 18.011 | 1.580 / 19.009 | 1.580 / 15.481 |
| Native audio completion | 5.873 / 12.742 | 7.032 / 38.390 | 4.632 / 61.160 | 4.632 / 38.378 |
| Animation completes | 5.862 / 12.737 | 7.006 / 38.331 | 4.426 / 55.815 | 4.426 / 35.723 |
| Visible Home after committed native return | 7.655 / 20.636 | 8.759 / 57.212 | 5.502 / 86.307 | 5.502 / 48.405 |

All four inserted-SIM quiet runs complete native boot without a trap.
Elapsed Home wall times span 36.576 seconds; deterministic wall times
span 37.902 seconds despite identical 9536 phases/5.501538 guest seconds.
Home process CPU times are 19.953/47.641 seconds elapsed and 69.812/46.875
seconds deterministic. The deterministic wall-minus-CPU gaps are 16.495/1.530
seconds. These large differences establish host variability in this batch,
not battery overhead, a new peripheral wait duration or a speedup. The
animation-end→Home interval is still 0.875385 guest seconds, with 30.492/12.682
quiet host seconds. Existing callback/NOR profiles remain separate attribution.

V1 deterministic repeats and the separate V1 causal/meter run have
identical complete CPU-bank, mapped-memory and NOR identities. The V1 battery
policy changes the native component report and ADC fields; complete RAM equality
with the pre-battery source is not claimed. The report provider executes once
in each of these six boots, so these trials do not isolate its host cost.

The V1 deterministic causal run again requests 55,737,206 instructions,
admits 54,508,896 and commits 54,508,689, with 207 aborted attempts and 9,743 CPU
calls. Its 9536 device slices are CPU slices, with no blocked-board slices or
cooperative NOR yields. Selector 0 has 296 phases/296,199 committed instructions;
selector 10 has 9240 phases/54,212,490 committed instructions. Selector labels
describe slice starts and cannot establish cycle counts or MHz. Instrumented
Home wall/CPU time is 54.962/53.891 seconds; its 30,869 sampled records occupy
9,912,134 bytes. Observation overhead excludes it from quiet comparisons.

At deterministic visible Home, 6974 NOR operations succeeded, none failed or
remain in flight. There are 1119 frame events, 67 software-timer arms/32 expiries
and 168 action arms/167 expiries. V1 pending-edge/clear counts are source 0
221/221, source 1 1119/1118, source 19 217/217, source 21 119/119, source 3 2/2,
source 8 567/567 and keypad source 2 2/2; the remaining frame cause stays pending.
Counts cover emitted callbacks, with the same native filtering/sampling limits
stated above. Elapsed NOR totals differ: 5662/5638 completed operations,
zero failures and none in flight; cross-mode state equality is not claimed.

The V1 no-SIM window reaches its expected native warning descriptor
08000604 after 24,000 quanta without a trap. Its declared result is
`budget_exhausted`/exit1, rather than native Home completion. Audio begins at
3.278 guest/6.866 host seconds, native audio completes at 6.330/11.541, and
animation ends at 6.494/11.831. All six V1 trials produce the canonical
startup WAV SHA256
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`,
67,294 frames at 22,050 Hz, eight DATA packets and one each of endpoint
acknowledgment, STOP, RELEASE and cleanup. These are historical startup
measurements, before the connected-presence V2 report.

### Historical V2 default-policy fresh-reset measurements

The six fresh-reset V2 trials in ignored
`early-start-20261005/battery-connected-measurements.json` and their individual
reports have frozen source fingerprint
`66532a3a30188913782c85ec9c01940549de94a7f350d691c0a23786924d58b8`,
parent revision `e66ba165819dc16a448785d03f7f34b49af23cf2`, and unchanged native
helper SHA256
`120d6b81cfc0dc2db9093110058993d484b5561b0986e30becfa281770539889`.
Every report records no source changes during execution. V2 reports connected
presence and a full percentage through the original native caller paths;
both providers execute once per boot. The native percentage is100 and initial
component flags are0A with charging bit clear. A later native failure clears
the connected flag before UI initialization; this is not sustained connectivity.
This is separate evidence from the
percentage-only `89724d4...` batch above.

The firmware, original writable NOR reset, local SIM, Timer0 board clock,
default bounded NOR policy, work scale/divisor 1/1 and quantum 1000 remain the
same. Quiet elapsed trials use the actual window; quiet deterministic trials
are headless. Trace, meter, profiler and frame dumps are disabled for quiet
runs. Construction/loading takes 0.515–0.711 host seconds outside guest reset.
Times below are **guest seconds / host seconds from guest reset**:

| Stage | V2 elapsed1 | V2 elapsed2 | V2 deterministic1 | V2 deterministic2 |
| --- | --- | --- | --- | --- |
| First nonblank | 3.470 / 10.313 | 3.480 / 14.020 | 1.403 / 16.541 | 1.403 / 14.800 |
| Startup audio begins | 3.338 / 9.729 | 3.380 / 13.555 | 1.580 / 20.324 | 1.580 / 19.031 |
| Native audio completion | 6.390 / 18.511 | 6.432 / 24.020 | 4.632 / 58.227 | 4.632 / 56.239 |
| Animation completes | 6.485 / 18.917 | 6.397 / 23.971 | 4.426 / 54.126 | 4.426 / 50.413 |
| Visible Home after committed native return | 8.160 / 36.211 | 8.178 / 36.741 | 5.502 / 73.433 | 5.502 / 71.535 |

All four inserted-SIM quiet runs complete native boot without a trap. Exact
Home wall times are 36.210945/36.740530 seconds elapsed and 73.433179/71.535124
seconds deterministic. Process CPU times are 34.812500/35.765625 elapsed and
72.156250/70.406250 deterministic. Wall spread is 0.529585 seconds elapsed and
1.898055 seconds deterministic; deterministic wall-minus-CPU is 1.276929/
1.128874 seconds. CPU time closely tracks wall time in this V2 batch. Together
with the larger V1 variation, these are host-variability measurements rather
than a battery-overhead, new peripheral-latency or speedup claim. No host
throughput correction was introduced. Animation-end→Home remains 0.875385
guest seconds in deterministic mode, with 19.306940/21.122248 quiet host
seconds; the prior callback/NOR profiles remain separate attribution.

V2 deterministic repeats and the separate V2 causal/meter run have identical
complete CPU-bank, mapped-memory and NOR identities, at 9536 phases and
5.501538 guest seconds. This comparison is within the V2 source; neither
pre-battery nor V1 complete RAM equality is claimed. The causal run requests
55,737,206 instructions, admits 54,508,897 and commits 54,508,690, with 207 aborted
attempts and 9743 CPU calls. All 9536 device slices are CPU slices, with no
blocked-board slices or cooperative NOR yields under the default policy.
Selector 0 accounts for 296 phases/297,000 requested/296,199 committed
instructions; selector 10 for 9240 phases/55,440,206 requested/54,212,491
committed. Slice-start labels and inside-slice transitions do not establish
CPU cycles or MHz. Causal Home wall/CPU is 64.707530/63.312500 seconds; its
30,871 sampled records occupy 9,912,952 bytes. Observation overhead excludes
this run from quiet comparisons, and emitted callbacks cannot reconstruct
every filtered native gate read or sampled IRQ/status ordering.

At deterministic visible Home, 6974 NOR operations succeeded, none failed or
remain in flight. There are 1119 frame events, 67 software-timer arms/32 expiries
and 168 action arms/167 expiries. Pending-edge/clear counts are source 0 221/221,
source 1 1119/1118, source 19 217/217, source 21 119/119, source 3 2/2, source 8
567/567 and keypad source 2 2/2; the remaining frame cause is retained. Elapsed
NOR totals are 5700/5706 successful operations, zero failures and none in flight;
cross-mode state equality is not claimed.

The V2 no-SIM actual-window trial ends at its 24,000-quantum budget without a
trap, with native warning descriptor08000604 and result `budget_exhausted`/exit1.
It is not a Home result. Startup audio begins at 3.620 guest/10.830 host seconds,
native audio completes at 6.672/17.610, and animation ends at 6.831/17.971. All
six V2 trials produce canonical WAV SHA256
`a14834207fa1621a44ca337e6d0acbc5b731e2c82a3d50a82066632c018204cd`,
67,294 frames at 22,050 Hz, eight DATA packets and one each of endpoint
acknowledgment, STOP, RELEASE and cleanup.

The separate actual-window `connected-window-battery-clock-artwork/` passive
diagnostic retains 14 original changed images through two modeled seconds
after Home. Those images show the rotating phone artwork rather than a
waiting-clock image. The native output is100, but a later component failure
causes the empty/flashing Home battery glyph; V2 does not claim to correct that
artwork. Capture overhead and extended termination exclude this diagnostic
from performance comparisons. Final native game and cross-process language
persistence checks passed. A subsequent passive native-query probe proves that UI query82 receives
100 and selects full indicator3; flags84/state88 become08/2 first, enabling
mode4, whose original timer overwrites that full indicator. The field changes
uniquely match the event5517 handler. A later direct capture proves its producer:
`C089D2 -> C1C3BA` rejects factory validity0, `C08A2C/2E -> C07D88(1)`
selects the error and `C07E10 -> C06F1C` queues5517. This closes the earlier
missing boundary; V3's guarded reporting change and completed validation are
documented separately from these V2 measurements.
See [battery evidence](ot715-virtual-battery.md). The tables above are startup
measurements.

One complete V2-source suite passed 5535 tests, 27 skipped, 0 failed in2049.30s;
source/tests/native helper were unchanged. Debug and Release were built and
installed through the established workflow, with source and staged/installed
runtime self-tests passing. Eight bounded package checks passed: OT SIM/no-SIM
startup and LG display/key/audio plus original AT routes in each build. All four
OT captures retain the canonical tune, eight DATA packets and one native
ACK/STOP/RELEASE/cleanup. Budget exits are expected and do not replace the
separate fresh-reset Home/game/persistence proofs. See
[validation](ot715-milestone-validation.md).

### Historical battery/display corrections: native diagnostic evidence

The later final-source `battery-hash-20261006/native-final-published/report.json`
passes on source/resources/scripts fingerprint
`2f3adb02f07894e095a2cedde496af5180a7115fb9cee8d359c55b3df21c33f2`.
The native Home battery service remains100/flags0A/state0 and original
bucket3/mode0 at the one-second samples through four modeled seconds; its
100x150 LCD crop is identical. Original physical/held `#` events complete108
130C loads/timer requests, and the native archive clone continues20 quanta.
Neither correction moves a physical start or changes an asynchronous deadline.

| Original stage | Modeled guest seconds | Diagnostic host seconds |
| --- | ---: | ---: |
| First nonblank LCD | 1.403077 | 7.640 |
| Startup audio begins | 1.579615 | 9.564 |
| Animation completes | 4.417500 | 29.826 |
| Startup audio completes | 4.631538 | 32.770 |
| Visible Home | 5.501538 | 42.832 |

This is an instrumented correctness run, not a quiet speed comparison; its
committed-work fields are unmeasured. The canonical tune and native
eight DATA/one ACK/STOP/RELEASE/cleanup remain intact. The final-source906
targeted checks and separate fresh native game/cross-process English settings
checks pass with unchanged source. The historical5535-test complete run
above belongs to V2; no new full-suite result is inferred by combining counts.
Current Debug/Release builds and installations, source/staged/installed runtime
self-tests and eight bounded OT/LG package checks pass. Their code/source audit
matches all 133 embedded modules and205 support files; the native helper remains
unchanged. Generated-only installation preserves the pre-build protected user
files and all 10 external firmware/handoff/audio-reference hashes.

These results do not meet the real handset's~5–6 host seconds, prove removal
of all native clock artwork, or establish physical ARM/DSP clock rates. The
supported rule is **advance independently triggered domains and preserve their
completion causes**. No additional early hardware trigger was established;
explicit unresolved producer/consumer contracts above replace the previous
blanket conclusion. The existing work-rate sweep has no valid complete-boot
bisection bracket; no multiplier/default work change was promoted.
