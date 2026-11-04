# Standalone native queued13 output

The [standalone voice-DAC24](standalone-voice-dac-route.md) path executes its
ordinary [microphone](afe-headset-microphone-config.md) and
[resistor-routing](afe-headset-resistor-config.md) configuration writes, then
the original queue consumer reaches80500208/13h. Its clean pre-store archive
is `native-headset-standalone-vac1-to13-20261104-171800/pre-standalone-queued13.ppst`,
SHA256 `d7c64a68e482184b67660bb2ad5eaef309baa4e036ec3224aed95d62d79b3d00`,
CPU209823310/device366029061, PC080D8EAA. The full110020-node state restores
exactly, with immutable source changes empty and no new contacts or inputs.

The real copied writer has R0=13h, R1=80500208, R3/SP40005C14, R4=45B24,
R5=45B64, R6=0 and LR080D9785. Its captured frame retains the consumed local
item `(80500208,13h,45BAC,1,580002A4,080D9785)` and the copied dispatcher
return40003255. The queue is6/6, exactly the first24 receipt's queue with its
pending item consumed; AM remains12h/0/4/4. This records actual final native
queue state, without claiming observation of an invented intermediate history.

The explicit standalone13 proof contains the same
`native-standalone-voice-dac-route-v1` identity as the first24 receipt, its
route hash, actual pre-output analog hash, clocks, full registers/frame,
register/AM queue data and native code hashes. It contains no Stop, Tone,
Wood or Sleep fields. Existing NoSIM dictionaries and all first24 fields
remain unchanged. The producer, copied writer, queue and consumer proof are
CPU-output provenance requirements, not an HLE caller permission list.

Only the real H16 store can append the existing dedicated analog authority
receipt. Its actual command is13h; documented low5 bits become representative13h,
known mask1Fh, upper11 unknown maskFFE0h. Every previous FF/partial1Ch/zero/FF
record remains intact. No new actor field, nullable-field meaning, policy,
schema, input value or budget is introduced. The existing Analog publication
method is unchanged and invokes the explicit tagged record checker.

Retained validation joins the published record back to its original route,
consumed queue and actual source hashes. It validates historical ownership
when later metadata/control views append, without rereading an expired frame
or demanding that a later current analog word remain13h forever. Ordinary
same-word reassertion still requires the current known13h control. Neither
port supplies physical analog readback, status, IRQs, samples or completion.

The101 configured checks pass without skips:26 new standalone13 checks,
32 previous standalone24 checks,34 original NoSIM route checks and nine older
foreign-bias ownership checks. They cover the actual installed STRH and
complete-state restore, all old analog receipts, changed source/queue/frame/
width/clock negatives, retained-publication corruption and later-metadata
lifetime. Synthetic corruption/lifetime views remain unit evidence, not new
native execution or physical behavior.

The separate native replay executes that one STRH and saves
`native-headset-standalone13-20261104-171900/actual-standalone13.ppst`,
SHA256 `ba8cab7723034126ef865dc9f3b101adb4231d93073c5b40fb99762d86810f81`,
CPU209823311/device366029062. All110030 graph nodes restore exactly. Bounded
no-contact execution then lets the previous "Earphone plugged in!" popup
return naturally to the existing `*` editor, Save/Clear, frame60. Its normal
boundary archive `next-native-frame-after13.ppst` has SHA256
`8cb558e77ad15e1860eb9196e862378c11204b6092e453a08be0c190a1cda828`,
CPU211363465/device400408224, with110052 nodes restored exactly.

The inspected native image changes14678 pixels from the popup; final RGB
SHA256 is `1415307c9997440fe662b1dc83e86a816e985f5434fc9eba772b9913f6e35507`.
The captured profile selects virtual-card and headset raw400. The four old
End/Star contact edges, two native callbacks and released matrix remain the
same. This is popup return after the audio control requests, not a new Star
input, physical headset/audio acceptance or a call connection. The source
manifest is unchanged. A separate capture-integrity case passes with the
26 earlier tests explicitly deselected.
