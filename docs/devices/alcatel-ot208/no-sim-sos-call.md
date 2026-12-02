# Native no-SIM SOS confirmation and tone configuration

The unlocked no-SIM Home's SOS softkey reaches the firmware's emergency-call
confirmation. It fills the number112 itself; no number buffer or native message
is written by the host. This confirms the native confirmation screen, not an
outgoing, connected or audible call.

## Native route and saved evidence

The seed is `native-warm-menu-20261104-082600/native-warm-home.ppst`, SHA256
`71fb0ddfcc44b21068e220e8dcbc23b48e0083be2f1a8440a4d910a43bbf8ffa`.
Its existing selected profile uses virtual-no-ATR SIM failure/retry and reusable
virtual audio epochs. The run imports immutable Git source
`ed9770b9b8c4ff17e73f5d4489c24b6f1ee34506`, with the native helper copied and
hashed separately. There is no desktop, cursor or OS-key input.

In `native-nosim-sos-20261104-160200`, internal matrix contact24 down/up passes
through the original keypad conversion to UI11. Its actual handlers are
080B24B9/down and080B24E5/up. At CPU206884933/device470138160, frame56 shows
Dutch “Alarmnummer bellen?” with “Ja” and “Nee”; screens712C6/8 are36EE and
the native UTF16 buffer735C contains112. The matrix is released and both ring
entries are consumed. The complete `native_sos_candidate.ppst` has SHA256
`1c91ac535da3bdf0da2345a8a21dbb830f66f77f65829b61480a74f8c56643dc`.
Native raw pixels have SHA256
`4a82a43dba42ec3ef125f954c27af2401b7464c9fa1f241eb46ca432e65fca55`.
The two native callbacks increase the existing count18 to20.

The confirmation's Yes controls are LSK/UI10 and OK/UI20, both registering
08080B9D/down and08080BCD/up. A later internal contact18 down/up is released
normally, but remains pending while the firmware services audio. The complete
`native-nosim-sos-confirm-20261104-160500/released-yes.ppst` is SHA256
`e09b52fb00cc04d87e3709c54446f0bf6e3b896450a3034e546f58a1cc1c3811`.
The Yes handler has not yet executed in the captured prefix. An independent
continuation without a new contact reaches the same audio read, establishing
that this comfort tone was already queued by the SOS confirmation.

## Ordinary audio configuration, not engine status

The first blocker is H16 read80400024 at0817CB3E. A read-only pre-instruction
hook captured `native-nosim-sos-afe-pre-20261104-160700/pre-configuration.ppst`,
SHA256`8b5c8d139c3287a8a2dffb7b551f259eb86dcb89cbf06a26bea9318123e9c772`,
CPU206892785/device470146012. The ordinary configuration latch contains900;
the separate audio-operation request80400020 remains1, with its physical
engine state unknown.

Raw0817CB20 selects a tone record, loads the configuration atCB3E, ORs3C and
stores it atCB44, then calls0818466C. Supporting original C `sub_17CF14`,
lines407503–407531, shows the same operation. The supplied family
`l1audio/tone2.c`, `tonePlayOn`, calls this hardware mute during tone playback.
The manufacturer MT6223C Rev2.10 printed pages249–250 identify CON1 fields
AMUTEL/R[3:2] and ARAMPSP[5:4] as R/W mute/ramp configuration. They are not
ready, completion or sample-status bits.

The completed first AFE start receipt now delegates later ordinary CON1 accesses
to the existing configuration latch. It does not authorize callers by PC or
consume another first-start token. The original first read/reassert records
remain unchanged. The passive latch accepts the observed93C word and retains
it for exact-width reads. Other unseen words remain diagnostic. The original
900 startup/off-state guard is unchanged; this is not an address-wide shadow.
Operation20 reads, stop/restart requests, DSP results and interrupt generation
retain their existing uncertainty and owners. Reserved-zero/passive retention
remains emulator policy, not complete physical readback.

The new installed test executes the real read900/OR3C/write93C and stops at
0817CB46 after four native instructions, CPU206892789/device470146016. All
first-start receipts and old input histories remain intact. Completed MED
snapshots report the new current latch value, while their captured accesses
stay unchanged. A normal save/reload compares the complete graph exactly.
The configured related AFE suite passes218 checks without skips, including
old native configuration tests and exhaustive discarded-read checks.

The actual two-module overlay run
`native-nosim-sos-tone-config-20261104-161000` retains a complete post-store
archive `native_tone_con1_written.ppst`, SHA256
`5f925477f1f965e58ff2edc880f67d70e54761f68269694632593f36d41b5f3e`.
It then reaches a separate fresh-WT queue-context guard at080E90CE,
CPU206898087/device470151314. Native callbacks remain20 and frame56 remains
the confirmation. Its AM queue contains a pending ordinary tone callback;
that coexistence is the next investigation. Source hashes are unchanged and
no extra contact or virtual hardware input is supplied by this continuation.
Speakerphone, headset, outgoing-call and speech milestones remain open.

## Pending Yes callback evidence

**CONFIRMED:** the later clean pre-VAPDN archive, SHA256
`68a2814deeaa341c30c03fdfcb3e977cc7c812929eb547e2ecd05dd973ff283e`,
still holds screen36EE and the native NUL-terminated112 buffer. Its current
Yes dispatch slots atA02FC contain08056475/down and08019421/up. The down
target is a native `BX LR`; the up target starts the substantive action.
The generic key handlers08080B9D/08080BCD call these slots after updating
their own pressed-state flags. A later run must drain the actual release;
invoking a callback directly would not establish native keypad acceptance.

**STRONG INFERENCE:** unlocked08019420 matches family C `sub_19314`,
lines47184–47226, by its two flag stores and complete branch/call sequence.
The unlocked branches call0800AD14,08030270,0803211C,0801A710,08045AE0 and
0801A768. The family has different function offsets, so its addresses must
not be substituted. These are lookahead trace points, not completed calls.

At this initial capture, the retained tone wait had not allowed the callback
to execute. A later [native wait continuation](voice-dac-native-wait.md)
reaches the actual Yes release and native L4/MMI messaging. An accepted
outgoing-call screen, network connection and speakerphone controls remain
**UNKNOWN**.

## Early no-SIM SOS choices

**CONFIRMED.** Both reported stops at `080E90CE` reproduce from early
confirmation saves with the real unlocked image. The second and third WT
owners expected a MIDI-only AM queue. The actual MED `157A` replacement
arrives after the firmware has independently consumed `VoiceOn`
(`08184E05`). This leaves AM bits `0x12`, a drained analog queue ending in
the MCU's H16 `0x13` store, and one extra consumed AM entry. The second
request uses AM cursor 4 and the third uses cursor 6. The original
MIDI-only histories retain their original guards.

The native MIDI-off callback retains AM bit 1 and omits the `839` notification.
The existing same-word `DP_AUDIO_CTRL2` mask-and-clobber proof covers this
branch. It leaves the upper fourteen bits unknown. The replacement program
runs the native 16-halfword FIR copy, the authored `93C → 13C → 93C` MED
configuration sequence, the bit-0 AFE operation echo, and the `838` producer.
The selected virtual request-cycles policy gives that fresh keypad-tone
request one idle input and one start input after the first native Sleep2.
It tracks the accepted SHERIF cursor across the wait and rejects a second
control write. It does not synthesize `839` or DSP samples.

For Yes, the native `157C` stop-by-string packet then owns a separate
seven-event stop. A matched replay with this stop unhandled reached the
original `jsmf.c:2019` timeout. The new route retains the actual packet,
prior start and analog queue before admitting it. The original firmware
performs the stop, L4/MMI exchange and rendering.

Three headless tests start from untouched firmware-generated confirmation
saves and drive the native keypad matrix. They check both key callbacks,
the drained ring, the resulting pixels, and save-state reload.

| Choice | Earlier WT stop | Firmware result | RGB565 SHA-256 |
| --- | --- | --- | --- |
| No | Second | No-SIM standby, `36E5` | `b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc` |
| Yes | Second | Outgoing SOS setup, `2722` | `7e08ba524c7e4bec0410e72ac35f64fe0c1884a5a795b3e721607e38b65ead2b` |
| Yes | Third, after Down | Outgoing SOS setup, `2722` | `7e08ba524c7e4bec0410e72ac35f64fe0c1884a5a795b3e721607e38b65ead2b` |

The regressions use `OT208_EARLY_NOSIM_SOS_RUN` to find the external
`no-control` and `yes-control` archives and their matching profiles. The
outgoing screen is local firmware behavior. Physical DSP completion and
cellular call establishment remain **UNKNOWN**.

### SOS confirmation with reused padding

The later no-SIM **SOS → Ja** capture stopped at the native `jsmf.c:2019`
timeout (`081D3EAC`, return `0821AE77`) with the playing state still 3,
after the second request's earlier stop completed. Its new MED `157C`
parameter held `01 00 06 00 00 00`; a verified earlier run held
`01 00 06 00 00 01`. The unlocked producer at `0810B8A0` allocates six bytes
and stores its only payload byte at `+4`; the reference C's stop helper
and `sub_21AC28` corroborate why the unchanged firmware waits for state 2.
The last byte is padding and stays in the receipt without selecting the
handler. The stop still requires the prior owned VoiceOn, the seven-stage
replacement start, the correct packet/frame, the native AM/register queues,
and its own seven notifications. No assertion is bypassed.

The fresh-reset replay used padding `00`, the same allocation `1092C`, and
AM6/6 with register queue 7/6 at the third stop. The paired earlier replay used
padding `01`. Both reach native screen `2722` and a drained key ring `04/04`.
A much earlier Yes press, before the confirmation frame is rendered, has
a separate pending VoiceOn request (AM4/3). The emulator records the same native stop byte, waits for the CPU to consume VoiceOn and publish queued H16 13, then schedules the first existing virtual stop notification after one observed AM service interval (160,000 device ticks). The earlier deadline did not preserve cleanup before the next FIR. This interval is an emulator scheduling choice, not physical DSP timing. The seven-event sequence is unchanged. The rapid replay reaches 2722, drains 04/04, and reloads its native ownership receipts.

The same cold checkpoint and key hold on the preceding implementation
(`d2451af`) leave the display at `36EE` and reproduce the exact assertion at
device tick 292,590,834. With the fixed admission the unchanged firmware
reaches `2722` by device tick 234,328,224.
