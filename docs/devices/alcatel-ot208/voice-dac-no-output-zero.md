# Native no-output voice-DAC zero

After the post-cancel [VAG_CON1677 command](afe-post-cancel-voice-gain.md),
native execution reaches a different80500208 consumer at08183F62. The clean
pre-read state is
`native-nosim-cancel-pre-analog13-20261104-172100/pre-cancel-analog13.ppst`,
SHA256 `9b498fa6659c105a140e79600c37fd7475ec565dec88c26372a79cbea635964a`,
CPU215750594/device610831418. It retains actual low13h, known mask1Fh and
unknown upper11 maskFFE0h. AM is2/0/27/27; the register queue is26/26 with
all four slots80500208/13h. Flags remain0000000001000000.

This consumer does not borrow the older080D8EE8 read's admission. Actual
08183F62 loads the H16 throughR1=80500200. LSL30 establishes that its known
low2 bits are nonzero; LSL28/LSR30 establishes that known bits3:2 are zero.
The native branches select08183FD6, which stores the independently knownR6=0
to80500208. The unknown upper11 stay only inR0 until08183FDA replacesR0
with14h. At08183FDC all fifteen retained registers and CPSR20000033 are
independent of those unknown lanes. Supplied original C around416155–416180
corroborates the no-active-output branch and its direct CPU zero.

All2048 possible upper-bit patterns execute the identical original path and
single H16 zero store, without an ordinary RAM write. The representative13h
therefore supplies no physical fullword, result, IRQ, power-off acknowledgment,
audio sample or completion. This proof records the CPU's own zero command;
it does not reuse a virtual commanded-off input.

The separate intrinsically disabled owner retains actual route13 ownership,
source analog history, registered L1AUDIO task, complete80-byte native frame,
queue/flags, code, registers and read/output timestamps. Board dispatch and
the independent global native-store hook must both observe the real zero
before its dedicated authority receipt is published. Every pending extra
device read/store or ordinary RAM write is diagnostic. Archives reject a
pending sequence. Historical validation uses owned data, not an expired frame.

The new nullable analog receipt preserves all old13,1Ch,zero/FF and shutdown
ledgers. Only low5 bits become representative0 with known1Fh/unknownFFE0h;
physical wholeword reads remain unsupported. No MIDI parent is manufactured,
no prior service budget is reset and no caller ACL or external input is added.
The exact V61 migration adds only the pristine new owner/nullable record.

The40 configured checks pass without skips:28 leaf cases, including both
store-hook orders and all2048 upper patterns, plus12 whole-state migration
and binding cases. The separate installed native replay reaches08183FDC
after11 admissions. Its real read is at device610831419, the zero store at
610831427, and the closed gate at CPU215750605/device610831429.
Ordinary RAM, IRQs, contacts and previous audio histories are unchanged.
`native-nosim-cancel-voice-zero62-20261104-172200/actual-voice-zero-gate.ppst`
has SHA256 `f4e0714a4bdea5d0d50dd7b1b824e35d33e15c5545dfdfaa158e105c37d106c0`;
all24780 graph nodes restore exactly and source changes are empty.

The first external driver's continuation left its test-only gate hook
installed and stopped at that same saved boundary again. The resulting
`RuntimeError` is preserved as a harness failure after the successful native
gate/archive, not additional execution or a production result. A fresh normal
restore without that host hook is the continuation source. Home return and
further native output remain separate acceptance milestones.
