# MCU clock-selector configuration readback

**CONFIRMED runtime:** after the actual DMA-idle read passed, the native IDLE
task reads H16 `80000118` at copied PC `40000EBA`, after69,920,778 admissions.
Before this read, the Board already retains the actual prior MCU-authored
configuration value771 (`0303`). The existing clock-setup write path accepted
that halfword earlier in the real boot. The comparison below is not its source.

## Primary register versus a requested clock

The [MT6223 Rev2.10 datasheet, section8.2.4, printed pages281–282](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=281)
defines CONFG+`0118` as MCUCLK_CON, a read/write selector register. Visual
inspection of the original table establishes the exact bit boundaries:

| Field | Bits | Defined reset | Meaning |
| --- | --- | --- | --- |
| MCU_FSEL | 3..0 | 3 | MCU dynamic-clock selection; values0..3 select nominal13/26/39/52MHz. |
| SRCCLK | 7 | 1 | External source frequency identifier:0 for13MHz,1 for26MHz. |
| ARM_FSEL | 11..8 | 3 | ARM dynamic-clock selection; values0..7 select nominal13..104MHz. |

These are configuration fields, not PLL lock, busy, clock-stable or completion
status. The actual selected output also depends on the PLL/source chain.
The manufacturer describes a bounded switching latency and software locking
delay; a retained selector read does not authenticate the physical waveform,
elapsed settling time or CPU instruction rate.

**DISPROVED reset inference:** neither the native comparison`0303` nor a
tentative bit6 interpretation`0343` represents the documented reset fields.
SRCCLK is bit7 in the visual table. The defined reset fields compose`0383`
with reserved bits excluded; a complete physical reset word is not inferred
from their unspecified bits. The emulator does not use any of these values as
an implicit reset answer at this port.

## Native writes and the IDLE comparison

The original-image supporting C `sub_D7478`, lines233570–233618, writes native
selector words`0703`, `0303`, `0101` or0 for its explicit modes. The native
code also adjusts EMI timing around selector changes. These are authored
configuration requests, not measured clock-frequency outputs. The exact
already-retained`0303` in the fresh unlocked execution is stronger evidence
for this read than the decompiler's inferred register types.

The copied IDLE code `40000E74..40000F53` matches external unlocked ROM
`0827D404..0827D4E3`, SHA256
`de167b79811c503c4f2f57b1c64123e7224c65eb228415ab0cdb74f4dfb4a7b5`.
At `40000EB8` it loads the CONFG base; `40000EBA` performs the halfword read;
`40000EBC` loads the comparison literal`0303`; `40000EBE` compares; and
`40000EC0` branches to `40000F14` on mismatch. A match continues to additional
native conditions at `40000EC2`. Supporting C `sub_27D518` has this predicate
at line599051.

## Compatibility change and limits

**EMULATOR POLICY:** the existing unlocked clock-setup owner may return an
exact H16 MCUCLK_CON value only when a prior native write has established it
in the shared configuration dictionary. The stored value must be an actual
unsigned16-bit integer. There is no reset fallback and no forced`0303` to
satisfy the IDLE condition. Other access widths, missing prior state, malformed
retained data and profiles outside that explicit unlocked clock policy remain
diagnostic. Existing clock writes retain their previous ownership; no new
clock module, speed calculation, status bit or acknowledgement is introduced.

The firmware's different branches remain meaningful: prior`0303` passes this
one comparison, while prior`0101` takes its ordinary mismatch path. Clock
output timing, physical PLL lock, source identity and sleep/wake behavior are
not established by this readback. No surrounding sleep request or system-wide
clock behavior is enabled by this evidence.

## Validation

`tests/test_ot208_mcu_clock_readback.py`:19 checks passed with the external
unlocked input. They verify missing-state diagnostics, readback of the actual
native0/`0101`/`0303`/`0703` words, exact halfword width, invalid retained values,
and unchanged original-image/disabled-clock scope. Two native regressions
execute the unchanged copied IDLE read/compare: written`0303` continues to
`40000EC2`; written`0101` branches to `40000F14`. Each reads exactly H16 once,
keeps the actual stored word, and produces no native memory write in the slice.
Firmware/reference files and the rendered primary table remain external;
reference C is not compiled.

## EMI timing companion in the same native switch

**CONFIRMED runtime:** after the discarded EMI fence at `40000ED0`, IDLE stores
state1 to `40006130` and passes mode0 through its ARM veneer `40004758` to
`080D6B30`. The native selector at `4000524C` is0, so the wrapper's ROM table
`0826DB94` selects Thumb callback`40001439`. The actual next read is W32
`80010000` at `40001494`, after69,920,818 admissions. This port already retains
the prior native word1,154,040,613 (`44C93F25`), not a reset guess.

The selected helper `40001438..400014D3` matches external ROM
`0827D9C8..0827DA63`, SHA256
`c22a12ca7c0681fc2df075deb1d24ab8def7f16aa3db24c57b6252bf4a4efa35`.
Its mode0 path is:

| PC | Effect |
| --- | --- |
| `40001494` | W32 read of the established EMI word at `80010000`. |
| `40001496` | Save that exact word to ordinary SRAM `40008300`. |
| `40001498` | W32 read of the established EMI word at `80010008`. |
| `4000149A` | Save that exact word to ordinary SRAM `40008304`. |
| `4000149E` | Author H16 MCUCLK_CON=0. |
| `400014A0..A4` | Execute the actual eight-iteration software delay. |
| `400014A8/AA` | Author W32 EMI words`44004203` at `80010000`/`80010008`. |

The [primary EMI definitions, section3.6.2, printed page81](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=81)
identify offset0 and8 as bank0/bank1 control registers EMI_CONA/B, with R/W
timing and mode fields. They are not transfer-completion status. The primary
clock-switch programming notes in section8.2.3 require EMI wait states to
change before increasing the clock and after decreasing it. Supporting C
`sub_27DADC`, lines599365–599418, describes these same four switch modes and
preserved EMI words.

**EMULATOR POLICY:** exact W32 readback at only `80010000` and `80010008` now
requires the unlocked memory-controller policy, completed remap state3 and an
existing actual unsigned32-bit native configuration word. There is no reset
fallback, forced wait-state word, new EMI completion or invented clock output.
The previous native write owner retains its scope. The readback lets the
firmware save its own values and issue its own mode0 writes. Other widths,
missing/malformed retained state, pre-remap and original/disabled-controller
profiles remain diagnostic.

`tests/test_ot208_emi_timing_readback.py`:24 checks passed with the external
image (43 combined with the19 MCUCLK checks). One executes the full selected
native mode0 helper, independently seeds two different prior EMI words,
verifies the exact two W32 reads and native SRAM saves, then observes the
actual H16 clock0 and two W32`44004203` writes. It does not synthesize a clock
frequency or alter the existing device-time policy. The other checks cover
missing state, width, malformed values and policy/remap boundaries. The live
continuation subsequently reaches the separate SLEEP_CON request3 at
`40000F10`; its sleep/wake semantics are separate evidence, not enabled by
these timing-register reads.
