# Native L1AUDIO analog-shutdown task

This record describes the read at `80500208`, PC`081842AC`, after the real
native commanded stop reached software state2. It supplies no new virtual
status, reserved-bit zero, DSP reply or hardware completion.

## Actual context

**CONFIRMED runtime, 2026-11-03:** the complete checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/known-analog-control-to-next-audio-read-checkpoint`,
diagnostic SHA-256
`e691ee1009d2144af0620c2567d9d293423eaa7901b800545500562aa18844dff`.
It stops at CPU195369829/device222031843, PC`081842AC`, SP`40007964`.
Matching ordinary RAM, SRAM, trace and authored configuration maps are external.
The image remains the exact external ALNL1 unlocked image.

The current TCB pointer at `40006594` is `296E4`. Its native task magic is
`5441534B` and its name is `L1AUDIO`. The saved return at `SP+34` is
`080E9673`: the native task event loop calls registered handlers through
`BLX R1` at `080E9670`. Its AFE handler pointer at `FBCC+1C` is `08183E09`,
the Thumb entry `08183E08` containing the current read.

Both signed output selectors at `SP+10` and `SP+14` are `FFFF` (-1).
Ordinary AM words at `45BAC` remain `(0,0,2,2)`. Object `12748` remains
state2/stop0. The current branch is native no-output shutdown work in the
L1AUDIO task; it is not an MMI key callback or another playing-stop request.

## Refresh and task delivery

**CONFIRMED raw and captures:** the earlier
[native state2 checkpoint](native-audio-stop-runtime.md) retains refresh
byte `45B75=1`; the current checkpoint has that byte0. Native frame-side
manager `080D8E20` reads it at `080D8EAE`, clears it at `080D8EB4`, and calls
`080E94C8` at `080D8EBA` with the registered AFE audio ID and event argument0.
The L1AUDIO event loop and its registered `08183E09` task handler provide the
ordinary software delivery route.

**STRONG INFERENCE:** these bracketed states and exact installed handler/caller
explain the task pass after audio stop through the native refresh event. This
record does not claim a separate traced observer hit at the event-post call.
The matching family `afe2.c:2237–2240` names the same refresh-clear/event path.
No host callback or fabricated message is required.

## Buffer shutdown before delayed DAC shutdown

**CONFIRMED raw:** in the no-output branch, `081842AC` reads one halfword from
`80500208`. Instructions `081842AE–081842B6` test only low-bit groups `0003`
and `000C`. The actual retained FF request establishes documented R/W low5
controls `001F`, so both tests are nonzero for every possible upper11 value.
The following shifts clear only low2 and the original store at `081842BC`
echoes the upper bits to the same word.

The code then prepares an ordinary register-queue record with address
`80500208` and value0. Native stores at `081842F8/081842FA` append the record,
and `08184300` advances its producer. At the captured read, this append has
**not executed**: producer/consumer `45B7C/45B80` are still1/1.

The supplied reference C `sub_1840C0:416154–416172` corroborates the masked
clear and delayed queue record. Matching family `afe2.c:2153–2166` explains
the intended software sequence: turn the output buffers off first, then queue
`AAPDN_POWER_DOWN` to turn off the DAC. This is **STRONG INFERENCE** about
software purpose, not evidence that analog circuitry executed either request.
The C is evidence only and is not compiled into the emulator.

**STRONG INFERENCE, unvisited at this checkpoint:** a later native frame-side
dequeue in `080D8E20` can write that queued0 at `080D8EAA`. It is an actual
CPU output and can be captured narrowly when it arrives. It is not a new
DSP reply or evidence of physical power-down completion.

## Reserved bits remain unknown

The supplied primary MT6223 Rev2.10 printed page311 defines five R/W power
controls for `AFE_AAPDN_CON`, with low-field reset0. It leaves bits15..5
reserved and does not establish their read value. The documented whole-register
FF write recommendation is not a reserved read-as-zero contract. See the
[original output evidence](analog-audio-power-request-evidence.md).

The present masked clear can preserve unknown upper11 while knowing the new
low5 value is `001C`. A later full MCU store0 establishes the authored output
and the documented low controls0; it does not establish physical reserved-bit
readback or a whole-word read0.

**UNKNOWN future essential behavior:** frame manager `080D8EE8` compares the
complete halfword with zero. With low5=0, unknown upper11 could make that test
either true or false. Its zero branch can request AAFE clock gating and
read/clear `80400020`, whose pending engine request must not become falsely
known-off. The earlier known-nonzero proof cannot authorize this later zero.
No new status input, RAZ inference or generic successful shutdown is justified.

## Input milestone and observers

The current MMI saved SP is `29244` and MED saved SP is `27F44`; the recorded
UI callback count remains0. Native state2 satisfies MED's existing stop-wait
condition, but this checkpoint does not show that the suspended caller has
returned or that a UI handler ran. Useful subsequent read-only boundaries are
the wait's reload `0821AE54`, taken state2 exit `0821AE84`, task-handler return
`0818437E`, queued output `080D8EAA`, and any new frame/control read.

The handler's analog-revision read at `08184372` already belongs to the
separately approved virtual revision0 policy. Its execution is still a future
observation here. Other new ports or consumers must stop diagnostically.
Physical host-key/UI acceptance remains OPEN; work remains headless and no
desktop/cursor control is used.

This evidence was cross-checked read-only against the complete current and
state2 captures, supplied raw instructions, original C and matching family
source. No guest state, device input or source behavior was changed to produce
this record.
