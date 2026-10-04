# OT-715 interrupt and timer evidence

The devices are local to `ot715.interrupts` and `ot715.timers`; neither changes
LG hardware nor replaces the firmware dispatcher. Evidence below uses the
external raw image SHA-256
`00028ebf54a5b7dca4ae4d20336d89c74f2f7c354f36f3f19a381c79ac285462`.
Canonical addresses are `0x03000000 + file_offset`; the observed executable
alias adds `0x00A00000`. Low vector addresses come from file offset `0x200000`;
other low routines are copied by the native bootstrap, with their original
file/canonical addresses given where relevant below.

## Interrupt controller

| Register | Implemented behavior | Evidence/confidence |
|---|---|---|
| `0x06002800 + 4*n` | 28 halfword configuration registers; low six bits retained | CONFIRMED stores in `0x032EFBD0..0x032EFC32` |
| `0x06002890/94` | Write-one mask clear, low/high halves | CONFIRMED original unmask helper `0x032EFD34`; low IRQ exit `0x238/240` |
| `0x06002898/9C` | Write-one mask set, low/high halves | CONFIRMED original mask helper `0x032EFD56`; low IRQ nesting `0x1EC/1F4` |
| `0x060028A8/AC` | Unmasked IRQ pending halves, non-destructive reads | CONFIRMED halfword reads `0xD0/D4`, repeated `0x244/248`; filtering is STRONG INFERENCE from the dispatch loop and nesting masks |
| `0x060028B8` | Exact halfword `2` asserts software source 19; `0` deasserts it | STRONG INFERENCE from original queue writers, source-19 handler installation and handler acknowledgement; other values/store widths stop |
| `0x060028C8` | Increment interrupt-inhibit nesting depth | STRONG INFERENCE from low `0x344` and enter helper `0x03200940` |
| `0x060028C0` | Decrement inhibit depth, return remaining depth | STRONG INFERENCE from low `0x374..37C`, which only reschedules when the returned value is zero |
| `0x060028C4` | Read inhibit depth without changing it | STRONG INFERENCE from low `0x324..340`, which drains C4/C0 until zero |
| `0x060028CC/D0`, `D4/D8` | Retain per-source qualifier set/clear writes | CONFIRMED accesses in `0x032EFC20..30`; qualifier meaning UNKNOWN, so it has no invented electrical effect |

Reset starts masked as a conservative local power-on policy. The original reset
immediately masks both halves itself at `0x03C005B8/5C4`. Peripheral lines retain
their state while masked. A peripheral acknowledges its own condition through
`clear_irq`/`set_line`; pending-register reads and arbitrary writes never clear
sources. The established software-trigger register is the local exception
described below. The original handler determines priority and nesting from its tables;
the host does not invoke handlers or perform RTOS scheduling.

Machine delivery tries FIQ first, then IRQ if FIQ was not CPU-eligible. A pending
FIQ masked by CPSR.F cannot block an IRQ permitted by CPSR.I. The independent
machine-loop regression `tests/test_ot715_irq_delivery.py` exercises all four
mask combinations with simultaneous real controller lines and the generic CPU;
it also verifies that exception entry does not acknowledge either device.

Source configuration bit `0x20` routes a source to FIQ (**STRONG INFERENCE**).
The actual low IRQ source-selection sequence at `0xDC..1B4` excludes source 22;
the default source-22 configuration is `0x3F`, whereas every normal IRQ has
bit 5 clear. The timer1 conversion path explicitly writes `0x20` to its source
configuration `0x06002858`. Low FIQ at `0x46C` calls the pointer at `0x35AB0`;
timer1 users install that pointer in `0x0350C188`. FIQ sources are excluded from
the normal pending halves and exposed separately as `fiq_pending/fiq_asserted`.

The C8/C0 return values were initially modeled as a binary gate. Real boot then
stopped at ARM PC `0x328` reading C4 (`artifacts/devices/alcatel-ot715/ot715-boot-02/summary.json`).
The binary established the counted protocol above, including post-decrement
status needed for outermost rescheduling. This was corrected before continuing
boot. Saturation at zero is a **TENTATIVE** underflow policy; hardware counter
width and overflow behavior remain **UNKNOWN**. Overflow stops explicitly.
Whether the gate inhibits FIQ as well as IRQ remains **TENTATIVE**; currently it
inhibits both. No source identification is inferred from the gate return value.

Unrecognized controller reads stop unless the same register was previously
written and can be returned as shadow state. Unknown writes are retained and
traced. All confirmed guest register transactions are 16-bit on four-byte
spacing. Byte-lane accesses preserve adjacent bytes; word reads zero-extend the
halfword, a provisional bus-width convenience rather than new silicon evidence.

## Free-running time source

The original Thumb routine `0x03237994` reads three halfwords at
`0x0600D000/4/8` and computes `(high << 17) + (middle << 1) + (low >> 15)`.
`0x032379B0` instead computes `(high << 27) + (middle << 11) + (low >> 5)`.
These identify consecutive low/middle/high counter limbs (**CONFIRMED**),
independent of the decompiler's types. The backend retains three 16-bit limbs;
the physical width of the highest limb is **UNKNOWN**.

Consecutive reads must stay stable between explicit time advances. Both getters
retry if a repeated low-halfword read differs. The delay function
`0x03237A5A..7A98` also uses stable double reads and explicitly handles 16-bit
wrap. The C representation incorrectly reduces one wrap path to an infinite
loop; the binary contains the working read-and-compare loop. Advancing once per
MMIO read would prevent either path from completing.

`Timers.advance(ticks)` advances deterministic abstract peripheral ticks. These
are neither ARM cycles nor the scheduler frequency. The millisecond conversion
at `0x032379CC` supports a 32,768 Hz counter interpretation (**STRONG INFERENCE**),
but no CPU-cycle conversion or physical scheduler tick rate is claimed. The
machine owns when to advance time; a debugger read does not consume ticks.

Words `D00C/10/14` are written as a future absolute value in `0x032376EC` using
the same representation, followed by a write to `D018`. The model retains these
alarm-like values and control `D01C`, but their interrupt/completion behavior is
**UNKNOWN** and is not synthesized.

## Three timer blocks

`0x0350FAB8..FB1E` initializes bases `0x06009000`, `0x06009100`, `0x06009200`,
masks sources **21, 22, 23**, installs handlers at `0x41980/84/88`, then unmasks
those same sources. Raw instruction immediates and literal pointers establish
the mapping (**CONFIRMED**). The installed runtime handlers are
`0x03C25B49`, `0x03C25C21`, `0x03C25C55` respectively. This does not establish
which source ultimately drives the kernel's normal scheduler cadence.

| Offset | Implemented behavior | Evidence/confidence |
|---|---|---|
| `+0` | Control shadow; bit 7 starts counting; bits `0x0800/0x4000` enable comparator A/B | STRONG INFERENCE from initialization, arming, and handlers |
| `+4` | Latched A/B match status bits 1/2 | CONFIRMED handler tests; latching/clearing details TENTATIVE |
| `+8` | Reload/terminal count | `0xFFFF` initialization CONFIRMED; generalized reload interpretation TENTATIVE |
| `+C` | Down-counting 16-bit counter | STRONG INFERENCE: original arming routines use `counter - delay` |
| `+10/+14` | A/B compare targets | CONFIRMED arming and handler accesses |

The original timer0 arming path `0x0350FB6A` writes `counter - delay` to `+10`
then enables `0x0800`; `0x0350FC72` writes `counter - 3*delay` to `+14` and
enables `0x4000`. Timer2 does the corresponding writes at `0x0350FD00/FD62`.
One deterministic timer decrement per `advance` tick is a **TENTATIVE** policy.
Prescaler/clock-select fields are retained but not interpreted. Timer1 external
conversion/capture mode remains **UNKNOWN**.

A comparison sets only its timer's pending source. Reading status does not
discard another condition. Reprogramming a comparator or disabling it clears its
latched status (**TENTATIVE**, based on the actual handler acknowledgement
patterns). Timer0 either disables or reprograms the fired comparator, timer1
increments both targets, and timer2 disables the fired comparator. No invented
write-one-to-clear status protocol is added; writes to status or the counter
currently stop for investigation. Masked events remain pending in the controller.

This is a causal timer model, not a free-running synthetic scheduler IRQ.
Boot must program/enable a timer and unmask its source before delivery. A device
test firing an IRQ is not evidence that boot reached `FIRST_TIMER_IRQ`.

## Validation

`tests/test_ot715_interrupts_timers.py` covers pending/masking, nested masks,
source bounds, FIQ separation, counted inhibit, retained unknown writes, stable
counter reads/carry, both comparators of all three timers, rearm/disable,
pending preservation, and explicit unsupported status writes. With
`OT715_FIRMWARE` set, it also executes the original mask/unmask helpers, original
delay routine on ordinary and wrapping counters, and low kernel gate entry/exit.
These focused original-routine tests create their own test CPU/state and do not
claim reset-to-scheduler integration. Without the environment variable these
external-firmware tests skip.

`tests/test_ot715_irq_firmware.py` additionally executes the complete unmodified
low IRQ vector/dispatcher/exception return from the external image, interrupted
from both ARM and Thumb state. Synthetic guest setup instructions populate a
controlled handler table, software masks, banked IRQ stack and comparator
registers. Both timer0/source21 and timer2/source23 expire; source23 stays masked.
The real dispatcher observes pending high halves `[0x20, 0]`, chooses source21,
sets/restores nesting masks, calls the test handler and restores the interrupted
registers, CPSR, PC and SP exactly. The tiny synthetic handler reads the real
timer model's status and disables its comparator through `STRH`; it does not
clear controller pending directly. Source23 remains pending afterward.

The harness deliberately sets the kernel scheduling guard to omit the outermost
reschedule call. It proves compatibility of the device protocol and CPU with the
original IRQ instructions, including preservation of masked pending events; it
does not establish cold-boot timer delivery, native scheduler progress, or
historical electrical timer acknowledgement semantics. Both cases pass with the
external reference image; neither embeds firmware in the repository.

## Software deferred-work interrupt

Actual frame-countdown expiry entered the original source-zero handler, queued
work, and then executed `STRH 2,[0x060028B8]` at low PC `0x0000666C`. Retaining
that write as an inert shadow left the native callback wait at `0x03C253B2`
spinning. The binary establishes the missing causal connection:

- Low initializer `0x00006670` (canonical `0x0350D7F8`, raw file `0x50D7F8`)
  masks `1<<19`, stores handler pointer `0x000064E9` at `0x4192C+0x4C`, then
  unmasks `1<<19`. The immediate shift and table index agree on source **19**.
- Low queue helper `0x00006642` (canonical `0x0350D7CA`) appends a twelve-byte
  work record and writes halfword `2` to `B8` at `0x666C`. Other original
  enqueue helpers at `0x658A`, `0x66B4` and `0x66EC` use the same value/register.
- Low handler `0x000064E8` (canonical `0x0350D670`) immediately writes halfword
  **zero** to `B8` at `0x64EE`, then processes the original pending-work state,
  callbacks and double-buffered queue. This is an explicit acknowledgement;
  pending-register reads and CPU exception entry do not replace it.

The model therefore treats this exact register as one software interrupt line.
Value `2` is not an IRQ source bitmap and does not raise source 1. Repeated
assertions coalesce at the controller; firmware owns queue counts and dispatch.
Normal source masking, inhibit depth, priority selection and exception return
continue to apply. A subsequent native write of zero clears only source 19,
leaving other pending peripherals intact. A fresh read is still unknown; after
an established write, harmless shadow readback returns the retained value.
Unobserved store values, byte stores, word stores and upper-lane stores stop
without changing either line or shadow. Additional software-control bits and
electrical trigger details remain **UNKNOWN**.

`tests/test_ot715_software_irq.py` verifies masked and gated pending retention,
coalescing, non-destructive reads, acknowledgement, and strict unknown stores.
Its external-image harness executes the original source-19 initializer and
request helper, complete low IRQ dispatcher, original deferred-work handler,
and exception return from both ARM and Thumb. The only synthetic callback
records its argument in test RAM; the original instructions call it and clear
the pending callback pointer. The interrupted CPU state is restored exactly.
That isolated harness suppresses unrelated RTOS rescheduling with an explicit
test guard, as the timer harness does above.

A separate real-reset regression observes the original `B8=0` acknowledgement
and stops only when native execution reaches `0x03C253B8` after its timer
callback wait. It uses the real task queues, scheduler, frame/countdown device,
software interrupt, and callback; no scheduling guard or return replacement is
installed. Frame timing details are documented separately from this controller.

## Outermost gate release and instruction boundaries

Arbitrating only after a whole CPU slice can miss an interrupt indefinitely:
the original idle path releases `C0` at `03C0B218`, then loops and acquires `C8`
again before the slice ends. A default reset reached 1,245 idle/wake cycles with
pending sources zero/one, enabled CPU interrupts and no native restore command.
Observing just the two idle release successors permitted restore, but the same
problem then appeared in ordinary critical sections around frame snapshots.

**CONFIRMED:** the common Thumb release helper is `03C00948..94C`; `94A` loads
the halfword at `060028C0` and `94C` returns. Low interworking thunk `2EC98`
targets this helper through literal `2ECA4=03C00949`. The original low ARM
kernel also releases at `374` before checking its returned count at `378`.
All seventeen release sites retained in the early trace use unsigned LDRH
with immediate offset zero and no writeback, including cases where destination
and base are the same register. The gate's counted semantics remain the
**STRONG INFERENCE** described above.

`ot715.irq_boundary.IRQBoundary` handles that established load form locally to
the OT machine, whether or not HLE peripherals are enabled. If a running CPU
is about to perform an outermost `C0` read and already has a controller-unmasked,
CPSR-eligible IRQ/FIQ, the board stops the load **before** accessing the device.
Unicorn cancels an MMIO load when its read callback stops execution; therefore
this first attempt does not decrement the gate, consume a bus read, or commit
a guest register. Outside the callback, the board runs exactly one unchanged
native instruction with deferral disabled. It verifies the single real bus
read, gate decrement `1→0`, zero load result, unchanged CPSR/other registers and
architectural successor PC, then uses ordinary exception arbitration.

No device time advances between these operations. The usual single device
advance follows the shortened CPU slice; no exact remaining instruction budget
or physical interrupt latency is claimed. This is not host emulation of an ARM
load: the backend executes its original bytes. It installs no global instruction
hook, does not patch instructions or invoke a handler, and does not acknowledge
any pending source. FIQ priority and the masked-FIQ/unmasked-IRQ fallback remain
the existing CPU/controller rules. Debugger reads are not deferred. Unsupported
eligible widths, offsets, writeback, PC targets or instruction forms stop
explicitly before touching the controller.

`tests/test_ot715_irq_boundary.py` exercises the backend transaction, aliases of
base/destination registers, cached blocks, instruction-budget edges, masks and
strict unsupported forms. `tests/test_ot715_idle_irq_boundary.py` additionally
executes original main-idle instructions and checks IRQ/FIQ entry at `B21A`,
after the load has committed and before any extra timer tick. Its full-reset
regression requires the native vector, restore callback and later task-context
installation; no test handler or forced ready flag substitutes for that path.
