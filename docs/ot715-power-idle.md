# OT-715 power-idle request and hardware wake

This compatibility boundary is local to the OT-715 machine. The original
firmware still schedules the wake timer, prepares interrupts, executes its
resume delay, releases the interrupt gate, and returns through its own
instructions. No task callback, exception return, or scheduler result is
replaced.

## Original instruction evidence

Physical/executable `0x03C0B298` is canonical `0x0320B298` in the supplied
external image. Its native sequence is:

| Address | Observed operation |
|---|---|
| `0x03C0B2B0` | Calls native timer creation through `0x03C413C0` |
| `0x03C0B2B6` | Calls the original time delay routine |
| `0x03C0B2BE` | Stores halfword `3` to `0x06004008` |
| `0x03C0B2C0..D6` | Performs native interrupt configuration and callback installation |
| `0x03C0B2DA` | Reads halfword `0x060028C8`, entering the counted interrupt gate |
| `0x03C0B2E0` | Stores halfword `2` to power control `0x06000800` |
| `0x03C0B2E2` | First successor instruction: `MOVS r1,0` |
| `0x03C0B2E6` | Calls original delay wrapper `0x03CF107E` with `r0=0x40,r1=0` |
| `0x03C0B2EA` | Reads halfword `0x060028C0`, releasing the counted interrupt gate |
| `0x03C0B2EE` | Stores halfword `1` to `0x06003000` before native return |

The register values, widths, instruction order and resume address are
**CONFIRMED** from raw bytes. Interpreting command `2` as an idle request is a
**STRONG INFERENCE** from the timer setup and surrounding interrupt/resume
sequence. Exact electrical clock gating, physical sleep latency and other
power-control command meanings remain **UNKNOWN**.

The post-wake wrapper computes `(0x40+31)>>5 = 2` and calls `0x03CF1048`.
That routine takes stable double reads of free-running `0x0600D000` until its
native threshold comparison passes. It is a timer delay, not a serial
transaction; the model does not skip it or force its comparison result.

## Model boundary

The accepted command is restricted to its verified native call sites and code.
The CPU pauses before executing its first successor instruction. Pausing and
waking do not alter registers, CPSR, PC, stack or firmware RAM. Device time
continues to advance while execution is paused.

Wake selection considers pending interrupt sources that are unmasked in the
controller. It includes both IRQ and FIQ routing and does not require CPSR
exception eligibility or a zero software gate depth. This separation is
necessary for the native sequence: the firmware enters the gate **before**
requesting idle and releases it only **after** resume. Making gate depth a
prerequisite for wake would prevent the firmware from reaching that release.

This hardware-wake policy is **TENTATIVE**. It does not bypass exception
masking: ordinary IRQ/FIQ delivery continues to obey CPSR and the counted gate.
An asserted controller-masked source does not wake the CPU. Wake resumes the
original successor rather than reissuing the power command, acknowledging an
interrupt, jumping to a callback, or manufacturing a successful return.

The boundary is enabled by the OT compatibility profile. Strict execution
retains an explicit blocker for this unmodeled power command. It has no effect
on LG hardware or on generic CPU instruction and exception semantics.

## Main task idle selection

After successful startup diagnostics, the main task calls `03C0B0DE` from
`03C25660`. Raw instructions show a returning idle policy routine, although
the C representation incorrectly marks it `noreturn`. It queries native work
and deadline predicates, tests registered callbacks, and selects among idle
levels. The path reached in the default boot chooses `r5=30`, records that
choice in byte `03080152`, writes frame control three, and installs the same
native command-four restore callback `03C0B067` through `03CEFC40`.

At `03C0B208` it reads `060028C8` to hold the interrupt gate, then writes
command two at **`03C0B20E`**. Its successor `03C0B210` sets `r1=0`; the
original `03CF107E(40, 0)` delay follows at `B214`, and `B218` reads the gate
release register. The routine returns through its original stack to the main
loop at `03C25546`. This is an idle/wake path, not the terminal shutdown
sequence `B274`/command one.

The guard accepts this second store only with its live original
`B0DE..B236` code and shared literals intact, Thumb/SVC state, command/register
operands, a held gate, `r4=060028C0`, `r5=30`, `r6=3`, nonzero `r7`, and native
cached idle choice `03080152=30`. The saved reset trace at tick 5771 exhibits
these values after executing the preceding conditions; no predicate or cached
value is replaced by the emulator. Pausing happens at successor `B210`, using
the same existing interrupt-driven wake mechanism and complete CPU-state
preservation as the earlier timer-specific idle path.

## Interrupt eligibility after wake

The first continued boot reached 1,245 native idle requests and hardware wakes
without executing command four or scheduling another task. At tick 11,999,
sources zero and one were pending and unmasked, CPSR allowed interrupts, and
the counted gate was held at depth one. The native `B218` release and subsequent
`B208` re-entry both fit inside one CPU slice. Arbitrating only after the slice
therefore missed the intervening eligible interval indefinitely. This is an
emulator scheduling defect, not evidence that the firmware ignores its timer.

The OT interrupt boundary now commits eligible outermost gate-release loads
before normal board arbitration. This includes main-idle `B218` (successor
`B21A`) and timer-specific `B2EA` (successor `B2EC`), as well as common release
helpers used outside idle. That broader scope is necessary: limiting the
boundary to idle alone allowed command-four restore to run, then encountered
the same starvation in ordinary frame-snapshot critical sections.

The mechanism is architectural OT interrupt handling, independent of the HLE
power device; see [the controller documentation](ot715-interrupts.md). It does
not acknowledge sources, call restore callbacks, or alter firmware state.
Nested controller gates, source masks and CPSR masks still govern delivery.
Only the two original pause observers belong to the power-idle device, and
both are removed when it closes.

## Interrupt-side restore command

The original helper at `0x03C0B066` issues halfword **4** to the same power
control at `0x03C0B076`. It enters nested gates, calls the same native
`0x03CF107E` delay, releases its inner gate at `0x03C0B080`, and writes frame
control `1` at `0x03C0B086`. Its later helper calls, callback removal, outer
gate release and return remain original execution.

Command `4` is retained only for this verified Thumb/SVC consumer, register
operands, and live routine/literal bytes. It is rejected while an idle request
or sleep is active. Retention does not set DSP running/ready status, complete
a frame event, invoke a callback, or change any CPU state. **CONFIRMED:** the
native store and surrounding sequence. **TENTATIVE:** the name “restore”; its
additional electrical domain effects remain **UNKNOWN**.

## Validation

`tests/test_ot715_power_idle.py` executes the original power-store and resume
sequences through the OT machine with `OT715_FIRMWARE`
pointing to the supplied external image; without it they skip. Both IRQ- and FIQ-routed pending sources
wake the CPU with CPSR masks set and the native counted gate held. The tests
check that controller-masked pending sources do not wake it, all device clocks
advance while asleep, the complete CPU snapshot stays unchanged, and wake
does not acknowledge a source. The original first successor executes once,
its native timebase delay completes, and the original C0 read releases the
gate. A quantum ending exactly after the power store is covered separately.

Other checks execute the original command-4 store and delay, verify unchanged
DSP status, and reject changed call sites, CPU state, operands, code, literal
pools, a missing counted gate, repeated requests and active-sleep restore attempts. Strict mode keeps
both commands unavailable. With the corrected clock and DSP startup devices,
normal reset no longer takes the earlier calibration retry/idle branch. A
separate bad-clock regression disables only virtual CPU scaling and verifies
the original failed comparison and subsequent native assertion loop at
`03C0B29E..B2A0`; it does not clear the DSP-ready flag to force an idle path.

These tests establish emulator control-flow consistency, not physical sleep
timing, current consumption, or complete phone boot.

`tests/test_ot715_main_idle.py` adds thirteen passing external-image checks for
the second path: the original store, IRQ/FIQ wake with gate held, a masked
source that cannot wake it, unchanged CPU state, original successor and delay,
native gate release, a quantum ending on the store, rejection of changed code,
literals, operands or cached prerequisites, and idempotent hook cleanup. Its
isolated fixture disables automatic startup-key input so unrelated keypad
activity does not supply the tested wake source.

`tests/test_ot715_idle_irq_boundary.py` checks that the original main-idle load
commits its zero return before IRQ/FIQ entry at `B21A`, with no device tick
between eligibility observation and exception entry and no pending-source
acknowledgement. A separate default-profile real-reset check pairs an eligible
native gate-load completion with the original IRQ entry at the same PC and
device tick, then follows the original handler/context restoration until the
native scheduler installs another task in supervisor mode. It verifies the
pending cause survives exception entry, the original load/vector/code bytes
are unchanged, and actual timer/scheduler milestones were reached. It supplies
no forced pending interrupt, handler, task-ready flag, or replacement instruction.

The earlier integration assertion additionally required default startup to
select power command2 within 8000 ticks. That was coupled to old board/startup
behavior rather than the gate/IRQ boundary: the current firmware can remain
in its native running choice20 and continue handling physical menu input.
Changing the test to a short physical power press was investigated separately;
it reached a legitimate shutdown path and unmodeled DSP0129, so that attempted
fixture was discarded. The integration check retains its original 8000-tick
maximum while testing the gate/IRQ/scheduler contract directly. The two
isolated idle IRQ/FIQ cases and separate power-command lifecycle tests remain
unchanged; no production idle behavior was adjusted to satisfy a test.

Final focused validation with the external firmware: all three cases in
`test_ot715_idle_irq_boundary.py` passed in 10.48 seconds, with no skips.
Protected NOR backing data from offset `000F0000` onward remains unchanged;
writable settings sectors and temporary flash bus overlays are excluded from
that protected-code assertion.
