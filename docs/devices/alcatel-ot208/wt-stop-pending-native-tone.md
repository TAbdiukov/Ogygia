# WT stop with an independently queued native tone

The [no-SIM SOS confirmation](no-sim-sos-call.md) queues a native comfort tone
while the existing Wood MIDI player is still active. Its subsequent MIDI stop
must retain that ordinary software queue work; it must not clear the tone,
pretend the queue is drained or reset an older notification budget.

## Actual pre-store baseline

The complete `native-nosim-sos-pre-stop-20261104-161200/pre-stop.ppst` has
SHA256`c12cdedc6a6b06998f44033162b47f85567d54355d52a0fcf7a2e12ef67704d9`.
At080E90C4, CPU206898086/device470151313, the actual frame and registered
Wood player retain their existing native identity. The latest completed
programming job consumed its playback callback at cursor23. The AM state is10h,
countdown0, producer24/consumer23, and slot7 contains08184E05/0, the pending
AM_ToneOn callback. Flags45B74..7B are`0001000000000000`; the ordinary audio
configuration latch is93C after the separately captured native mute/ramp update.

Raw tonePlayOn0817CB20 calls AFE_TurnOnSpeaker0818466C, which sets45B75.
The native AM manager080D9740 dequeues a callback by storing the next consumer
atD977A, then calls it atD977C. Callback08184E04 calls080D918C before it can
OR2 into the AM state at08184E58. Thus the pending record is ordinary firmware
work, independent of the WT virtual mailbox/status convention. The standard
native queue/callback code and supplied family `tone2.c`/`am.c` corroborate
this order; runtime observations determine which steps have actually executed.

## Preserved request and queue receipts

The reusable WT owner retains its existing real pre/store/commit and bounded
seven-notification/42-read policy. The pending-tone case adds a conditional
receipt inside its already serialized pre-store record. Its immutable admission
binds the actual80-byte AM baseline, flags,93C configuration, previous playback
dequeue and native code hashes. It does not manufacture a past enqueue timestamp.
Separate append-only observations retain the real ToneOn consumer store/commit,
and, only if reached, its state store/return. No new actor field or hardware input
is introduced. Ordinary legacy drained-queue receipts retain their old shape.

The WT request records the admission digest before any virtual notification.
Later native off enqueues retain their three actual stores and their original
slot baseline. The pending tone's own consumer transition can execute normally,
without being mistaken for the seventh WT shutdown dequeue. The owner supplies
no tone status, tone completion, samples, speech or extra interrupt.

The normal archive validator checks the conditional receipt before save and
after restore. Dropped admission/consumer joins, changed source/code/typed fields
and reordered receipts reject. A partial native store/commit remains tied to its
unexecuted native commit boundary. Future completed MIDI shutdowns cannot omit
the preceding observed tone callback. No current player or freed MED buffer is
used to reconstruct an earlier request.

## Executed frontier

The immutable candidate executes the fresh twelfth WT request: seven source31
notifications, all42 exact H16 test reads, six control2 values and one control0,
plus the real native command3. The ordinary ToneOn consumer advances23→24 at
080D977A/C. Its state store has not yet executed. All old stop/start histories
and spent budgets remain intact, apart from the expected observation of this
new stop byte as retirement metadata in older owners.

`native-nosim-sos-pending-tone-pre-voice-20261104-161700/pre-voice.ppst` is a
normal complete archive, SHA256
`8a7574c7e22b5318897f4f91af57ad5be9c2cce78bf3161f52e308065fe80108`.
It stops before H16 voice-operation output80400000=1 at080D91A2,
CPU206907332/device470189149. Source hashes are unchanged. The current AM
state remains10h, the tone state receipts are still null, no839 is claimed,
and native MIDI state2 is not yet observed. Native callbacks remain20 and
frame56 is still the SOS confirmation. No additional contact was supplied.

A current-policy replay from the genuine pre-stop archive reaches this same
boundary with identical clocks, low RAM, SRAM, keypad and WT receipts. The
full archive also saves/reloads with an exact graph comparison. Its normal
creator and loader reject missing conditional history. The new focused checks
and existing WT/manager regressions are recorded separately in the frozen
manifest. The voice request, later tone state, outgoing SOS, speakerphone,
headset and speech milestones remain separate work.
