# No-SIM speakerphone cancellation and Home return

**CONFIRMED.** After the native “Luidspreker is aan” confirmation and Cancel,
the original helper reads `80400020` at `080D8EF8`. It clears bit 0 with a
halfword store to the same address, then clears the byte at `45B78`. The
supplied decompiler reference for `sub_D8E10` corroborates this sequence.
All 32,768 assignments of the unknown upper bits follow the same path, write
those bits only to the original halfword, and converge in registers and flags
at `080D978A`. The documented AAFEON mask is `0001`. The upper bits remain
**UNKNOWN**, with mask `FFFE`. Unrelated full reads remain diagnostic.

The operation requires the retained V64 virtual idle input, the actual queued
VAPDN request and the original AAFEON start record. Both store observers and
the ordinary flag write must run before the operation is recorded as complete.
V65 save states preserve those receipts. A closed MED programming record
retains its historical operation value only when its original `838` receipt
authenticates the captured programming fields. The current AFE latch stays
cleared. Live instruction checks compare the same original code bytes and
compute hashes only when recording or validating the receipt.

The run `resume-speaker-20261119` resumed the original pre-clear state and
reached `080D978A` at CPU 215908260 and device tick 610989084. After saving
and restoring there, unchanged firmware reached frame 69 at CPU 216277288.
The LCD shows “Plaats SIM”, “Opties” and “SOS”. Both Home screen IDs are
`36E5` and the native Options and SOS handlers are installed. Speakerphone
and route words are zero, the key ring is drained at 28/28 and all 30 edges
are released. Both archives restore the complete model. This verifies the
local outgoing UI, speakerphone toggle, cancellation and Home return. A
connected call and speech remain open.

Use `OT208_UNLOCKED_FIRMWARE` and `OT208_VOICE_AFE_OFF_RUN` pointing to the
original `native-nosim-virtual-audio-zero64-20261104-174500` capture. Run
`tests/test_ot208_no_sim_speaker_on_return.py` with `-p no:faulthandler`.
