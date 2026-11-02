# Queued analog audio-power request

## Exact captured output

`AnalogAudioPowerRequest` captures the first native queued H16
`00FF@80500208` at `080D8EAA`. It records MCU control output only and is
disabled intrinsically. It does not execute analog circuitry, stabilize power,
produce DAC samples, deliver interrupts or acknowledge a DSP request.

The complete external checkpoint is
`runs/cold-unlocked-bounded-gaps-20261103/marker-history-to-analog-audio-power-checkpoint`.
Its diagnostic SHA256 is
`468d04c58bb79c4c58fca8604aec677086eb5d050d85dc71b0f39b7aba4fc7f2`.
Matching RAM, SRAM, trace, UI observation and an authored SHERIF-word export
are present. At CPU185317338/device199631994 the pending store has
`R0=FF`, `R1=80500208`, `R3=SP=40005C14`, `R4=45B24`, `R5=45B64`,
`R6=0`, `LR=080D9785`. The prior shared configuration word is0.

All2228 captured DSP receive commands remain pending; the approved receive
provider has delivered6657 words. The guarded
[AFE start](afe-pending-audio-start-evidence.md) and
[VBI notification](vbi-pending-audio-notification-evidence.md) also remain
pending. Those software facts establish no physical audio completion, Home
acceptance or key transition.

## Primary and native evidence

**CONFIRMED primary:** the supplied MT6223 Rev2.10 printed page311 was
rendered and visually checked. `MIXED+0208`, `AFE_AAPDN_CON`, defines five
unstruck R/W control fields at bits4..0 with reset0: bias, right/left DAC and
right/left output buffer. Its prose defines0 as power down and1 as power up
and suggests the whole register value `00FF`. Bits15..5 are shaded and their
read behavior is not defined. Printed page348 describes the corresponding
power-down controls; it supplies no power-ready or stabilization status.

The documented R/W fields support retaining the authored power controls.
They do not establish the reserved bits' full-word physical readback or prove
that analog circuitry has reached a requested state. This model therefore
withholds whole-port readback after the request. It does not infer a ready
flag, self-clear, timeout, output waveform or IRQ.

**CONFIRMED raw:** `080D8E20` is a bounded register-queue consumer. It checks
producer/consumer at `45B7C/45B80`, selects one of four eight-byte records,
copies its address/value to the native stack, increments the queue consumer,
then loads the low halfword and writes it at `080D8EAA`.
The actual first queue has producer1/consumer1 after that increment, with its
retained first record `(80500208,000000FF)`. Stack `SP+10/+14` contains the
same address/value; the saved dispatcher return is `080D9785` at `SP+24`.

The supplied C `sub_D8E10`, around lines235613–235619, corroborates this
dequeue/copy/increment/write order. It is supporting evidence rather than
compiled implementation. The matching family `afe2.c` defines
`AAPDN_ALL_ON=00FF` near lines571–573 and queues the address/value near
lines2120–2124, with a comment about delaying amplifier activation. Neither
that comment nor queue consumption is treated as evidence of physical
stabilization.

**CONFIRMED raw/capture:** the caller is the audio manager's empty-CPU-queue
path at `080D9780`. Its ordinary manager state and first consumed packet are
exactly `(10,0,1,1,08184AF9,00020040)` at `45BAC`. The queue helper's
remaining branches inspect ordinary bytes `45B75`, `45B77` and `45B78`.
All are0, so it skips the deferred callback and voice/audio disable paths,
performs no further device access, and returns at `080D8F04` to `080D9784`.
The audio read at `080D8EE8` is guarded by nonzero `45B78` and is not taken.
The full remainder was inspected and executed; no further helper outputs
are silently accepted.

## Narrow owner and strict boundaries

The owner requires the exact external unlocked image and shared AFE backing,
plus real `memory_read`, `registers`, `afe_start_snapshot` and `vbi_snapshot`
callbacks. It admits only this first H16 `00FF` at the captured PC, with the
native register queue, copied item, saved caller frame, relevant operands,
ordinary audio packet/state and zero following-operation guards intact.
Live queue-helper, manager and callback bytes must match the external image.
Unrelated registers and stale local stack bytes are not pinned.

Both earlier output owners must still report the actual pending request and
their exact AFE start/read900/reassert900 and VBI0838 records. Known AFE/MIXED
configuration must match before the new request. None of those owners or
their counters is reset or completed.

The shared `80500208` backing becomes the actual authoredFF, so it cannot
remain falsely known-off0. Snapshot metadata separately identifies documented
R/W control mask1F, requested undocumented lanesE0, and unknown physical power
and readback. The generic passive AFE owner also refuses an overwrite of a
capturedFF; fallback handling cannot silently turn it back into known-off0.

All subsequent full-word reads, shutdowns, retries and reconfiguration remain
diagnostic, including after capture is disabled. Prior native zero
initialization delegates to the existing passive owner. Other ports are not
owned. There is no generalFF whitelist, new device map, status substitution,
analog engine, audio renderer, DSP result or `5800041C` acknowledgement.

## Validation

The component/native suite passes77 checks with zero skips. Tests cover
intrinsic defaults, exact width/value/PC/address/frame, queue and caller
provenance, pending predecessor records, altered code/configuration, reserved
readback, future operation retirement and passive fallback rejection.

The external regression restores the actual captured RAM/registers and starts
at its pending native store, without rewinding a queue counter or replacing
guest state. It executes the complete remaining queue helper through return
`080D9784`, observes only the singleFF output and no device read, and verifies
low RAM/SRAM, AFE/VBI request history and2228 pending DSP requests remain
unchanged. Only the shared authored configuration word changes toFF; the
native saved registers and caller stack are restored normally.

Root's three Machine checks pass with zero skips, including exact Board
routing, strict defaults, real pending predecessor binding and preserved IRQ,
RAM and DSP request state. The focused total is80 passes. External evidence
uses `OT208_UNLOCKED_FIRMWARE` and `OT208_ANALOG_AUDIO_POWER_CHECKPOINT`;
missing optional evidence skips rather than passes. No desktop or cursor
actions are used.

The broader analog/AFE/VBI/opaque-guard ten-file union passes413 checks with
zero skips in29.03 seconds. Compilation and whitespace checks pass. An
independent read-only source/primary/capture audit found no actionable issue.
These focused results do not establish physical audio, Home or key acceptance.
