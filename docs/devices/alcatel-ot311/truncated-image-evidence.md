# OT-311 missing high image window

## Observation

**CONFIRMED.** The supplied repair dump is `0x1A0000` bytes. Native reset
literals and scatter sources place that dump at `0x03C00000`, so the last
mapped byte is `0x03D9FFFF`.

**CONFIRMED.** Thumb code in the supplied image issues 1,859 BL/BLX-form
calls to 171 unique destinations in `0x03DA0000`–`0x03DFFFFF`. The first
Thumb veneer sequence after scatter includes `BL #0x03DFC12C` at
`0x03C0142C`. Runtime execution after the configuration reads reaches
`PC=0x03DFC248`, `LR=0x03C1DC0F`.

**CONFIRMED.** Those high addresses are outside the dump:
`0x03DFC248 - 0x03C00000 = 0x1FC248`, which is past `0x1A0000`.

A 2 MiB flash view would end at `0x03E00000`. The missing `0x60000` bytes are
exactly the high window this boot path needs. No other OT-311 dump was
present beside the identical repair archives.

## Policy

The emulator maps only the supplied bytes. It does not pad the window with
`FF` or synthesize library code. Default `high_window_hle` handles only
established caller ABIs; unknown high-window calls trap. With HLE disabled, a
fetch or execute into the unmapped high window stops with the missing-image
diagnostic. A later complete image that still carries the same vector table
can be mapped at its real length.

The first firmware clear frame is reached through guarded HLE. The no-SIM
screen and the key milestone stay open. See
[runtime milestones](runtime-milestones.md).
