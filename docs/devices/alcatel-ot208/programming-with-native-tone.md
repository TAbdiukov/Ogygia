# A fresh Wood program while the native tone remains active

The [native MIDI completion](native-midi-end-with-pending-tone.md) leaves the
independent comfort-tone bit2 active. The firmware next opens a new Wood player
and reaches a fresh16-word FIR copy. It has not run analog shutdown12: the
nonzero-read and low2-clear receipts remain unissued, the analog queue is
genuinely drained22/22 ending inFF, and the originalFF source still has only
its documented low five bits known. No low2 operation, queued zero, AM0 or839
is reconstructed to fit the ordinary audio path.

The clean first-FIR archive is
`native-nosim-sos-tone-native-state2-v2-20261104-163500/pre-next-fir.ppst`,
SHA256 `2c65ca323eb7ef57b437f4bd1844def8cb754e28992751a636ca4285b859c246`.
At080D97C4, CPU206921300/device470359718, the registered player12748,
Wood asset082929AC/84, native MED task/frame and full request retain their
existing identities. AM is2/0/25/25. The actual fresh-open retirement store
is080E8F50. The current MCU-authored voice control is1, operation bit0 is1,
and the ordinary configuration latch is93C after the real tone mute/ramp update.
None of these authored controls proves physical engine behavior.

The new program's first actual accepted FIR store seals a conditional receipt
inside its existing request. It binds the completed ToneOn/MIDI-off/native2
history, its own completed partial-clear actor, the wholly unissued analog
shutdown, originalFF source, full80-byte AM baseline and40-byte drained analog
queue. All earlier shutdown and zero/FF histories remain present. The ordinary
program path keeps its original receipt shape. No actor field, policy, callback
or input budget is added.

Continuous execution captures all16 original source halfwords, then the native
MED helper reads93C, writes13C, reads13C and writes93C. Its AND/OR instructions
preserve the tone mute/ramp bits3C while updating the documented sampling-rate
bits. The old900/100/900 path is unchanged. The completed MED archive is
`native-nosim-sos-program13-20261104-163600/native-med13-complete.ppst`,
SHA256 `3b210c3abe5a7eb83f62284ce93a4e4684b4b24eecc659f6d0c3c664e9a3ece1`,
at CPU206921408/device470359826. The focused23 checks pass without skips,
including normal complete-state comparisons after both native prefixes,
18 malformed-source cases, disabled delegation and three missing-seal cases.

The next genuine archive is before the operation read at0818459C,
CPU206925362/device470509220, SHA256
`5acdecad0426d664580a1e9db866eb037d1be2c7b259567e3fc8c225f6f5db5a`.
Source hashes are unchanged. That actual boundary permits the same native
operation OR1 algorithm with the known93C configuration tail. Its class and
saved-field shape stay unchanged, and the original900 path delegates to its
original algorithm. All32768 odd operation words (bit0 known1, upper15 unknown)
echo to the same port and converge after the real configuration read and register
clobber. Both stores require Board and global observations. The native final
registers are R0/R2=93C and CPSR33; no engine result or IRQ is supplied.

The32 focused FIR/MED/operation cases pass without skips, including this
exhaustive native-code proof and the installed operation/full-state roundtrip.
The final production source also passes all48 existing programming-epoch checks
without skips, including the original900 configuration path.
The completed operation archive is
`native-nosim-sos-operation13-20261104-163700/native-operation13-complete.ppst`,
SHA256 `09ef343ae1ff944b4d240444245382a8c43973f5684333006b549aedcdad5016`.
One additional installed check executes the actual838 output, compares its
complete archive, rejects a dropped first-FIR seal in a saved archive and verifies
that completed-source validation does not reread freed MED or a later analog
epoch. Retained MED/enqueue/dequeue prefixes remain strictly typed and joined.

Continuous native execution captures the one838 at08184B86 and reaches the
next precondition at081880E6. The complete pre-idle archive is
`native-nosim-sos-vbi13-to-idle-20261104-163800/pre-idle12.ppst`, SHA256
`9fe0355b53914ee68ca7fc7245ef4ab8c3c76b2e996a30d3ff1c2c3a56c0e6b1`.
At CPU206927241/device470511099, AM is12h/0/26/26; the independent tone
remains active alongside the new playback request. No new virtual idle/start
input has been supplied. Native callbacks remain20 and frame56 remains the
SOS confirmation. This is not outgoing/connected speech or speakerphone/headset
acceptance.
