# RTC counter-increment configuration

**CONFIRMED runtime:** the active unlocked continuation writes H16`1` to
`8021000C` at`08160F76`,62,991,818 admissions. Immediately before it, native
code reads`80210008`, clears bit2 and sets bit1, then writes that halfword
back at`08160F74`. This enables the RTC tick source and chooses second updates.
The capture remains external at`runs/cold-unlocked-debug-windows-20261102`.

The [MT6223 Rev2.10 manufacturer manual, section3.18, pages169–170](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=170)
identifies`RTC_CII_EN` at+0C: bits9:0 select counter-increment events from
one-eighth-second through year updates; bit0 selects second updates. Bit15
is the read-only write-in-progress indicator. Bits14:10 have no defined role.
This register is distinct from the IRQ status at+04 and IRQ enable at+08.

**CONFIRMED raw:** the unlocked helper begins`08160F54`. When its native
state byte`F6E1` is0, it changes that byte to1. Unless`F6E2` is1, it executes
the configuration above and returns normally. Original supporting C is
`sub_1613F0`, lines379181–379214; its original-image address differs from
the unlocked helper. No reference C is compiled or used as executable code.

**EMULATOR POLICY:** retain only the ten documented R/W enable bits, with
the existing zero-reset/immediate-write RTC policy. The frozen calendar
generates no counter updates, tick status or interrupts. The busy bit reads0
under the existing immediate-write policy; this is not a measured physical
commit delay. Attempts to write busy/reserved bits or use other access widths
remain diagnostic. Calendar, alarm fields and signatures remain native-owned.

Regression coverage includes native execution of the external fragment with
four prior IRQ-enable values, checking the exact two H16 stores. Additional
checks cover retained configuration, reserved/busy bits, access widths and
unchanged calendar/status. After the model was added in the held live machine,
execution continued to the essential DSP measurement read`500000B0` at
`080EB408`,63,148,617 admissions. That continuation does not establish RTC
time progression, Home or an interactive key transition.
