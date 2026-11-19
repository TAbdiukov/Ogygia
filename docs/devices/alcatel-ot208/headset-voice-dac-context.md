# NoSIM headset VoiceOn callback and VAPDN24

The NoSIM virtual-headset path reaches a real `8050010C=24h` CPU command after
the connected-headset popup, native profile1 coefficient copy and its VLB tail.
This is a passive R/W control request. It supplies no voice-engine samples,
physical readback, ADC input, DSP completion, IRQ or connected call. HLE remains
globally default-allow; this change validates the native command's retained
ownership and callback data.

The clean pre-store archive is
`runs/native-nosim-headset-pre-vapdn24-v2-07af-20261104/pre-vapdn24.ppst`, SHA256
`7957d65ff6182d7a9686fa2a7904e54f52c64ad447d5c3f9d5cb9faa9cdd1627`.
It stops before `0818425E: STRH R5,[R3,#C]`, with R5=24h/R3=80500100,
CPU202328073/device454991488. All19510 graph nodes restore exactly. The source
is the immutable checked07af NoSIM-headset continuation, with unchanged source
hashes. One host plug event, Bias20h/20h/0 and the single raw400 conversion/getter
are retained. No further contacts or accessory actions occur.

The existing standalone identity expected the saved VoiceOn frame
`(0,08184E05,4,4,45BAC,080D977F)`. The actual native AM producer/consumer is8/8;
its already captured callback frame is
`(0,08184E05,8,4,45BAC,080D977F)`, SHA256
`0b97e85fc5dec66cecad3f556b365665991f9afb6ff089e28cb702d9d78b2670`.
The register queue is9/8 with a real pending `80500208/13h` item. The current
AM state is12h and the actual L1AUDIO task/frame owns the producer.

Raw `080D976A..080D977C` masks the AM consumer to select its eight-slot queue,
loads callback R1 and argument R0, increments the consumer into R2, then executes
`BLX R1`. `08184E04` pushes R0..R4/LR. The pinned `080D918C` VAFEON routine
preserves R3/R4, whose actual values are also retained in the voice request.
Thus the saved R2 is the consumed cursor8; inherited R3 remains4. Treating both
as a literal4 incorrectly rejected this real callback. Related-family
`l1audio/am.c:1601..1603` dequeues a queue function and calls its data argument;
`l1audio/afe2.c:1873..1877` identifies the AFE event handler's L1Audio task context.
These references support the native transport. The exact executed binary and
captured source records determine the actual register/frame values.

The identity now derives the expected saved frame from the validated consumed
callback/argument and consumer, the captured voice-request R3/R4, and the pinned
BLX return. It compares that expected frame with the existing actual limiter
frame seal. Missing or changed retained history still rejects. No frame, request,
timestamp or callback is reconstructed into the model. Later validation uses
owned records and never rereads an expired live callback frame.

The original consumer4 standalone24 frame derives the same bytes and identity
hashes as before. Original standalone13 and MIDI-backed record shapes are
unchanged. There are no new instance fields, callbacks, source keys, profile
choices or state-schema requirements. Unrelated traffic keeps its existing
early return before source snapshots. Native execution and regression results
are recorded with the frozen acceptance bundle.

The actual STRH reaches CPU202328074/device454991489/PC08184260. Its normal
archive in `runs/native-nosim-headset-voice24-20261105/after-voice24.ppst` has
SHA256`77615c32beb506c7ad6f0d8d62d178832e42bb0f1a8cd7f11a45005eb2b5d341`;
all19517 graph nodes restore exactly. Ordinary RAM/SRAM, Bias3, analog FF,
VAFEON/limiter, headset, ADC and key histories stay unchanged. The firmware
then consumes the already queued13h through its original writer and the
existing partial authority, retaining known1F/unknownFFE0.

With no new input, native Home-ready0801C642 is observed at
CPU203672982/device489249559. The following native full Home frame34 displays
**Plaats SIM / Opties / SOS** and the headset icon. At
CPU203673087/device489249664 the complete archive
`runs/native-nosim-headset-voice24-20261105/next-boundary.ppst` has SHA256
`9f5beaaae8b040701c2123be81b297ed2d9cf049338ebd4043a6531e5ba5a5df`;
all19540 nodes restore exactly, with unchanged source hashes. Native RGB565
source59CE0 hashes to
`68e4367c78d4919b2f142f32391de543c7e1a123bfeffc2fe750cac30008daf0`;
decoded RGB hashes to
`06c8cc8320e4427a03fd9066df7a94e0ed5a4fa3a7911f1e2f0e2a66443bc44a`.
The PNG was visually checked. Home screen36E5, its entry/exit801C53D/8021995,
LSK801C259 and SOS RSK8051E65 are all registered natively. Driver ring6/6 is
drained; native key count5 and8released matrix edges are unchanged. The
speakerphone word remains0, card state remains absent, and the one completed
plug still has exactly one400 publication/getter. This accepts a stable wired
NoSIM starting point; outgoing SOS, connection and speech remain separate.

Validation on the immutable checked NoSIM source passes84cases with one
optional capture fixture skipped in186.35s. That omitted original SIM
popup-return fixture then passes separately with0skips in2.81s (26other cases
deselected); it is not included in the84passing count. The unchanged MIDI-backed route suite passes
34cases with0skips in3.40s. The new native fixture is selected by
`OT208_HEADSET_VOICE24_RUN`; wired Home uses`OT208_WIRED_NOSIM_HOME_RUN`.
Both require the external image in`OT208_UNLOCKED_FIRMWARE` and normal complete
archives. No reference binary, NVRAM or runtime capture is committed.

The source-bound wired Home acceptance passes separately with0skips in23.05s
(14other cases deselected). It checks native pixels against RAM and decoded
PNG, the headset icon's exact frame bytes, native screen/handlers, released
driver/matrix state, full normal archive restore and matched256-instruction
no-input continuations. The production helper is byte-identical across all
these immutable test sources; no validation comparator or retained history is
relaxed.

## TEST SIM editor continuation

**CONFIRMED.** The accessory popup on the TEST SIM path queues an independent
VoiceOn after the previous editor sound has already reached native state 2.
The older shutdown consumed AM cursor 10. At `080D977A`, the actual dispatcher
advances from cursor 11 to 12 with callback `08184E05` and argument zero. It
invokes the callback and writes H16 `VAFEON` bit 0 before reading `580003B6`
at `080D91A6`. The same native OR1 echo and clobber prove that its upper 15
bits stay unknown. A later retired stop cannot substitute for the recorded
original dequeue. No request or hardware reply is created from elapsed time.

The preserved external `native-sim-wired-voice-gate-20261119/voice-echo-closed.ppst`
restores the exact machine graph. The subsequent native route reaches AM
state `12h` and the original queued analog output `13h`. The popup returns
control to the `112` editor, with the coded Send handler and key ring 10/10.
On Send, the next native MED packet is `157A`. The old wired NoSIM `157C`
receipt does not describe that request.

The 36-byte packet names the Wood MIDI asset while the previous editor tone
still owns registered player `127D8`. Its dispatch frame selects the native
replacement path through `081B6761`. The new stop runs seven notifications
and the native state 2 commit while the independent VoiceOn bit stays active.
The retained audio-off archive validates the wired callback frame and stop
identity even after the player byte is written by a later request.
