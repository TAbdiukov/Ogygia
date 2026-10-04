# OT-715 native startup animation timing

The September 27 reset capture at tick11999 does **not** establish a blocked
startup GUI. Its UI task is waiting for an ordinary message while the original
seven-frame animation has reached frame index6. A subsequent fresh reset
confirms that its timer completes normally and original firmware draws the
SIM warning. This finding concerns the supported KK188451 image; it introduces
no emulated hardware or GUI HLE.

## Saved native state

Evidence is the ignored capture
`artifacts/devices/alcatel-ot715/ot715-detection-reset-recovery/initial-summary.json`,
`initial-low-ram.bin`, and `initial-initialized-ram.bin`. The snapshot reports
47,500 native GUI stores,22,800 LCD data writes and nine changed captures.
Its final packed display digest is
`6538299a44adc08f48283d7a909d5b9c660b6b003ecbfc5a98ff2a718c0023b2`.
It remains a startup image, not a proven interactive menu.

**CONFIRMED:** UI task7 has TCB`000016E0` and saved SP`0307592C`.
Its saved stack contains the return chain `C423D3 -> DF0971 -> DC390F ->
DF0867`. Original `DC3908` loads the general UI receive handle, `DC390A`
calls `DF0968`, and `DC390E` stores the returned message. This is the outer
receive loop, not the nested `5011` service-response wait. The three deferred
queues at `030989F8`, `03098A04`, and `03098A10` have zero head/count.

The view stack at `030989E4` is `[1,2]`, with depth2 at `030989EE`.
Raw `DC2B9E..DC2BB4` reads `stack[depth-1]`, so the current top is view2.
Its descriptor at `0309DB20` contains state6, class5 and display/layout1.
The current native context pointer at `030989AC` is `0309DD74`:

| Offset | Access | Saved value | Native use |
| --- | --- | --- | --- |
| `+14` | word | `030268DC` | Current decoded animation image |
| `+18` | halfword | `6` | Zero-based animation frame index |
| `+1A` | halfword | `7` | Frame count |
| `+1C` | byte | `0` | Selects the animated path |

These widths and offsets come from raw instructions. The decompiler's
`MEMORY[0x17]`/`MEMORY[0x19]` expressions are not correct byte offsets.

## Original timer and transition

**CONFIRMED:** state6's raw dispatch range is entries28..32, from table
`03DF8F60`. In the event table at `03DF95A4` and handler table at
`03DFAD3C`, event`7A` selects `03DB4D51` (Thumb), and event`71` selects
`03DB4D93` (Thumb).

Original `DB4A92` decodes the selected frame and calls the original graphics
routine. At `DB4B1A..DB4B30` it schedules the next timer using ten times the
decoded halfword duration, timer mode3 and subtype`19`. No host rendering or
completion callback is needed for this sequence.

For the captured animated mode, `DB4D72..DB4D80` loads the frame-index
halfword, increments and stores it, then compares it with the count halfword.
When the new index is at least the count, `DB4D88..DB4D8C` calls
`DC288E(2,6)`. That routine requests class6 for view2 through the native
pending-transition table; this is not a host menu milestone. The alternative
event`71` handler requests the same transition. Successful dispatch and the
resulting screen still need runtime observation.

The saved device countdown has remaining85, frame period8 and no pending
timer cause. This is the next hardware countdown, **not a proven identity of
the animation's queued timer**. Assuming its configuration remains unchanged,
it expires on the 86th subsequent frame edge, at device tick12680. Native
software may reprogram it before then. These are emulator ticks, not recovered
wall-clock milliseconds.

## Useful passive continuation probes

Observe `DB4D50` (timer handler and context), `DB4D88` (finished-animation
branch), `DC288E` (R0=view,R1=requested class), and `DC2488` (application of
pending transitions). Record the current task, stack, context, view stack and
display digest without changing them. Continue normal time before concluding
that the startup screen is stuck.

The asynchronous ADC6 request is independently pending in the same capture;
this evidence does not establish an ADC dependency for the animation. The
later physical Select probe reaches the original UI key consumer at tick12041
and the missing key-sound resource`1708` at12042. That separate input boundary
interrupts the proposed continuation before the timer can be assessed.

## Observed completion from a fresh reset

`artifacts/devices/alcatel-ot715/ot715-board-irq-reset.log` records passive original-code probes
after the integrated ADC/board-IRQ changes. At tick12682, `DB4D50` runs with
index6/count7; `DB4D88` observes the native increment to7; `DC288E` receives
R0=2,R1=6. At12693, the native class6 entry requests `DC288E(130,8)`.
Argument130 encodes **view2 plus the explicit-state flag**, not view130:
the wrapper uses byte-sized `2*R0` to index the pending transition halfword
and puts R0 bit7 into pending bit12.

The saved `startup-timer-continuation-*` snapshot at13999 has view2 descriptor
`0309DB20 = 08 00 06 04 ...`: state8,class6,display/layout4. The original
screen says `SIM卡不存在 或无法阅读!` (SIM card absent or unreadable), with an
SOS indicator. The animation's timer, handler, pending transition, SIM query,
font rendering and LCD output all execute natively; no animation-completion
callback, event or GUI transition was fabricated. This confirms completion
of the startup animation, not general menu access. See the
[native SIM warning and key paths](ot715-sim-warning.md).

Validation for these findings was read-only inspection of saved guest RAM,
the raw firmware instructions/tables, the supplied C for semantics, and the
passive fresh-reset observations. No emulator behavior changed and no
regression tests were run for this document.
