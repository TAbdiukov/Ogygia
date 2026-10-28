# OT-756 virtual Source1 periodic clock

Fresh runtime launches enable the periodic clock with the corrected
`counter32768` grid, `instruction-budget` epochs, `quantum=2000` and four raw ticks
per epoch. `--legacy-clock` selects `legacy1024`, `legacy-yields`, `quantum=1000`
and 32 ticks; an explicit `--quantum` wins. Diagnostic constructors retain their
historical defaults. Existing archives require their captured matching profile
and grid; no timer, pending IRQ or clock is silently retimed.

The corrected grid joins counter and timer units with exact rational boundaries;
physical oscillator frequency remains unknown. See [virtual time](virtual-time.md)
and the [three-stage lifecycle record](clock-lifecycle-2026-10-27.md).
The cold Home recording has 4,473 safe observer samples; the separate Menu and
normal-shutdown stages do not claim an uninterrupted final-tree cold cycle.
The earlier native248/254 logger and native266 reset-like stops retain their
historical scope. Subsequent native ABI, factory/writer, IRQ-latch and Source0
cleanup repairs pass their recorded focused and staged checks. They do not
constitute the separate [native Camera stage evidence](camera.md) or the final
full regression. Camera's normal Back/reopen route has separate saved-state
evidence; its display and Deny/Home limits remain documented.

An optional Windows CPython companion accelerates only the retired-history
scalar scan. It scans the current rows and mapping descriptors on every call;
live context/code checks, every original polling instruction and every status
read remain in their existing paths. Custom or unsupported inputs retain the
Python validator. This changes host cost, not the clock policy or saved-state
grammar; see [performance evidence](performance.md).

## Retained legacy fixed1024 policy and evidence

The following v1 description and dated runs retain their original scope.
The current v2 family selects its exact grid from the captured profile.

`ot756.frame_clock.Source1PeriodicClock` implements the historical policy
`ot756-source1-fixed1024-native-pair-periodic-delayed-ack-v1`. This experimental
diagnostic is disabled in the diagnostic class defaults; the runtime HLE
profile enables it. Explicit boolean profile setting
`virtual_periodic_clock: true` enables it. False consumes existing time epochs
coherently but cannot arm, assert a cause or supply status. The enabled setting
and policy are save-state identity.

**TENTATIVE — virtual policy:** the period is fixed at1024 existing raw-board
ticks, chosen before execution. Physical frequency, setup-pair arming,
missed-frame coalescing and delayed acknowledgement remain UNKNOWN. The period
is not derived from a CPU quantum or tuned to a startup deadline. `Timers`
remains the sole counter owner; status reads never create time.

Later [native038](queued-timer.md#original-reset038-disabled-backing-readback-and-active-write-stop)
observes disabled timer service and sampled original handler POP→214 under this
cause. The historical036 stop below is preserved; active countdown, expiry,
causal wake and complete M3 remain unproved.

## Original instructions and scope

The supported external raw16MiB image has SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Intervals are half-open, with no container offset. C names are navigation only.
Copied code executes in independent RAM after native scatterload, with its
current identity/lifetime checked separately from immutable source bytes.

| Evidence | Raw interval | Runtime interval / state |
| --- | --- | --- |
| Source1 handler/pools | `[0xFD6390,0xFD63C8)` | `[0x16E34,0x16E6C)`, Thumb/data |
| Periodic helper/pools | `[0xFD6428,0xFD64C4)` | `[0x16ECC,0x16F68)`, Thumb/data |
| Original helper bridges | `[0xFD15BC,0xFD16BC)` | `[0x12060,0x12160)`, split Thumb/ARM/literal records |
| Setup/installation | `[0xB76A1C,0xB76AA8)` | `[0x03B76A1C,0x03B76AA8)`, Thumb/data |
| Bootstrap SP initializer/pool | `[0xB69FD8,0xB6A000)` | `[0x03B69FD8,0x03B6A000)`, ARM/data |
| Bootstrap TCB constructor | `[0xB800F0,0xB80158)` | `[0x03B800F0,0x03B80158)`, Thumb/data |

**CONFIRMED — BINARY:** native installation sets slot3C30C to odd16E35,
configuration13. Halfword read06004010 at16E3A loads r1; original STRH
publishes it at03166B1E. Clear bit15 permits native periodic housekeeping,
including keypad pacing12120→B47F5A. Captured bit0 gates17658,1BCDC and
120E0 together; zero skips all three. Final LDRH16E5A loads r0 and polls bit15.

This endpoint does not implement those services' counter registers.17658 uses
the separate18-bit6014/6018 pair; queued-timer updater1BCDC uses25-bit601C/
6020. Frame snapshots6006000/4 have a separate bounded
[source1 high/low contract](frame-snapshot.md); other origins remain strict.
None is an alias or ready-value aperture. Newly reached accesses must diagnose
their original caller/transaction.

## Owned virtual event and lifecycle

At the next positive existing epoch, exact completed [setup-pair](irq-setup.md)
state provides a typed scalar arming witness for6010=60/4008=1 and its retired
stack extent. A valid later [mailbox RMW](mailbox-control.md), including stored0,
does not invalidate the original pair or disable this independent clock. This
avoids quantum-dependent arming when one slice contains both transactions.
Expired initializer RAM is not reread. A pending mailbox witness must be at
its valid native continuation; completed mailbox state uses scalar proof only.

Absolute1024-tick boundaries assert only source1 owner`periodic-frame-clock`.
The cause survives controller masks, inhibit nesting and CPSR.I. Native vectors
and dispatch choose the handler. Elapsed frames coalesce into one outstanding
generation, with separate frame/generation/coalesced counts and no callback
backlog. First exact16E3A read returns1. A separate positive existing epoch
clears only source1 and exposes8000 to exact poll16E5A. Same-epoch polls remain1;
the final8000 read retires the handler lease. Source7/source19 remain independent.
No software flag, queue, timer record, callback result, task state or guest PC
is written. Full handler return and task wake remain separate proof gates.

Guards require exact image/raw/cache ownership, vector/dispatcher/copied-handler/
helper/bridge/literal bytes, native slot/configuration and active copy lifetime.
The shared16-byte handler frame is at3C2E8, with native return214; interrupted
0x34-byte context ownership comes from3C3F8 and the dynamic current TCB.
Regular task stack extents are independent of this shared SVC frame.

Only bootstrapTCB1A3C may have basefield0/size400: original ARM initialization
and copied fixed3260 prove its actual stack`[0x26CC,0x2ACC)`. The constructor
historically copied a zero bottom word into its base field. This authorizes
neither stack`[0,0x400)` nor an immutable-zero requirement on reused26CC RAM.
Other base-zero TCBs fail; mutable3200 globals are not compared as a whole page.

Pending state retains typed chronology, absolute deadline, owned cause and
handler/interrupted frames. IRQ-active byte2D35 must remain1 and currentTCB
must match its captured owner: original admission/gate release defer switching
until outer IRQ exit. Nested work may have different current PC/SP/LR. The
known post-LDRH16E3C boundary still requires its actual r1=1/context; unretired
host-read state at16E3A rejects on restoration. Retired history contains bounded
typed scalars without expired-frame reads. Reset clears events and awaits a new pair.

## Validation

Initial `frame-clock-v1-focused-001` records **76PASS/5FAIL/0SKIP**,51.41s,
on fingerprint`f3793b8d9a3b10f153e9dc71542bee376e67bb660eb1c5ca98c4c45a66c18444`.
All five failures were saved-count restoration: shared archive host-field name
`frames` omitted the device count. Model-adapter-only override
`INCLUDED={'Source1PeriodicClock':('frames',)}` preserves that guest scalar on
capture/hydration without changing shared exclusions. Clock/test bytes did not change.

Rerun `frame-clock-v1-focused-002` passes **81/0FAIL/0SKIP**,52.58s, on
unchanged repaired fingerprint
`5de61fa1cceb7d05b9c012414e2ff96c9adc161e7ebff30b0fdf1fa12b1257e4`:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_frame_clock.py --junitxml=artifacts/shared/ot756-port/frame-clock-v1-focused-002.xml -q
```

**CONFIRMED — CONTROLLED NATIVE IRQ FIXTURE:** synthetic installer/task
prerequisites plus an owned cause execute the original vector, dispatcher and
first LDRH, stopping at16E3C before shadow publication/timer services. Save/load
preserves that actual boundary without CPU repair. This is not complete
housekeeping/handler return, native timer consumption, wakeup, startup-barrier,
Home or physical-clock proof.

Retained `frame-clock-v1-risk-003` passes **190/0FAIL/0SKIP**,179.64s, on
the same repaired fingerprint: mailbox-control54, interrupt-setup53,
free-counter-alarm63 and startup-lifecycle20. Its roster is disjoint from the
new81 checks, giving **271 selected current-tree checks PASS across two runs**.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_mailbox_control.py tests/test_ot756_interrupt_setup.py tests/test_ot756_free_counter_alarm.py tests/test_ot756_startup_lifecycle.py --junitxml=artifacts/shared/ot756-port/frame-clock-v1-risk-003.xml -q
```

## Original-reset036: native entry and first status only

With explicit `--periodic-clock`, fresh writable NOR,32 counter ticks per
opportunity and22,000 requested quanta, original reset records six passive
boundaries: vector0x18, handler0x16E34, first-status0x16E3A, retired load0x16E3C,
retired shadow store0x16E40 and periodic-helper call0x16E52. All five applicable
predecessors and all source identities match. The329 detailed events fit below
4,096 with zero observer errors. The bootstrap exception is not used: current
TCB0x1ABC owns ordinary stack`[0x0314DF20,0x0314E308)` and the captured
interrupted frame at0x0314E24C.

The pair arms at624544/epoch19517. Its first1024-tick deadline asserts source1
at625568/19549; the original vector and first LDRH execute at625600/19550.
Original instructions load virtual status1 and publish shadow03166B1E=1.
This is a **scoped native vector/status-load/shadow PASS under virtual policy**,
not a completed periodic service.

Whole036 is **FAIL exit1** on unimplemented halfword read`0x06006004` at
PC`0x03B72062`, LR`0x03B7887B`, SP`0x3C2D8`, CPSR`0x60000033` (Thumb/SVC).
The trap is followed by the existing machine time epoch:625632/19551 changes
the virtual endpoint to`ack-ready` and clears its cause. No original poll16E5A
executes: poll samples0, serviced0, retired historyempty and captured handler
still owned. Thus cause0 is not native ACK, return or task-resumption evidence.

Work is19,551 returned quanta/19,559,000 requested/6,505,464 instruction entries;
memory imports15,362calls/282,687bytes. There is one IRQ entry, no completed or
pending NOR operation/delta, and the native logo PNG is unchanged (SHA-256
`a5c99fe332bed92c99cb0d902b12d7d209e3fa4b65aabeae744fde6996c65d7d`).
The tested executable fingerprint remains`5de61fa1…`; archived observer SHA-256
is`81f347d05f947ac0a89b025d8c03fa85cb6c01d3e4e6092dbd9df199ecc06234`.
Ignored artifacts are under`m3-context-observation-036/`. Timer apertures,
complete handler/ACK poll, queued-timer expiry, causal wake, startup-barrier
release and Home remain unproved. Full regressions/current packaging are deferred/not run.
