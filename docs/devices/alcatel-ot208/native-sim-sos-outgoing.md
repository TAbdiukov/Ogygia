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
