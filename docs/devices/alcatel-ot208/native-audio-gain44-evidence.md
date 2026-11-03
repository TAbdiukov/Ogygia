# Native mode4 analog gain configuration

## Actual output and raw/C evidence

**CONFIRMED runtime:** after the second queued analog-zero command, CPU195386031
stops at H16 store80500200/0044, PC081AD114, SP4000795C. The complete external
`queued-analog-zero-next-native-boundary-checkpoint` has diagnostic SHA256
`cf911d72818029a9816bf925920f0d83a839a0198a884e003e07fbd6eae66b344`.
The old gain word is0077. Start reply2 is unused and native Sleep2 has not
returned; this write is independent of supplying that approved input.

Raw081AD0F8 selects a byte from ordinary native table45B24, indexed by mode4.
Its high nibble is4. At081AD104 the existing passive gain latch reads77;
the CPU retains mask0C00 and ORs the paired gain nibbles44, then performs
the observed halfword store. Supporting original C `sub_1AD830`, around
lines459914–459926, describes the same expression. The C is not compiled.

## Documented fields and an important variant contradiction

Primary MT6223 Rev2.10 pages309–310 identify MIXED+0200 as AFE_AAG_CON.
The low two nibbles are R/W gain controls; mute controls occupy bits8/9.
Its documented field mask is03FF. The actual44 sets only the two documented
gain nibbles, with neither mute nor operation/status bits enabled. Physical
gain, samples, sound and analog execution remain **UNKNOWN**.

**DISPROVED:** raw mask0C00 is not this primary document's mute mask.
The matching family source calls those other lanes ADC_COUPLE/AVCM_MODE,
while this primary leaves bits10/11 reserved. That cross-variant comment does
not establish OT-208 semantics. No new R/W or physical-read authority is
assigned to those lanes. The current authored77 has those bits clear.

The exact passive AFE configuration whitelist adds only44 alongside77.
Its existing explicit reserved-zero/readback convention is unchanged; no new
reset value, hardware input, engine completion or interrupt is introduced.
Other values, widths, operation controls and unknown ports remain diagnostic.

## Validation and next actual boundary

The two new checks plus existing AFE checks pass89 tests without skips.
The actual-capture native test executes the original RMW, using the real
mode4 table byte, and observes exactly H16 read77/write44. Ordinary RAM/SRAM
remain unchanged. Other gain values, wider/narrower stores and changes to
other AFE controls are rejected or preserved as appropriate.

Actual continuation accepts44 and executes the following CPU zero store
to58000228. It next dequeues a third analog pair80500208/FF at080D8EAA,
CPU195387916, SP40005C14. Queue producer/consumer is3/3, with unchanged
FF/0 slots plus the newFF slot. Complete external
`native-gain44-to-third-analog-request-checkpoint` diagnostic SHA256 is
`92ae6ff26488e7aa465bc58c993043ea49fdd9f4de2b1a3b3cd5b5f41f28cf2ee`.
The third output remains a separate strict boundary. Start2 remains unused,
native key callback count0 and frame14 remain unchanged. No commit or
desktop action occurred.
