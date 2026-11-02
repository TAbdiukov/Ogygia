# One known-nonzero analog-control read

## Actual blocker and request provenance

The approved seven WT stop notifications have executed through native CIRQ,
HISR, task and queued audio-frame cleanup. The CPU has performed its own
state5→2 store at `0813D328/0813D32A`. This is software progress, not physical
DSP or analog completion.

The next complete external checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/native-state2-to-analog-control-read-checkpoint`,
diagnostic SHA256
`372132a9d049007999dfc3b88b7923fc198c2c9a4aa2ad786b0dcba1046bc9a2`.
It contains matching ordinary RAM/SRAM, authored configuration/SHERIF maps,
trace and bounded WT-owner history. At CPU195367248/device222029262 the native
instruction is halfword read `80500208` at `080D8EE8`, `SP=40005C14`.

**CONFIRMED runtime:** the actual shared control request remainsFF. The
[analog output owner](analog-audio-power-request-evidence.md) still records
its exact first queued FF request at `080D8EAA`. AFE start remains pending1;
the seven-input WT owner retains native control3, pending VBI839 output and
observed native state2. No owner history or pending hardware request is reset.

The ordinary flags at `45B74..45B7B` are `00 00 00 00 01 00 00 00`:
refresh and voice-off flags are0, while the audio-clock-off request at45B78
is1. AM words remain `(0,0,2,2)`, with the original two consumed packets.
The separate queued-register producer/consumer are1/1.

## What is known about the read

**CONFIRMED primary:** supplied MT6223 Rev2.10 printed page311 defines
`AFE_AAPDN_CON` low5 bits as R/W power controls. The actual FF write therefore
establishes the authored control fields1F. Bits15..5 are reserved and their
readback remains **UNKNOWN**. These control fields do not report physical
power readiness, analog stabilization, DSP activity or samples.

The earlier output owner correctly withheld general whole-word readback.
This exact later consumer needs less information: every halfword whose low5
bits are1F is nonzero. Zero extension by LDRH also makes every such value
positive as a32-bit operand. Thus native `CMP R1,0` always produces the same
NZCV and its BNE always takes the same branch, for all2048 possible upper-bit
combinations. A full value, reserved read-as-zero convention or physical
completion input is unnecessary.

**CONFIRMED raw:** the supported path is:

`080D8EE8` read → `080D8EEA` compare → `080D8EEC` taken BNE →
`080D8F02` restore stack → `080D8F04` pop caller registers →
`080D9784` overwriteR1 with ordinary AM state0 →
`080D9786` overwriteR0/NZCV → `080D9788` compare known AM state →
`080D978A` clobber gate before the caller's branch.

There is no store or further MMIO access on this path. The zero/off branch,
including its `80400020` read/clear, is skipped. Supplied reference C
`sub_D8E10`, lines235633–235642, corroborates this conditional shape; it is
supporting evidence and is not compiled into the emulator.

## Narrow implementation

`OpaqueAnalogAudioPowerRead` is intrinsically disabled. It requires the exact
external unlocked image, actual pending-output snapshots, actual shared FF,
ordinary native memory and registers. It returns the representative1F with
known mask001F and unknown maskFFE0 only for this first halfword read at the
actual PC/frame. The shared authored backing staysFF. No reserved bit becomes
known and no whole-port value is claimed.

Guards require the consumed native packets, separate request flags and register
queue; pending analog/AFE requests; all seven WT events and the actual native
state2/control3/VBI839 records; exact helper/manager code; copied frame caller
and ARM thunk. The saved helper return is `SP+24=080D9785`, and the copied
parent return is `SP+44=40003255`. Unrelated interrupted registers are captured
at admission and retained through the short sequence, rather than fixed to
values from another task or frame.

All eight continuation boundaries recheck the native code, entire saved frame,
registers, NZCV, ordinary context and pending-output identity. Any store while
the representative is live is diagnostic. At the gate R1 is known0, R0 is
known1 and CPSR is60000033 for every reserved-bit combination; no opaque value
survives into ordinary memory or the caller's branch.

Before the captured analog/WT phase exists, the owner delegates without reading
RAM or registers. Startup's existing known-zero configuration path retains its
owner. After this one admission, later reads delegate to the original pending
analog owner's retirement guard and remain diagnostic, including after this
opaque owner is disabled. Zero/reconfigured requests and other native callers
do not receive this behavior.

**UNKNOWN and unsupported:** full reserved-bit readback, physical power
state, a later zero comparison after a native power-off request, repeated
reads, new DSP notifications and the AFE20 off branch. In particular, known
low5=0 would not determine whether a complete halfword is zero; this proof
must not be generalized to supply that zero.

## Validation

The new component/native suite passes50 checks with zero skips in2.08 seconds.
It covers exact types/widths/PC/frame, altered native/context/parent provenance,
early disabled/unready delegation, unexpected stores, bad clobber steps,
future retirement and image identity.

The actual-capture regression executes the original read and complete clobber
path without guest patches, callback substitutions or extra hardware values.
Only that halfword read occurs; ordinary RAM/SRAM, shared FF and all predecessor
records remain unchanged. An exhaustive native test separately executes all
2048 reserved-bit representatives and proves the identical path and final
register/NZCV outcome with no stores. This is an uncertainty-liveness proof,
not measured physical readback.

Tests use `OT208_UNLOCKED_FIRMWARE` and
`OT208_ANALOG_CONTROL_READ_CHECKPOINT`; missing external evidence skips rather
than passes. This slice establishes neither physical audio nor host-key/UI
acceptance. No desktop or live-runtime input is used by its preparation.

## Board integration and actual continuation

Four additional Board checks bind the real pending-request owners and restore
the actual captured parent metadata for an isolated nine-instruction replay.
The read precedes the old full-word retirement guard, arms the exclusive
instruction/write observer, then retires after the caller clobbers. Future
reads still reach the old diagnostic guard; wrong widths mutate no backing
or exclusive state. The configured component/Board/predecessor/WT/state2 union
passes168 checks without skips in25.84 seconds. An initial trace-only test
expectation omitted the ordinary access log; correcting that assertion changes
no emulator behavior.

Controlled actual execution now completes this same masked read and clobber
path, keeping shared FF and exactly seven spent notifications. It then stops
at a different essential read of80500208, PC081842AC/CPU195,369,829, before any
native UI-key callback. Complete external checkpoint
`known-analog-control-to-next-audio-read-checkpoint` in the same source-cold
run has diagnostic SHA256
`e691ee1009d2144af0620c2567d9d293423eaa7901b800545500562aa18844dff`.
That later same-word clear/queued request remains a separate strict boundary;
this completed one-read provider supplies nothing further.
