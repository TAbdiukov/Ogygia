# Native unlocked no-SIM standby

The unlocked image reaches its native persistent no-SIM application screen:
Dutch **“Plaats SIM”**, with **Opties / SOS** softkeys. This establishes the
no-SIM standby GUI milestone. A physical host-key event causing a visible UI
transition remains OPEN. SIM-present idle and cellular registration are UNKNOWN.

## Cold execution and captured pixels

**CONFIRMED runtime:** an independent reset uses the normal checked-in unlocked
profile from source commit `88d70472a4e9e394c43af195fadd2363ac572f7d`. No runtime
model upgrade or guest CPU/RAM patch is used. The configured virtual-board
inputs remain explicit, including exactly one approved initial playback test2.
The normal boot-power policy holds mapped contact6 and releases it after the
logo. These two recorded edges are not a postboot or physical-host-key test.
The external source manifest's shorthand “no synthetic contacts” is corrected
by a preserved `scope-amendment.json`; the original manifest is not rewritten.

After the five-frame native startup animation, LCD transfer8 completes at
CPU194,612,953, PC081A2AD4. The complete external checkpoint is:

`runs/cold-unlocked-normal-standby-20261103/native-no-sim-screen-before-key-checkpoint`

Its diagnostic SHA256 is
`376cc7cf3a1a6d278632ec89e16d4e8801f40fcbdbbc41cda9bfab2f87bbd06f`.
Matching RAM/SRAM, trace, source manifest, native PNG and RGB565 remain external.
All16,384 pixels are projected from native RAM59CE0 through native LCD
descriptors. Raw SHA256 is
`b004b92e0fdf36b14ed040e8c9a5e6dd418e28ac243b65667d35c0f406e5a9cc`.
The host draws no standby text, icons or controls into these pixels.

**CONFIRMED raw and runtime:** entry0801C53C selects screen36E5 and writes
ENTER_SIM_INSERTION5 at7740. Current/previous screen IDs712C6/712C8 are36E5;
entry/exit callbacks712D0/712D4 are0801C53D/08021995. Saved return29370 is
0801C5D9. Native startup gates have cleared except7735=1. Supporting original
C `sub_1C430` and matching family `SimDetection.c` name this the no-SIM
insertion screen. It is distinct from the SIM-present `IDLE_SCREEN_ID`.

The native receive job now contains target/issued/consumed/result-producer2740.
This ordinary CPU-side completion does not complete the2740 captured DSP
command records: all remain pending. The approved receive provider has issued
exactly8208 continuation words and rejects serial2741. The initial audio reply
has been spent once; sound, later DSP replies and playback completion remain
unsupported.

## Drawing precedes input readiness

**CONFIRMED raw:** transfer8 pauses inside the renderer before entry0801C53C
finishes registering its softkeys. At that instant LSK-upA0300 is still the
native no-op08056475. Treating a rendered frame as completed key setup would
be incorrect.

Unchanged execution continues to0801C642 at CPU194,613,970. The firmware itself
installs LSK-up0801C259 and RSK-up08051E65 atA0300/A030C. A separate complete
external `native-no-sim-key-setup-complete-checkpoint` has diagnostic SHA256
`45d788e4343d552019ab5c47478e2f1be90e535e30d1395cdcbfddbbf2101559`.
No postboot contact has been delivered at that checkpoint. Passive audio-stop
observers were installed before advancing, with no guest-state change.

**STRONG INFERENCE, not executed acceptance:** LSK-up0801C258 selects Options
screen36E4/menu01C3 through renderer0804DBFC. The internal contact test on the
separate controlled run reaches normal native key preprocessing, then waits
synchronously for startup-melody stop. See [the actual downstream wait](keypad-down-up-native-audio-stop-evidence.md).
It has not yet invoked the UI callback or displayed Options. No desktop,
cursor, focus or OS key automation is used.

## Regression scope

`tests/test_ot208_no_sim_standby.py` checks the complete normal-profile capture,
screen identity, native job counters, finite input budgets, exact native pixels
and descriptor projection. Its isolated unchanged-CPU registration fragment
proves native LSK/RSK-up installation without callbacks, RAM-table patches or
an MMIO map; the separate actual ready capture confirms the same result in
the cold run. It does not claim a full boot rerun or physical-key acceptance.

Use external `OT208_UNLOCKED_FIRMWARE` and `OT208_NO_SIM_STANDBY_RUN`. Missing
optional evidence skips; configured missing or incorrect evidence fails.
