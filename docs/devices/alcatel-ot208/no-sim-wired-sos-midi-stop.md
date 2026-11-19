# Wired NoSIM SOS key and MIDI stop

**CONFIRMED.** The saved NoSIM Home screen recognizes the virtual headset.
Contact 24 enters the native key ring. Its first press starts a fresh MED
MIDI stop at `080E90CE`. The firmware's independent VoiceOn callback
`08184E05` has already run at AM cursor 8, following the original MIDI callback
`08184AF9` at cursor 7. The native queue has drained at 8/8 in AM state `12h`.
The register queue has drained at 9/9 after the actual halfword `13h` output.

The previous playback guard expected AM state `10h` and an authored `FFh`.
The new stop admission joins the same live player, MED frame and native
byte store with the retained standalone VoiceOn record and both native
queues. Only the existing explicit request-cycle policy supplies the seven
virtual notifications and 42 halfword reads after that fresh stop commits.
`080D9812` clears the MIDI bit, leaving AM state 2. The real cleanup skips
the `839h` notification, completes its opaque off-word clear and returns
the MIDI player to state 2.

At `080D8EE8`, the same native branch consumes a partial `13h` word. Its
known low five bits prove the whole word nonzero, and the code overwrites
the read register and flags before they can influence any other operation.
The earlier hypothesis that this stack would still contain a pending `13h`
item was disproved. RAM shows it was already drained before the MIDI stop.
The standalone admission binds the actual saved queue and VoiceOn receipt.
The physical upper 11 bits remain **UNKNOWN**. The original stop-by-string
path keeps its own native frame and item requirements.

The wired replay reaches the next native programming store at `080D97C4`,
after a real MIDI reopen. The key is released at the host matrix and its
release is still queued at 7/8. AM remains 2 with the headset route `01/01`.
The new playback has a pending `80500208/13h` item at 10/9. It remains
diagnostic before the first programming store. No SOS prompt, connected
call or speech was observed from this boundary.

The headless regression uses `OT208_UNLOCKED_FIRMWARE` and
`OT208_WIRED_NOSIM_HOME_RUN`. It replays the native key and checks the held
voice route, closed stop, exact halfword mask, released matrix, full archive
round trip and rejection of a missing native stop receipt.

## Native SOS confirmation

**CONFIRMED.** The wired continuation captures all 16 halfword FIR outputs,
the four native `93C/13C` configuration accesses, and wrapped AM enqueue and
dequeue at 9 to 10 under the original VoiceOn route. Native code reasserts
the known AFE operation bit and discards the unknown upper lanes. It then
produces `838h` after the nine verified parameter stores. No new hardware
sample or voice output is supplied by programming.

The next fresh keytone request uses the selected request-cycle policy.
Its own idle sample and start reply follow the native read, MCU store of 1,
authored poll and actual Sleep2 call and return at ticks 2668 and 2670. During
that wait, the firmware outputs `13h` at `080D8EAA` twice and the native
register ring drains at 11/11. The early prediction of one pending item and
a 10/10 return was disproved. The authority retains the original VoiceOn
receipt and known mask `001F` during those same-word native reassertions.

The actual SOS release, logical key 11 and native handler `080B24E5`, drains
the keypad ring at 8/8. Frame 38 displays **Alarmnummer bellen? / Ja / Nee**,
with the headset icon and the firmware's own `112` number. The PNG was
visually checked. The source archive `wired-nosim-sos-confirm-20261119/native-confirm.ppst`
has SHA256 `74f88ba8c0759421b2196674d6a45849b35f25367ab83788d5fc3bac6c8e17ca`
and restores all 19,690 model nodes. Its native raw frame SHA256 is
`ce07fedb13cbafb1a3a12c3db34e53715c27bd6f856080f58e68c59b240503b0`.

A headless Yes press and release reaches a separate native WT stop at
`080E90CE`. The release is queued at 9/10, AM remains `12h` and the register
queue is already drained at 11/11. This next stop needs its own producer
proof. Outgoing and connected wired calls remain open.

The history normalization now copies only the detached maps it edits.
On the replay's actual predecessor records, five alternating sets of 4,000
normalizations reduced the median from 844 to 3.70 microseconds. The
normalized values and original records compare exactly. This measurement
covers normalization alone.

## Wired outgoing screen

**CONFIRMED.** From the saved confirmation, one Yes press and release now
runs a fresh stop and a full programming and keypad-tone sequence. The
second stop inherits the same standalone VoiceOn route through the actual
previous program, drained AM ring and native register queue. Each stop has
its own seven notifications and each new keypad tone has its own bound
request and native wait. The `13h` nonzero read records the specific stop
that led to it, including each of the eight later reads in the final span.
The first read and its saved source remain in the archive.

At `0818462E`, the native microphone-bias helper reads the active `24h`
VAPDN request and ORs `20h`. It returns the same halfword to the same register.
The copied code at `40001B80` overwrites R1 with the native timer halfword.
All 1,024 possible upper-ten-bit values reached the same registers, flags,
instruction path and ordinary stores after that read in an isolated binary
test of the captured CPU and copied code. The original timer path is used by
the emulator. Its partial VAPDN authority stays at known `003F` and unknown
`FFC0`. The transient proof checks the exact MMIO echo and four native timer
stack stores. Save-state export refuses the live interval before the overwrite.

The Yes callbacks run at `08080B9D` and `08080BCD` and drain the key ring at
10/10. The original `157C` stop-by-string then carries `010006000001` on the
wired path. The corresponding local TEST SIM packet ends in `00`. The
original frame and separate parameter receipts identify the two cases. Any
physical meaning of the differing last byte is **UNKNOWN**.

Frame 41 of the wired run displays **Alarmnummer / Handsf. / Annul.** with
the headset icon and speakerphone flag zero. It retains the native wired
route bytes `01/01` and the original `112`. At CPU 206,311,585 and device
tick 493,486,592, the full external archive
`wired-nosim-sos-native-call-stop-v2-20261119/native-outgoing.ppst` restores
19,916 model nodes. Its SHA256 is
`77ce9c83aaf711a3f17ffd75f6f91dbf506597e23e4e7a9fc21fd61de4d38cf5`.
The visibly checked native RGB565 frame has SHA256
`f5b2c4e0670cdad3d98b6b2dfce3ad75b01b26d782090f2191496a20467819a3`.
The headless regression starts from external `OT208_WIRED_SOS_CONFIRM_RUN`
and exercises the key, both native stop producers, reset-safe archive
validation and the bias read's exact retirement boundary.

## Wired SOS controls and held-headset conversion

Both controls initially wait behind the next native channel-2 selector
at `08108B70`. It reuses the same descriptor and selector frame as the
original headset measurement. The native AUX state has changed from the
initial plug sequence to stable connected `01 01 00 01`. The native battery
conversion at epoch 16 follows the original headset result at epoch 15.

The selected virtual headset input now follows a verified fresh start
at the stable descriptor. Each request still needs its own native AUXEV1
and exact halfword getter. The original sample and its source are retained
in the archive. No new sample follows from a held key or elapsed host time.
The first fresh instance is epoch 17 at tick 493,551,797. The native getter
reads virtual raw 400 at tick 493,711,625. Physical voltage, ADC accuracy and
headset audio remain **UNKNOWN**.

From the outgoing archive, native Cancel renders **Oproep geannuleerd** in
frame 45 and returns to **Plaats SIM** with the headset icon in frame 46.
The ring remains drained at 12/12 and the wired route stays `01/01`.
The Home archive `wired-nosim-sos-cancel-after-control-20261119/native-home.ppst`
restores all 21,936 nodes and hashes to
`99ef140a728c6d33bc57a8a9ad675f2e9ee49c2858743337a6546afbef6d9428`.

On a separate replay, the native Handsf. release renders **Luidspreker is aan**
in frame 45. The speakerphone flag is 1, the wired selector remains present
and the route bytes become `02/01`. The ring is drained at 12/12. The rendered
frame and its cancellation counterpart were visually checked. The complete
speaker archive `wired-nosim-sos-speaker-after-control-20261119/native-speaker-rendered.ppst`
restores 20,239 nodes and hashes to
`26583359e8ff83f3e96670f6c8d3fa51171c8ba70d50926e8483a8f0a889e908`.
Its next native step requests coefficient profile 2 at `081854FC`.

## Speakerphone cancellation and wired Home return

**CONFIRMED.** The original MED copy loop publishes both 45-halfword tables
selected by its copied caller frame. The speakerphone path selects profile 2.
After Cancel, the same loop selects profile 1 to restore the wired route. Each
copy has its own ordered stores, predecessor receipt and native IIR OR8 echo.
Bit 3 is authored by the echo. The other bits retain their original authority
and physical DSP output remains **UNKNOWN**.

After the speakerphone confirmation timed out to the outgoing screen, Cancel
consumed both native key edges. Frame 50 displays **Oproep geannuleerd**.
Frame 51 shows wired **Plaats SIM** Home with route `01/01`, speakerphone flag
zero, ring 14/14 and no held contacts. The external archive
`wired-nosim-sos-speaker-home-v2-20261119/native-home.ppst` restores 24,166
model nodes. Its SHA256 is
`67c490d22851003427353a3dc3d9da72ae0bda8eaae34a98c8ba8f6048142ae7`.
The first unconsumed profile 2 store and the drained Cancel states are replay
seeds for the coefficient and Home regressions.

The profile dispatcher already validates retained history before each store.
Removing the duplicate validation from the later store handler reduced the
median saved profile 2 copy interval from about 994 to 845 ms over five
alternating pairs. Guest clocks and the coefficient receipt were identical.
