# OT-715 offline DSP power and frame snapshots

`ot715.dsp.DspControl` supplies a bounded offline hardware
boundary. It preserves the original revision check, power commands, polling,
snapshot copy and return instructions. It does not execute DSP code, supply
radio service or claim a measured frame frequency. The OT-715 machine enables
the responses only with `factory_resource_fallback`, enabled by default.
`--no-factory-resource-fallback` selects strict mode, which retains known
writes but stops on unknown device responses. LG W5200 does not use this device.

## Evidence from the original instructions

Addresses are executed aliases unless stated otherwise. The supplied raw
KK188451 image is authoritative; the C representation loses details of the
copied low-memory code and must not substitute for its actual instructions.

| Register | Native evidence | Confidence |
| --- | --- | --- |
| `0600403C`, read16 | `03C258FE` compares the value with `1043`, stored in literal `03C25B24`; the matching path sets `03084DF9` to one and polls frame phase | CONFIRMED comparison; the actual installed revision is UNKNOWN |
| `06000800`, write16 | `03C258BC` writes `0080` then polls status bit zero set; patch paths at `03C25974` and `03C259D0` write `0040` then poll that bit clear | STRONG INFERENCE: domain enable/disable commands |
| `06000804`, read16 | Bit zero is the acknowledgment consumed by those command loops; `03C0B28A` waits for bit one clear after command `0010` | CONFIRMED polling polarities; physical domain identities UNKNOWN |
| `06000800`, write16 `0010`/`0020` | `03C0B400`/`03C0B42C` issue the command, delay, store zero/one to `03080157`, and return | CONFIRMED native pair; separate domain disable/enable is STRONG INFERENCE |
| `06000814`, read/write16 | The power-up path reads it, clears bits zero and two with `FFFA`, and writes it back; a patch path writes four | CONFIRMED storage/RMW behavior; physical bit meanings UNKNOWN |
| `06006048`, write16 | The copied snapshot routine writes one before polling and zero after validity | CONFIRMED request/release sequence |
| `06006028`, read16 | The copied routine waits for bit 15, extracts bits 14:12 as a byte, and stores bits 11:0 as a halfword | CONFIRMED layout and width; physical counter interpretation remains an inference |
| `06006004`, then `06006000`, read16 | Copied getter `000056D4` loads the high halfword at `000056D8`, the low halfword at `000056DA`, then combines them into a u32 | CONFIRMED access order, width and composition; physical rate and rollover behavior UNKNOWN |

Boot also writes `0014` to `06000800` before its first revision read. The model
retains this known early configuration without inferring a power transition.
The later auxiliary serial initializer `03CF081C` writes `0200` and `0100`
around its C300-bank setup. Standalone helpers `03CF09A8` and `03CF09C2` issue
the same strobes, execute the original delay routine, then read the IRQ bank.
These two commands are retained separately from the DSP handshake: they do not
alter status bit zero, cancel a pending DSP transition or manufacture auxiliary
completion. Their physical domain effects remain **UNKNOWN**. Other control
values stop explicitly. Native-helper tests verify both commands and their real
delay, including unchanged NOR bytes.

`03C41550` is a Thumb-to-ARM veneer, not the snapshot implementation: `BX PC`
switches state, then ARM `LDR ip,[pc]` / `BX ip` uses the literal `00005439`.
After original boot copies the low-memory code, bytes at `00005438` match raw
file offset `0050C5C0` (canonical `0350C5C0`). This was checked against a live
boot memory capture. Its relevant instructions are:

```text
00005446  STRH 1 -> 06006048
0000544A  LDRH   <- 06006028
0000544C  LSR #15; retry while zero
00005452  STRH 0 -> 06006048
00005454  extract bits 14:12
0000545C  STRB phase -> destination+0
0000545E  STRH low12 -> destination+2
```

The surrounding callers retry snapshots when the returned phase is zero or
seven. Nearby arithmetic involving 13, 26 and 51 is consistent with GSM frame
and multiframe counters, but this identification is **TENTATIVE**. Returning a
constant successful phase would conceal the request and time dependencies.

The original reset also copies getter `000056D4` from raw file offset
`0050C85C`. Its literal at `00005718` is `06006040`; the code subtracts `40`
and reads `[base+4]` followed by `[base]`. The native shifts/OR form the return
value; the emulator does not replace that getter. The register pair is exposed
as `FRAME_COUNTER_HIGH` and `FRAME_COUNTER_LOW`.

The provided `1302` HLE resource has bit seven clear. The original branch at
`03C2592C` therefore omits the optional DSP patch download. No DSP upload is
reported as successful and no native function return is replaced. Another
revision consumer accepts `1043` or `20C3`; this model selects only the former,
which is the revision expressly handled by the boot initializer.

## Explicit offline behavior

`offline=False` is the standalone default. Unknown revision, status and frame
responses trap in that mode. Already written control/configuration halfwords
can be read back; those shadows do not create a completion.

The compatibility model exposes revision `1043`, an initially stopped power domain
and configuration reset zero. These are **TENTATIVE HLE profile choices**, not
recovered factory or electrical reset values. Command `0080` schedules status
bit zero becoming one; command `0040` schedules it becoming zero. Status bit one
belongs to the separate command pair described below; higher bits remain locally
clear and their meanings are unsupported. Reads do not
advance time. The default delay is two abstract device ticks. Overlapping
power requests stop instead of silently discarding an in-flight transition.

A frame request clears validity and schedules one snapshot. After the default
one-tick delay, the model samples an advancing abstract timebase at that
deadline, packs the three-bit phase and twelve-bit counter, and sets bit 15.
The snapshot stays unchanged until release. Release clears validity; release
before completion cancels the pending snapshot. A second request before
release stops. The timebase runs independently of the DSP power acknowledgment,
since the first native phase poll occurs before the later power-enable command.

For `phase_ticks=1`, each abstract tick advances one phase, and eight phases
advance the twelve-bit counter once. Sampling the scheduled deadline makes
bulk and split advancement produce the same result. These ratios have no
established relationship to an oscillator, GSM timeslot or real elapsed time.
The machine's coarse execution quantum also limits timing fidelity. The
initial revision/frame path can proceed through its original loop without
claiming a physical frequency, DSP initialization or network functionality.

The free-running u32 counter uses the same abstract domain:
`floor(ticks / phase_ticks / 8) modulo 2^32`. Reading either halfword does not
advance time, request a snapshot, or alter the power state. Its lower twelve
bits agree with a phase snapshot's counter at the snapshot's deadline; later
time advances the free-running value while the requested snapshot remains
latched. The 32-bit wrap and this clock relationship are **TENTATIVE HLE
choices**, not measurements of physical hardware. No separate high/low-read
latch is inferred. The native getter is tested within one execution quantum;
physical cross-rollover atomicity remains unknown.

Only the listed exact halfword registers are routed. Adjacent registers, other
widths, unrecognized commands and writes to response registers stop. Existing
timer, serial and board-register ownership is unchanged. Trace category `dsp`
records requests, scheduled completions, phase/counter values and releases;
`snapshot()` exposes pending deadlines and transaction counts.

## Validation and remaining boundaries

The initial validation passed seven focused unit tests in `tests/test_ot715_dsp.py`. They covered strict
mode, supported revision, delayed power acknowledgment, request/valid/release,
phase-zero/seven retries, native configuration RMW, split/bulk timing and
rejected overlaps/unknown accesses. An eighth test, enabled by external
`OT715_FIRMWARE`, boots the original reset path and reaches the initializer's
return site `03C25A48`. It verifies revision flag `03084DF9=1`, one complete
request/snapshot/release transaction, the native destination stores, the copied
routine's original bytes, and unchanged NOR/executable bytes. All eight passed
with the supplied external image. The external test skips when that path is
not supplied; it is not counted as a passing firmware check in that case.

The corresponding standalone native continuation encountered the next unknown
read at `03C027E8`: halfword `0600B004`, at abstract time 1998. At this checkpoint
power control was still `0014` and no power-enable transition had been
requested. Thus the native revision/frame path is exercised, while the later
`0080` power-up path is currently covered by device tests only. Subsequent boot
progress belongs in [runtime discoveries](../lg-w5200/runtime-discoveries.md).

Unresolved questions include the actual device revision, all physical clock
rates, other power domains and status bits, reset values, counter rollover
semantics beyond the consumed bit fields, frame interrupts, and DSP execution.
Any later native dependency on these requires new evidence and a narrow model;
this module supplies no broad ready/success fallback.

The subsequent frame-counter coverage checks complete-frame advancement for
three phase durations, repeated reads without elapsed time, low-to-high carry,
u32 wrap, agreement with the independently latched snapshot, strict-mode reads,
exact halfword accesses and rejected writes. An external-image test boots to
`MILESTONE_OS_BOOTSTRAP`, checks that reset copied the original getter and
literal, and executes it at five counter values through the 32-bit wrap. The
observed bus sequence is exactly high/read16 then low/read16; native R0 contains
the combined value and all NOR bytes remain unchanged.

The expanded DSP test file passed 18 tests with the external image. Without
`OT715_FIRMWARE`, 14 unit tests pass and four external checks skip.

## Auxiliary domain and native shutdown polling

The original Thumb routines `03C0B3F6` and `03C0B422` enter the IRQ gate,
write `0010` or `0020` at `03C0B400`/`03C0B42C`, execute
`03CF107E(64, 0)`, release the gate, and store zero or one respectively to
`03080157`. Both return normally. The delay computes `ceil(64 / 32) = 2`
then waits until the stable-read timebase has passed that target. Thus command
`0010` cannot mean an immediate ARM CPU halt.

The distinct shutdown routine `03C0B274` writes `0010` at `03C0B27E`, delays,
then repeatedly reads `06000804` at `03C0B28A` until bit one clears. Only then
does it write `0001` at `03C0B292` and self-loop at `03C0B294`. The clear
polarity is **CONFIRMED**. Treating `0020` as enabling the same domain and
asserting bit one is **STRONG INFERENCE** from the paired helper and cache.
The electrical domain identity and physical latency remain **UNKNOWN**.

In the default OT compatibility profile, these two commands schedule an
independent `aux_power_running` transition. Initial state stopped and the
default `aux_power_ticks=2` are **TENTATIVE HLE choices**. Before the deadline,
status retains the previous state; a disable request for an already stopped
domain does not manufacture a busy bit. Reads never advance time. A second
request to the same domain before completion traps without changing state.
Concurrent DSP bit-zero requests and frame snapshots retain their own state
and deadlines, as do the separately retained serial strobes `0100`/`0200`.
Early combined bootstrap command `0014` retains its previous limited behavior.

Trace events `aux_power_request` and `aux_power_complete` expose the target,
deadline and completion under the existing `dsp` category. The snapshot includes
pending auxiliary state and its completed transaction count. Strict mode rejects
the commands. Terminal command `0001` was unimplemented at this historical
auxiliary-power checkpoint. The later [native shutdown policy](ot715-shutdown.md)
admits it only after the original owned final transaction and bounded counter
wait. No guest shutdown reason is bypassed, and the auxiliary-power tests alone
do not establish successful GUI boot or shutdown.

`tests/test_ot715_aux_power.py` covers delayed status, independent transactions,
read-only polling, bulk/split advancement, stopped-domain requests, overlap
rejection, access widths and strict terminal behavior. External-image tests
execute both complete native helpers and prove normal returns, cache stores,
real delays, balanced gates and unchanged NOR. A separate native shutdown test
starts the domain active and lengthens its transition beyond the firmware's
fixed delay: original instructions repeatedly observe bit one set, then clear,
before reaching the still-strict `0001` command. The new file and existing DSP
suite together pass 37 tests with the external image.
