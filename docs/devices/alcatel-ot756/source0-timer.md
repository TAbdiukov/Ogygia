# Owned source0 timer IRQ

Current Source0 v9 supports retained queued/deadline/mailbox owners, shared
pending-event arbitration, nested native frames and same-quantum admission
after a real final ACK. See the [current contract and evidence](source0-mailbox-availability.md).
The v2 and v1 results below are historical.

<a id="dual-timer-v2"></a>

## Historical dual timer V2

The v2 policy was `ot756-owned-dual-timer-source0-status-frame-packet-v2`.
One exact due owner is selected: [deadline18](deadline-timer.md#active-v2-and-source0-selection)
returns status4, while the existing [queued25](queued-timer.md) returns8.
Both use the original handler, coherent virtual frame fields and a later
positive-epoch8000 ACK. IRQ0 is owned here; neither producer directly asserts
it. A simultaneous pair before first-status selection stays diagnostic and
preserves both due records. A queued due arising during an18 service keeps
its cause through that service's ACK for later native admission.

For deadline18, the selected immutable program survives native17540 collector
clears and native disable/reprogram stores. Final ACK requires the original
expired node cleared/unlinked and acknowledges only that retained generation.
The host performs no native record/list/callback/task write. Mixed retired
history retains typed counter kind/generation scalars and never reopens old
frames or records. Original source1/source0 native body work and source19
scheduling remain separately observed, not supplied by the endpoint.

Core selected validation has38 PASS/0skip on the fingerprint documented in
[deadline18](deadline-timer.md#active-v2-and-source0-selection). The new
original-reset checkpoint reaches generation396 with the prior queued25
service retained as kind`queued25`, but no deadline18 service. Later restored
resume001 observes original active18 programming for frame407; resume004 ends
at frame406 before that deadline. Native18 expiry/collector/ACK remain
NOT_OBSERVED. All10 new active/collector controlled cases pass; the separate
aged-history fixture failure/one-case repair is preserved in [deadline18](deadline-timer.md#active-v2-and-source0-selection).
No Home/No-SIM or full-suite result follows. The historical V1 results below keep their original
fingerprints and scopes.

Latest serial-v7 resume001 ends at frame407 with modeled deadline due2 and
source0 phase`due`/kind`deadline18`/counter_generation2, handlerNone. The cause
is retained, but the native18 handler STATUS/collector/final ACK remain
**NOT_OBSERVED** because a task1008 mode80 timestamp read has stopped the guest.
This scalar transition must not be reported as native18 service or a task wake.

## Historical queued25-only V1 contract

**412 selected checks PASS; native039 source0 service NOT_OBSERVED.**
`ot756.source0_timer.Source0TimerIRQ` uses policy
`ot756-owned-queued25-source0-status-frame-packet-v1`. It accepts only one due
generation from the separately owned [active queued25 counter](queued-timer.md#active-v2-scoped-contract-and-native-programming).
It does not invent an RF packet, call a task/callback, edit a native queue,
advance time or recover physical frame phase/frequency. Source1 remains the
independent opted-in frame-grid owner.

## Original handler and input sites

Intervals are half-open for the supported external16MiB image, SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
Raw/container offset is zero. C output is navigation only and is never compiled.

| Original evidence | Raw interval | Runtime / backing and lifetime |
| --- | --- | --- |
| Vector/dispatcher | `[0xC00000,0xC004F4)` | `[0,0x4F4)`, independent copied RAM, ARM/Thumb/pools |
| Source0 handler/body | `[0xFD6130,0xFD6390)` | `[0x16BD4,0x16E34)`, copied Thumb/code/pools |
| Native header helper | `[0xFD4B1C,0xFD4BB0)` | `[0x155C0,0x15654)`, copied code/pools |
| Common high/low leaf | `[0xB72060,0xB72070)` | `[0x03B72060,0x03B72070)`, immutable RX/read-only pool |
| Native header reader | `[0xB72488,0xB724EC)` | `[0x03B72488,0x03B724EC)`, immutable Thumb RX/pools |

Exact image and current copied code/bridges/literal identities are distinct
guards. The native slot0 handler pointer16BD5/configuration0B, ordinary
interrupted task stack/current TCB and shared16-byte handler frame at3C2E8
must agree with original dispatcher ownership. Native return214 and r8=3C2FC
remain required. Source0/source1 simultaneous active frame ownership, nested
unsupported IRQs and nonquiet mailbox/body work stay strict.

## Due, status and coherent virtual fields

**TENTATIVE — virtual hardware:** one accepted queued25 due event asserts only
source0 owner`queued-timer-expiry`. Exact FIRST16BD8 halfword400C returns8,
selecting the native timer-only path. A separate positive existing epoch clears
the owned cause and exposes8000 to final poll16BEE, after the original quiet
body's required reads and native busy clear. Reads never advance time; other
status bits, initial status and a blanket ready aperture are not implemented.

The first read captures one frame number`FN = frame_clock.frames % 0x297000`.
Finite native timestamp callers use the original high/low leaf and a coherent
latched pair; optional pre-body power and body origins have separate frame,
flag/cache and LR guards. Native header sites receive:

- `0x06006030`: `FN // 1326`.
- `0x06006038`: `(FN % 13) | (((FN // 13) & 1) << 4) | (((FN // 13) & 7) << 8)`.
- `0x06006040`: `FN % 51`.

These are declared coherent virtual fields, not proof of physical radio phase,
RF reception or a physical clock ratio. Header reads follow their original
order and bind native initialized PUSH words, output/ring bounds and cache;
dead/padding bytes are excluded. The host supplies no assembled header or
packet. Original instructions perform stores and any subsequent deferred work.

## Ownership, restoration and proof boundaries

Due/event/handler/ACK progress is typed and tied to the full immutable queued
program, not merely an equal dictionary of selected fields. The active native
TCB/interrupted/shared frames remain stable through nested work without fixing
the current housekeeping PC/SP. Each accepted read has a typed receipt so an
archive cannot replay its unretired LDRH; native post-read results and partial
header/high-low continuations must remain resumable. Retired history is bounded
and scalar-only, with serviced/generation/clock chronology constraints.

The final native poll proves the exact peer generation before the atomic
counter acknowledgement. That retires only the due scalar/cause lease. Native
handler POP, source19 producer/consumer, callback dispatch, actual task admission
and resumed task instructions remain separate observations; no host shortcut
may stand in for them. Reset clears the component and policies reject foreign
state before live adoption.

## Focused validation and limits

Combined `queued-source0-v2-focused-001` passes **70/0FAIL/0SKIP**,103.64s,
with37 source0/33 active-counter checks on unchanged fingerprint
`a75c1b9dda90a7a049f99afa750dcde1d2b66c7d3556fcb29a60148c34d9e107`.
The controlled native source0 fixture uses explicit synthetic prerequisites
and stops before16DA6, leaving the notification path and complete IRQ return
unproved by that fragment. Real post-LOW/partial-header archives preserve CPU
state; protocol-only fixtures have separately labelled retired prerequisites.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_queued_timer_active.py tests/test_ot756_source0_timer.py --junitxml=artifacts/shared/ot756-port/queued-source0-v2-focused-001.xml -q
```

Retained `queued-source0-v2-risk-002` passes **320/0FAIL/0SKIP**,513.02s,
on the same fingerprint: deadline33/disabledqueued33/snapshot34/clock81/
lifecycle20/freealarm63/IRQdispatch2/timers54. It is disjoint from focused70,
giving390 current OT756 selected passes. A disjoint22 shared/existing-device
synthetic IRQ checks pass1.41s on the same tree, giving412 selected passes.
These are not old-device boots, a full regression or current packaging.
Native039 starts from original
reset with only the completed038 NOR seed, SHA-256
`5daee8c0c9b5a98af3820eba32d1b114100bcb72093dc197614ebf4453be9a28`,
and no CPU or RAM state. Its opted-in P1024/ticks32/quantum1000/max40000
profile is unchanged. The archived observer SHA-256 is
`16077be2de000dd99633866289c9c49a7f227f19d7873d7acdc0cc628a6d3f54`;
its static/fake-metadata smoke checks are not runtime acceptance.

Five detailed native039 boundaries confirm queued25 low9/high0 and updater
POP, not source0 execution. The inclusive10-frame program at frame387 has
deadline397/ticks1031296; finalticks1021120 are earlier. Due remainsNone;
source0 is idle/generation0/serviced0; source19 timer-join route isNone/events0.
No source0 status8/header input, deferred timer callback or resumed waiter is
proved. Whole039 **FAILS exit1** at halfword06000800=0080,
PC03B429EE/LR16EEB/SP3C2D8/CPSR33. All2,829 detailed events fit below4096
with zero observer errors. Those JSON events are late-join evidence; trace
copies of generic passive observations cap at100. Bank restoration and IRQ
return with independently masked FIQ remain controlled fixtures, not complete
bank captures of every reset-run IRQ.
Historical038 only reaches the rejected active25 write and contains no source0
expiry proof. M3 stays partial; no callback, causal wake, startup release/Home/
settings or milestone commit follows. Full regressions/current packaging remain
deferred/not run.

## Original-reset041: scoped native timer-worker chain

The subsequent command80 tree has127 selected checks on unchanged cbb5e0c2…;
the earlier412 remain historical a75c… coverage. With the same completed038
NOR seed and original CPU reset, generation2 expires at frame397. Detailed
native status8/header/notification/final8000/POP214 observations join the exact
type2/source19 record to1003's wait owner, pending publication, native saved
frame restore/resume/next, callback CD66CB, node free and1002 poll exit.
Source0 ends idle/generation2/serviced1, queued generation2 acknowledged.
No host callback, scheduler call or guest flag write supplies those joins.

The28 timer-route events retain two incorrect passive return-site predecessor
expectations, not guest defects: B7F986 follows035C/4 and B7E27C follows
C0096C/2. Complete architectural IRQ return is not captured by this observer.
See [the exact native041 scope](native-contexts.md#original-reset-observation-041).
Whole041 still FAILS at a later frame-snapshot caller; M3 awaits production
scenario validation/current supporting IRQ contracts. Physical phase/rate,
Home and settings remain unproved.
