# Native TEST SIM SOS call setup

**CONFIRMED.** Contact 8 is Send in the unlocked matrix. From the native `112`
editor, the firmware consumes its press and release and invokes the Send
release handler at `0802CC80`. The original MED producer then issues
stop-by-string message `157C`. Its six-byte parameter, copied caller frame
and preceding MED request identify the actual player. The supplied
decompiler's `sub_2CC78` corroborates the Send flow and the binary establishes
the actual callback address.

The stop completes its original seven-event sequence and native audio-off
cleanup. The analog helper records a queued halfword zero at `80500208` from
the drained register queue. The zero establishes low mask `001F`. The upper
eleven bits of the subsequent full read at `080D8EE8` remain **UNKNOWN**.

For this route, `--set voice_audio_off_policy=virtual-sim-call-idle` selects
one explicit virtual zero after the verified native store. It requires the
local TEST SIM and the unlocked interactive board. The strict profile stops
diagnostically on the full read. The selected policy retains its one input
alongside the actual queue source. The firmware then performs its own clock
gate and clears AAFEON bit 0. The opaque upper 15 bits are confined to the
same register and discarded at the native clobber gate.

The native LCD draws frame 86 with **Emergency number**, **Handsf.** and
**Cancel** in screen `2722`. The key ring is drained at 12/12. Send retains
the original 139 SIM transfers and adds four, for a total of 143.
`resume-sim-call-requested-idle-20261119/native-frame.ppst`
restores 115,692 model nodes. A read-only trace from the editor observed the
native `093B` request with `112`, `093C` parsing reply and L4-to-MMI `08FE`
message with ten local-parameter bytes `01000A00010A7E080000`. A separate
no-input replay draws “Unable to connect!” in frame 87 with ring 12/12 and
the same 14 released edges. Both softkey attempts lose that outgoing screen
before their callbacks execute. The frame and message sequence establish the
firmware's failure path. The physical cause and a working local call peer
remain open.

**CONFIRMED native transport.** A read-only replay at the native ILM send
veneers captured the cause before the L4-to-MMI release. Module 6 sends
`01F8` to module 5 with local parameter `0100080000050900`. Module 5 returns
`0270` with `0100080000007E08`. The `05B8` message from module 6 to 17
retains `087E` at offset 10. Module 17 sends `0430` to L4 with an 18-byte
local parameter. L4 consumes it at `081E0C94`, and its original code sends
the observed `08FE` to MMI. **STRONG INFERENCE.** The directions and related
family definitions identify the first pair as mobility management and radio
resource control. The family cause enumeration identifies `087E` as
`CM_MM_NO_SERVICE`. This locates the reported failure below L4.

**CONFIRMED in the executable.** The L4 connection producer at `0807CD28`
selects `08FD` and calls its own 50-byte local-parameter builder `0805E0D0`.
MMI registers the corresponding `08001845` consumer at `0800171C`. Its
normalization passes through `080324EC`. The native replay never visits the
connection producer or consumer. Connection requires a separately verified
peer and native state progression.

The finished stop gives up its queue observer at native state 2. That keeps
independent later AM producers from invoking retired stop checks. The original
stop byte remains observed for its native reopen write. Normalizing the
already detached historical MED view now copies only its two changed maps.
On the real saved programming record, median view construction fell from
454 to 1.71 microseconds over five alternating sets of 10,000, excluding
source acquisition and digest computation. For replays, set
`OT208_UNLOCKED_FIRMWARE`, `OT208_SIM_CALL_EDITOR_RUN` to the visible `112`
capture directory, and `OT208_SIM_CALL_PRE_IDLE_RUN` to the pre-read capture
directory. Both captures remain external.

## Wired accessory at the TEST SIM editor

**CONFIRMED.** From the released `112` state, one wired plug input reaches the
native debounce, bias and ADC consumers. The first native FF request follows
Bias2 in IDLE with register queue 12/12. The second follows raw400 classification
and the native bias clear in MMI with register queue 13/13. Both keep the earlier
zero/FF histories. The virtual ADC lease still owns one measured request and
getter, with physical voltage **UNKNOWN**.

Native frame 87 displays **Earphone plugged in!** with route `01/01`. The
editor retains `112`, its released ring 10/10, and all 139 card and DMA
transfers. The full capture
`native-sim-wired-editor-ff-v3-20261119/native-sim-editor-wired.ppst` restores
111,159 model nodes and hashes to
`bb96b17efb519e84b4f326a8f99c485beb235baf2574519fe11d99de7403650a`.
The popup continuation reaches a native VoiceOn request before new host keys.
Its limiter consumer at `080D91A6` uses the consumed callback alongside the
already completed editor stop. See [the retained VoiceOn evidence](headset-voice-dac-context.md).

**CONFIRMED.** The native replacement play and stop lifecycle proceeds through
the recorded MED `157A` packet and the existing wired analog output. The
firmware completes its new 16-halfword FIR programming and AM callback with
its own VoiceOn route still active. Its Send-up callback `0802CC81` executes
and drains the ring to 12/12. The external
`native-sim-wired-send-pre-select-v2-20261119/pre-select.ppst` captures the
next SELECT with SHA256
`9f8bee137a77a05a0b46b87982453575378ff9bdf9f604ba8227cb067a6d1795`.

The next native SIM logger admits its usual two discarded halfwords with the
actual scratch register R12 preserved. The pinned logger path does not touch
R12. Its old flash return value and the observed SRAM value `40001D81` yield
the same access and overwrite constraints. No physical SIM status is provided.

The subsequent `157C` stop-by-string is a separate request with the same
registered player. Its native parameter is `010006000001`. The register queue
has already consumed the new `13h` output at 16/16 by the time the producer
stops. Seven further native notifications and a separately bound analog read
complete the stop. The original earlier stop and analog-read receipts remain
in the archive.

Frame 90 shows **Emergency number**, **Handsf.** and **Cancel** with the wired
headset icon. The route is `01/01`, the key ring remains 12/12 and the card
and DMA counters agree at 143. The external
`native-sim-wired-call-stop-after-select-v3-20261119/native-outgoing.ppst`
has SHA256 `3d8c692ead7c6f252b538e2443884493d6d6354d4ccdb9f583c0213c0b8b9a6a`.

The wired continuation enters screen `2732` before either outgoing softkey
callback. A fresh channel 2 selector uses the same descriptor and the same
critical-section mask, with the firmware's separate timer snapshot in R6
changed from `0DA3` to `0DA2`. The copied helpers at `40001B50` and `40001B74`
pack, restore and account for the timer independently of the ADC selector.
The held-headset input now preserves the full native R6 in each receipt and
compares only its mask across requests. Each sample still needs the current
selector, fresh AUXEV1 and actual H16 getter.

With the headset route still active, unchanged firmware draws **Unable to
connect!** in frame 91. The no-input run keeps ring 12/12 and all 143 card
and DMA transfers. This is the native no-service result of the test image.
The first wired replays labelled Handsf. and Cancel used contacts 7 and 21,
which are Star and Hash. The unlocked matrix places the softkeys at 18 and 24.
Independent corrected replays with Handsf. on contact 18 and Cancel on
contact 24 both reach the same failure frame before either outgoing
handler runs. In each replay the ring is 12/14 and the speakerphone
field remains zero.

## Native radio state at the no-service branch

**CONFIRMED.** A replay from the released `112` state reads the native radio
context pointer at `00062B14` as `00062B20`. On `01F8`, the byte at that context
is `10h`. The original jump table at `081F0B9C` selects `081F0BD6`, which
passes cause `087E` to the original response builder at `081F01D0`. The
external `native-sim-rr-state16-20261119/pre-no-service.ppst` captures this
branch before the response is sent. Its SHA256 is
`d0461253cb4b224be89a5ee82ffe5a379bb913feda8fd6f1c280079a43a579ab`.

The connected-state path remains **UNKNOWN** on real execution. The native
table has alternate routes for other radio states. One queues the original
message before further processing. The observed local TEST SIM transactions
do not transition this radio state. The virtual peer must establish a native
call-control transition and preserve the matching network-side state for
subsequent release. Changing the displayed result would leave both unverified.
