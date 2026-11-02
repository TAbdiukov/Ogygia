# Passive AFE configuration and write-only request retention

**CONFIRMED raw:** unlocked `080D8D1A..080D8D9A` uses halfword accesses to
initialize `80400000/0C/14/18/20/24` and `80500100/104/108/10C/110/200/204/208`.
It writes `7FFF` to `80400040`, then zero to44 following coefficients at four-byte
spacing through `804000F0`. Helper `081843B8` writes `40@80500104` and
`80@8040000C`. Supporting original reference C `sub_D8C8C` is at lines235482ff;
`sub_184670` is at416212ff. Raw widths/values take precedence over guessed types.

The [manufacturer register definitions, sections6.2 and9.2.6–7](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=247)
corroborate passive configuration separately from operation enables. Voice/audio
starts generate periodic interrupts. The equalizer coefficients are write-only.
Analog power and AGC controls also require behavior beyond retaining a setting.
Those starts are intentionally unsupported. Documented zero field resets support
initial passive values; returning zero for reserved or struck-out bits is
**EMULATOR POLICY**, not a full physical reset-word claim. `80500108` has a nonzero reset field and requires its native write
before model readback. `80500004` revision/identity is not implemented.

`AFEConfiguration` is a standalone helper; it returns `None`/`False` for unowned
addresses so the board can diagnose them. Owned accesses require exact16-bit
width and the narrow native startup values. Configuration reads retain accepted
values, while coefficient reads trap. No audio samples, interrupt, calibration
result, ready state or identity value is supplied. This records supporting
evidence and independently checked behavior; machine wiring and actual native
startup acceptance are separate steps.

## Native interpolation-path selection after the FIR copy

**CONFIRMED runtime:** after the native16-halfword upsampling configuration
copy, MED helper`080D8FDC` reaches H16`0900@80400024` at`080D8FF0`,
CPU184,940,025. The prior accepted word is`0100`; both voice/audio operation
controls remain0. The external checkpoint is
`cold-unlocked-runtime-debug-20261103/fir-copy-to-afe-0900-checkpoint`, diagnostic
SHA256`60c04133fc3e242b6a29415921fbf09e2051e59d9d8c3084ccddcbb6b31bfef8`.

Raw instructions clear mask`0C00`, write the retained`0100`, reread it, OR`0800`
and write`0900`, then return immediately. Original C`sub_184738`,
lines416258–416263, corroborates the same two updates. Matching supplied family
`afe2.c`, lines707–713, names the helper`AFE_SetSamplingRate` and performs those
same masks. Its comment about hardware EQ is supporting source context, not
proof that a DAC, filter or DSP algorithm has executed.

The visually checked manufacturer printed page249 identifies`80400024` as
`AFE_AMCU_CON1`. Its unstruck R/W fields include BYPASS[11:10] and ADITHON[8].
BYPASS encoding10 selects bypass of two interpolation stages, retaining the EQ
path; ADITHON remains1. The distinct`80400020.AAFEON` operation bit starts the
audio path and periodic interrupt generation. It stays0. This register table
has no struck-out ambiguity analogous to the VLB bit3 described below.

The narrow extension adds only the observed`0900` to the existing`0000/0100`
configuration values. It requires both operation controls to be known integer
zero before that new store. Reads retain the exact accepted R/W word. Unseen
`0800`, other bypass encodings, mono/mute/rate fields, wrong widths/types and
AFE operation/power starts remain diagnostic. No audio data, status, readiness,
completion or IRQ is generated; this is MCU configuration output, not a new
virtual hardware input.

26 new checks pass with0 skips, including an executable external-image helper
regression. Starting with the captured retained word`0100`, unchanged native
code executes read100/write100/read100/write900 and returns to`080D97D2`.
Other AFE words and existing IIR uncertainty are untouched, and ROM stays
unchanged. The broader relevant AFE union passes145 checks with0 skips and
one explicitly deselected unrelated exhaustive coefficient-discard check; that
discard algorithm was not changed. The new external evidence variable is
`OT208_AFE_BYPASS_CHECKPOINT`, alongside`OT208_UNLOCKED_FIRMWARE`. Missing
external evidence skips rather than passes. Subsequent audio/channel work,
physical audio, Home and key acceptance remain separate runtime milestones.

The root rerun includes the previously deselected exhaustive case:146 AFE
configuration/bypass/guard/VLB checks pass without skips or deselections in
13.93 seconds, with external firmware and the actual bypass checkpoint supplied.
This is the narrow configuration slice, not audio playback or Home acceptance.

## Native bit3 request with unknown physical meaning

**CONFIRMED raw:** after the DP_AUDIO_PAR echo, unlocked `08185528..32` reads
halfword `80400018` at `0818552A`, ORs8 into it, writes at `08185530`, then
returns. The external native-tail regression executes this read/store/return
using the existing passive-zero state. There is no sample, ready polling,
completion acknowledgement or generated hardware result in this tail.

The primary PDF page248 was visually checked. Its `AFE_VLB_CON` table and prose
strike out bit3's `VBYPASSIIR` name, R/W attribute, reset0 and IIR-bypass
description. Bits0..2 remain the documented loopback controls. Consequently the
physical bit3 function and readback are **UNKNOWN**; the surviving extracted
text alone must not be treated as a confirmed active field definition.

Optional `retain_iir_request=False` remains strict by default. When explicitly
enabled, only the exact halfword bus request8 is retained, and only while both
voice/audio operation controls are knownzero. This records MCU output only.
No filter or audio calculation, samples, readiness, completion or interrupt is
produced. Later reads of `80400018` stop diagnostically after this request;
neither8 nor0 is substituted as physical readback. A subsequent accepted native
zero overwrite restores the existing passive readback policy. Loopback modes,
AFE operation starts and other bit combinations remain unsupported.

The later guarded opaque echo at `080D8D4E` is distinct from that full native
zero overwrite. `record_vlb_masked_clear(value=0,pc=080D8D4E)` records its zero
representative once, while preserving unknown bit3. `word_known_mask(80400018)`
and snapshot metadata expose known`FFF7`/unknown`0008`; ordinary reads still
trap even when the representative bus word iszero. The Board callback performs
the single mutation after its separate guard validates the native store; the
global write observer verifies that store independently. A duplicate or wrong
callback traps. The partial echo does not increment full-zero-overwrite counts.
Only a subsequent genuine full native zero write releases the unknown bit.

Tests cover the strict default, exact width/value, unknown or active operation
gates, withheld readback, native zero overwrite and the real helper tail.

## Discarded equalizer workaround reads

**CONFIRMED primary:** Rev2.10 section6.2, page252, explicitly labels all45
`AFE_EQCOEF` halfword fields write-only. Its filter description does not establish
physical coefficient readback. Retaining the earlier MCU coefficient writes as
read responses would therefore be an unsupported inference.

**CONFIRMED raw:** actual unlocked execution reaches `080DA5D6` and reads
`80400040` after the reset helper `080DA5A0` has written each coefficient400
times. The helper then reads all45 words at four-byte spacing. Each result is
loaded intoR1. For indices0..43, `080DA5D2` overwritesR1 with the next index
shifted left2 before any use of the previous value. The last result survives
only until `080D9056`, whose literal load overwritesR1 with `80000300`. That
callee later requests `1000@80000318`; its request does not depend on a read
coefficient. Original referenceC `sub_DA524`, lines236964ff, loses these unused
loads in its decompiled final loop. The runtime and raw instructions prevail.

Supporting manufacturer-family source
[`audioeq.c`, fixed revision9837076](https://github.com/mtek-hack-hack/mtktest/blob/98370766a36fffb8b0dde1cc6dd144599ea184f6/%20mtktest%20--username%20qq413187589/N65/N65_V1/l1audio/audioeq.c#L973)
contains the corresponding `Audio_HW_FIR_Reset` sequence for a chip selection
includingMT6223/MT6223P. It assigns each read to an unused local and identifies
the reads as a workaround for MT6228. This supports the purpose of the access;
it does not establish a physical MT6223 return value or contradict the primary
write-only access type.

Optional `OpaqueAFECoefficientRead` is **EMULATOR POLICY**, disabled by default.
It requires the exact external unlocked image, unchanged live reset/caller/
discard code, the native saved return `081851F3` atSP+12, and all45 prior
MCU-authored coefficient requests. It admits only the45 sequential halfword
reads at `080DA5D6` with matching nativeR0 index andR5 base. Each opaque zero
representative remains under the common instruction/write guard until the
known R1 clobber executes. Any divergence, intervening guest write, wrong
width, frame, index or code stops diagnostically. Ordinary coefficient reads
still trap; no coefficient word becomes readable RAM.

For the first44 reads, release at `080DA5D4` requiresR0=index+1,
R1=4*(index+1), andNZCV=0. For the45th, release at `080D9058` requiresR0=1,
R1=`80000300`, andNZCV=`20000000`, preserving the native carry fromCMP45,45.
An external regression exhausts all65536 possible read words for each of the
two native discard paths and verifies identical known registers/flags with no
intervening write. A separate real45-read-loop regression verifies every access
passes through the short guard. These checks prove nonessential results for
the bounded native path; the physical write-only read value remains **UNKNOWN**.
