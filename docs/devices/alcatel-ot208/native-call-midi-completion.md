# Actual native MIDI completion for the call-origin stop

After the [owned opaque cleanup](audio-off-call-origin-stop.md), unchanged
firmware reaches0813D328 with R4=12748, R6=2, LR081CA423 and the player state5.
The actual byte store changes only low-RAM12748 from5 to2. Its commit at
0813D32A is CPU207172637/device471151534. The complete archive is
`native-nosim-sos-native-end13-next-20261104-165500/native-call-state2.ppst`,
SHA256 `5ccfcf748d44891e673efe58d2f6b31da1a4e1141d1bc10a50bd5095215b3790`.

This completion requires the original sealed call-stop producer, seven spent
notifications, actual own enqueue/dequeue and fresh partial-clear publication
for that request. The retained validator joins its own completed opaque actor,
both real store observations and the closed register/flags gate. It avoids
expired MED/frame reads and bounded recent-log dependence after completion.
The ordinary and earlier pending-ToneOn completion paths are unchanged.
No839 or AM0 is invented: AM remains2 with cursor27/27. Unknown upper14 of
5800037E remain unknown, and the generic partial-clear count is10.

The14 focused checks pass without skips, covering the original byte store,
exact RAM/SRAM delta, complete-state restore, missing own-clear creator
negatives and changed native commit/publication queries. The18 original
pending-ToneOn completion checks also pass without skips. No new contact,
DSP input, timing value or serialized field is added.

Continuing from the real state2 archive finally lets the already queued second
13h item reach its original writer. The clean pre-store is
`pre-next13.ppst` in the same run, SHA256
`3169c42fb8ce1798964ccf136f6c8c04b9ca912a74ec194256a9c6ab1d16f216`,
CPU207174588/device471309134 at080D8EAA. Its actual register queue is24/24.
This remains a new ordinary-output boundary, separate from completion above.
Native callback count22 and frame58 remain the112 confirmation. Software
MIDI-stop completion is not a physical audio result, an outgoing-call screen
or a connected SOS call.
