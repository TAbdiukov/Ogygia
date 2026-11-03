# Third queued analog FF output during the same keytone wait

## Actual request

After the [queued zero](queued-analog-zero-request-evidence.md) and intervening
native gain44 write, the firmware consumed its next register item. The complete
external checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/native-gain44-to-third-analog-request-checkpoint`,
diagnostic SHA256
`92ae6ff26488e7aa465bc58c993043ea49fdd9f4de2b1a3b3cd5b5f41f28cf2ee`.
At CPU195387916 the pending instruction is H16 `FF@80500208`,
`PC=080D8EAA`, `SP=40005C14`.

**CONFIRMED runtime:** the native register queue is3/3. Its three retained
slots are `(80500208,FF)`, `(80500208,0)`, `(80500208,FF)`; the current copied
item is the thirdFF atSP+10/+14. The saved helper/manager chain remains
`(45BAC,1,580002A4,080D9785)` and copied return40003255. All bytes45B74..7B
are0. AM state/queue remain `(10,0,3,3)` with the original packets intact.

The same keytone request1 is still pending after its observed Sleep2 call.
Start reply2 remains unused, and no wait return has occurred. MED remains
sleeping with its actual active timer/remaining2. Kernel997 is the observed
Sleep-call996+1; this is a captured native scheduling constraint, not a
physical settling delay. Current other task29798 remains an incidental
captured-context guard.

## Native producer and request meaning

**CONFIRMED raw/C:** the AFE update queues the address andFF through
`0818419C..081841E6`. Its shared queue writer retains the selected item and
increments the producer. The later `080D8E20` consumer copies that item,
increments consumer to3 and issues the H16 bus output at `080D8EAA`.
Original C `sub_1840C0`, lines416101–416114, corroborates the FF selection,
queued80500208 address and producer increment. Runtime and raw instructions
govern; no C is compiled into the emulator.

**CONFIRMED primary:** MT6223 Rev2.10 printed311 defines low5 of
`AFE_AAPDN_CON` as R/W power controls and suggests the FF bus request.
The current MCU bus output is thereforeFF, while established read-control
bits are1F. Upper11 physical read bits remain **UNKNOWN**. Neither the
repeated FF bus request nor native queue consumption proves power is ready,
on/stabilized or that an earlier request physically completed.

With the current flags all0, this helper iteration skips the later physical
voice/analog reads and AFE-off branch. The model does not manufacture those
reads or change an operation bit.

## Separate third-output ownership

`AnalogThirdQueuedFFRequest` is intrinsically disabled and admits only this
third H16 output. It requires the exact native operands, complete queue3/3
and all three payload slots, current local pair, flags, AM packets, saved
frame and external-image producer/consumer/caller code.

The prior zero must be an actual recorded output bound to this same keytone
request and observed Sleep-call. Original AFE and partial operation requests
and second838 remain pending. The current keytone wait, exact sleeping MED
timer context, unused2 and absent native return are checked before capture.
No history is inferred from a current register value.

The dedicated `AnalogAudioPowerRequest.record_third_queued_ff` API requires
the intact firstFF, captured1C and secondzero records and current shared0.
It preserves those records/counts, captures a separate thirdFF and changes the
shared authored bus word toFF. Current partial read knowledge becomes
representative1F / known001F / unknownFFE0. This distinction preserves the
actual authored reservedE0 request without claiming physical reserved-bit
readback. Snapshot shape stays identical before the new publication, including
for held objects upgraded without history reset.

The third owner's snapshot is static. Its proof binds the current keytone
request hash, observed Sleep-call hash and actual secondzero request hash.
It does not call keytone from `snapshot`, and supplies no readback or input.
Further reads/requests retire diagnostically, including after disable and
through the existing old-zero/old-analog fallback owners.

## Ordered keytone queue proof

The optional `queued_ff_snapshot` callback or
`configure_queued_ff_snapshot` setter changes no keytone snapshot, parent
baseline, request age or input counter. Earlier keytone phases retain their
original2/1 guard. Return/reply phases may admit exact3/3 only after the third
owner captured this actual output, with all three unchanged payload slots,
the same request/Sleep-call and the actual preceding zero proof.

Once thirdFF exists, neither old2/2 nor2/1 can pass. Before its proof exists,
a changed3/3 remains diagnostic. The previously approved single2 still
requires the genuine native Sleep2 return, runnable expired MED timer and
captured-return register relation. This is bookkeeping for the same approved
input, not another reply or native-history reconstruction.

**UNKNOWN and unsupported:** physical analog/AFE/DSP completion, whole-word
readback, an extra input/IRQ, a fourth power request, another keytone start
and host-key/UI acceptance.

## Validation

The two new component/native/callback files pass66 checks with zero skips
in3.46 seconds. Compilation and whitespace checks pass. Independent source,
publication, integration and one-way queue review found no remaining issue.

The actual-capture regression executes the original pending STRH and stops
at `080D8EAC`. It changes only the current shared bus/control representation
and separate third-output record. RAM/SRAM, original FF/1C/zero histories,
keytone request/wait/input counters and pending AFE/operation/VBI snapshots
remain unchanged. No wait return or2 input is invented.

Future-return callback tests are explicitly synthetic component fixtures.
They cover exact3/3, missing or foreign third/zero proof, rollback to either
earlier queue and unchanged input credit. The actual third-store test is
separate from those conditional fixtures.

Root's configured combined suite passes373 checks with zero skips in38 seconds.
The actual held run then accepted thirdFF and observed its genuine Sleep2
return at device222510834/kernel998. The already approved2 was consumed once
at device222510841. A native callback with code18/kind1/handler08027EC1
executed at CPU195393952, followed by frame15 at CPU196215293. That frame
changes1543 pixels from the prior No-SIM frame. Its complete diagnostic SHA256
is `336bb471e48d59c86b13f8b7cb00ee3b22841aa526e3045730ad2d97a03c6a9b0`.
The earlier callback checkpoint SHA256 is
`52a3f0fabf9302e060bb46ef4414ca878ac538d43997f3d272cfe57c3cb34c03`.
This establishes headless native-key/UI progress under the approved policy;
the actual key meaning and new screen require their own runtime evidence.
Physical host-key acceptance remains open and no desktop input was used.

External evidence uses `OT208_UNLOCKED_FIRMWARE`,
`OT208_THIRD_QUEUED_ANALOG_FF_CHECKPOINT` and
`OT208_KEYTONE_START_CHECKPOINT`. Missing evidence skips rather than passes.
Preparation uses no desktop action, live input, staging or commit.
