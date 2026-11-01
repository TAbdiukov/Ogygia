# TDMA counter and inactive interrupt positions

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

Validation: TDMA unit checks cover counter progression, inclusive wrap,
fractional timing, widths, monotonic clock checks, inactive-position readback
and rejected active/unknown behavior. Real-image evidence above records actual
getter and first inactive-position arrival; it does not establish later event
delivery or GUI interaction.
