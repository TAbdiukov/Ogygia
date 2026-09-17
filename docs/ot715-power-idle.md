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

The accepted command is restricted to its verified native call site and code.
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
both commands unavailable. A real-reset integration check reaches the native
startup boundary at `0x03C257EA` after one idle request, one hardware wake and
one restore command, with real task scheduling and no test return stubs.

These tests establish emulator control-flow consistency, not physical sleep
timing, current consumption, or complete phone boot.
