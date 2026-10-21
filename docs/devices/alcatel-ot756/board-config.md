# OT-756 additional stored configuration

This evidence concerns the supported external image SHA-256
`fd8c990a491fc1b084562bb95c89dd8454ce49de795f5e6c398f3d847e7da880`.
These bounded endpoints retain native configuration. They generate no waveform,
ready bit, peripheral reply, interrupt or task completion.

## Single-word duty/control configuration

**CONFIRMED — BINARY:** original Thumb code accesses `0x0600D800` only as a
halfword in the recovered routines. Its software-visible fields are:

| Bits | Original consumption |
| --- | --- |
| 6:0 | Seven-bit comparison bound |
| 7 | Separate flag from resource `0x1B0A` byte 9 bit 7 |
| 14:8 | Seven-bit compared value written by the native setter/ramp |
| 15 | Enable bit explicitly written by native software |

Setter `0x03B706EC` writes `(old & 0x80FF) | (argument << 8)`.
Control routine `0x03B7069C` sets bit 15 when the compared value is nonzero.
If that value is zero or exceeds the bound, original instructions perform a
delay and clear requested clock 11. An over-bound value therefore leaves the
stored enable bit set while disabling the requested clock. The endpoint must
retain that native result; it does not normalize enable or advance time on reads.

Native initializer `0x03B4B854` consumes actual resource `0x1B0A` at
runtime `0x02FFE72A`, raw `0x7FE72A`, length 10. Byte 9 is `0x40`, providing
bound 64 and flag zero. It retains native validation, writes and clock policy.
A PWM/duty-output interpretation is **STRONG INFERENCE — BINARY** from the
percentage/ramp consumers. Physical waveform, polarity, frequency and pin wiring
remain **UNKNOWN**.

`PwmConfig` policy `ot756-stored-pwm-config-uint16-v3` owns this word and
`0x06008800`, `0x06008804`, `0x06008808`, `0x0600880C`. Each retains a complete
unsigned halfword, including bits whose physical effects are unknown. Initial
zero and this storage behavior are **virtual policy**, not recovered factory
values or a waveform implementation. Known words can be read or written from
any caller or CPU mode without a requested-clock prerequisite. Native software
still performs its comparisons, masks and clock requests. Access itself changes
only storage and diagnostic counts; it supplies no time, IRQ, readiness or
visible brightness.

The supported image, typed component ownership, halfword width, exact five-word
address set, uint16 values and complete owned write transaction remain checked.
Foreign leases or unfinished host assists reject. Saved state keeps the same
fields with exact integer keys and values; the state adapter declares the older
v2 policy as a bounded compatibility input. Stored configuration survives clock
clear until reset.

The external-image selection `general-pwm-debug-focused-20261021-018` passed
170 checks with zero failures/errors/skips: PWM56, signal/pin80 and debug34 in
one batch. PWM coverage includes complete uint16 values, absent requested
clocks, arbitrary caller context, a controlled native STRH/LDRH pair, own versus
foreign write leases and ordinary save/load/reset. The selected sources/tests
stayed unchanged; the report's overall tree-change flag records concurrent edits
to two unrelated test files. The report and exact file-pin note are documented
in [debug output](debug-channel.md). This is selected validation, not a full
regression or physical PWM evidence.

Historically v2 required original caller/routine identity, Thumb SVC and clock
11 for this word (clock 6 for the earlier bank), and restricted some stored bits.
Those were access restrictions, not additional hardware results; v3 removes
them. Earlier observations and selected results remain historical evidence.

## Current stored board policy

Board v9 follows [general service availability](hle-availability.md). Known
reset/platform/clock configuration words, E000 fields and0810 use full halfword
storage with virtual zero reset/readback. Pin mode C0 retains any uint16 word.
The8058 display pin remains write-only and accepts any uint16 store; reset
removes its retained key. No current caller, CPU mode, original BL or copied
wrapper identity is an admission rule for these stored fields. Supported image,
width, typed values and nonconflicting bus ownership remain required.
Clock set/clear records requests only; no ready bit or device completion follows.
Power/IRQ/timer/mailbox command and status owners retain their own protocols.

Selected017 passes137 checks;018 separately passes170 PWM/debug/signal checks.
Older v5/v8 descriptions below preserve the historical investigation and its
binary evidence; their caller restrictions are superseded by v9.

## Pin-mode configuration

**CONFIRMED — BINARY:** halfword reads at `0x03B4B900` and `0x03B4B922`
test whether low three bits of `0x060080C0` equal 4. Otherwise original code
writes 6 at `0x03B4B90C` during initialization, or 3 at `0x03B4B92E` during
cleanup. Literal references elsewhere compute different addresses and do not
authorize a readable aperture.

The independent stored `signal_pin_mode` starts at zero as **virtual policy**.
Only those exact read sites and store/value pairs are accepted, with complete
original code/literal and Thumb SVC/image guards. A requested-clock-11 guard
would be incorrect here: original duty control can clear that clock before
reaching the pin. Physical reset mode, alternate mode 4 and electrical effect
remain **UNKNOWN**. Board policy changes reject older incompatible states before
live replacement; the state graph retains the separate mode field.

## Write-only display pin configuration

**CONFIRMED — BINARY:** `0x03B48716` writes halfword 3 to `0x06008058`
before selecting the original display resource/callback. Native display wrappers
also write 3 at `0x03BBAF7C` and `0x03BBAFA2`. The copied transfer wrapper
additionally writes `0x8003` at `0x00013BFC` and 3 at `0x00013C3A`. Its complete
code and literals occupy `[0x00013B8C,0x00013C50)`, backed by the original raw
file interval `[0xFD30E8,0xFD31AC)`. These are explicit scatter-copy extents.
The endpoint accepts only those five exact site/value pairs, the supported image
and Thumb SVC. It verifies complete original routines and their address literals;
the two copied sites additionally require the active low-memory remap and full
current copied-wrapper byte identity. Stale copied code cannot authorize a write.
The register has no synthesized reset value: it enters stored configuration only
after a guest write. Its saved value must be integer 3 or `0x8003`; reset removes it.

This register remains write-only. In particular, the initialized pin-bank
readback rule excludes it. Adjacent addresses and other transfer-code contexts
remain unsupported. Transfer wrappers
provide a **STRONG INFERENCE — BINARY** of a display/bus role, but the electrical
meaning of bit 15 and physical pin wiring are **UNKNOWN**. Recording this store
neither chooses an LCD identity nor acknowledges a transfer.

## Native clock-selector readback

**CONFIRMED — BINARY:** halfword read `0x03BBAEA4` in the complete original
routine `[0x03BBAE9C,0x03BBAEBA)` consumes `0x06000000` after native profile
code initializes that configuration. It extracts bits 4 through 6 and interworks
through the original Thumb/ARM bridges to an ARM halfword store at
`0x0600200C`. The endpoint returns the existing stored word unchanged; an absent
initial write is diagnostic. Other read sites remain unsupported.

Controlled original instructions with stored word `0x0646` (selector 4) write
`0x04A8` for argument 0 and `0x0454` for argument 1. These are original bus
configuration choices, without a hardware-ready bit or host timing completion.
The physical bus timing represented by these fields remains **UNKNOWN**.

Board policy `ot756-bounded-config-virtual-revision-clock-pin-v5` covers the
separate pin mode, bounded write-only pin key and clock-selector consumer.
Version 5 adds the two original copied-wrapper stores and their lifetime guards.
Its compatibility identity is independent of PWM policy v2. Native allocation,
resource getters, display callbacks and interworking remain guest instructions.

## Execution coverage

Controlled original routine fixtures confirm field retention, both native
clock decisions and the over-bound enable/clock distinction. They enter the
tested routine explicitly and do not establish boot or scheduler execution.

The separate original-reset run `hle-signal-config-resume/` uses source latch
16, held startup contact and 32 virtual raw ticks per returned CPU opportunity.
It reaches native startup admission, then performs the D800/C0 configuration.
Native D800 becomes `0x40`; the combined configuration endpoint records 20 reads
and eight writes. The run stops at the next strict halfword store to
`0x06008058`, value 3, PC `0x03B48716`, LR `0x03B3E601`, SP `0x2A3C`,
CPSR `0x33`. Its source fingerprint is
`3733f298891cf62b5bad8107556192e3b5babe9bbbf4379d5e3dad01acc940ef`.
This advances M2 investigation, without passing Home, dispatch, LCD or settings.
The original instruction/register evidence remains ignored under
`hle-investigation/d800-pin-config-evidence.json`.

The later original-reset run `hle-display-pin-resume/` uses the same explicit
input/time policy and passes those configuration operations, the display pin
stores and the native clock-selector/ARM-store path. It reaches the first LCD
probe attempt: halfword write 0 to `0x02400000` at PC `0x03BBAF5E`,
LR `0x03BBAFAD`, SP `0x2A14`, CPSR `0x33`, after 1,449 quanta and
1,439,794 pre-instruction entries. The strict stop reports exit 1; it is not an
LCD, Home or completed-boot pass. The run's executable/test fingerprint is
`02c651cb2ab7a7c09d521ab087562c39aa915d008e69afd061ff983685676dd9`.
The original instruction evidence remains ignored under
`hle-investigation/pin8058-clock-selector-evidence.json`.

On that source tree, this focused check passed **162 tests** with the external
image configured, including 11 controlled original-instruction fixtures:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_signal_config.py tests/test_ot756_pwm.py tests/test_ot756_clock_control.py tests/test_ot756_machine.py::test_strict_board_preserves_width_and_never_uses_write_as_ready
```

No full suite was run for these additions. A separate 40-case archive/lifecycle
subset passed on the prior D800/C0 tree, before the display-pin/clock-read changes;
that result is not coverage of a later executable tree.

The copied-wrapper extension passed **32 focused tests**, with 49 unrelated
signal-file cases deselected, in 0.92 seconds. This includes five controlled
original instruction fragments: the three upper-ROM stores and the two copied
stores. The copied fixtures execute original LDR/MOV/STRH bytes with controlled
entry/register context; they do not establish a reset, transfer or pixel result.
Other cases reject wrong site/value pairs, remap lifetime, mode, access width,
image and any changed wrapper body/literal bytes. The focused command was:

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:faulthandler tests/test_ot756_signal_config.py -k 'display_pin or copied_pin'
```

The exact checked file hashes, external image identity and JUnit output are
recorded under ignored `hle-investigation/copied8058-draft/`. No full suite was run.
