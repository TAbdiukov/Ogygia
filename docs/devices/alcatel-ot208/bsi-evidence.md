# BSI retained boot context

**CONFIRMED runtime:** after native scheduler dispatch into the unlocked L1
task, PC `08197FA8` reads a32-bit word from `80220008`. The code retains its
low16 bits in guest global `B9E36`. If the value is `ABCD`, it instead reads
the retained word at+10. This is guest boot context, not a measured RF response.
Original reference C `sub_1984FC`, lines436692–436694, supports that raw sequence.

**STRONG INFERENCE:** `80220000` is the Baseband Serial Interface. The
[MT6223 Rev2.10, section4.1](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=201)
maps+08/+10 to32-bit R/W `D0_DAT/D1_DAT`. Its control bit8 selects active-buffer
writes and bit3 starts an immediate transfer. Those definitions match native
control toggles and the `A7/AF` pair. The data registers' physical reset values
are unspecified. This layout does not match the documented hardware divider.

**EMULATOR POLICY:** two configured unsigned cold-boot values initialize these
retained data latches, with explicit default0. They are virtual board inputs,
not handset reset measurements, factory identity or a transceiver response.
Exact32-bit stores replace only the selected latch; reads have no side effects.
Diagnostics retain configured inputs separately from current register values.

Only+08/+10 are implemented. Controls, event masks, immediate serial transfers
and external RF input remain diagnostic. In particular, `AF` is not accepted as
an automatic success command. Later native use must establish the next required
behavior before that scope expands.
