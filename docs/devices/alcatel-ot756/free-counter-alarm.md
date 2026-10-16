# Free-counter alarm: guarded virtual contract

`ot756.free_counter_alarm.FreeCounterAlarm` implements a guarded virtual
endpoint from the original comparator programmer,
copied source7 handler and actual026 transaction. The225 focused checks pass;
original-reset027 completes all seven observed programmer retirement stages.
The whole run remains **FAIL** at a later unscoped odd halfword load.
Physical control/acknowledgement semantics
remain **UNKNOWN**; staging and owned acknowledgement timing are explicit
**TENTATIVE virtual policy**, not recovered silicon behavior.

Policy identity: `ot756-owned-25bit-staged-counter-source7-delayed-ack-v1`.
The board owns `free_counter_alarm`; source7 is registered solely as
`free-counter-alarm`. Public endpoints are `write/read`, `observe_epoch`,
`validate_state` and a JSON-safe `summary`. Source19 retains its own owner.

## Established instructions and actual026 boundary

The supported external16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
See [timer evidence](timer-evidence.md) for the half-open raw/runtime spans,
copied-code lifetime, code hashes and separate timer-bank limits. No image
patch, physical alias or enlarged executable backing is required.

**CONFIRMED — BINARY:** original programmer03B5E378 performs halfword
D018=1, ordered D00C/D010/D014 stores, then D018=0. Its target packing is
`(target<<15)&FFFF`, `(target>>1)&FFFF`, `(target>>17)&FF`; native inverse
arithmetic uses a25-bit logical target and wrap1<<25. These are software
observations, not a physical counter-width or clock measurement.

**STRONG INFERENCE — BINARY:** this is a software calendar-alarm route.
B5D93A validates a10-byte year/month/day/hour/minute/second record;
B5D978/B5D9CE calculate calendar minutes and their difference, while
B5DC24/B5DB2A carry elapsed logical-counter units through seconds/date fields.
B5E3D4 programs `60*d-current.seconds` for positive `d<558720`;
the far value `558720*60=0x01FF8600` represents388 days in that software
arithmetic. This establishes neither physical seconds nor a scheduler-bank
role. The nonpositive branch atB5E40C callsB5E3B0 directly after far programming,
so callback entry alone cannot prove source7/source19 interrupt causality.

**CONFIRMED — NATIVE_RUN_WITH_HLE / STRICT_STOP:** original-reset026 reaches
the first D018=1 store at03B5E38E/LR03B5E389/SP03157F78/CPSR33, current
TCB23FC/worker8002. The16-byte native programmer frame saves callerB5E433.
The store candidate sees raw counter976416/gate1; final counter is976448.
Target0116E3C8 and positive interval0116E3AB are captured, with logical current29.
That interval exceeds a half25-bit cycle; a half-range heuristic would reject
this actual future request.026 does not complete the first store or arm an
alarm. Earlier bank controls remain stored configuration, not expiry proof.

**CONFIRMED — BINARY / NATIVE INSTALLATION:** native source7 slot03C324 holds
odd copied16F85. Handler[16F84,16FB4) reads halfword06004028 at16F88 and
polls at16FA4. Captured bit0/bit15 branches lead through mixed-state copied
bridge[12160,12170) to original callbackB5E4F6, then native deferred queue/
source19 machinery. Source7 wiring to a comparator is **STRONG INFERENCE**;
the status protocol and bit15 meaning remain UNKNOWN. Host code must never
call these handlers, callbacks, task dispatchers or enqueue functions directly.

## Implemented ownership and timing limits

The existing `Timers` object remains the sole48-bit free-counter/epoch owner.
Alarm observation follows one existing positive board epoch; reads do not
advance time. A25-bit logical target shifted15 bits selects a40-bit virtual
comparison domain. One logical unit is32768 raw ticks as policy, without a
CPU-frequency, physical-seconds or timer-bank-rate claim.

Ordered staging captures the original programmer/caller/frame/gate/full target
and interval. Commit requires all three correctly packed halfwords; partial
staging does not expose partial readback or silently cancel an older armed
generation. Completed readback has no expired programmer-frame lease.
Future replacements increment an independent generation only on full commit.
Positive modular distance must fit the captured positive interval, without a
half-cycle cutoff; equal/past/ambiguous requests, zero interval and a deadline
passed before commit stop. A far-future request is replacement, not a hardware
disable or acknowledgement. No guest alarm flags are set or cleared by the host.

An owned elapsed alarm may assert only source7 through the native interrupt
controller. Masks, counted gates and CPSR.I/F remain separate from the cause.
The first guarded status1 read captures the native handler frame and
generation; a later positive epoch completes the explicit virtual ACK, clears
only owned source7 and makes one exact final8000 poll available. Reads alone
do not progress ACK time. Nested work must validate the still-live captured
outer frame rather than require the current CPU stack to equal it. Retired
ACK state releases that frame. Unknown status sites/bits and foreign ownership
remain diagnostic; this does not implement a permissive status aperture.

Programming is limited to the original five halfword-store sites under saved
caller03B5E433, volatileLR03B5E389, positive counted gate and the original
dynamic TCB/stack/r10/full source-register constraints. Live writes allow only
no lease or the exact current typed Board/address/address+2 architectural
marker. Reads/epoch/state validation reject unfinished architectural leases.
Completed D00C/D010/D014 readback is limited to the original B5E488/B5E48A/
B5E48E leaf and its consuming context; D018 read semantics stay unavailable.

The source7 first16F88 read and16FA4 poll use the real shared SVC dispatcher
stack: handlerSP03C2E8, r8=03C2FC, saved return214. The separately captured
0x34-byte interrupted SVC task frame is identified through03C3F8 and its native
TCB extent. Epoch completion validates these still-live captured bytes/code,
independently of the current nested CPU stack. It does not read an expired
handler frame after the final8000 poll retires its lease. These are guarded
software contexts, not a claim of arbitrary interrupt-mode/stack support.

All relevant original/copy byte identities, supported image/backing, widths,
caller/stack/allocation extents, current source-slot ownership and bus leases
remain guarded. Native vectors, callbacks, flags, messages, deferred records,
queues and scheduler instructions continue normally. No host alarm flag,
completion callback, resource getter, message, TCB or readiness mask is supplied.

## State, validation and scope

State retains typed phase/generation, staged owner/parts/deadline, committed
target/parts/absolute deadline, consumed counter ticks/epoch, captured handler
and interrupted frames, and ACK timing. Phases are idle, armed, due,
ack-pending, ack-ready and retired; a partial stage may coexist with the prior
generation. Restore checks cause7 consistency and exact controller/counter/code/
frame ownership before live adoption; the host image cache is reconstructed.
Reset cancels transactions/causes through fresh devices and leaves NOR retention
to its existing contract. Earlier states reject under the new policy identity.

`free-counter-alarm-v1-focused-001` passes **225 cases /0 FAIL /0 SKIP**,
168.68pytest seconds(169.39host), on unchanged fingerprint
`ab2b76c9df512f767acf751e5c99cb67753a215bab96b49983405067afaa9f42`.
Source SHA-256 is
`0a8f6e81299056dcde6bc67542bdfddf63a28872e7e2be77cd374658d632d16e`.

```powershell
$env:OT756_FIRMWARE='C:/external-firmware/ot756-full.bin'
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_free_counter_alarm.py tests/test_ot756_timers.py tests/test_ot756_interrupts.py tests/test_ot756_irq_dispatch.py tests/test_ot756_machine.py tests/test_ot756_startup_lifecycle.py tests/test_ot756_board_identity.py tests/test_ot756_machine_selection.py tests/test_ot756_milestone_tool.py --junitxml=artifacts/shared/ot756-port/free-counter-alarm-v1-focused-001.xml -q
```

The selection is63 new alarm checks,54 timers,14 interrupts,two source19
dispatch,36 machine,20 lifecycle,19 board-identity,10 model-selection and seven
milestone-tool cases. It covers ordered staging/replacement/low40 wrap, source7
cause/ACK/mask survival/source19 independence, copied-frame guards and state/reset.
The original BL/programmer fixture publishes6026 through guest instructions.
A separate original-vector/dispatcher/handler/exception-return fixture uses
explicitly synthetic task/controller preconditions and6026=0 no-work callback
state; it verifies IRQ delivery with F masked/I clear. It does not prove a
boot-created task, native deferred-work completion or task wakeup.

## Original-reset027 scoped programming result

**CONFIRMED — NATIVE RUN WITH HLE / PASSIVE OBSERVER:** on the same tested
fingerprint, all seven retirement events pass: staging command, three parts,
commit command, native6026 store and original programmer POP returnB5E432.
Generation1 is armed under the virtual policy with target0116E3C8,
parts[0000,71E4,008B], programmed counter976416 and absolute virtual deadline
598911221760. The original native store publishes6026=1; no host flag write is
used. Finalcounter976960 remains far before the deadline. Expiry, source7 ACK,
natural IRQ and task wakeup are **NOT_OBSERVED** in this reset run.

Worker8002's initializer then returns and enters its group barrier. The whole
run is **FAILexit1** at original ThumbLDRH opcode8800, PC0003C57A,
address0314DD9D/width2, LR03B70347/SP0314DCD8/CPSR33. ARM7 odd-halfword
behavior has no scoped policy for that site; the load does not complete. Static/trace correspondence strongly identifies
a copied NOR-program routine; its full runtime copy identity was not captured
by this observer.
There are1,706 detailed events below4,096 and zero observer errors; observer
SHA-256 is890f81792d1c29bb549a26cb99e80520812ce797013ae68801987add75b203e2.
See [native027](native-contexts.md#original-reset-observation-027).

Controlled IRQ/programmer fixtures remain separate from native-reset expiry
or wakeup proof. The three16-bit timer banks remain unresolved; no OT-715
timing ratios, hardware constants or factory defaults apply. M3/Home/game/
settings/current packaging remain unpassed; full regressions deferred.
