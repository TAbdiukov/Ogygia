# Fresh start while a native comfort tone remains active

The [thirteenth Wood programming job](programming-with-native-tone.md) completes
with AM state12h, retaining the independently queued comfort tone alongside
the new playback request. Its genuine `081880E6` archive is
`native-nosim-sos-vbi13-to-idle-20261104-163800/pre-idle12.ppst`, SHA256
`9fe0355b53914ee68ca7fc7245ef4ab8c3c76b2e996a30d3ff1c2c3a56c0e6b1`.
At CPU206927241/device470511099, the consumed AM cursor is26/26 and the
analog queue remains drained22/22 ending inFF. Shutdown12 never ran.

The existing per-request idle0/start2 convention now recognizes this source
through the actual first-FIR seal, completed16-word copy/MED93C cycle/opaque
operation/838, native ToneOn/MIDI-off/state2 history and unchangedFF authority.
It does not substitute AM10h, invent a low2 clear or create a queued zero/FF.
The actual idle admission retains the same immutable programming-source seal
inside its existing record. Original context and record shapes are unchanged
for ordinary starts. There is no new field, policy, callback or input value.

The original request/poll/first-Sleep2 engine remains responsible for credit:
one idle0 must precede an actual native pre/store/commit of1, the first poll
returns that authored1, and only a genuinely observed first sleep return can
permit a single2. Request ages and clocks are never imported or reconstructed.
Unknown analog upper bits and operation/status readback remain unknown.
The retained-source checks qualify these virtual inputs; they are not an HLE
caller-authorization list.

The first31 focused checks pass without skips, including actual idle/native
request/poll/SleepCall with complete-state restore,25 changed-source negatives,
three missing-seal cases and disabled delegation. An additional genuine
first-SleepCall negative rejects a premature reply query without spending2.
The final combined new/legacy epoch group passes100 checks without skips,
including the ordinary900/1C native wait and its original two queued outputs.
An earlier run exposed an output-only consumer reusing the program-proof
method without an idle field; the optional lookup is now explicit. That failed
run is retained, and the final group covers the corrected shared interface.
The normal archive creator/loader invokes the new retained-idle validator;
completed records avoid rereading a freed MED packet or later analog epoch.

Continuous immutable execution supplies the one idle0, observes the new MCU1,
and reaches the first native Sleep2 call at08188136,
CPU206927256/device470511114. The complete archive is
`native-nosim-sos-tone12-start-20261104-163900/first-sleep12-call.ppst`,
SHA256 `f5f2a8737c8f50d93840af61e03650d607698f9adb5b91e636cca4cace1eccaf`.
Source hashes are unchanged; underlying MCU control is1, the sleep return is
still absent and reply2 remains unused. Native callbacks remain20 and frame56
remains the SOS confirmation.

The next real boundary during that wait is H16 output80500204=1240h at
08184166. Its clean pre-store complete archive is
`native-nosim-sos-buffer-pre-20261104-164000/pre-buffer-config.ppst`,
SHA256 `25f4aeb8ea7173c438da1b0de9b0d69456bf25a0f2845bf2dd0655c2496d4982`,
CPU206931173/device470671457. Supporting this ordinary analog
buffer configuration is a separate evidence step. This prefix does not establish
an outgoing/connected call, speech, speakerphone or headset operation.
