# Native ToneOn return and the remaining tone bit

The no-SIM SOS prompt's independently queued ToneOn now executes its actual
state write. The earlier pending-tone observer compared its saved Thumb return
with `080D977D`. Raw `080D977C` is `BLX R1`, so its saved return is
`080D977F`. The dequeue commit observation remains at `080D977C`, before that
call. Only this saved-frame check changed; all existing receipts and budgets
retain their original form.

The failed original-source continuation is retained in
`native-nosim-sos-limiter-to-off-20261104-163000`. Its complete limiter-gate
archive has SHA256
`e1734dbee173d7f2a38fc1ebc712546a0b5859d73617b636512771855bbd3fd6`.
The actual saved frame contains `45BAC,080D977F` at `SP+16`. No failed-store
history was imported to continue it.

An immutable source replay from the genuine pre-limiter archive executes the
unchanged limiter and ToneOn instructions. At `08184E58`, the firmware writes
AM state `12h`; the observed return at `08184E5A` is CPU206907345,
device470189162. Its complete archive is
`native-nosim-sos-limiter-to-off-v2-20261104-163100/tone-state-return.ppst`,
SHA256 `d4ab131c40379b2f0a52d218c3aa9146e35d909e06c4bb21f8765b54fc59cbc6`.
The focused three checks cover native execution and exact full-state restore,
plus rejection of two deliberately malformed saved-return fixtures.

The same continuous run next consumes the real MIDI-off callback at cursor25.
Its native mask clears bit10h and retains AM state2 for the independent tone.
The firmware consequently skips the839 output and AFE clock-off helper.
At `080D9856`, CPU206910673/device470349091, flags45B77/78 are0/1;
the genuine pre-read archive has SHA256
`ed80b8c5afaa4807f35442f0ca7c9888865b17ca16614c9581550fc41ba71e63`.
All source hashes remain unchanged. The twelfth WT service still has exactly
seven notifications/42 reads, no839 and no observed MIDI state2. Native key
callbacks remain20, and frame56 remains the SOS confirmation. This establishes
ordinary native queue progress, not an outgoing or connected call, speech,
speakerphone, headset operation or physical DSP completion.
