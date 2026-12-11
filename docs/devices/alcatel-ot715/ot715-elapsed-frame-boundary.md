# OT-715 acknowledged frame boundary

The elapsed-time pacer previously stopped before another frame edge whenever
the original frame handler was active, even after its status read acknowledged
the previous cause. This could freeze an independent timer that the same
handler awaited. The correction is OT-local: only an **unconsumed pending
frame cause** clips the next edge. Device deadlines, IRQ masks/gates and the
one-bit coalesced latch remain intact. Timer reads never advance time.

## Original instruction evidence

The copied handler at `61CC` reads halfword `06004010` at `61D4`, calls `6186`
once, and drains subsequent status reads at `61F2` until bit15 says empty.
It does not call the callback again for each drained cause. The original loop
therefore permits a new coalesced cause before the handler returns at `61F8`.

An actual interrupted boot reached:

`61CC → 6186 → 61A0/2ED88 → C0B488 → C0B4A0 → CF107E → CF1048`.

The unchanged `C0B4A0` store requests DSP power-on with `06000800=0080`.
`CF107E(64,0)` rounds to two free-counter counts; the original `CF1048` waits
until `0600D000` is strictly beyond its baseline plus two. At board phase2079,
the acknowledged handler had depth1, IRQ gate1, no pending frame cause and
elapsed debt3330. The pacer returned zero, leaving the free counter at `9986`
while the firmware awaited a value greater than `9988`.

This is a **confirmed model dependency error**, not a physical oscillator
measurement. The existing free-counter conversion and DSP power latency remain
compatibility policies; neither becomes an independent ARM frequency anchor.

## Implementation and causal validation

`ot715.pacing.bounded_board_ticks` now uses pending-cause state rather than
handler depth. The existing frame-return observer still records the committed
original POP and keeps save-state/lifecycle observations accurate.

The captured failure archive continued without guest writes, firmware patches,
forced responses or clearing the IRQ gate. One genuine pending board phase
advanced the counter `9986 → 9999`; original `CF1072` returned to `C0B4AA`,
the handler committed `61F8`, and firmware released the gate. The following
phase2081 completed its already-scheduled DSP power transition normally.

The 21 focused pacing tests passed with the external firmware. They include
the original `CF107E/CF1048` delay inside an acknowledged active handler,
original `61F2` coalesced draining, pending-cause clipping, masked IRQs, pure
timer reads, DSP deadlines and SIM byte-consumption boundaries. Captures and
machine-readable causal proof are ignored under
`artifacts/devices/alcatel-ot715/startup-scenes-current-20261005/`.

## Shutdown with an unread frame cause

A realtime-policy replay from reset with the external KK188451 image and a
held physical C contact reproduced the shutdown failure with no SIM.
At phase 17,391 the frame cause was pending, the native IRQ gate depth was
two, and the next frame edge was one board phase away. The original serial
loads at `03C1BBE0/6` read zero while the `E0 00` transfer was due at phase
17,392. The firmware exhausted its software timeout, then the original
`03CF105E/60` delay kept reading the same free-counter value at `0600D000`
until the emulator trapped. The reported `BA04` is likewise the exact
counter sample at phase 33,719, also one phase before a frame edge.

The pacer can now cross that single edge after a committed load proves
that one of those two native loops needs board time. The serial case
requires the active transfer, matching native byte count and a live timeout.
The counter case requires equal consecutive samples within the original
rollover-aware wait bounds. Both use the original Thumb instructions from
the supported image. Normal deadline limits remain in force and the
existing frame cause coalesces through the ordinary latch. The native
comparisons, timeout, IRQ gates and final power command still execute.
The elapsed phase follows the existing virtual board clock policy.

A firmware-backed regression reproduces the `BA04` trap before the fix and
now reaches the committed power-off instruction at the next phase. The
original serial loop is also checked with a CPU budget ending exactly on
the observed load and with a budget reaching its successor hook. The
fresh no-SIM replay completes the serial transfer and powers off at
`03C0B294`, phase 17,393.

## Repeated startup artwork

A separate passive fresh reset showed one original startup-score request, then
native class11/state23 reusing graphics resource25202. The SIM-presence query
had already succeeded; this run did not take the earlier pending-SIM state7.
Class11 checks required service bits `000C1D24` through original `DCA430`.
At phase8049 the missing bitmap was `00081D24`. Original service replies carried
status6 at phases8041–8048 and later status0 at9329–9352; firmware alone set
the readiness bits and advanced to Home. This localizes the repeated artwork
to native service activation, rather than a second startup audio request.
The replies are generated by **original firmware**, not an HLE status producer.
`D4DBC4` routes request5010 to `D0AA2E`; at `D0AAEC` the original byte load
checks the service record's availability field at `+0A`. Its observed
zero takes `D0AAF2`, which supplies status6 to the original5011 builder.
Native providers later call `D0B028(available=1)` and commit the `D0B044` byte
store at phases9309–9321. Their original callers include `CF9AF7`, `D02371`,
`D2D395`, `D1F19D`, `D260A1`, `D29175`, `D2F171`, `D36DBF` and `D412E1`.
The next native queries succeed. The common initialization delay remains under
investigation; no readiness bits or universally successful responses are
fabricated. This establishes the immediate producer of the second view, not
the full real-device discrepancy. The provider callbacks also require common
readiness bits `(mask & 7C) == 7C`; the captured callbacks carried `FD`.
The producer and timing of that shared notification were not witnessed in this
capture. The later [startup-readiness investigation](ot715-startup-readiness.md#late-native-readiness-producer)
follows its native provider/common-readiness producer and the separate
[Timer0 wake ordering](ot715-startup-readiness.md#timer0-domain-and-native-wake-ordering).

See [startup measurements](ot715-boot-measurement.md),
[clock constraints](ot715-clock-calibration-evidence.md) and
[native IRQ/frame device](ot715-frame-timer.md).
