# Proposed finite first-keytone start test inputs

## Status and exact new boundary

**Separately approved and explicitly selected.** Intrinsic defaults remain
disabled; the active unlocked profile selects
`keytone_start_policy="virtual-first-keytone-start"`. The user approved these
two bounded inputs separately from the spent initial reply2 and seven WT-stop
events. Their earlier histories are not reinterpreted as persistent readback.

The complete external checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/second-vbi-output-to-keytone-precondition-checkpoint`,
diagnostic SHA256
`e55eab7eead7418a276c82377aadd994633bdfe7fa1630496a4b110caae86fff2`.
At CPU195382129/device222191102, kernel996, the essential H16 read is
`5800041C@081880E6`. Its current authoritative MCU word is3.
`SP=27FA4`, `R0=58000440`, `R4=58000400`, `R5=0`; MED is the actual current
TCB280AC. The distinct Wood_mid request remains the key-down preprocessing
operation described in [its caller evidence](second-keytone-audio-start-evidence.md).

**CONFIRMED runtime:** the second FIR, MED configuration cycle, partial AFE
operation echo and second838 output have completed their native CPU paths.
Original AFE/VBI requests and both earlier input histories remain unchanged.
AM state/queue are `(10,0,3,3)` and the analog-zero queue remains2/1.
The current idle read cannot be derived as0 from authored3 or from a previous
one-use virtual input.

## Evidence and finite convention

**CONFIRMED raw/C:** `081880E6..8106` requires idle0 before its native
`1@5800041C` store at `08188108`. A nonzero value reaches the unchanged
assertion call at `08188102`. Poll `08188112` first sees its newly authored1,
then reaches `Sleep(2)` at `08188136`. On return at `0818813A`, native code
increments R5 and loops to its first subsequent poll withR5=1. Original C
`sub_1883F0`, lines420301–420310, corroborates the idle precondition, request1,
poll2, sleep2 and20-iteration limit; the raw instructions govern exact order.
No C is compiled into the emulator.

This separate proposal supplies at most two deliberately virtual reads:

| Native consumer | Prepared value and prerequisite |
| --- | --- |
| `081880E6`, first Wood_mid idle check | One virtual0 after the actual second838 and all fresh caller/setup guards. Shared authored3 remains3. |
| `08188112`, first subsequent pollR5=1 | One virtual2 only after an actual new MCU request1, the real initial authored1 poll, and an observed native Sleep2 call and return. Shared authored1 remains1. |

The immediate pollR5=0 returns the actual authoritative MCU word1 with its
full authored mask. That is a guarded retained-request read, not a third
virtual input. It must be mediated before the retired earlier owners, whose
guards would otherwise reject this later access.

**UNKNOWN:** physical DSP idle/readiness values, reset execution, request
completion, waveform, samples and hardware timing. The proposed0/2 are an
explicit emulator test convention, not recovered outputs or proof of sound.
No IRQ or notification is generated. No assertion, ordinary state, queue,
callback or task is patched.

## Continuous new-request ownership

`VirtualKeytoneStart` starts disabled. If separately approved/selected, idle0
requires the current second838, complete second FIR/configuration/partial
operation histories, original pending AFE, both spent earlier inputs, exact
Wood_mid asset/handle, current MED task/frame and all13 actual native setup
stores immediately preceding the read. Live request/poll/sleep/caller bytes
must match the external unlocked image.

The idle input captures the actual current absolute SHERIF write cursor and
device/kernel clocks. It creates no request. A read-only
`preflight_native_request` permits only the next exact H16 native1 store at
`08188108` to pass the retired WT output boundary. It does not write or capture
anything. The Board must then retain the normal order: authoritative SHERIF
write, old initial-ACK observer, new keytone observer.

Only that accepted store can create a new token, recording its real ordinal,
device tick, kernel clock and current frame/parent hashes. Every later
accepted SHERIF write is observed with an exact advancing absolute cursor.
A missing/repeated observer event invalidates continuity; any later rewrite
of the control word permanently invalidates the new token, including another
write1. The captured ordinal survives bounded-ledger rollover; current values
or a rolled-off request cannot create replacement history. There is no
existing-request/held-poll bootstrap method.

The old initial-ACK observer still executes. Its genuine invalidating-write
record changes from the prior native3 to the new native1. The proposal allows
only that transition while hashing its original request/input/spent history
unchanged. The WT seven-event history and native-open invalidation remain
unchanged; no earlier token is reset or repaired.

## Actual-wait gate and strict unknowns

The provider passively observes native `08188136` withR0=2, then the actual
return at `0818813A`. Device/kernel chronology must not move backward across
idle→request→initial poll→sleep call. Return must occur after the call with
at least two kernel ticks advanced, the same MED/frame/parents and an expired,
runnable native MED timer. Extra scheduling delay is allowed; no exact
physical delay is invented.

Future returned volatile registers are captured directly. Six unchanged
native instructions lead from that return to `08188112`; onlyR0 changes to
58000400 andR5 to1. The candidate reply requires that exact relation to the
observed returned tuple and nondecreasing clocks. It does not copy volatile
values or request age from the earlier startup wait. Identical debugger
revisits before an unexecuted call/return are idempotent; another native wait
or request creates no credit.

**Future runtime wait remains unvisited.** Native sleep could expose the
pending analog-zero write or another essential operation before a reply is
eligible. Such behavior remains diagnostic. In particular, changed analog
queue/context or parents are not normalized merely to make2 available.
Unobserved/wrong timer state, another poll, repeated inputs, foreign tasks,
changed code, missing history and later playback reads remain diagnostic.
The two inputs do not establish Home, physical host-key acceptance or a
visible key transition.

## Prepared validation

The component/native file passes65 checks with zero skips in2.39 seconds.
Compilation and whitespace checks pass. Its actual-capture native regression
executes the original idle check, native request1 store, retained1 poll and
arrival at the actual Sleep2 call. It stops before executing that BL: no
future timer or sleep completion is claimed. RAM/SRAM remain unchanged in
this prefix; only the genuine request store updates the simulated
authoritative MCU word.

Positive future-return tests use explicitly synthetic component timer/clock
and returned-register fixtures. They verify the conditional gate, allow
observed scheduling delays and retain authored1; they are not live captures,
state patches to the main emulator or evidence that the real wait completed.
Negatives cover the early source-cold phase, width/PC/frame/task/asset,
parents, preflight, missing observer, later same-word rewrites, chronology,
timer state, changed returned registers, rollover and repeated input.

Root's configured component/Board/profile/second-VBI/old-ACK/WT union passes
209 checks with zero skips in32.63 seconds. The disabled provider was then
installed in the actual paused object with a freeze proof: CPU195382129,
PC081880E6, authored control3, guest state, clocks and all parents unchanged.
Its idle/reply/request/wait histories are empty. Append-only disabled-install
and snapshot sidecars were saved beside the real idle checkpoint; no CPU
advancement or live input accompanied the installation.

External evidence uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_KEYTONE_START_CHECKPOINT`; absent evidence skips rather than passes.
Preparation uses no desktop action, live policy input, staging or commit.

## Approved live selection and intervening output

After the209-check union passed without skips, the disabled observer was
installed at the genuine idle boundary with zero inputs/requests recorded.
CPU/RAM/clocks and every parent snapshot were checked unchanged. The user's
separate approval then enabled only this existing provider, again preserving
those states. No commit or desktop operation occurred.

**CONFIRMED runtime:** the one idle0 is consumed at device222191103/kernel996,
with absolute write baseline35779. Unchanged firmware authors the new1 at
device222191107, genuine write ordinal35780. The initial poll reads authored1
at222191112, then the actual Sleep2 call is observed at222191117. Its frame
hash is `e6d4b05bf59aaf3f669a4ee0148976234745b83098a54cff463ef4977e6cab02`.
Old request/input tokens remain spent and unchanged; the old initial-ACK
invalidation updates only through its actual new native1 store.

Before that native wait returns, the separate analog queue dequeues its zero
record. CPU195383673 stops at H16 output80500208/080D8EAA; the queue consumer
has advanced to2/2. Complete external
`approved-keytone-idle-to-queued-analog-zero-checkpoint` diagnostic SHA256 is
`ad3367bf93a5f48f24641f5704dc196e091b0d3edcffc357ce143be138b8c8af`.
It retains actual request/Sleep2-call host metadata; no request age or future
return is reconstructed. Start reply2 remains unused, the MCU word remains1,
and the unknown output stops diagnostically. Native key callback count0,
frame14 and screen36E5 remain unchanged. The queued output is the next
evidence-backed slice; approval is not used to skip it or deliver2 early.
