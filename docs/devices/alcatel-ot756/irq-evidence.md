# OT-756 interrupt inhibit and IRQ endpoint evidence

Image identity and reset mapping are recorded in [reset evidence](reset-evidence.md).
This endpoint owns OT-756 register contracts; it has no OT-715 board inheritance,
exact-PC polling shortcut, task substitution or host call to guest IRQ handlers.

## Evidence ledger

| Claim | Confidence / evidence | Source and limitations |
| --- | --- | --- |
| Gate accesses are halfwords | CONFIRMED — BINARY and NATIVE_RUN | First post-scatter diagnostic `native-bootstrap-001` stops on Thumb `LDRH` at `0x03BBA8BA`, reading `0x060028C8`; original acquire/release wrappers at `0x03C00960/968` also use `LDRH`. |
| `C8` acquires, `C0` releases, `C4` peeks | STRONG INFERENCE — BINARY | Copied ARM initializer `[0x318,0x360)` peeks at `C4`, repeatedly releases at `C0` until zero, then acquires at `C8`; source identity is raw `0x00C00318`. |
| Release returns the remaining inhibit depth | STRONG INFERENCE — BINARY | Copied outer release at `0x360` reads `C0` at `0x374`; it admits scheduling only when the returned value is zero. Nested routines bracket operations with independent acquire/release reads. |
| A counted, bounded inhibit counter supports those routines | CONFIRMED — FIXTURE for implemented policy | Original copied ARM initializer was executed in an isolated fixture with initial depths 0 and 3; both drain then acquire depth 1 and return normally. This fixture starts at a selected PC and is not a boot. |
| Acquire returns the incremented depth | TENTATIVE; virtual policy | Identified native callers discard the acquired value. This return choice is unverified hardware behavior. |
| Masks clear at `90/94`, set at `98/9C` | STRONG INFERENCE — BINARY | Thumb `0x03BB9314` clears the firmware shadow and writes its inverse to `90/94`; `0x03BB9336` sets the shadow and writes the requested bits to `98/9C`. Low/high halves are halfword stores. |
| Peripheral causes outlive masking and status reads | Device contract; virtual policy consistent with dispatcher | IRQ dispatcher masks an active source while invoking its native callback and re-enables afterward. Only the owning modeled peripheral changes its cause. Pending reads do not acknowledge it. |
| `A8/AC` expose unmasked IRQ causes | STRONG INFERENCE — BINARY | Copied IRQ dispatcher reads both halves, masks a source around native callback execution, then polls again. Exposing masked causes there would redispatch intentionally inhibited sources. |
| 28 source configuration registers use four-byte spacing | CONFIRMED — BINARY | Native `0x03BB91B0` writes halfword `descriptor & 0x3F` to `0x06002800+4*n`, `n=0..27`. Readback is supported only after initialization. |
| Deferred request `B8=2`, deassert `B8=0`, source 19 | STRONG INFERENCE — BINARY/C | Native enqueue paths and copied dispatcher correspond to these writes; installed odd pointer `0x13925` has byte-copy backing at raw `0x00FD2E80`. Actual delivery remains a separate runtime milestone. |
| Initialization control writes `A4=6` then `A4=0` | CONFIRMED — BINARY | `0x03BB91BA` and `0x03BB91BE`. These writes are accepted in order; no ready bit or pending-clear semantics are invented. |
| Selected image requests no FIQ-source selection bits | CONFIRMED — BINARY | 28 initialized descriptors at runtime `0x033CB5A8`, raw `0x00FF8F6C`, all have bit `0x40` clear. Native startup writes zero to `CC/D0` and clears the complement through `D4/D8`. |
| Nonzero `CC/D0` establishes FIQ routing | UNKNOWN | The implementation rejects nonzero selection. Clearing its dormant zero selection is represented; no FIQ-source delivery is claimed. |

Register suffixes in this table are offsets from `0x06002800`. Masked source
causes remain owned state even when `A8/AC` returns zero. The source configuration
priority/edge meanings beyond stored six-bit values are not established.

## Implementation and validation scope

`ot756.interrupts.InterruptController` implements width checking, bounded counted
inhibition, masks, owned level causes, initialized source readback and source 19's
deferred request. The initial gate depth 0 and all-masked state are **virtual
policy**, not recovered electrical reset values. The original reset immediately
writes both mask-set halves itself. Gate underflow, overflow, wrong access width,
uninitialized readback and unknown registers stop diagnostically.

IRQ eligibility tests CPSR.I independently of CPSR.F; an IRQ remains eligible with
FIQ masked. The machine must deliver an exception through low vector `0x18`, and
must arbitrate after native gate release at an instruction boundary. Computing
eligibility in this endpoint does not establish native exception delivery,
peripheral timing, scheduler dispatch or idle/wake correctness.

Snapshot validation covers gate depth, masks, configuration, cause ownership and
the initialization-control phase before changing live state. The parent machine's
state identity/version must include policy `ot756-counted-inhibit-irq-v1` when it
includes this endpoint. Unsupported FIQ selection is rejected on restoration too.

Focused validation with external `OT756_FIRMWARE` configured:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler -q tests/test_ot756_interrupts.py
```

Result at the endpoint implementation revision: **14 passed**, including four
controlled original-instruction fixtures. The outer-release fixtures retain
CPSR.F while testing IRQ eligibility before and after the actual native release.
This result does not pass M3: native
IRQ/timer delivery, initialized task frames and actual dispatch still need a
reset-to-milestone run.

## Controlled native source-19 delivery and return

**CONFIRMED — CONTROLLED ORIGINAL-INSTRUCTION IRQ FIXTURE:** the focused
batch documented in [serial evidence](serial-evidence.md) passes both cases in
`tests/test_ot756_irq_dispatch.py`, on fingerprint
`393d2494297d7f269191b838fa08c239061485877765e485695750f0b98777e7`.
It first executes original reset to the LCD boundary, then manually enters
original producer `0x03B76B1C` with an original no-op callback and test cookie.
The native stack/LR, vector, handler table and queue initialization are retained;
the host creates neither a queue record nor an exception frame.

The producer's original halfword request at `0x03B76B46` triggers arbitration
before its next POP at `0x03B76B48`. Execution reaches original vector `0x18`,
ARM entry `0x40`, the SVC dispatcher and copied Thumb handler `0x13924`.
The handler's own `B8=0` deasserts the cause, switches/drains its native queue,
and dispatches original callback `0x03B5D59E` through the original copied and
upper-ROM bridges. Native `0x214/0x218/0x2B4/0x2B8` returns to the interrupted
POP. No host handler call, return, queue mutation or scheduler substitute is used.

Both CPSR.F states pass with CPSR.I clear. Full architectural comparisons
account for the original IRQ-LR scratch value and retained IRQ/SVC SPSRs;
GPRs, SVC SP/LR, CPSR and the FIQ bank otherwise restore as expected. The
post-IRQ stopped machine saves/loads, and its restored copy independently
executes the same original POP. Causes, masks and gate nesting balance, both
queue counts clear, and NOR fields other than elapsed time remain unchanged.

This is a controlled producer/IRQ composition fixture. It establishes neither
natural reset-to-source-19 execution, timer expiry, task dispatch/wakeup nor
active-handler save/load. Those remain separate M3/M8 requirements; source-7
acknowledgement and FIQ-source routing remain unresolved.
