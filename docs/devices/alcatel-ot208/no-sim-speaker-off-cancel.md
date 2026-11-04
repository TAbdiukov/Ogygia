# NoSIM speaker-off native UI/control cycle

This case verifies the local native outgoing UI, Cancel callback and return
to NoSIM Home with speakerphone off and the native absent-accessory baseline.
It does not establish a connected SOS call, network response, emergency-service
connection, speech or physical audio. No real call or external peer is used.

The genuine outgoing seed is
`runs/native-nosim-sos-outgoing-clean-20261104-170500/actual_native_next_frame.ppst`,
SHA256`22293f711c60ec390e4110c917af9d6685a52f76caf0d3f3bd9cc5d7e522edb1`.
The immutable V61 source waits for actual RSK-up registration`0800E319`.
It then supplies one internal contact24 press/release through the native
key driver. No speakerphone press, headset action, OS input, cursor operation
or guest patch occurs. The matrix advances26→28 edges and native callbacks
22→24; all contacts are released. An observer captures actual Cancel entry
`0800E318` at CPU208617643 rather than calling it directly.

The firmware renders Dutch “Oproep geannuleerd” in frame63. Archive
`runs/native-nosim-sos-off-cancel61-20261104/cancel_native_frame.ppst`, SHA256
`14e8417024ea418c8d6ac3727548a1eee90bddf018de35274747b634426f8b4f`,
is coherent at CPU209799770/device473934316. All21634 graph nodes restore
exactly. Speakerphone word`96012` and route selector`9807A` remain0.

## Native Home reentry

No further contact or hardware input is supplied. The same unchanged native
NoSIM setup routine reaches`0801C642` at CPU212257460/device541742793.
Both screen IDs are`36E5`; entry/exit handlers are`0801C53D`/`08021995`;
Options/SOS up handlers are`0801C259`/`08051E65`. The original setup code,
Star conversion/handler, keypad registration and IRQ mapping all match their
native evidence. The actual key ring is drained26/26, the key cache/matrix
is released, and no contact IRQ is pending. This is warm native reentry with
24 callbacks/28 edges; it is not the cold checkpoint's zero-callback case.

The rendered native128×128 canvas shows “Plaats SIM”, “Opties” and “SOS”.
Its raw SHA256 is
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.
The native RGB565 RAM, decoder, RGB bytes and PNG agree.
`runs/native-nosim-sos-off-home61-20261104/home-ready.ppst`, SHA256
`43af978710bee1d941991a109aa377aa6ae402b1139937b65da5573a491a6707`,
restores all22918 graph nodes exactly. Native22 read-only readiness guards
pass. Source/import hashes stay unchanged.

The source is `research/checked-vlb-followup61-v2-20261104/source`.
A separate bounded no-contact continuation also reaches Home pixels without
an essential hardware blocker; its normal archive is
`runs/native-nosim-sos-off-cancel-next61-20261104/next-prestore.ppst`, SHA256
`4b09dd012ff1c7329691cfcf25ba92e2fef21ffd648b8e3420699c4a1408114c`.
The predicted first-profile0 blocker was disproved in this lane: no new
coefficient request occurs. The bootstrap90 output remains the only copy,
and both first/subsequent profile ledgers remainNone. The model was not
extended for that unvisited request shape.

This establishes the NoSIM × speakerphone-off × absent-headset local native
UI/control/cancel-return cell. Connected-call and speech acceptance remain
separate. The speakerphone-on lane has distinct copy/VLB/gain evidence and
must not be inferred from this off case.

The two acceptance regressions pass with0skips in27.08s on a separate
immutable V61 source. They validate the captured native RSK/cancel path,
normal complete states, native RAM/RGB/PNG agreement, exact Home setup,
released/drained input, full save/load equivalence and256 further native
admissions without contact or coefficient changes. Set
`OT208_NOSIM_SPEAKER_OFF_CANCEL_RUN` and
`OT208_NOSIM_SPEAKER_OFF_HOME_RUN` to the corresponding capture directories,
with the external `OT208_UNLOCKED_FIRMWARE`, and run
`tests/test_ot208_no_sim_speaker_off_cycle.py` using
`-p no:cacheprovider -p no:faulthandler`. No production model file changed
for this case.
