# Native commanded audio stop reaches software state2

**CONFIRMED runtime, 2026-11-03:** the external unlocked firmware executes its
real commanded-stop end handler and writes state2 to object `12748` at
`0813D328`. The complete post-store checkpoint pauses at `0813D32A`,
CPU195362037/device221871611. This satisfies the recorded native stop-state
wait's condition. It does not establish physical DSP/audio completion, sound,
a host-key event or a visible UI transition.

## Capture and continuation scope

The controlling image is the external ALNL1 unlocked image, SHA-256
`4aa032ae600760f8f38b653b5f8ad38cd251696da97f9acd8684c6615a5dcccb`.
The complete checkpoint is
`runs/cold-unlocked-wt-stop-observer-20261103/approved-stop-to-native-state2-checkpoint`.
Its diagnostic SHA-256 is
`b789e297da4f431090fcf189b77d27577f5586afe5f79094a15e00db27cefa75`.
Matching ordinary RAM, SRAM, trace, authored-word maps, private observer state,
activation record and pre/post cleanup observations remain external.

This is a controlled continuation of the source-cold observer run. The user
separately approved the [bounded first-stop policy](virtual-wt-stop-service-proposal.md).
It was selected only after the actual native stop store and commit had been
continuously observed, at device221858119/221858120. The activation record
preserves that request and records unchanged CPU, RAM, clocks and history.
No invalidated earlier request was repaired or reconstructed.

All seven notifications and 42 exact halfword test reads use the approved
virtual convention. The first six control2 inputs make native software create
STOP `FFFE`, enter state5 and drain four native buffer slots. The CPU then
authors control3 itself. The seventh, ending-token-guarded control0 schedules
the real queued audio-off path. These values and scheduling remain explicitly
virtual; they do not establish a physical DSP protocol or notification period.

The live839 callback exposed an incorrect constructed countdown1 assumption.
The correction pins the raw `080D9048` literal and separate `45B78` byte,
requires the actual zero AM countdown, and preserves both native flag bytes.
Only the two passive guard classes were updated at that stop; the seven spent
inputs, request history, guest state and clocks were retained. See the
[corrected opaque-clear evidence](opaque-audio-off-control.md).

## Actual native store and queue cleanup

The passive observation record captures these real instruction boundaries:

| PC | CPU admissions | Device tick | Observed state |
| --- | ---: | ---: | --- |
| `081CA3AE` | 195361376 | 221870950 | Native queued AM-off wait returned; object state5, queue2/2 |
| `081CA420` | 195362022 | 221871596 | Native cleanup calls object end handler `0813D2F9` |
| `0813D328` | 195362036 | 221871610 | R4=`12748`, R6=2, object state5/stop0 before `STRB R6,[R4]` |
| `0813D32A` | 195362037 | 221871611 | Object state2/stop0 after the original byte store |

The pre/post object's 52 recorded bytes differ only at byte0, from5 to2.
Registers are unchanged across that instruction except the PC advancing by2.
Raw bytes `26 70` at `0813D328` encode that `STRB`; the next native instruction
branches to the handler epilogue. Original reference C `sub_13D868`,
lines343484–343517, corroborates state5→2. Raw execution and the actual
observations govern; the C is not compiled into the emulator.

The AM words at `45BAC` are `(0,0,2,2)`: native state zero, countdown zero,
producer2 and consumer2. The consumed entry is callback `080D97F5`, argument0.
The CPU emits the pending VBI839 output at `080D9844`, sets ordinary flag bytes
`45B77/45B78`, and executes the following masked `5800037E` clear. Its separate
opaque owner completes the real caller's register/flag clobber proof. Only
bits1:0 become known zero; upper14 remain unknown, excluded from the fully
known SHERIF map. This is not a fully known zero register or an engine result.
The native WT notification registration is retired and the synth ring is4/4.

## Budgets and remaining limits

The captured policy has one genuine stop request, seven issued/completed native
tick events, seven recorded virtual notifications and no next deadline. Its
input control sequence remains `[2,2,2,2,2,2,0]`; the trace contains exactly42
returned test-read events in the seven ordered native passes. No eighth event
is supplied.
The authoritative MCU control word is3, from the CPU's actual store. That store
also invalidates the already-spent initial reply's request, preserving its
history rather than reviving it.

All2740 captured DSP command records remain pending. The receive provider stays
at8208 words/next serial2741. AFE start, initial VBI and analog-power requests
remain pending in their owners; AFE operation control is still MCU-authored1.
Software state2 therefore does not claim physical playback, an AFE stop,
hardware acknowledgement or completion of any DSP algorithm.

The input that triggered this wait is an internal headless contact7 press.
The captured UI callback count remains0 and the visible frame remains the
native no-SIM screen36E5. There is no physical host-key/UI-transition acceptance.
Subsequent execution reaches a separate analog-control read at
`80500208`, PC`080D8EE8`; its evidence and any guarded treatment are separate
from this software-state milestone. Desktop/cursor control stays disabled.

## Validation

`tests/test_ot208_audio_stop_runtime.py` reads the complete immutable capture
and external image. It checks actual pre/post store deltas, raw instruction
bytes, one-request/seven-event provenance, queue2/2, native control3, retained
unknown bits and pending-hardware/input limits. It neither fabricates pre-RAM
nor replays CPU instructions or emits a test input.

Use `OT208_UNLOCKED_FIRMWARE` and `OT208_AUDIO_STOP_CHECKPOINT`. Missing optional
evidence skips; configured missing or incorrect artifacts fail. No skipped
check is counted as passing. The four capture checks pass with zero skips in
1.00 second using the complete checkpoint and external image. Compilation
and whitespace checks also pass.
