# OT-715 frame interrupt and native software timers

The native software-timer queue uses a countdown in the `060060xx` block.
It does not initially arm any of the three `06009000/9100/9200` compare
timers. `FrameTimer` supplies a bounded offline clock and interrupt interface;
the original queue, IRQ dispatch, event wakeup, scheduler and callback code
continue to execute. Only the OT-715 compatibility profile enables its clock.
Strict mode creates no frame events or countdown responses, and LG W5200
does not import or instantiate this device.

## Binary and runtime evidence

The copied addresses below were checked against the external raw image, using
file offset `00507188 + low_address`. The C representation loses several of
these copied functions and is not authoritative for their branches or values.

1. `03C253AE` calls the native `03C413C0` veneer with delay ten, unit one,
   and callback `03C25347`. The veneer enters copied `0000AFBA`.
   `AF30` leaves this unit's delay unchanged; `AF10/B6D6` allocate and insert
   a native timer descriptor and set dirty byte `0309330E`.
2. Native initializer `00006414` installs handler `000063F3` in
   `0004192C[0]` and `000061CD` in `[1]`. It unmasks their actual IRQ sources,
   then writes `0060` to `06006010` and one to `06004008`.
3. Source-one handler `61CC` reads `06004010`. Bit zero invokes `6186`,
   whose call at `619C` enters the native countdown programmer `BA6E`.
   It consumes the queue's dirty flag, decrements the head delay by one,
   writes the low halfword to `0600601C`, and writes the high nine bits to
   `06006020`, clearing bit 15. With no head, it writes low zero/high `8000`.
   The clean-queue branch reads the same pair back into `03093320`.
4. Source-zero handler `63F2` reads `0600400C`. Its bit-three path calls
   `BA4A` with `r0=1`, signaling the native timer task. That task's `B85A`
   loop calls `B760`, which invokes the saved original callback. Callback
   `03C25346` stores one at `03084DEC`, releasing the real `253B2` loop.
   The software interrupt used by the event wakeup is independently modeled
   in the IRQ controller; this device does not select or run a task.
5. Both handlers reread status until bit 15 is one, but source zero dispatches
   only its initial `63F8` value: `63FC` caches it at `03080906`, and `6408`
   calls `61FA`. Its final `640C..10` reads do not dispatch newly returned
   causes. The supported source-zero handler therefore uses the guarded
   snapshot/drain boundary described below. Source one retains ordinary
   consume-on-read. The exact physical FIFO/ack circuit is **UNKNOWN**.

An initial interpretation of `4008.bit0` as a frame enable was disproved by
execution. Native `5AC8` clears that bit while publishing a command-ring entry
and sets software flag `0308090C.bit2`. Native `62E8` sets the bit when those
flags become empty. Disabling frame service on that clear deadlocks the very
operation just published. The emulator uses a one-to-zero transition of bit zero
to request command service, without gating the independent frame clock. Native power-idle initializer
`03C0B298` also writes three at `03C0B2BE`; that exact value is retained, while
bit one's electrical effects remain **UNKNOWN**. Other encodings still stop.
The native publication RMW can subsequently clear bit zero of that retained
three, producing two. Values zero through three are therefore accepted without
inventing electrical effects for bit one.

In the observed real-reset continuation, native `BA6E` wrote nine at abstract
tick 3848 and the countdown expired at tick 3928. The original expiry handler,
software interrupt, task switch and callback then completed, reaching
`03C253B8`. These tick values describe this emulator quantum, not physical
milliseconds. Delivery of the actual countdown IRQ records
`MILESTONE_FIRST_TIMER_IRQ`; recurring frame IRQs alone do not record it.

## Explicit compatibility behavior

The eight exact halfword registers are `4008`, `400C`, `4010`, `6010`, `6014`,
`6018`, `601C` and `6020` within the `06000000` peripheral bank. The separate
18-bit action countdown at `6014/6018` is documented in
[native action timing](ot715-action-timer.md). Known initialization activates
an abstract periodic frame event. Its period is eight DSP phases and follows
the configured `DspControl.phase_ticks`; no physical oscillator or GSM rate
is established. No events accumulate before native configuration.

The high countdown write commits a previously written low halfword. A value
of N expires after N+1 abstract frames, consistent with the native programmer's
subtraction. High bit 15 disables the counter only in the observed low-zero,
high-`8000` form. Unrecognized upper bits and incomplete programming stop.
Expiry asserts source zero; each frame asserts source one. Pending causes
coalesce while unread. The initial source-zero status read consumes its
represented causes; standalone/component and other-PC reads retain ordinary
consume-on-read. `400C` returns eight for software countdown, four for action,
one for command service, two for a completed mailbox response, or their bitwise combination; `4010`
returns one for its frame cause. An empty register returns the native marker
`8000`. Reads never create elapsed time. Reprogramming or disabling the software
countdown does not erase its unread expiry. The separate action countdown's
valid high-halfword commit replaces its unread old cause, for both disable and
rearm; a cause already returned to the native handler cannot be retracted.
This prevents an old head's expiry from prematurely dispatching its replacement,
as established by [startup sound traces](ot715-startup-sound-initialization.md).
A subsequent frame can assert a fresh cause after an earlier read.
Coalescing and exact electrical acknowledgement timing
are deliberately local to this model. The native source-zero snapshot boundary
below is a **STRONG runtime inference**; other electrical acknowledgment and
coalescing details remain **TENTATIVE**.

## Native source-zero snapshot and final drain

An original countdown can expire while source-zero's worker is running. A
consume-on-every-read model then lets the final `640C` read discard its sole
timer-task wakeup: no `61FA -> BA4A` runs for that new value. The causal audit
observed exactly this producer/expiry/final-drain relationship while the
original countdown and unrelated device work continued. A retained software
request is not permission to restart its hardware countdown or force a
callback. See the [expanded early-start audit](ot715-early-start-audit.md).

Machine-wired `63F8` opens a snapshot and consumes the eligible causes
represented by its returned value. Original `640C` closes that snapshot and
returns `8000` for its completed drain, leaving later timer/action/command/
response causes latched for the next native dispatch. Normal masking and
mailbox eligibility still control IRQ delivery. The device
continues advancing while the worker runs; neither masks nor frame/counter
time are frozen. Source-one `4010` behavior is unchanged. Empty initial
snapshots also require their original final drain.

This boundary requires original Thumb execution in SVC mode and exact
`63F2..6414` handler bytes plus literal pointers at `6480/6494`. Changed
instructions, wrong state/mode, snapshot reentry or a final drain without an
initial snapshot stop. Unwired components and other consumer PCs retain
their existing status-read behavior. This is a **STRONG runtime inference**
about the native delivery boundary, not a recovered silicon FIFO design or a
new start epoch.

`service_snapshot_open` is saved alongside pending causes and in-flight
countdowns; the code reader is constructor-bound host wiring. Complete-phone
archives bind `service_status_policy=native-dispatch-snapshot`, preventing
silent reinterpretation of states using the previous acknowledgment policy.

## Native command service

The self-test at `03C1C200` sends halfword packets through veneer `03C41390`
to copied queue producer `5A1C`. After copying the packet, `5AC8` clears
`06004008.bit0` and `5AD2` sets software flag `0308090C.bit2`. Source-zero
handler `61FA` inspects cached `0600400C.bit0` at `62AA`; when that cause and
the software flag are present, its call at `6364` executes worker `5E50`.
The worker copies original queued halfwords to the DSP mailbox at `06003804`
with four-byte bus stride, using native `03C39130`. Once software work flags
are empty, native `62E8` sets control bit zero again. The `E0` packet later
expected by `1C200` belongs to this mailbox, not the board-control serial FIFO.

The relation between native publication and source-zero status bit zero is a
**STRONG INFERENCE**. In compatibility mode, a retained control-bit transition
from one to zero requests command-service events on subsequent abstract frame
boundaries. Requests continue while that bit remains clear so the original
handler can transmit queued work and subsequently close its own service window.
An initial write of zero, without a preceding initialized one, creates no such
request. Setting bit zero stops future service events without erasing a cause
already pending. Known frame configuration and the offline profile remain
required. Exact delay, repeated-event timing and physical mask polarity are
**TENTATIVE**.

Command service and countdown expiry share source zero but retain independent
pending state. Initial `400C` returns their combined eligible cause bits and
acknowledges only represented causes. The supported native final drain returns
`8000` for that snapshot while fresh causes remain pending, even if device
time advanced during the handler. Ordinary component reads still consume
eligible causes. A busy mailbox defers command eligibility and retains its latch,
as described below. Reads of `4010`, counter programming and control writes cannot discard
either pending source-zero cause. The original IRQ controller still applies
its masks and gate. Trace events `command_service_requested` and
`command_service_pending` and snapshot fields expose this behavior.

Command service supplies the causal opportunity for the original transmitter
to run. It does not itself create a DSP response or place a packet in guest RAM.
The separate [bounded DSP mailbox](ot715-dsp-mailbox.md) calls `raise_response()`
only after a real modeled transaction has completed and its reply is available.
That latches independent status bit one, which combines with command and
countdown causes without overwriting either. The initial source-zero snapshot
consumes all represented causes; a later cause survives its final drain.
Mailbox payload remains available until native copying
and the distinct mailbox acknowledgement finish.
`tests/test_ot715_command_service.py` verifies delay, cold configuration,
strict mode, repeated service, combined countdown causes, acknowledgement,
bulk/split advancement, and the original copied publication/completion stores.

## Packed frame-counter components

The expiry handler also enters original copied frame readers. In particular,
`55A2` reads `6030`, `6038`, and `6040` and computes:

```text
T1 = read16(6030) & 07FF
T2 = (read16(6038) & 000F) + 13 * ((read16(6038) >> 4) & 1)
T3 = read16(6040) & 003F
FN = 1326*T1 + 51*((T3-T2) mod 26) + T3
```

These extraction widths and arithmetic are **CONFIRMED**. The interpretation
as GSM frame components is a **STRONG INFERENCE**. The offline device derives
them from elapsed abstract frames (`FN`): `T1=(FN//1326) & 07FF`,
`T2=FN%26`, and `T3=FN%51`. Bits 10:8 of `6038` also feed a second phase field;
the provisional policy chooses the same whole-frame T2 for that field. This
phase relationship is **TENTATIVE**, not recovered calibration or electrical
timing. Only the inspected original Thumb consumer PCs can read the new
components in the machine; a new consumer stops for investigation.

The three components repeat every 2,715,648 abstract frames (`1326*2048`).
Original `6242` and `63E2` read T1 as a halfword at `06006030` and compare
the values across the source-zero IRQ. The offline model presents the wrapped
T1 value to both loads. The Python device and native read cache use the same
encoding. The separate `6000/6004` register pair carries the low 32 bits of
the elapsed frame count, and the board clock and deadlines continue across
packed rollover. Counter-setting registers such as `602C/6034/603C` and
physical DSP synchronization remain outside this model.

The later display-task event loop reaches original copied reader `56E2`. It
stable-double-reads `6038` around the other component reads and stores four
bytes: T1 low/high, T2 and T3. Its exact reads at `56EA/EC/EE/F0` are supported;
the same native boundary tests verify both output layouts without inventing
additional status bits.

## Checks

`tests/test_ot715_frame_timer.py` covers causal configuration, quiet strict
mode, read consumption, independent pending causes, countdown commit/disable,
bulk versus split time, the disproved `4008` gate assumption, shared DSP clock
ratios, and rejection of unknown fields and access widths. External-firmware
tests execute the unmodified `BA6E` programmer and `55A2` packed reader,
including 13/26/51/1326 boundaries and frames on both sides of T1 rollover.
The read cache checks the original `6242` load and the independent 32-bit
counter at their wrap boundaries. A real reset integration test observes
`03C25346` and stops at `03C253B8`, proving the
original callback path and unchanged executable NOR bytes. Those native tests
skip when `OT715_FIRMWARE` is absent; no external firmware is embedded.

A headless replay set the DSP clock six frames before rollover and programmed
test countdowns through the emulated timer. On both the Python device path
and native read-cache path, original `6244` stored T1 as 2047 before rollover
and 0 at frame 2,715,648. The subsequent frame events and T1 reads continued,
and the original Voice memo menu remained active.

## Command-service readiness and owned mailbox transport, 2026-10-05

The earlier periodic bit0 policy could admit a second native TX while the
strict mailbox still owned its preceding delayed transaction. Fresh realtime
physical menu/settings runs reached original `03C39136` one phase before
CONTROL or RELEASE transport completion, with no unread RX. Changing the
transport delay or permitting arbitrary overlap would obscure that cause.

**CONFIRMED raw instruction relationships:** copied `5AC0..5AD2` clears
`06004008.bit0` after queue publication and sets software flag
`0308090C.bit2`. Source-zero handler `63F8..6408` reads `0600400C`, stores it
at `03080906`, and calls `61FA` for a nonempty cause. Its `62AA..62B0` and
`633C..633E` branches test that saved bit0; with queued software bit2,
`6364` calls `5E50`, which stages payload through the original `03C39136`
sender. `63B0` calls `5FBC`, then `6022` writes the header and `63C2` strobes
the command count. That admitted TX route has no per-word mailbox-busy poll.
Bit0 as a TX opportunity is therefore a **STRONG INFERENCE**; its electrical
generation, exact latency and relation to real DSP processing remain unknown.

The OT compatibility wiring now defers only command eligibility while the
mailbox owns partial TX/header, an active transfer or unread RX. The unread
`command_pending` cause remains latched even if the original handler polls
status while busy. Frame counts, action/software countdowns and response
causes remain independent; mask registers and elapsed time are unchanged.
Real delayed completion and full native RX acknowledgement refresh eligibility,
so deferred work is admitted without waiting for an invented extra frame.
All mailbox overlap, source, packet, completion and lifecycle guards remain
strict, with the same transport delays. This coupling is a **PROVISIONAL
device-local compatibility model**, not a measured physical latency.

The readiness callback is host wiring: complete save states omit it and bind
the restored phone's own mailbox after loading. The original pending cause,
mailbox reservation, deadline and IRQ mask are saved. No callback object or
live host pointer is restored from an archive. The newer source-zero
acknowledgment contract is independently bound in the archive configuration
as described above.

Focused validation passed **167 tests, zero skips, in51.29 seconds** across
command readiness, frame timers, action countdowns, mailbox, key-sound state
and pending START configuration. The17 new cases cover partial/header/active/RX
ownership, independent causes, masked pending state, timer reads without time
advancement, split/bulk completion, unchanged overlap rejection and save/load.
One executes unchanged `63F2..6412` handler bytes: busy admission remains empty
and preserves the command latch; genuine completion then dispatches original
status1. Only its tracing callee and downstream dispatcher body are isolated.
These checks are separate from fresh native UI/game/persistence validation and
do not themselves establish a whole-phone timing improvement.

A subsequent isolated fresh-reset realtime settings writer explicitly disabled
sound diagnostics and retained strict native key-sound guards. Its source hashes
were unchanged during the run. It reached the native language list through
15 select/down presses, eight START/CONTROL/DATA/RX/acknowledgement lifecycles
and seven STOP/RELEASE lifecycles. No active-mailbox overlap occurred before its
new boundary at phase17648/quanta4856: original `03CD85E4` returned from an
action6 enqueue while the preceding key endpoint was already acknowledged;
the prestart guard rejected this unmodeled ordering. The mailbox was empty,
with95 published/completed transfers, and original1918 configuration for
request14 had completed. No settings write/restart success is claimed for
this strict run, and no NOR-only reader was run after its failure. This leaves
post-DATA replacement/arm provenance for later investigation; default sound
diagnostics avoids allocating those provisional key-tone requests.
