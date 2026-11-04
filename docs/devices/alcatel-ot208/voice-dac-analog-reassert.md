# Same-word native13 control reassert

After the actual [call-origin MIDI stop completed](native-call-midi-completion.md),
the pending register item is genuinely consumed: cursor24/24, AM2/27:27,
flags `0001000001000000`. The original copied writer reaches080D8EAA with
R0=13h/R1=80500208 and its actual local item13h. Its clean pre-store archive
is `native-nosim-sos-native-end13-next-20261104-165500/pre-next13.ppst`, SHA256
`3169c42fb8ce1798964ccf136f6c8c04b9ca912a74ec194256a9c6ab1d16f216`.

This is a reassert of the existing commanded low5 control13h, not another
start-wait result. The voice-DAC owner validates its original24h/13h receipts,
current same command and known1Fh/unknownFFE0h masks, then retains that same
control. Both original receipt digests remain exact. There is no second
initial-publication record, new field, input credit, IRQ or physical readback.
Current AM/flags are preserved; the older first-wait AM12h/flags0 are not
substituted. Other values, changed current commands and malformed widths
remain unsupported. Ordinary supported control writes have no caller ACL.

The11 new tests and45 existing initial-route/24h-reassert checks pass together:
56 passed, zero skips. They include the real single STRH, unchanged ordinary
RAM and every prior receipt/budget, complete-state equality, source/width/mask
negatives and a synthetic no-caller-ACL/no-republication contract.

Installed unchanged execution saves the actual accepted second13h command in
`native-nosim-sos-native13-next-frame-20261104-165600/actual_second13.ppst`,
SHA256 `e3b569af0aeae881428d28965a4efce083922498bf95e8732fd86077244c53b5`,
CPU207174589/device471309135. After133 native CPU instructions, an80500208
read at080D8EE8 hits the existing analog-shutdown context guard. The current
known low13h proves nonzero, but unknown upper11 require a separately checked
native confinement path; the ordinary output above supplies no read value.
Frame58 remains the112 confirmation, and a connected SOS call is unverified.
