# TDMA counter, inactive interrupts and passive startup timing

The explicit unlocked image executes these accesses. Physical clock calibration
remains **UNKNOWN**. The model does not generate TDMA interrupts or radio events.

## Native counter sampling

**CONFIRMED runtime:** the live unlocked run reaches halfword read `80200000`
at copied SRAM PC `40001B66`. Its getter starts at `40001B50`, matching unlocked
ROM `0827E0E0` and original ROM `0827E1F4`. The getter disables IRQ/FIQ through
native ARM code and combines the prior interrupt mask with the sampled counter
in the high halfword. Already-disabled callers receive the native `FFFFFFFF`
sentinel. The matching restore routine `40001B74` samples again, handles a wrap
through `80200004`, restores the prior mask and reports long critical sections.
Original reference C `sub_27E1F4/sub_27E218`, lines599850–599900, supports the
raw interpretation; its types and optimized reads are secondary evidence.

The manufacturer [MT6223 Rev2.10, section7.1 and register map](https://device.report/m/c9e153670c7ff6adbf1a964e21b7c7c3d0dd289b0269585cf77c5287654a6581.pdf#page=258)
describes continuous counting through the wrap value, inclusive. The map on
PDF page265 identifies `TQCNT` at+00 as a 14-bit read-only counter, and
`WRAP/WRAPIMD` at+04/+08 with reset4999. TQCNT's reset phase is unspecified.
Section7.2's map on PDF page272 separately identifies the 24-bit RTC-domain
`RTCCOUNT` at+230. These are distinct clock domains.

**EMULATOR POLICY:** `TDMAClock` advances using the shared monotonic instruction
count, initially32 instructions per qbit, with fractional instructions retained.
Counter phase starts at zero when constructed. Repeated reads at the same
instruction count do not advance time. These choices establish neither handset
frequency nor a calibrated ratio to RTCCOUNT. Reasserting the existing4999 wrap
is supported; changing the wrap remains diagnostic.

## Inactive interrupt positions

**CONFIRMED runtime:** native PC `080EDC94` writes halfword10000 to `80200014`.
**CONFIRMED raw:** the next stores at `080EDC96/98` write the same position to
+18/+10. Original C `sub_EDADC`, lines256623–256655, shows the matching disable
branch and its subsequent wrap/event-latch setup. The other branch programs
in-frame positions3381/2756 and enables events; it requires additional behavior.

The manufacturer map identifies+14/+18 as MCU and+10 as DSP interrupt positions.
Section7.1 describes counter/event equality comparisons and separately latched
event values. Position10000 exceeds the current0..4999 range, so it cannot
match. The implementation retains this exact observed inactive position for
+10/+14/+18 and exposes readback after programming. It supplies no guessed reset
value for an unprogrammed position and makes no active-buffer or IRQ claim.
The native sequence next reads+0C (`EVTVAL`), adds2, reasserts wrap4999 and
writes4939 to+0C before waiting for the counter to leave and revisit its target.
The model retains documented EVTVAL reset0 and this exact4939 write as passive
configuration. With the wrap unchanged and interrupt positions out of range,
this requires neither an active-buffer transfer nor generated interrupt.
In-frame or other unobserved positions, event enables, changed wraps and pause
behavior remain diagnostic.

## Passive baseband startup timing

**CONFIRMED runtime:** after the two AFC configuration writes, unlocked L1
reaches halfword `2F00` to `80200188` at PC `08198512`.
**CONFIRMED raw:** the same native routine reads three external-image halfwords
at `0826DBDC/DE/E0`, then stores them to `80200188/18C/190` at
`08198512/18/1E`. Its next store at `08198520` writes halfword zero to
`80200180`. Original reference C `sub_198A68`, lines 437143–437146,
supports this sequence; the native stores establish their widths.

Manufacturer section 7.1.1, PDF page 264, and Table 35, page 269, identify:

| Offset | Register | Retained fields |
| --- | --- | --- |
| `180` | `DTXCON` | Four transmit suppression flags, bits 0–3 |
| `188` | `BDLCON` | RX ADC setup bits 8–15 and hold bits 0–5 |
| `18C` | `BULCON1` | TX DAC setup bits 8–15 and hold bits 0–7 |
| `190` | `BULCON2` | APC hysteresis bits 0–7 |

Page 264 was visually checked from the external primary PDF (SHA256
`8b23c73ad3f610ba640be676079352859f462f942145c9a0125f91e2d65dfb0c`).
The broad 16-bit `BDLCON` row in Table 35 does not define its reserved bits
6–7; the detailed field table establishes the implemented `FF3F` mask.
The map provides no reset values for these four registers, so an unprogrammed
read stops diagnostically. Programmed defined fields are retained for readback;
reserved bits read zero by explicit emulator policy. No window, ADC/DAC signal,
event-latch propagation, transmit activity or interrupt is generated. All event
enables remain unsupported, preserving the boundary around this passive slice.

Validation: TDMA unit checks cover counter progression, inclusive wrap,
fractional timing, widths, monotonic clock checks, inactive-position readback
and rejected active/unknown behavior. Passive startup checks cover the native
store order, independent readback, detailed field masks, exact halfword widths
and uninterrupted counter progression. Real-image evidence records the actual
getter, inactive-position and first baseband-configuration arrivals; it does
not establish later event delivery or GUI interaction.
