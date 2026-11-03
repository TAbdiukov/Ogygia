# Second queued analog-zero output during keytone wait

## Actual blocking store

The separately approved keytone policy supplied its bounded idle0. The CPU
then authored a fresh request1 at ordinal35780, read that authored1 and reached
its genuine `Sleep2` call. Start reply2 is still unused and no native wait
return has yet been observed.

The complete external checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/approved-keytone-idle-to-queued-analog-zero-checkpoint`,
diagnostic SHA256
`ad3367bf93a5f48f24641f5704dc196e091b0d3edcffc357ce143be138b8c8af`.
At CPU195383673 the pending instruction is H16 `0@80500208`,
`PC=080D8EAA`, `SP=40005C14`. Matching RAM/SRAM, authored maps, current
keytone snapshot/observer state and all prior output sidecars are present.

**CONFIRMED runtime:** the register queue already has producer2/consumer2.
Its first retained item is `(80500208,FF)` and its second is `(80500208,0)`;
the latter address/value is copied toSP+10/+14. This dequeue is CPU work,
not a host counter change. The caller frame retains
`(45BAC,1,580002A4,080D9785)` atSP+18..24 and copied return40003255 atSP+44.
AM state/queue remain `(10,0,3,3)` with all original packets.

The actual keytone Sleep-call record has kernel996/device222191117. MED
TCB280AC is sleeping (state byte2), timer active1, remaining2, owner pointer
self and saved timer entry2F8A4; the kernel is still996. The current other
task29798 is a captured-context constraint, not a universal audio scheduling
rule. The reply owner has no return record or2 input.

## Binary/C and primary meaning

**CONFIRMED raw:** the zero was queued by the earlier AFE update after its
same-word low2 clear at `081842BC`. The register-queue consumer copies its
second record to the stack, increments consumer to2 at `080D8EA2`, loads the
low halfword and issues the zero at `080D8EAA`. Original C `sub_D8E10` and
`sub_1840C0`, including lines416157–416168, corroborate the queue/copy order.
Runtime and raw instructions govern; no reference C is compiled.

**CONFIRMED primary:** supplied MT6223 Rev2.10 printed311 defines low5 of
`AFE_AAPDN_CON`,80500208, as R/W power-control requests. Writing0 requests
those controls off. The reserved upper11 have no established read-as-zero or
physical readback contract. A zero output therefore does not prove a whole
halfword reads0 or that power has stabilized/off completed.

Current ordinary flags are45B75=1 and45B77=45B78=0. The helper next clears
flag75 and posts its native AFE event. With77/78 still0, this iteration skips
the later voice read and whole-word analog-zero test. The output owner
supplies neither that read nor an AFE-off branch/result. Later native flag or
queue changes remain subject to their own actual evidence.

## Narrow publication and retained uncertainty

`AnalogQueuedZeroRequest` is intrinsically disabled. It captures this one
second queued output with exact width/value/PC, loop operands, consumed
payload slots, native frame/code, flags, AM packets and genuinely in-progress
MED Sleep2 state. The current keytone request, actual Sleep-call and unused
reply are required alongside the earlier pending AFE, partial operation echo
and second838 output.

The dedicated `AnalogAudioPowerRequest.record_second_queued_zero` API
requires the original FF request, intact captured1C clear and shared1C.
It changes only the current shared representative to0, publishes current
known low5=0 / unknown upper11=FFE0, and records the separate queued-zero
request. The original FF and captured1C records and their existing counts
remain unchanged. Snapshot shape is identical before the zero publication;
held owners upgrade using absent-field-safe access without resetting history.

The new zero snapshot is static and records hashes of the actual keytone
request and observed Sleep-call. It never calls back into keytone, avoiding
recursive snapshots. Readback/retries are diagnostic after capture, including
after disable. Removing the new owner still leaves the original analog
owner's persistent read retirement before generic AFE handling, so shared0
cannot become a generic physical readzero.

## Same approved reply, updated native queue proof

Keytone accepts an optional single `queued_zero_snapshot` binding, or a pure
`configure_queued_zero_snapshot` call. Binding changes no input/request/wait
record or parent baseline. Idle/request/initial-poll/Sleep-call contexts still
require queue2/1. Only actual Sleep-return/reply contexts can admit exact2/2,
with unchanged payload slots and a captured zero proof matching that exact
keytone request and Sleep-call. No old request or another zero output grants
credit.

Once the passive zero owner records its output, a rolled-back queue2/1 is
rejected rather than treated as the earlier state. Missing/changed proof or
premature dequeue remains diagnostic. This updates MCU bookkeeping for the
already approved single2; it adds no hardware input or physical timing claim.
The genuine wait, expired/runnable MED timer, returned-register relation and
all existing guards remain necessary before2.

**UNKNOWN and unsupported:** physical power state/readback, a full-word zero
comparison, reserved read-as-zero, new AFE/DSP results or IRQs, another
analog request, extra playback inputs and key/UI acceptance.

## Validation

The two new component/native/callback files pass63 checks with zero skips
in4.00 seconds. The actual-capture regression executes the pending native
STRH and stops at `080D8EAC`, verifying only the zero output changes current
control knowledge. RAM/SRAM, original records, keytone counters/request/wait
and prior AFE/operation/VBI snapshots remain unchanged. It does not execute
or invent the future wait return.

Conditional future-wait callback tests are explicitly synthetic component
fixtures, separate from the actual zero-store test. They verify request/call
binding, exact2/2, rejected2/1 rollback, missing/foreign proof and no callback
rebasing or extra input credit. The original full-read retirement is tested
with current backing0 and after disable.

Root's configured zero/callback/keytone/original-analog union passes214 checks
with zero skips in21.50 seconds. Compilation and whitespace checks pass;
independent source/publication/rollback review found no remaining issue.
The actual held run then accepted its native zero output without another
input. Shared representative became0 while firstFF/captured1C records and
the unused keytone2 remained intact. It next stopped at an independent
gain-control output `44@80500200`, `PC=081AD114`, CPU195386031, before any
Sleep2 return or2 reply. The matching next-boundary diagnostic SHA256 is
`cf911d72818029a9816bf925920f0d83a839a0198a884e003e07fbd6eae66b344`.

External evidence uses `OT208_UNLOCKED_FIRMWARE`,
`OT208_QUEUED_ANALOG_ZERO_CHECKPOINT` and, for the conditional callback fixtures,
`OT208_KEYTONE_START_CHECKPOINT`. Missing evidence skips rather than passes.
Preparation uses no desktop action, live input, staging or commit.
