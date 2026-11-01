# BSI boot context and inactive configuration

**CONFIRMED runtime:** after native scheduler dispatch into the unlocked L1
task, PC `08197FA8` reads a32-bit word from `80220008`. The code retains its
low16 bits in guest global `B9E36`. If the value is `ABCD`, it instead reads
the retained word at+10. This is guest boot context, not a measured RF response.
Original reference C `sub_1984FC`, lines436692–436694, supports that raw sequence.

**CONFIRMED manufacturer map:** `80220000` is the Baseband Serial Interface
(Table5, PDF page41). The
[MT6223 Rev2.10, section4.1](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=201)
maps+08/+10 to32-bit R/W `D0_DAT/D1_DAT`. Its control bit8 selects active-buffer
writes and bit3 starts an immediate transfer. Those definitions match native
control toggles and the `A7/AF` pair. The data registers' physical reset values
are unspecified.

**EMULATOR POLICY:** two configured unsigned cold-boot values initialize these
retained data latches, with explicit default0. They are virtual board inputs,
not handset reset measurements, factory identity or a transceiver response.
Exact32-bit stores replace only the selected latch; reads have no side effects.
Diagnostics retain configured inputs separately from current register values.

## Native inactive-slot initialization

**CONFIRMED runtime:** native L1 PC `0819855C` reads halfword `BSI_CON` at+00.
**CONFIRMED raw:** routine `08198558` clears SETENV bit8, writes20 to all44
slot-control registers, sets SETENV, repeats the44 inactive writes, programs
control `A7` and writes44 to `PAIR_NUM` at+1A4. The corresponding original C
is `sub_198AE8`, lines437166–437188. Slots0..39 use control offsets
`4+8*n`; slots40..43 use `144+10*n` for n=0..3.

The manufacturer defines CON's R/W-field reset0, data-slot event IDs0..19,
reserved IDs20..30, and ID31 for immediate transfer. SETENV selects the active
control buffer instead of the write buffer. The pair count can select up to44
slots. These definitions support the guest's inactive setup without a transfer.

The component now retains exact halfword CON configuration with IMOD bit3 clear,
the observed inactive slot value20 in separate write/active control banks, and
the observed pair-count write44. Unprogrammed slot/pair-count reads remain
diagnostic. It does not implement event validation or active-buffer data access.
Existing word-wide boot-data latches remain distinct from these halfword forms.

Event masks, active slot requests, immediate serial transfers and external RF
input remain diagnostic. In particular, CON `AF` triggers an unsupported command
and never receives an automatic success response. Validation:111 focused BSI
checks pass, including the complete native inactive setup and rejected transfers.
