# Native local TEST SIM Idle/Searching screen

The unlocked firmware reaches its SIM-present Idle screen with the labelled
local synthetic TEST SIM. The native LCD displays **Searching**, the clock,
music/battery icons, an animated search image and **Radio / Dir.** softkeys.
This is the native searching branch of Idle, not cellular registration or a
physical card/network result. No postboot key was supplied in this run.

The fixed complete checkpoint is
`runs/test-sim-after-capacity-20261104-095000/checkpoint-206862495.ppst`, SHA256
`7dd784132decaeefff9f0135a27566f96e760a73a875872ab3c84f85b1682464`.
Use the adjacent diagnostic's `settings` to construct its historical profile.
It contains 109,060 complete graph objects at CPU206862495/device334968224;
the [trusted graph capacity](save-state-graph-capacity.md) preserves every
history beyond the previous host limit. The immutable execution source is
`research/checked-v47-graph-capacity-20261104/source`, original checked V47 plus
only that host capacity addition. Later RF/audio working changes are absent.

The unchanged continuation reaches its original CPU221223769 ceiling with
123 native LCD transfers, 139 card transactions/DMA starts, all 8208 words of
the existing finite receive-job provider, no error, no archive refusal and
`source_changes=[]`. All 2740 captured DSP commands remain pending in their
owner; ordinary CPU job retirement does not establish DSP execution. The
first initial audio test2 has been consumed once. No WT stop, keypad-tone
reply, postboot matrix edge or native key callback has occurred here.

## Screen identity and released keypad

**CONFIRMED raw and captured RAM:** current/previous screen IDs at 712C6/712C8 are
11001 (`2AF9`). Entry08013D34 loads that exact literal at 080140F8 and calls
the native screen-entry service with exit08020985. The original C
`sub_13C28`, lines 43123–43126, corroborates screen11001. Family
`IdleAppResDef.h:85` names `IDLE_SCREEN_ID`; `IdleApp.c`'s
`mmi_idle_entry_searching_screen` explicitly draws this Searching category.

The registered softkey-UP handlers are08193E25 and0809EE21. Digits, Star and
Hash have the native DOWN handler08027E7D; their empty Star-UP slot is expected
for this Idle branch. End-DOWN is0800DECD and long-End08052C11. This differs
from the earlier no-SIM insertion screen's Star-UP registration. These are
installed routes, not an executed key transition.

The matrix is released, the keyboard ring is 0/0, cached banks are all FF, and
the only two recorded edges are the existing boot-power press/release.
Native keypad IRQ7 is registered and unmasked. No cursor, focus or OS-key
automation was used.

## Pixels and validation

At the fixed checkpoint, native frame51 is the full 128×128 canvas from RAM59CE0,
even though its latest animated update has a smaller ROI. All 32768 raw bytes
match RAM exactly. Raw SHA256 is
`8488e7b061dc97c3c4243a7803493d27413b6cbcbef5d5834c1eb8fdd510005c`;
RGB SHA256 is
`f2dc9fbc8300b1909775e5087ed2ff87842932c276eae25b4e1c05bf3f38922e`.
The read-only inspection, PNG and RAM are in
`standby206-inspection/` beneath the run. The host supplied no screen text.

Five configured capture/native-state regressions pass, zero skipped, including
normal save/load with complete graph/CPU/blob equality and another 500 native
admissions on both restored copies. Use external `OT208_UNLOCKED_FIRMWARE` and
`OT208_SIM_STANDBY_RUN`. This milestone does not establish physical keyboard
acceptance, successful RF/network operation, physical SIM timing or sound.

The normal shared-window check independently presents the exact same pixels;
see [shared UI acceptance](shared-host-window.md#native-test-sim-standby-preview--2026-11-04).
It corrects an earlier visual transcription of the right softkey as Menu.
The original inspection PNG, shared LCD crop and native post-run image all
retain RGB SHA256f2dc9f…8922e. The literal handler0809EE21 is recorded above;
its semantic identity is not inferred from the earlier mistaken label.
